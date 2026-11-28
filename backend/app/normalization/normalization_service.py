import uuid
from datetime import datetime, timezone
from typing import List, Optional, Dict, Any, Tuple
from sqlalchemy.orm import Session

from backend.app.models.document import Document
from backend.app.models.context import DocumentAccessPolicy, EmployeeMention, ProjectMention
from backend.app.models.extraction import (
    ExtractionRun,
    ExtractedClaim,
    ExtractedDecision,
    ExtractedEvent,
    ExtractedEntityMention,
    ExtractedRelationship,
)
from backend.app.models.normalization import (
    NormalizationRun,
    CanonicalEntity,
    EntityResolutionRecord,
    NormalizedClaim,
    CanonicalDecision,
    CanonicalEvent,
    NormalizedRelationship,
    ConflictCandidate,
    NormalizationReviewQueue,
    ProvenanceRecord,
)
from backend.app.extraction.schemas import DocumentExtractionOutput
from backend.app.normalization.enums import (
    NormalizationRunStatus,
    EntityResolutionStatus,
    EntityResolutionMethod,
    ClaimNormalizationStatus,
    DecisionResolutionStatus,
    EventResolutionStatus,
    NormalizedRelationshipStatus,
    ConflictCategory,
    ConflictStatus,
)
from backend.app.normalization.schemas import (
    Layer4NormalizedKnowledgeOutput,
    CanonicalEntityRecord,
    EntityResolutionOutput,
    NormalizedClaimRecord,
    CanonicalDecisionRecord,
    CanonicalEventRecord,
    NormalizedRelationshipRecord,
    ConflictCandidateRecord,
    NormalizationQualityMetric,
    ProvenanceLink,
)
from backend.app.normalization.exceptions import (
    NormalizationError,
    EntityResolutionError,
    ProvenanceIntegrityError,
    ConflictDetectionError,
    PermissionPropagationError,
)
from backend.app.normalization.provenance.provenance_manager import ProvenanceManager
from backend.app.normalization.entity_resolution.entity_matcher import EntityMatcher
from backend.app.normalization.claim_normalization.claim_normalizer import ClaimNormalizer
from backend.app.normalization.decision_resolution.decision_identity_resolver import DecisionIdentityResolver
from backend.app.normalization.event_normalization.event_normalizer import EventNormalizer
from backend.app.normalization.relationship_resolution.relationship_consolidator import RelationshipConsolidator
from backend.app.normalization.conflict_detection.conflict_candidate_detector import ConflictCandidateDetector
from backend.app.normalization.quality.normalization_validator import NormalizationValidator


