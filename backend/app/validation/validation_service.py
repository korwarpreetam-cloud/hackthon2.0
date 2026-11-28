import uuid
from datetime import datetime, timezone
from typing import List, Optional, Dict, Any
from sqlalchemy.orm import Session

from backend.app.models.document import Document
from backend.app.models.context import DocumentAccessPolicy
from backend.app.models.normalization import NormalizationRun
from backend.app.models.validation import (
    ValidationRun,
    EvidenceVerification,
    ValidatedClaim,
    ValidatedDecision,
    ValidatedEvent,
    ContradictionAssessment,
    SourceReliabilityAssessment,
    HumanReviewTask,
)
from backend.app.normalization.schemas import Layer4NormalizedKnowledgeOutput
from backend.app.normalization.normalization_service import NormalizationService
from backend.app.validation.enums import (
    ValidationRunStatus,
    EvidenceVerificationOutcome,
    ClaimValidationOutcome,
    ContradictionOutcome,
    ApprovalValidationOutcome,
    HumanReviewStatus,
)
from backend.app.validation.schemas import (
    Layer5ValidatedKnowledgeOutput,
    EvidenceVerificationRecord,
    ValidatedClaimRecord,
    ValidatedDecisionRecord,
    ValidatedEventRecord,
    ContradictionAssessmentRecord,
    SourceReliabilityAssessmentRecord,
    HumanReviewTaskRecord,
    ValidationConfidenceDimension,
    ValidationQualityMetric,
)
from backend.app.validation.exceptions import (
    ValidationError,
    PermissionDeniedError,
)
from backend.app.validation.evidence.evidence_verification_service import EvidenceVerificationService
from backend.app.validation.claims.claim_validation_service import ClaimValidationService
from backend.app.validation.contradictions.contradiction_detection_service import ContradictionDetectionService
from backend.app.validation.decisions.decision_validation_service import DecisionValidationService
from backend.app.validation.temporal.temporal_validity_service import TemporalValidityService
from backend.app.validation.reliability.source_reliability_engine import SourceReliabilityEngine
from backend.app.validation.confidence.validation_confidence_engine import ValidationConfidenceEngine
from backend.app.validation.review.review_queue_service import ReviewQueueService
from backend.app.validation.audit.validation_audit_service import ValidationAuditService


