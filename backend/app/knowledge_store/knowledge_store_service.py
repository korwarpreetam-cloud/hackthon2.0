import uuid
import time
from datetime import datetime, timezone
from typing import List, Optional, Dict, Any, Tuple
from sqlalchemy.orm import Session
from sqlalchemy import or_, and_

from backend.app.models.document import Document
from backend.app.models.context import DocumentAccessPolicy
from backend.app.models.knowledge_store import (
    KnowledgeIngestionRun,
    KnowledgeRecord,
    KnowledgeRecordVersion,
    KnowledgeEntity,
    KnowledgeClaim,
    KnowledgeDecision,
    KnowledgeEvent,
    KnowledgeRationale,
    KnowledgeRelationship,
    KnowledgeEvidenceLink,
    KnowledgeValidationLink,
    KnowledgeConflict,
)
from backend.app.models.validation import ValidationRun
from backend.app.validation.schemas import (
    Layer5ValidatedKnowledgeOutput,
    EvidenceVerificationRecord,
    ValidatedClaimRecord,
    ValidatedDecisionRecord,
    ValidatedEventRecord,
    ContradictionAssessmentRecord,
)
from backend.app.knowledge_store.enums import (
    KnowledgeRecordType,
    KnowledgeLifecycleStatus,
    KnowledgeValidationStatus,
    KnowledgeIngestionStatus,
    KnowledgeChangeType,
    GraphRelationshipType,
)
from backend.app.knowledge_store.schemas import (
    KnowledgeRecordDTO,
    KnowledgeEntityDTO,
    KnowledgeClaimDTO,
    KnowledgeDecisionDTO,
    KnowledgeEventDTO,
    KnowledgeRationaleDTO,
    KnowledgeRelationshipDTO,
    KnowledgeEvidenceLinkDTO,
    KnowledgeValidationLinkDTO,
    KnowledgeVersionDTO,
    KnowledgeTimelineEventDTO,
    KnowledgeGraphViewDTO,
    KnowledgeGraphNodeDTO,
    KnowledgeGraphEdgeDTO,
    KnowledgeSearchQueryDTO,
    KnowledgeSearchResultDTO,
    KnowledgeReconciliationReportDTO,
    KnowledgeIngestionSummaryDTO,
    Layer6KnowledgeStoreOutput,
)
from backend.app.knowledge_store.access.knowledge_access_service import KnowledgeAccessService
from backend.app.knowledge_store.relationship_store.knowledge_graph_service import KnowledgeGraphService
from backend.app.knowledge_store.temporal.temporal_knowledge_service import TemporalKnowledgeService
from backend.app.knowledge_store.indexing.search_index_service import KnowledgeSearchIndexService
from backend.app.knowledge_store.consistency.reconciliation_service import KnowledgeReconciliationService
from backend.app.knowledge_store.exceptions import (
    KnowledgeIngestionError,
    KnowledgeRecordNotFoundError,
    KnowledgeSecurityError,
)


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class KnowledgeStoreService:
    """
    Master Orchestrator for Layer 6: Unified Organizational Knowledge Store.
    Consolidates Layer 5 validated outputs into canonical, versioned, historically
    traceable, graph-connected, and permission-aware organizational memory.
    """

    def __init__(self, db: Session):
        self.db = db
        self.access_service = KnowledgeAccessService(db)
        self.graph_service = KnowledgeGraphService(db)
        self.temporal_service = TemporalKnowledgeService(db)
        self.search_service = KnowledgeSearchIndexService(db)
        self.reconciliation_service = KnowledgeReconciliationService(db)

    def ingest_validated_knowledge(
        self,
        validated_output: Layer5ValidatedKnowledgeOutput,
        caller_role: str = "INTERNAL_USER",
        caller_user_id: Optional[str] = None,
    ) -> Layer6KnowledgeStoreOutput:
        """
        Consumes Layer 5 output, validates permissions, and persists typed canonical records,
        evidence links, validation links, graph edges, and search indices.
        """
        start_time = time.time()
        doc_id = validated_output.document_id

        # 1. Enforce RBAC and quarantine access check
        self.access_service.check_document_access(
            document_id=doc_id,
            caller_role=caller_role,
            caller_user_id=caller_user_id,
        )

        # 2. Check source document and access policy
        doc = self.db.query(Document).filter(Document.id == doc_id).first()
        if not doc:
            raise KnowledgeIngestionError(f"Document {doc_id} not found in database.")

        policy = (
            self.db.query(DocumentAccessPolicy)
            .filter(DocumentAccessPolicy.document_id == doc_id)
            .first()
        )
        classification = policy.classification if policy else "INTERNAL"
        is_quarantined = policy.is_quarantined if policy else False

        # 3. Create Ingestion Run Record
        run_id = str(uuid.uuid4())
        ingestion_run = KnowledgeIngestionRun(
            id=run_id,
            document_id=doc_id,
            validation_run_id=validated_output.validation_run_id,
            status=KnowledgeIngestionStatus.PROCESSING.value,
        )
        self.db.add(ingestion_run)
        self.db.flush()

        records_created = 0
        records_updated = 0
        versions_created = 0
        relationships_created = 0
        evidence_links_created = 0

        created_records: List[KnowledgeRecord] = []
        created_edges: List[KnowledgeRelationship] = []

        try:
            # Map evidence ID to verification record for fast lookup
            ev_map = {ev.evidence_id: ev for ev in validated_output.evidence_verifications}

            # 4. Ingest Validated Claims
            for val_claim in validated_output.validated_claims:
                record, updated, v_created = self._ingest_claim(
                    val_claim=val_claim,
                    doc_id=doc_id,
                    classification=classification,
                    is_quarantined=is_quarantined,
                    validation_run_id=validated_output.validation_run_id,
                    ev_map=ev_map,
                )
                if updated:
                    records_updated += 1
                else:
                    records_created += 1
                if v_created:
                    versions_created += 1

                created_records.append(record)
                evidence_links_created += len(val_claim.supporting_evidence_ids)

            # 5. Ingest Validated Decisions
            for val_dec in validated_output.validated_decisions:
                record, updated, v_created = self._ingest_decision(
                    val_dec=val_dec,
                    doc_id=doc_id,
                    classification=classification,
                    is_quarantined=is_quarantined,
                    validation_run_id=validated_output.validation_run_id,
                    ev_map=ev_map,
                )
                if updated:
                    records_updated += 1
                else:
                    records_created += 1
                if v_created:
                    versions_created += 1

                created_records.append(record)
                evidence_links_created += len(val_dec.supporting_evidence_ids)

            # 6. Ingest Validated Events
            for val_event in validated_output.validated_events:
                record, updated, v_created = self._ingest_event(
                    val_event=val_event,
                    doc_id=doc_id,
                    classification=classification,
                    is_quarantined=is_quarantined,
                    validation_run_id=validated_output.validation_run_id,
                    ev_map=ev_map,
                )
                if updated:
                    records_updated += 1
                else:
                    records_created += 1
                if v_created:
                    versions_created += 1

                created_records.append(record)
                evidence_links_created += len(val_event.supporting_evidence_ids)

            # 7. Ingest Contradictions / Conflicts
            for c_assess in validated_output.contradiction_assessments:
                self._ingest_contradiction(c_assess)

            # 8. Establish Relationships & Build Subgraph
            new_edges = self._build_cross_record_relationships(created_records)
            relationships_created += len(new_edges)
            created_edges.extend(new_edges)

            # 9. Update Search Indices for all ingested records
            for rec in created_records:
                self.search_service.index_record(rec)

            duration = time.time() - start_time
            ingestion_run.status = KnowledgeIngestionStatus.COMPLETED.value
            ingestion_run.records_created = records_created
            ingestion_run.records_updated = records_updated
            ingestion_run.versions_created = versions_created
            ingestion_run.relationships_created = relationships_created
            ingestion_run.evidence_links_created = evidence_links_created
            ingestion_run.duration_seconds = duration
            ingestion_run.completed_at = utc_now()

            self.db.commit()

            # 10. Run reconciliation consistency check
            recon_report = self.reconciliation_service.run_reconciliation()

            # 11. Format Master Layer 6 Output Contract
            records_dto = [self._to_record_dto(r) for r in created_records]
            edges_dto = [
                KnowledgeRelationshipDTO(
                    id=e.id,
                    source_record_id=e.source_record_id,
                    source_node_type=KnowledgeRecordType(e.source_node_type),
                    target_record_id=e.target_record_id,
                    target_node_type=KnowledgeRecordType(e.target_node_type),
                    relationship_type=e.relationship_type,
                    confidence=e.confidence,
                    lifecycle_status=KnowledgeLifecycleStatus(e.lifecycle_status),
                    effective_from=e.effective_from,
                    effective_to=e.effective_to,
                    created_at=e.created_at,
                )
                for e in created_edges
            ]

            graph_nodes = [
                KnowledgeGraphNodeDTO(
                    node_id=r.id,
                    node_type=r.record_type,
                    canonical_identifier=r.canonical_identifier,
                    label=r.title,
                    lifecycle_status=r.lifecycle_status,
                    validation_status=r.validation_status,
                    classification=r.classification,
                )
                for r in records_dto
            ]
            graph_edges = [
                KnowledgeGraphEdgeDTO(
                    relationship_id=e.id,
                    source_node_id=e.source_record_id,
                    target_node_id=e.target_record_id,
                    relationship_type=e.relationship_type,
                    confidence=e.confidence,
                    effective_from=e.effective_from,
                    effective_to=e.effective_to,
                )
                for e in edges_dto
            ]

            return Layer6KnowledgeStoreOutput(
                knowledge_ingestion_run_id=run_id,
                document_id=doc_id,
                source_id=validated_output.source_id,
                title=validated_output.title,
                status=KnowledgeIngestionStatus.COMPLETED,
                records=records_dto,
                relationships=edges_dto,
                graph_view=KnowledgeGraphViewDTO(nodes=graph_nodes, edges=graph_edges),
                reconciliation_summary=recon_report,
                created_at=utc_now(),
            )

        except Exception as e:
            self.db.rollback()
            ingestion_run.status = KnowledgeIngestionStatus.FAILED.value
            ingestion_run.error_message = str(e)
            self.db.commit()
            raise

    # ------------------------------------------------------------------
    # Sub-ingestion Helper Methods
    # ------------------------------------------------------------------
    def _ingest_claim(
        self,
        val_claim: ValidatedClaimRecord,
        doc_id: str,
        classification: str,
        is_quarantined: bool,
        validation_run_id: str,
        ev_map: Dict[str, EvidenceVerificationRecord],
    ) -> Tuple[KnowledgeRecord, bool, bool]:
        """Ingests a validated claim into KnowledgeRecord and KnowledgeClaim."""
        canonical_id = val_claim.normalized_claim_id
        val_status = KnowledgeValidationStatus(val_claim.validation_outcome.value)

        # Separate lifecycle status from validation status
        if val_claim.validation_outcome.value == "CONTRADICTED":
            lifecycle = KnowledgeLifecycleStatus.DISPUTED
        elif val_claim.validation_outcome.value in ["UNVERIFIABLE", "INSUFFICIENT_EVIDENCE"]:
            lifecycle = KnowledgeLifecycleStatus.UNRESOLVED
        else:
            lifecycle = KnowledgeLifecycleStatus.ACTIVE

        existing = (
            self.db.query(KnowledgeRecord)
            .filter(
                KnowledgeRecord.record_type == KnowledgeRecordType.CLAIM.value,
                KnowledgeRecord.canonical_identifier == canonical_id,
            )
            .first()
        )

        version_created = False
        if existing:
            # Create version snapshot of old state
            existing.version_number += 1
            self._create_version_snapshot(
                record=existing,
                reason="Claim validation updated by subsequent validation run",
                change_type=KnowledgeChangeType.VALIDATION_CHANGED,
            )
            version_created = True

            existing.title = val_claim.canonical_claim_text[:500]
            existing.description = val_claim.explanation
            existing.validation_status = val_status.value
            existing.lifecycle_status = lifecycle.value
            existing.confidence_score = val_claim.confidence_score
            existing.updated_at = utc_now()
            record = existing
            updated = True
        else:
            record = KnowledgeRecord(
                id=str(uuid.uuid4()),
                record_type=KnowledgeRecordType.CLAIM.value,
                canonical_identifier=canonical_id,
                title=val_claim.canonical_claim_text[:500],
                description=val_claim.explanation,
                lifecycle_status=lifecycle.value,
                validation_status=val_status.value,
                confidence_score=val_claim.confidence_score,
                source_document_id=doc_id,
                classification=classification,
                is_quarantined=is_quarantined,
                version_number=1,
            )
            self.db.add(record)
            self.db.flush()

            # Create initial version
            self._create_version_snapshot(
                record=record,
                reason="Initial canonical claim ingestion",
                change_type=KnowledgeChangeType.CREATED,
            )
            version_created = True

            claim_detail = KnowledgeClaim(
                knowledge_record_id=record.id,
                canonical_claim_id=canonical_id,
                normalized_predicate="validated_predicate",
                normalized_object=val_claim.canonical_claim_text,
                claim_fingerprint=canonical_id,
            )
            self.db.add(claim_detail)
            updated = False

        # Link validation run
        val_link = KnowledgeValidationLink(
            knowledge_record_id=record.id,
            validation_run_id=validation_run_id,
            validation_outcome=val_status.value,
            confidence_score=val_claim.confidence_score,
            explanation=val_claim.explanation,
        )
        self.db.add(val_link)

        # Link supporting evidence
        for ev_id in val_claim.supporting_evidence_ids:
            ev_rec = ev_map.get(ev_id)
            if ev_rec:
                ev_link = KnowledgeEvidenceLink(
                    knowledge_record_id=record.id,
                    evidence_id=ev_id,
                    source_document_id=ev_rec.source_document_id,
                    source_chunk_id=ev_rec.source_chunk_id,
                    quoted_text=ev_rec.quoted_text,
                    exact_match=ev_rec.exact_match,
                    offset_validation_status=ev_rec.offset_validation_status,
                    verification_status=ev_rec.verification_status.value,
                )
                self.db.add(ev_link)

        return record, updated, version_created

    def _ingest_decision(
        self,
        val_dec: ValidatedDecisionRecord,
        doc_id: str,
        classification: str,
        is_quarantined: bool,
        validation_run_id: str,
        ev_map: Dict[str, EvidenceVerificationRecord],
    ) -> Tuple[KnowledgeRecord, bool, bool]:
        """Ingests a validated decision into KnowledgeRecord and KnowledgeDecision."""
        canonical_id = val_dec.canonical_decision_id
        if val_dec.approval_status.value == "APPROVER_AUTHORITY_VERIFIED":
            val_status = KnowledgeValidationStatus.SUPPORTED
        elif val_dec.approval_status.value == "APPROVER_UNAUTHORIZED":
            val_status = KnowledgeValidationStatus.REQUIRES_HUMAN_REVIEW
        elif val_dec.approval_status.value == "APPROVAL_NOT_STATED":
            val_status = KnowledgeValidationStatus.UNVERIFIABLE
        elif val_dec.approval_status.value == "APPROVER_AUTHORITY_UNVERIFIED":
            val_status = KnowledgeValidationStatus.PARTIALLY_SUPPORTED
        else:
            val_status = KnowledgeValidationStatus.SUPPORTED

        # Determine lifecycle status
        if val_dec.reversed_by_id:
            lifecycle = KnowledgeLifecycleStatus.REVERSED
        elif val_dec.superseded_by_id:
            lifecycle = KnowledgeLifecycleStatus.SUPERSEDED
        elif val_dec.cycle_detected:
            lifecycle = KnowledgeLifecycleStatus.DISPUTED
        else:
            lifecycle = KnowledgeLifecycleStatus.ACTIVE

        existing = (
            self.db.query(KnowledgeRecord)
            .filter(
                KnowledgeRecord.record_type == KnowledgeRecordType.DECISION.value,
                KnowledgeRecord.canonical_identifier == canonical_id,
            )
            .first()
        )

        version_created = False
        if existing:
            existing.version_number += 1
            self._create_version_snapshot(
                record=existing,
                reason="Decision status or lineage updated",
                change_type=KnowledgeChangeType.UPDATED,
            )
            version_created = True

            existing.title = val_dec.decision_title[:500]
            existing.description = val_dec.explanation
            existing.validation_status = val_status.value
            existing.lifecycle_status = lifecycle.value
            existing.updated_at = utc_now()
            record = existing
            updated = True
        else:
            record = KnowledgeRecord(
                id=str(uuid.uuid4()),
                record_type=KnowledgeRecordType.DECISION.value,
                canonical_identifier=canonical_id,
                title=val_dec.decision_title[:500],
                description=val_dec.explanation,
                lifecycle_status=lifecycle.value,
                validation_status=val_status.value,
                confidence_score=1.0 if not val_dec.cycle_detected else 0.5,
                source_document_id=doc_id,
                classification=classification,
                is_quarantined=is_quarantined,
                version_number=1,
            )
            self.db.add(record)
            self.db.flush()

            self._create_version_snapshot(
                record=record,
                reason="Initial canonical decision ingestion",
                change_type=KnowledgeChangeType.CREATED,
            )
            version_created = True

            dec_detail = KnowledgeDecision(
                knowledge_record_id=record.id,
                canonical_decision_id=canonical_id,
                decision_action="APPROVE",
                stated_status=val_dec.stated_status,
                approval_status=val_dec.approval_status.value,
                authority_status=val_dec.authority_status.value,
                approver_canonical_id=val_dec.approver_canonical_id,
                superseded_by_id=val_dec.superseded_by_id,
                reversed_by_id=val_dec.reversed_by_id,
                cycle_detected=val_dec.cycle_detected,
            )
            self.db.add(dec_detail)
            updated = False

        val_link = KnowledgeValidationLink(
            knowledge_record_id=record.id,
            validation_run_id=validation_run_id,
            validation_outcome=val_status.value,
            confidence_score=1.0,
            explanation=val_dec.explanation,
        )
        self.db.add(val_link)

        for ev_id in val_dec.supporting_evidence_ids:
            ev_rec = ev_map.get(ev_id)
            if ev_rec:
                ev_link = KnowledgeEvidenceLink(
                    knowledge_record_id=record.id,
                    evidence_id=ev_id,
                    source_document_id=ev_rec.source_document_id,
                    source_chunk_id=ev_rec.source_chunk_id,
                    quoted_text=ev_rec.quoted_text,
                    exact_match=ev_rec.exact_match,
                    offset_validation_status=ev_rec.offset_validation_status,
                    verification_status=ev_rec.verification_status.value,
                )
                self.db.add(ev_link)

        return record, updated, version_created

    def _ingest_event(
        self,
        val_event: ValidatedEventRecord,
        doc_id: str,
        classification: str,
        is_quarantined: bool,
        validation_run_id: str,
        ev_map: Dict[str, EvidenceVerificationRecord],
    ) -> Tuple[KnowledgeRecord, bool, bool]:
        """Ingests a validated event into KnowledgeRecord and KnowledgeEvent."""
        canonical_id = val_event.canonical_event_id
        val_status = KnowledgeValidationStatus.SUPPORTED

        existing = (
            self.db.query(KnowledgeRecord)
            .filter(
                KnowledgeRecord.record_type == KnowledgeRecordType.EVENT.value,
                KnowledgeRecord.canonical_identifier == canonical_id,
            )
            .first()
        )

        version_created = False
        if existing:
            existing.version_number += 1
            self._create_version_snapshot(
                record=existing,
                reason="Event metadata updated",
                change_type=KnowledgeChangeType.UPDATED,
            )
            version_created = True
            existing.title = val_event.event_title[:500]
            existing.description = val_event.explanation
            existing.updated_at = utc_now()
            record = existing
            updated = True
        else:
            record = KnowledgeRecord(
                id=str(uuid.uuid4()),
                record_type=KnowledgeRecordType.EVENT.value,
                canonical_identifier=canonical_id,
                title=val_event.event_title[:500],
                description=val_event.explanation,
                lifecycle_status=KnowledgeLifecycleStatus.ACTIVE.value,
                validation_status=val_status.value,
                confidence_score=1.0,
                source_document_id=doc_id,
                classification=classification,
                is_quarantined=is_quarantined,
                version_number=1,
            )
            self.db.add(record)
            self.db.flush()

            self._create_version_snapshot(
                record=record,
                reason="Initial canonical event ingestion",
                change_type=KnowledgeChangeType.CREATED,
            )
            version_created = True

            ev_detail = KnowledgeEvent(
                knowledge_record_id=record.id,
                canonical_event_id=canonical_id,
                event_type=val_event.event_type,
                participant_ids=val_event.participant_ids,
            )
            self.db.add(ev_detail)
            updated = False

        val_link = KnowledgeValidationLink(
            knowledge_record_id=record.id,
            validation_run_id=validation_run_id,
            validation_outcome=val_status.value,
            confidence_score=1.0,
            explanation=val_event.explanation,
        )
        self.db.add(val_link)

        return record, updated, version_created

    def _ingest_contradiction(self, c_assess: ContradictionAssessmentRecord) -> None:
        """Stores contradiction assessment between knowledge records."""
        # Find primary and conflicting records by canonical id
        primary_rec = (
            self.db.query(KnowledgeRecord)
            .filter(KnowledgeRecord.canonical_identifier == c_assess.primary_record_id)
            .first()
        )
        conflicting_rec = (
            self.db.query(KnowledgeRecord)
            .filter(KnowledgeRecord.canonical_identifier == c_assess.conflicting_record_id)
            .first()
        )

        if primary_rec and conflicting_rec:
            conflict = KnowledgeConflict(
                primary_record_id=primary_rec.id,
                conflicting_record_id=conflicting_rec.id,
                conflict_category=c_assess.conflict_category,
                outcome=c_assess.outcome.value,
                is_genuine_contradiction=c_assess.is_genuine_contradiction,
                temporal_evolution_explanation=c_assess.temporal_evolution_explanation,
                status="ACTIVE",
            )
            self.db.add(conflict)

            # If confirmed contradiction, add relationship edge
            if c_assess.is_genuine_contradiction:
                edge = KnowledgeRelationship(
                    source_record_id=primary_rec.id,
                    source_node_type=primary_rec.record_type,
                    target_record_id=conflicting_rec.id,
                    target_node_type=conflicting_rec.record_type,
                    relationship_type=GraphRelationshipType.CLAIM_CONTRADICTS_CLAIM.value,
                    confidence=1.0,
                    lifecycle_status=KnowledgeLifecycleStatus.DISPUTED.value,
                )
                self.db.add(edge)

    def _build_cross_record_relationships(
        self, records: List[KnowledgeRecord]
    ) -> List[KnowledgeRelationship]:
        """Automatically builds relationship graph edges across newly ingested records."""
        edges: List[KnowledgeRelationship] = []
        decisions = [r for r in records if r.record_type == KnowledgeRecordType.DECISION.value]
        claims = [r for r in records if r.record_type == KnowledgeRecordType.CLAIM.value]
        events = [r for r in records if r.record_type == KnowledgeRecordType.EVENT.value]

        # Connect claims to decisions within the same document
        for claim in claims:
            for dec in decisions:
                edge = KnowledgeRelationship(
                    source_record_id=claim.id,
                    source_node_type=claim.record_type,
                    target_record_id=dec.id,
                    target_node_type=dec.record_type,
                    relationship_type=GraphRelationshipType.CLAIM_REFERENCES_DECISION.value,
                    confidence=0.9,
                    lifecycle_status=KnowledgeLifecycleStatus.ACTIVE.value,
                )
                self.db.add(edge)
                edges.append(edge)

        # Connect decisions to events
        for dec in decisions:
            for ev in events:
                edge = KnowledgeRelationship(
                    source_record_id=dec.id,
                    source_node_type=dec.record_type,
                    target_record_id=ev.id,
                    target_node_type=ev.record_type,
                    relationship_type=GraphRelationshipType.DECISION_REFERENCED_IN_EVENT.value,
                    confidence=0.9,
                    lifecycle_status=KnowledgeLifecycleStatus.ACTIVE.value,
                )
                self.db.add(edge)
                edges.append(edge)

        self.db.flush()
        return edges

    def _create_version_snapshot(
        self,
        record: KnowledgeRecord,
        reason: str,
        change_type: KnowledgeChangeType,
    ) -> KnowledgeRecordVersion:
        """Creates an immutable snapshot version of a KnowledgeRecord."""
        snapshot = {
            "title": record.title,
            "description": record.description,
            "lifecycle_status": record.lifecycle_status,
            "validation_status": record.validation_status,
            "confidence_score": record.confidence_score,
            "effective_from": record.effective_from.isoformat() if record.effective_from else None,
            "effective_to": record.effective_to.isoformat() if record.effective_to else None,
        }
        ver = KnowledgeRecordVersion(
            knowledge_record_id=record.id,
            version_number=record.version_number,
            change_type=change_type.value,
            change_reason=reason,
            state_snapshot_json=snapshot,
            effective_from=record.effective_from,
            effective_to=record.effective_to,
            recorded_at=record.recorded_at,
        )
        self.db.add(ver)
        return ver

    def _to_record_dto(self, r: KnowledgeRecord) -> KnowledgeRecordDTO:
        """Converts KnowledgeRecord ORM model to KnowledgeRecordDTO."""
        ev_dtos = [
            KnowledgeEvidenceLinkDTO(
                id=ev.id,
                knowledge_record_id=ev.knowledge_record_id,
                evidence_id=ev.evidence_id,
                source_document_id=ev.source_document_id,
                source_chunk_id=ev.source_chunk_id,
                quoted_text=ev.quoted_text,
                exact_match=ev.exact_match,
                offset_validation_status=ev.offset_validation_status,
                verification_status=ev.verification_status,
                created_at=ev.created_at,
            )
            for ev in (r.evidence_links or [])
        ]
        val_dtos = [
            KnowledgeValidationLinkDTO(
                id=vl.id,
                knowledge_record_id=vl.knowledge_record_id,
                validation_run_id=vl.validation_run_id,
                validation_outcome=vl.validation_outcome,
                confidence_score=vl.confidence_score,
                explanation=vl.explanation,
                created_at=vl.created_at,
            )
            for vl in (r.validation_links or [])
        ]

        claim_dto = None
        if r.claim_detail:
            claim_dto = KnowledgeClaimDTO(
                id=r.claim_detail.id,
                knowledge_record_id=r.id,
                canonical_claim_id=r.claim_detail.canonical_claim_id,
                canonical_subject_id=r.claim_detail.canonical_subject_id,
                normalized_predicate=r.claim_detail.normalized_predicate,
                normalized_object=r.claim_detail.normalized_object,
                normalized_value=r.claim_detail.normalized_value,
                normalized_unit=r.claim_detail.normalized_unit,
                polarity=r.claim_detail.polarity,
                modality=r.claim_detail.modality,
                claim_fingerprint=r.claim_detail.claim_fingerprint,
            )

        dec_dto = None
        if r.decision_detail:
            dec_dto = KnowledgeDecisionDTO(
                id=r.decision_detail.id,
                knowledge_record_id=r.id,
                canonical_decision_id=r.decision_detail.canonical_decision_id,
                decision_action=r.decision_detail.decision_action,
                stated_status=r.decision_detail.stated_status,
                approval_status=r.decision_detail.approval_status,
                authority_status=r.decision_detail.authority_status,
                approver_canonical_id=r.decision_detail.approver_canonical_id,
                decision_maker_ids=r.decision_detail.decision_maker_ids or [],
                superseded_by_id=r.decision_detail.superseded_by_id,
                reversed_by_id=r.decision_detail.reversed_by_id,
                cycle_detected=r.decision_detail.cycle_detected,
            )

        ev_detail_dto = None
        if r.event_detail:
            ev_detail_dto = KnowledgeEventDTO(
                id=r.event_detail.id,
                knowledge_record_id=r.id,
                canonical_event_id=r.event_detail.canonical_event_id,
                event_type=r.event_detail.event_type,
                start_time=r.event_detail.start_time,
                end_time=r.event_detail.end_time,
                timezone=r.event_detail.timezone,
                participant_ids=r.event_detail.participant_ids or [],
            )

        return KnowledgeRecordDTO(
            id=r.id,
            record_type=KnowledgeRecordType(r.record_type),
            canonical_identifier=r.canonical_identifier,
            title=r.title,
            description=r.description,
            lifecycle_status=KnowledgeLifecycleStatus(r.lifecycle_status),
            validation_status=KnowledgeValidationStatus(r.validation_status),
            confidence_score=r.confidence_score,
            source_document_id=r.source_document_id,
            project_id=r.project_id,
            classification=r.classification,
            is_quarantined=r.is_quarantined,
            version_number=r.version_number,
            effective_from=r.effective_from,
            effective_to=r.effective_to,
            recorded_at=r.recorded_at,
            created_at=r.created_at,
            updated_at=r.updated_at,
            claim_data=claim_dto,
            decision_data=dec_dto,
            event_data=ev_detail_dto,
            evidence_links=ev_dtos,
            validation_links=val_dtos,
        )

    # ------------------------------------------------------------------
    # Query & Retrieval Operations
    # ------------------------------------------------------------------
    def get_record(self, record_id: str, caller_role: str = "INTERNAL_USER") -> KnowledgeRecordDTO:
        """Retrieves a single KnowledgeRecord with full authorization enforcement."""
        record = self.db.query(KnowledgeRecord).filter(KnowledgeRecord.id == record_id).first()
        if not record:
            raise KnowledgeRecordNotFoundError(f"Knowledge record {record_id} not found.")

        # Permission check
        permitted = self.access_service.filter_permitted_records([record], caller_role=caller_role)
        if not permitted:
            raise KnowledgeSecurityError(f"Access denied to record {record_id}.")

        return self._to_record_dto(record)

    def query_records(
        self,
        record_type: Optional[str] = None,
        project_id: Optional[str] = None,
        lifecycle_status: Optional[str] = None,
        validation_status: Optional[str] = None,
        caller_role: str = "INTERNAL_USER",
        limit: int = 50,
        offset: int = 0,
    ) -> List[KnowledgeRecordDTO]:
        """Queries knowledge records with filtering, pagination, and RBAC."""
        query = self.db.query(KnowledgeRecord)

        if record_type:
            query = query.filter(KnowledgeRecord.record_type == record_type)
        if project_id:
            query = query.filter(KnowledgeRecord.project_id == project_id)
        if lifecycle_status:
            query = query.filter(KnowledgeRecord.lifecycle_status == lifecycle_status)
        if validation_status:
            query = query.filter(KnowledgeRecord.validation_status == validation_status)

        records = query.offset(offset).limit(limit).all()
        permitted = self.access_service.filter_permitted_records(records, caller_role=caller_role)
        return [self._to_record_dto(r) for r in permitted]

    def get_decision_timeline(
        self, decision_id: str, caller_role: str = "INTERNAL_USER"
    ) -> List[KnowledgeTimelineEventDTO]:
        """Reconstructs the full historical lifecycle timeline of a decision."""
        # Find record
        record = (
            self.db.query(KnowledgeRecord)
            .filter(
                KnowledgeRecord.record_type == KnowledgeRecordType.DECISION.value,
                KnowledgeRecord.canonical_identifier == decision_id,
            )
            .first()
        )
        if not record:
            raise KnowledgeRecordNotFoundError(f"Decision {decision_id} not found.")

        permitted = self.access_service.filter_permitted_records([record], caller_role=caller_role)
        if not permitted:
            raise KnowledgeSecurityError(f"Access denied to decision {decision_id}.")

        # Fetch versions
        versions = self.temporal_service.get_record_version_history(record.id)
        timeline: List[KnowledgeTimelineEventDTO] = []

        for v in versions:
            timeline.append(
                KnowledgeTimelineEventDTO(
                    timestamp=v.recorded_at,
                    record_id=record.id,
                    record_type=KnowledgeRecordType.DECISION,
                    title=f"Version {v.version_number}: {v.change_reason}",
                    event_description=f"Change type: {v.change_type}. Lifecycle: {v.state_snapshot_json.get('lifecycle_status')}",
                    status=v.state_snapshot_json.get("lifecycle_status", "ACTIVE"),
                    source_document_id=record.source_document_id,
                )
            )

        return timeline

    def search_records(
        self, query: KnowledgeSearchQueryDTO, caller_role: str = "INTERNAL_USER"
    ) -> KnowledgeSearchResultDTO:
        """Executes permission-filtered search across the Knowledge Store."""
        allowed_classes = self.access_service.get_allowed_classifications(caller_role)
        record_ids = self.search_service.search(query, allowed_classifications=allowed_classes)

        if not record_ids:
            return KnowledgeSearchResultDTO(total_results=0, records=[])

        records = (
            self.db.query(KnowledgeRecord)
            .filter(KnowledgeRecord.id.in_(record_ids))
            .all()
        )
        permitted = self.access_service.filter_permitted_records(records, caller_role=caller_role)
        dtos = [self._to_record_dto(r) for r in permitted]
        return KnowledgeSearchResultDTO(total_results=len(dtos), records=dtos)