class NormalizationService:
    """
    Master orchestrator for Layer 4: Normalization and Entity Resolution.
    Ingests Layer 3 DocumentExtractionOutput, coordinates sub-engines, guarantees provenance,
    enforces permissions and quarantine rules, and emits Layer4NormalizedKnowledgeOutput.
    """

    def __init__(self, db: Session):
        self.db = db
        self.prov_mgr = ProvenanceManager(db)
        self.entity_matcher = EntityMatcher(db, self.prov_mgr)
        self.claim_normalizer = ClaimNormalizer(db, self.prov_mgr)
        self.decision_resolver = DecisionIdentityResolver(db, self.prov_mgr)
        self.event_normalizer = EventNormalizer(db, self.prov_mgr)
        self.rel_consolidator = RelationshipConsolidator(db, self.prov_mgr)
        self.conflict_detector = ConflictCandidateDetector(db, self.prov_mgr)
        self.quality_validator = NormalizationValidator(db)

    def check_permissions(self, document_id: str, caller_auth: Optional[Dict[str, Any]] = None) -> str:
        """Enforces access control and returns effective document classification."""
        doc = self.db.query(Document).filter(Document.id == document_id).first()
        if not doc:
            raise NormalizationError(f"Document {document_id} not found")

        policy = self.db.query(DocumentAccessPolicy).filter(
            DocumentAccessPolicy.document_id == document_id
        ).first()

        classification = policy.classification if policy else "INTERNAL"

        if policy and policy.is_quarantined:
            user_roles = (caller_auth or {}).get("roles", [])
            is_admin = (caller_auth or {}).get("is_admin", False) or "admin" in user_roles
            if not is_admin:
                raise PermissionPropagationError(
                    f"Access denied: Document {document_id} is quarantined and requires admin privileges"
                )

        return classification

    def process_document(
        self,
        document_id: str,
        extraction_output: Optional[DocumentExtractionOutput] = None,
        caller_auth: Optional[Dict[str, Any]] = None,
    ) -> Layer4NormalizedKnowledgeOutput:
        """
        Executes complete normalization and entity resolution for a document.
        """
        doc = self.db.query(Document).filter(Document.id == document_id).first()
        classification = self.check_permissions(document_id, caller_auth)

        # Get or create NormalizationRun
        run = NormalizationRun(
            document_id=document_id,
            status=NormalizationRunStatus.RUNNING.value,
        )
        self.db.add(run)
        self.db.flush()

        try:
            # 1. Gather Layer 2 context mentions if available
            layer2_emp_map: Dict[str, str] = {}
            layer2_proj_map: Dict[str, str] = {}

            emp_mentions = self.db.query(EmployeeMention).filter(
                EmployeeMention.document_id == document_id
            ).all()
            for em in emp_mentions:
                text = getattr(em, "original_text", getattr(em, "mention_text", ""))
                if em.employee_id and text:
                    layer2_emp_map[text.strip().lower()] = em.employee_id

            proj_mentions = self.db.query(ProjectMention).filter(
                ProjectMention.document_id == document_id
            ).all()
            for pm in proj_mentions:
                text = getattr(pm, "original_text", getattr(pm, "mention_text", ""))
                if pm.project_id and text:
                    layer2_proj_map[text.strip().lower()] = pm.project_id

            # 2. Gather extracted elements (either from passed contract or from DB)
            input_entities = []
            input_claims = []
            input_decisions = []
            input_events = []
            input_relationships = []

            if extraction_output:
                input_entities = getattr(extraction_output, "entity_mentions", []) or getattr(extraction_output, "entities", [])
                input_claims = getattr(extraction_output, "claims", [])
                input_decisions = getattr(extraction_output, "decisions", [])
                input_events = getattr(extraction_output, "events", [])
                input_relationships = getattr(extraction_output, "candidate_relationships", []) or getattr(extraction_output, "relationships", [])
            else:
                input_entities = self.db.query(ExtractedEntityMention).filter(
                    ExtractedEntityMention.document_id == document_id
                ).all()
                input_claims = self.db.query(ExtractedClaim).filter(
                    ExtractedClaim.document_id == document_id
                ).all()
                input_decisions = self.db.query(ExtractedDecision).filter(
                    ExtractedDecision.document_id == document_id
                ).all()
                input_events = self.db.query(ExtractedEvent).filter(
                    ExtractedEvent.document_id == document_id
                ).all()
                input_relationships = self.db.query(ExtractedRelationship).filter(
                    ExtractedRelationship.document_id == document_id
                ).all()

            # 3. Entity Resolution
            canonical_entities_map: Dict[str, CanonicalEntity] = {}
            mention_to_canonical_id: Dict[str, str] = {}
            entity_resolutions: List[EntityResolutionOutput] = []

            for ent in input_entities:
                mention_text = (
                    getattr(ent, "original_text", None)
                    or getattr(ent, "mention_text", None)
                    or getattr(ent, "text", "")
                )
                entity_type = getattr(ent, "entity_type", "ORGANIZATION")
                ent_type_val = entity_type.value if hasattr(entity_type, "value") else str(entity_type)
                chunk_id = getattr(ent, "chunk_id", None)
                source_id = getattr(ent, "source_id", None)
                raw_quote = getattr(ent, "quote", getattr(ent, "raw_quote", mention_text))
                char_start = getattr(ent, "char_start", None)
                char_end = getattr(ent, "char_end", None)

                ev_refs = getattr(ent, "evidence_references", [])
                if ev_refs and not chunk_id:
                    chunk_id = getattr(ev_refs[0], "chunk_id", None)
                    raw_quote = getattr(ev_refs[0], "quoted_text", raw_quote)

                # Check Layer 2 canonical links
                norm_key = mention_text.strip().lower()
                l2_emp_id = layer2_emp_map.get(norm_key)
                l2_proj_id = layer2_proj_map.get(norm_key)

                can_entity, res_rec = self.entity_matcher.resolve_mention(
                    mention_text=mention_text,
                    entity_type=ent_type_val,
                    document_id=document_id,
                    chunk_id=chunk_id,
                    source_id=source_id,
                    raw_quote=raw_quote,
                    char_start=char_start,
                    char_end=char_end,
                    layer2_employee_id=l2_emp_id,
                    layer2_project_id=l2_proj_id,
                    classification=classification,
                )
                canonical_entities_map[can_entity.id] = can_entity
                mention_to_canonical_id[mention_text.strip().lower()] = can_entity.id

                ent_id = getattr(ent, "id", getattr(ent, "entity_mention_id", None)) or f"mention_{uuid.uuid4().hex[:8]}"
                if ent_id:
                    mention_to_canonical_id[str(ent_id)] = can_entity.id

                entity_resolutions.append(
                    EntityResolutionOutput(
                        source_mention_id=str(ent_id),
                        canonical_entity_id=can_entity.id,
                        entity_type=can_entity.entity_type,
                        original_name=mention_text,
                        normalized_name=can_entity.canonical_name,
                        resolution_status=EntityResolutionStatus(can_entity.resolution_status),
                        resolution_method=EntityResolutionMethod(res_rec.resolution_method),
                        confidence=res_rec.confidence_score,
                        provenance=self.prov_mgr.get_provenance_links(can_entity.id, "ENTITY"),
                    )
                )

            # 4. Claim Normalization
            normalized_claims_map: Dict[str, NormalizedClaim] = {}
            conflicts_created: List[ConflictCandidate] = []

            for claim in input_claims:
                claim_text = (
                    getattr(claim, "normalized_statement", None)
                    or getattr(claim, "original_text", None)
                    or getattr(claim, "claim_text", "")
                )
                sub = getattr(claim, "subject_text", getattr(claim, "subject_entity", None))
                pred = getattr(claim, "predicate", "states") or "states"
                obj = getattr(claim, "object_text", getattr(claim, "object_entity", None))
                raw_val = getattr(claim, "raw_value", getattr(claim, "object_value", getattr(claim, "object_text", None)))
                temporal = getattr(claim, "temporal_expression", getattr(claim, "temporal_anchor", None))
                conf = getattr(claim, "extraction_confidence", getattr(claim, "confidence_score", 1.0))
                extracted_claim_id = getattr(claim, "id", getattr(claim, "claim_id", None))
                chunk_id = getattr(claim, "chunk_id", None)
                source_id = getattr(claim, "source_id", None)
                raw_quote = getattr(claim, "quote", getattr(claim, "raw_quote", claim_text))
                char_start = getattr(claim, "char_start", None)
                char_end = getattr(claim, "char_end", None)

                ev_refs = getattr(claim, "evidence_references", [])
                if ev_refs and not chunk_id:
                    chunk_id = getattr(ev_refs[0], "chunk_id", None)
                    raw_quote = getattr(ev_refs[0], "quoted_text", raw_quote)

                # Resolve subject & object canonical IDs
                sub_can_id = mention_to_canonical_id.get(sub.strip().lower()) if sub else None
                obj_can_id = mention_to_canonical_id.get(obj.strip().lower()) if obj else None

                norm_claim, is_new, conflict_cand = self.claim_normalizer.normalize_claim(
                    raw_claim_text=claim_text,
                    subject_canonical_id=sub_can_id,
                    predicate=pred,
                    object_canonical_id=obj_can_id,
                    raw_object_value=raw_val,
                    temporal_anchor=temporal,
                    document_id=document_id,
                    extracted_claim_id=extracted_claim_id,
                    chunk_id=chunk_id,
                    source_id=source_id,
                    raw_quote=raw_quote,
                    char_start=char_start,
                    char_end=char_end,
                    confidence_score=conf,
                    classification=classification,
                )
                normalized_claims_map[norm_claim.id] = norm_claim

                if conflict_cand:
                    conf_rec = self.conflict_detector.register_value_conflict(
                        primary_claim=norm_claim,
                        conflicting_claim=conflict_cand,
                        document_id=document_id,
                        classification=classification,
                    )
                    conflicts_created.append(conf_rec)

            # 5. Decision Resolution
            canonical_decisions_map: Dict[str, CanonicalDecision] = {}

            for dec in input_decisions:
                dec_text = getattr(dec, "decision_description", getattr(dec, "decision_text", ""))
                title = getattr(dec, "decision_title", getattr(dec, "title", dec_text[:60]))
                makers = getattr(dec, "mentioned_decision_makers", [])
                maker = makers[0] if makers else getattr(dec, "maker_entity", None)
                status_raw = getattr(dec, "stated_status", "APPROVED_AS_STATED")
                status_val = status_raw.value if hasattr(status_raw, "value") else str(status_raw)
                scope = getattr(dec, "scope", None)
                extracted_dec_id = getattr(dec, "id", getattr(dec, "decision_record_id", None))
                chunk_id = getattr(dec, "chunk_id", None)
                source_id = getattr(dec, "source_id", None)
                raw_quote = getattr(dec, "quote", getattr(dec, "raw_quote", dec_text))
                char_start = getattr(dec, "char_start", None)
                char_end = getattr(dec, "char_end", None)

                ev_refs = getattr(dec, "evidence_references", [])
                if ev_refs and not chunk_id:
                    chunk_id = getattr(ev_refs[0], "chunk_id", None)
                    raw_quote = getattr(ev_refs[0], "quoted_text", raw_quote)

                maker_can_id = mention_to_canonical_id.get(maker.strip().lower()) if maker else None

                can_dec, is_new, prev_dec = self.decision_resolver.resolve_decision(
                    decision_text=dec_text,
                    title=title,
                    maker_entity_id=maker_can_id,
                    stated_status=status_val,
                    scope=scope,
                    document_id=document_id,
                    extracted_decision_id=extracted_dec_id,
                    chunk_id=chunk_id,
                    source_id=source_id,
                    raw_quote=raw_quote,
                    char_start=char_start,
                    char_end=char_end,
                    classification=classification,
                )
                canonical_decisions_map[can_dec.id] = can_dec

                if prev_dec:
                    # Register decision evolution / status contradiction conflict
                    conf_rec = self.conflict_detector.register_decision_conflict(
                        decision_1=prev_dec,
                        decision_2=can_dec,
                        document_id=document_id,
                        classification=classification,
                    )
                    conflicts_created.append(conf_rec)

            # 6. Event Normalization
            canonical_events_map: Dict[str, CanonicalEvent] = {}

            for ev in input_events:
                desc = getattr(ev, "event_description", getattr(ev, "canonical_description", ""))
                title = getattr(ev, "event_title", getattr(ev, "title", desc[:60]))
                ev_type = getattr(ev, "event_type", "MILESTONE")
                ev_type_val = ev_type.value if hasattr(ev_type, "value") else str(ev_type)
                occ_date = getattr(ev, "occurred_date", None)
                temp = getattr(ev, "event_time_expression", getattr(ev, "temporal_anchor", None))
                participants = getattr(ev, "participants", [])
                pri_ent = participants[0] if participants else getattr(ev, "primary_entity", None)
                extracted_ev_id = getattr(ev, "id", getattr(ev, "event_id", None))
                chunk_id = getattr(ev, "chunk_id", None)
                source_id = getattr(ev, "source_id", None)
                raw_quote = getattr(ev, "quote", getattr(ev, "raw_quote", desc))
                char_start = getattr(ev, "char_start", None)
                char_end = getattr(ev, "char_end", None)

                ev_refs = getattr(ev, "evidence_references", [])
                if ev_refs and not chunk_id:
                    chunk_id = getattr(ev_refs[0], "chunk_id", None)
                    raw_quote = getattr(ev_refs[0], "quoted_text", raw_quote)

                pri_can_id = mention_to_canonical_id.get(pri_ent.strip().lower()) if pri_ent else None

                can_ev, is_new = self.event_normalizer.normalize_event(
                    event_description=desc,
                    title=title,
                    event_type=ev_type_val,
                    occurred_date=occ_date,
                    temporal_anchor=temp,
                    primary_entity_id=pri_can_id,
                    document_id=document_id,
                    extracted_event_id=extracted_ev_id,
                    chunk_id=chunk_id,
                    source_id=source_id,
                    raw_quote=raw_quote,
                    char_start=char_start,
                    char_end=char_end,
                    classification=classification,
                )
                canonical_events_map[can_ev.id] = can_ev

            # 7. Relationship Consolidation
            consolidated_rels: List[NormalizedRelationship] = []

            for rel in input_relationships:
                src_ent = getattr(rel, "source_record_id", getattr(rel, "source_entity", None))
                tgt_ent = getattr(rel, "target_record_id", getattr(rel, "target_entity", None))
                rel_type = getattr(rel, "relationship_type", "RELATED_TO")
                rel_type_val = rel_type.value if hasattr(rel_type, "value") else str(rel_type)
                temp = getattr(rel, "temporal_anchor", None)
                conf = getattr(rel, "extraction_confidence", getattr(rel, "confidence_score", 1.0))
                chunk_id = getattr(rel, "chunk_id", None)
                source_id = getattr(rel, "source_id", None)
                raw_quote = getattr(rel, "raw_quote", None)
                char_start = getattr(rel, "char_start", None)
                char_end = getattr(rel, "char_end", None)

                ev_refs = getattr(rel, "evidence_references", [])
                if ev_refs and not chunk_id:
                    chunk_id = getattr(ev_refs[0], "chunk_id", None)
                    raw_quote = getattr(ev_refs[0], "quoted_text", raw_quote)

                src_can_id = mention_to_canonical_id.get(src_ent.strip().lower()) if src_ent else None
                tgt_can_id = mention_to_canonical_id.get(tgt_ent.strip().lower()) if tgt_ent else None

                if src_can_id and tgt_can_id:
                    norm_rel, is_new = self.rel_consolidator.consolidate_relationship(
                        source_canonical_id=src_can_id,
                        relationship_type=rel_type_val,
                        target_canonical_id=tgt_can_id,
                        temporal_anchor=temp,
                        confidence_score=conf,
                        document_id=document_id,
                        chunk_id=chunk_id,
                        source_id=source_id,
                        raw_quote=raw_quote,
                        char_start=char_start,
                        char_end=char_end,
                        classification=classification,
                    )
                    consolidated_rels.append(norm_rel)

            # 8. Compute Quality Metrics
            ambiguous_count = sum(
                1 for e in canonical_entities_map.values()
                if e.resolution_status in [EntityResolutionStatus.AMBIGUOUS.value, EntityResolutionStatus.HUMAN_REVIEW_REQUIRED.value]
            )

            total_prov_targets = (
                len(canonical_entities_map)
                + len(normalized_claims_map)
                + len(canonical_decisions_map)
                + len(canonical_events_map)
            )

            metrics = self.quality_validator.calculate_quality_metrics(
                total_input_mentions=len(input_entities),
                resolved_entities_count=len(canonical_entities_map),
                ambiguous_entities_count=ambiguous_count,
                total_input_claims=len(input_claims),
                normalized_claims_count=len(normalized_claims_map),
                total_input_decisions=len(input_decisions),
                canonical_decisions_count=len(canonical_decisions_map),
                conflict_candidates_count=len(conflicts_created),
                verified_provenance_count=total_prov_targets,
                total_provenance_targets=total_prov_targets,
            )

            run.status = NormalizationRunStatus.COMPLETED.value
            run.quality_metrics = metrics.model_dump()
            run.completed_at = datetime.now(timezone.utc)
            self.db.commit()

            # Assemble Layer4NormalizedKnowledgeOutput
            canonical_entity_records = [
                CanonicalEntityRecord(
                    canonical_entity_id=e.id,
                    entity_type=e.entity_type,
                    canonical_name=e.canonical_name,
                    normalized_name=e.canonical_name.lower().strip(),
                    aliases=e.aliases or [],
                    entity_fingerprint=e.id,
                    resolution_status=EntityResolutionStatus(e.resolution_status),
                    resolution_method=EntityResolutionMethod(e.resolution_method),
                    confidence=e.confidence_score,
                    mention_ids=[],
                    provenance=self.prov_mgr.get_provenance_links(e.id, "ENTITY"),
                    metadata_json=e.attributes or {},
                )
                for e in canonical_entities_map.values()
            ]

            normalized_claim_records = [
                NormalizedClaimRecord(
                    normalized_claim_id=c.id,
                    canonical_subject_id=c.subject_entity_id,
                    canonical_subject_name=canonical_entities_map.get(c.subject_entity_id, None).canonical_name if c.subject_entity_id and c.subject_entity_id in canonical_entities_map else None,
                    normalized_predicate=c.predicate,
                    normalized_object=c.object_value or "",
                    normalized_value=c.object_value,
                    normalized_unit=c.object_unit,
                    normalized_time=c.temporal_anchor,
                    claim_fingerprint=c.fingerprint,
                    source_claim_ids=[],
                    original_statements=[c.canonical_claim_text],
                    provenance=self.prov_mgr.get_provenance_links(c.id, "CLAIM"),
                    confidence=c.confidence_score,
                    normalization_status=ClaimNormalizationStatus(c.normalization_status),
                )
                for c in normalized_claims_map.values()
            ]

            canonical_decision_records = [
                CanonicalDecisionRecord(
                    canonical_decision_id=d.id,
                    canonical_subject_id=d.maker_entity_id,
                    normalized_action="APPROVE",
                    normalized_decision_description=d.canonical_decision_text,
                    stated_status=d.stated_status,
                    resolution_status=DecisionResolutionStatus(d.resolution_status),
                    provenance=self.prov_mgr.get_provenance_links(d.id, "DECISION"),
                )
                for d in canonical_decisions_map.values()
            ]

            canonical_event_records = [
                CanonicalEventRecord(
                    canonical_event_id=ev.id,
                    normalized_title=ev.title,
                    event_type=ev.event_type,
                    normalized_description=ev.canonical_description,
                    event_start=ev.temporal_anchor,
                    resolution_status=EventResolutionStatus(ev.resolution_status),
                    provenance=self.prov_mgr.get_provenance_links(ev.id, "EVENT"),
                )
                for ev in canonical_events_map.values()
            ]

            normalized_rel_records = [
                NormalizedRelationshipRecord(
                    relationship_id=r.id,
                    source_record_id=r.source_entity_id,
                    source_record_type="ENTITY",
                    target_record_id=r.target_entity_id,
                    target_record_type="ENTITY",
                    relationship_type=r.relationship_type,
                    confidence=r.confidence_score,
                    resolution_status=NormalizedRelationshipStatus(r.status),
                    provenance=self.prov_mgr.get_provenance_links(r.id, "RELATIONSHIP"),
                )
                for r in consolidated_rels
            ]

            conflict_records = [
                ConflictCandidateRecord(
                    conflict_candidate_id=conf.id,
                    conflict_category=ConflictCategory(conf.category),
                    involved_record_ids=list(filter(None, [conf.primary_record_id, conf.conflicting_record_id])),
                    source_document_ids=conf.involved_document_ids or [],
                    description=conf.description,
                    comparison_dimensions={"rationale": conf.detection_rationale},
                    confidence=conf.confidence_score,
                    conflict_status=ConflictStatus(conf.status),
                )
                for conf in conflicts_created
            ]

            all_provenance = (
                self.prov_mgr.get_provenance_links(run.id)
                + [p for e in canonical_entity_records for p in e.provenance]
                + [p for c in normalized_claim_records for p in c.provenance]
                + [p for d in canonical_decision_records for p in d.provenance]
                + [p for ev in canonical_event_records for p in ev.provenance]
            )

            return Layer4NormalizedKnowledgeOutput(
                normalization_run_id=run.id,
                document_id=document_id,
                source_id=doc.source_id if doc else "unknown",
                title=doc.title if doc else "Untitled Document",
                status=NormalizationRunStatus.COMPLETED,
                canonical_entities=canonical_entity_records,
                entity_resolutions=entity_resolutions,
                normalized_claims=normalized_claim_records,
                canonical_decisions=canonical_decision_records,
                canonical_events=canonical_event_records,
                normalized_relationships=normalized_rel_records,
                conflict_candidates=conflict_records,
                provenance_records=all_provenance,
                quality_metrics=metrics,
                created_at=run.created_at,
            )

        except Exception as e:
            self.db.rollback()
            run.status = NormalizationRunStatus.FAILED.value
            run.error_message = str(e)
            run.completed_at = datetime.now(timezone.utc)
            self.db.add(run)
            self.db.commit()
            raise NormalizationError(f"Normalization failed for document {document_id}: {str(e)}") from e

    def process_batch(
        self,
        document_ids: List[str],
        caller_auth: Optional[Dict[str, Any]] = None,
    ) -> List[Layer4NormalizedKnowledgeOutput]:
        """Processes multiple documents sequentially within their respective transactions."""
        outputs = []
        for doc_id in document_ids:
            out = self.process_document(document_id=doc_id, caller_auth=caller_auth)
            outputs.append(out)
        return outputs