class ValidationService:
    """
    Master orchestrator for Layer 5: Claim and Evidence Validation Engine.
    Consumes Layer4NormalizedKnowledgeOutput, executes multi-dimensional validation,
    enforces RBAC, and emits the standardized Layer5ValidatedKnowledgeOutput.
    """

    def __init__(self, db: Session):
        self.db = db
        self.evidence_service = EvidenceVerificationService(db)
        self.temporal_service = TemporalValidityService()
        self.claim_service = ClaimValidationService(db, self.temporal_service)
        self.contradiction_service = ContradictionDetectionService(db)
        self.decision_service = DecisionValidationService(db)
        self.reliability_service = SourceReliabilityEngine(db)
        self.confidence_engine = ValidationConfidenceEngine()
        self.review_service = ReviewQueueService(db)
        self.audit_service = ValidationAuditService(db)

    def check_permissions(self, document_id: str, caller_auth: Optional[Dict[str, Any]] = None) -> str:
        """Enforces access control and returns effective document classification."""
        doc = self.db.query(Document).filter(Document.id == document_id).first()
        if not doc:
            raise ValidationError(f"Document {document_id} not found")

        policy = self.db.query(DocumentAccessPolicy).filter(
            DocumentAccessPolicy.document_id == document_id
        ).first()

        classification = policy.classification if policy else "INTERNAL"

        if policy and policy.is_quarantined:
            user_roles = (caller_auth or {}).get("roles", [])
            is_admin = (caller_auth or {}).get("is_admin", False) or "admin" in user_roles
            if not is_admin:
                raise PermissionDeniedError(
                    f"Access denied: Document {document_id} is quarantined and requires admin privileges."
                )

        return classification

    def process_validation(
        self,
        document_id: str,
        layer4_output: Optional[Layer4NormalizedKnowledgeOutput] = None,
        caller_auth: Optional[Dict[str, Any]] = None,
        fx_rates: Optional[Dict[str, float]] = None,
    ) -> Layer5ValidatedKnowledgeOutput:
        """
        Executes end-to-end evidence and claim validation for a document.
        """
        classification = self.check_permissions(document_id, caller_auth)

        # Retrieve Layer 4 output if not directly passed
        if not layer4_output:
            norm_service = NormalizationService(self.db)
            layer4_output = norm_service.process_document(document_id=document_id, caller_auth=caller_auth)

        # 1. Create ValidationRun
        run = ValidationRun(
            document_id=document_id,
            normalization_run_id=layer4_output.normalization_run_id,
            status=ValidationRunStatus.RUNNING.value,
        )
        self.db.add(run)
        self.db.flush()

        try:
            # 2. Evidence & Provenance Verification
            evidence_verifications: List[EvidenceVerificationRecord] = []
            verified_map: Dict[str, List[EvidenceVerificationRecord]] = {}

            all_provenance_links = (
                layer4_output.provenance_records
                + [p for e in layer4_output.canonical_entities for p in e.provenance]
                + [p for c in layer4_output.normalized_claims for p in c.provenance]
                + [p for d in layer4_output.canonical_decisions for p in d.provenance]
                + [p for ev in layer4_output.canonical_events for p in ev.provenance]
            )

            for link in all_provenance_links:
                ver_rec = self.evidence_service.verify_provenance_link(link=link, run_id=run.id)
                evidence_verifications.append(ver_rec)

                target_key = link.source_record_id
                if target_key not in verified_map:
                    verified_map[target_key] = []
                verified_map[target_key].append(ver_rec)

                # Persist DB record
                ev_db = EvidenceVerification(
                    validation_run_id=run.id,
                    evidence_id=ver_rec.evidence_id,
                    source_document_id=ver_rec.source_document_id,
                    source_chunk_id=ver_rec.source_chunk_id,
                    quoted_text=ver_rec.quoted_text,
                    verification_status=ver_rec.verification_status.value,
                    exact_match=ver_rec.exact_match,
                    offset_validation_status=ver_rec.offset_validation_status,
                    comparison_method=ver_rec.comparison_method,
                    source_integrity_status=ver_rec.source_integrity_status,
                    validation_reason=ver_rec.validation_reason,
                    verified_at=ver_rec.verified_at,
                )
                self.db.add(ev_db)

            # 3. Claim Validation
            validated_claims: List[ValidatedClaimRecord] = []
            claims_dict = {c.normalized_claim_id: c for c in layer4_output.normalized_claims}

            for claim in layer4_output.normalized_claims:
                claim_evidences = verified_map.get(claim.normalized_claim_id, [])
                if not claim_evidences and claim.provenance:
                    claim_evidences = [
                        self.evidence_service.verify_provenance_link(p, run.id) for p in claim.provenance
                    ]

                val_claim = self.claim_service.validate_claim(claim=claim, verified_evidence=claim_evidences)
                validated_claims.append(val_claim)

                # Persist DB record
                self.db.add(ValidatedClaim(
                    id=val_claim.validated_claim_id,
                    validation_run_id=run.id,
                    normalized_claim_id=val_claim.normalized_claim_id,
                    canonical_claim_text=val_claim.canonical_claim_text,
                    validation_outcome=val_claim.validation_outcome.value,
                    supporting_evidence_ids=val_claim.supporting_evidence_ids,
                    contradicting_evidence_ids=val_claim.contradicting_evidence_ids,
                    temporal_status=val_claim.temporal_status.value,
                    confidence_score=val_claim.confidence_score,
                    explanation=val_claim.explanation,
                    unresolved_reason=val_claim.unresolved_reason,
                    created_at=val_claim.created_at,
                ))

            # 4. Decision Validation & Cycle Detection
            validated_decisions: List[ValidatedDecisionRecord] = []
            decisions_dict = {d.canonical_decision_id: d for d in layer4_output.canonical_decisions}

            for dec in layer4_output.canonical_decisions:
                dec_evidences = verified_map.get(dec.canonical_decision_id, [])
                val_dec = self.decision_service.validate_decision(
                    decision=dec,
                    verified_evidence=dec_evidences,
                    all_decisions_map=decisions_dict,
                )
                validated_decisions.append(val_dec)

                # Persist DB record
                self.db.add(ValidatedDecision(
                    id=val_dec.validated_decision_id,
                    validation_run_id=run.id,
                    canonical_decision_id=val_dec.canonical_decision_id,
                    decision_title=val_dec.decision_title,
                    stated_status=val_dec.stated_status,
                    approval_status=val_dec.approval_status.value,
                    authority_status=val_dec.authority_status.value,
                    approver_canonical_id=val_dec.approver_canonical_id,
                    authority_policy_id=val_dec.authority_policy_id,
                    decision_history_valid=val_dec.decision_history_valid,
                    cycle_detected=val_dec.cycle_detected,
                    supporting_evidence_ids=val_dec.supporting_evidence_ids,
                    explanation=val_dec.explanation,
                    created_at=val_dec.created_at,
                ))

            # 5. Event Validation
            validated_events: List[ValidatedEventRecord] = []
            for ev in layer4_output.canonical_events:
                temporal_out, temp_expl = self.temporal_service.evaluate_temporal_expression(ev.event_start)
                val_ev = ValidatedEventRecord(
                    validated_event_id=f"ve_{uuid.uuid4().hex[:12]}",
                    canonical_event_id=ev.canonical_event_id,
                    event_title=ev.normalized_title,
                    event_type=ev.event_type,
                    temporal_status=temporal_out,
                    occurred_date_validated=True,
                    participant_ids=ev.participant_ids or [],
                    supporting_evidence_ids=[],
                    explanation=f"Event temporal status verified: {temp_expl}",
                )
                validated_events.append(val_ev)

                self.db.add(ValidatedEvent(
                    id=val_ev.validated_event_id,
                    validation_run_id=run.id,
                    canonical_event_id=val_ev.canonical_event_id,
                    event_title=val_ev.event_title,
                    event_type=val_ev.event_type,
                    temporal_status=val_ev.temporal_status.value,
                    occurred_date_validated=val_ev.occurred_date_validated,
                    participant_ids=val_ev.participant_ids,
                    supporting_evidence_ids=val_ev.supporting_evidence_ids,
                    explanation=val_ev.explanation,
                    created_at=val_ev.created_at,
                ))

            # 6. Contradiction Assessment
            contradiction_assessments: List[ContradictionAssessmentRecord] = []
            for conf_cand in layer4_output.conflict_candidates:
                contra_rec = self.contradiction_service.evaluate_contradiction_candidate(
                    candidate=conf_cand,
                    claims_map=claims_dict,
                    fx_rates=fx_rates,
                )
                contradiction_assessments.append(contra_rec)

                self.db.add(ContradictionAssessment(
                    id=contra_rec.contradiction_id,
                    validation_run_id=run.id,
                    conflict_candidate_id=contra_rec.conflict_candidate_id,
                    conflict_category=contra_rec.conflict_category,
                    primary_record_id=contra_rec.primary_record_id,
                    conflicting_record_id=contra_rec.conflicting_record_id,
                    outcome=contra_rec.outcome.value,
                    is_genuine_contradiction=contra_rec.is_genuine_contradiction,
                    temporal_evolution_explanation=contra_rec.temporal_evolution_explanation,
                    currency_conversion_metadata=contra_rec.currency_conversion_metadata,
                    explanation=contra_rec.explanation,
                    created_at=contra_rec.created_at,
                ))

            # 7. Source Reliability & Independence
            referenced_docs = list(set([document_id] + [p.document_id for p in all_provenance_links if p.document_id]))
            reliability_rec = self.reliability_service.evaluate_source_independence(
                document_id=document_id,
                referenced_document_ids=referenced_docs,
            )
            reliability_assessments = [reliability_rec]

            self.db.add(SourceReliabilityAssessment(
                id=reliability_rec.assessment_id,
                validation_run_id=run.id,
                document_id=reliability_rec.document_id,
                independence_status=reliability_rec.independence_status.value,
                corroboration_count=reliability_rec.corroboration_count,
                independent_source_count=reliability_rec.independent_source_count,
                shared_lineage_document_ids=reliability_rec.shared_lineage_document_ids,
                reliability_explanation=reliability_rec.reliability_explanation,
                created_at=reliability_rec.created_at,
            ))

            # 8. Human Review Task Generation
            human_review_tasks: List[HumanReviewTaskRecord] = []

            # Review trigger: Confirmed Contradictions
            for contra in contradiction_assessments:
                if contra.is_genuine_contradiction:
                    task = self.review_service.create_review_task(
                        target_record_id=contra.conflict_candidate_id,
                        target_record_type="CONTRADICTION",
                        reason=contra.explanation,
                        priority="HIGH",
                        validation_run_id=run.id,
                    )
                    human_review_tasks.append(HumanReviewTaskRecord(
                        review_id=task.id,
                        target_record_id=task.target_record_id,
                        target_record_type=task.target_record_type,
                        reason=task.reason,
                        priority=task.priority,
                        status=HumanReviewStatus(task.status),
                        created_at=task.created_at,
                    ))

            # Review trigger: Circular Decision History or Unauthorized Approvers
            for dec_rec in validated_decisions:
                if dec_rec.cycle_detected or dec_rec.authority_status == ApprovalValidationOutcome.APPROVER_UNAUTHORIZED:
                    task = self.review_service.create_review_task(
                        target_record_id=dec_rec.canonical_decision_id,
                        target_record_type="DECISION",
                        reason=dec_rec.explanation,
                        priority="HIGH",
                        validation_run_id=run.id,
                    )
                    human_review_tasks.append(HumanReviewTaskRecord(
                        review_id=task.id,
                        target_record_id=task.target_record_id,
                        target_record_type=task.target_record_type,
                        reason=task.reason,
                        priority=task.priority,
                        status=HumanReviewStatus(task.status),
                        created_at=task.created_at,
                    ))

            # 9. Confidence Engine Assessment
            confidence_dim = self.confidence_engine.compute_confidence_summary(
                evidence_records=evidence_verifications,
                claim_records=validated_claims,
                decision_records=validated_decisions,
                reliability_records=reliability_assessments,
            )

            # 10. Quality Metrics Computation
            supported_count = sum(1 for c in validated_claims if c.validation_outcome == ClaimValidationOutcome.SUPPORTED)
            contradicted_count = sum(1 for c in validated_claims if c.validation_outcome == ClaimValidationOutcome.CONTRADICTED)
            auth_count = sum(1 for d in validated_decisions if d.authority_status == ApprovalValidationOutcome.APPROVER_AUTHORITY_VERIFIED)
            confirmed_contra_count = sum(1 for k in contradiction_assessments if k.is_genuine_contradiction)
            temporal_upd_count = sum(1 for k in contradiction_assessments if k.outcome == ContradictionOutcome.TEMPORAL_UPDATE)

            quality_metric = ValidationQualityMetric(
                total_claims_evaluated=len(validated_claims),
                supported_claims_count=supported_count,
                contradicted_claims_count=contradicted_count,
                decisions_evaluated=len(validated_decisions),
                authority_verified_count=auth_count,
                conflicts_evaluated=len(contradiction_assessments),
                confirmed_contradictions_count=confirmed_contra_count,
                temporal_updates_count=temporal_upd_count,
                evidence_integrity_score=confidence_dim.evidence_integrity,
                review_tasks_generated=len(human_review_tasks),
            )

            # Finalize run
            run.status = ValidationRunStatus.COMPLETED.value
            run.quality_metrics = quality_metric.model_dump()
            run.confidence_summary = confidence_dim.model_dump()
            run.completed_at = datetime.now(timezone.utc)
            self.db.commit()

            return Layer5ValidatedKnowledgeOutput(
                validation_run_id=run.id,
                document_id=document_id,
                source_id=layer4_output.source_id,
                title=layer4_output.title,
                status=ValidationRunStatus.COMPLETED,
                evidence_verifications=evidence_verifications,
                validated_claims=validated_claims,
                validated_decisions=validated_decisions,
                validated_events=validated_events,
                contradiction_assessments=contradiction_assessments,
                reliability_assessments=reliability_assessments,
                human_review_tasks=human_review_tasks,
                confidence_summary=confidence_dim,
                quality_metrics=quality_metric,
                created_at=run.created_at,
            )

        except Exception as e:
            self.db.rollback()
            run.status = ValidationRunStatus.FAILED.value
            run.error_message = str(e)
            run.completed_at = datetime.now(timezone.utc)
            self.db.add(run)
            self.db.commit()
            raise ValidationError(f"Validation failed for document {document_id}: {str(e)}") from e

    def process_batch(
        self,
        document_ids: List[str],
        caller_auth: Optional[Dict[str, Any]] = None,
    ) -> List[Layer5ValidatedKnowledgeOutput]:
        """Processes validation for multiple documents sequentially."""
        outputs = []
        for doc_id in document_ids:
            out = self.process_validation(document_id=doc_id, caller_auth=caller_auth)
            outputs.append(out)
        return outputs
