import uuid
import time
import logging
from datetime import datetime, timezone
from typing import Optional, List, Dict, Any
from sqlalchemy.orm import Session
from sqlalchemy import desc
from fastapi import HTTPException, status

from backend.app.core.config import settings
from backend.app.extraction.exceptions import ExtractionError
from backend.app.extraction.enums import ExtractionRunStatus
from backend.app.models.document import Document, DocumentChunk
from backend.app.models.extraction import (
    ExtractionRun,
    ExtractedClaim,
    ExtractedDecision,
    ExtractedEvent,
    ExtractedEntityMention,
    ExtractedRationale,
    EvidenceRecord,
    ExtractedRelationship,
)
from backend.app.extraction.schemas import (
    DocumentExtractionOutput,
    ClaimItem,
    DecisionItem,
    EventItem,
    EntityMentionItem,
    RationaleItem,
    EvidenceItem,
    RelationshipCandidateItem,
    ExtractionQualityMetric,
)
from backend.app.extraction.chunk_processor import chunk_processor
from backend.app.extraction.confidence_engine import confidence_engine
from backend.app.context.context_service import context_service
from backend.app.context.schemas import Layer3DocumentOutput

logger = logging.getLogger("extraction.service")


class ExtractionService:
    """
    Main Orchestration Service for Layer 3: AI Extraction Layer.
    Consumes context-enriched documents (Layer 2 Layer3DocumentOutput),
    processes chunks with LLMs, grounds evidence, enforces RBAC,
    persists extracted records in PostgreSQL/Supabase, and generates the master
    DocumentExtractionOutput contract for Layers 4 and 5.
    """

    def process_document_extraction(
        self,
        db: Session,
        document_id: str,
        layer2_output: Optional[Layer3DocumentOutput] = None,
        caller_auth: Optional[Dict[str, Any]] = None,
    ) -> DocumentExtractionOutput:
        start_time = time.time()

        # 1. Fetch document and context
        doc: Optional[Document] = db.query(Document).filter(Document.id == document_id).first()
        if not doc:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Document '{document_id}' not found.",
            )

        if doc.is_archived:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Document '{document_id}' is archived and cannot be extracted.",
            )

        # 2. Retrieve Layer 2 Context if not supplied
        if layer2_output is None:
            layer2_output = context_service.get_context_document(db, document_id, caller_auth)

        # Enforce Access Controls and Quarantining
        if layer2_output.access_context.is_quarantined:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Document '{document_id}' is quarantined: {layer2_output.access_context.quarantine_reason or 'Restricted content'}.",
            )

        if not layer2_output.access_context.is_accessible_to_caller:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Access denied: Caller lacks required permissions for document '{document_id}'.",
            )

        # 3. Create initial ExtractionRun record
        run = ExtractionRun(
            id=str(uuid.uuid4()),
            document_id=document_id,
            status=ExtractionRunStatus.PROCESSING.value,
            llm_provider=settings.LLM_PROVIDER,
            llm_model=settings.LLM_MODEL,
            prompt_version=settings.EXTRACTION_PROMPT_VERSION,
            quality_metrics={},
            created_at=datetime.now(timezone.utc),
        )
        db.add(run)
        db.commit()

        try:
            # 4. Fetch Chunks
            chunks = (
                db.query(DocumentChunk)
                .filter(DocumentChunk.document_id == document_id)
                .order_by(DocumentChunk.chunk_index.asc())
                .all()
            )

            # If no chunks exist, create a temporary synthetic chunk
            if not chunks:
                synthetic_text = layer2_output.cleaned_text or layer2_output.raw_text or doc.raw_text or ""
                synth_chunk = DocumentChunk(
                    id=str(uuid.uuid4()),
                    document_id=document_id,
                    source_id=doc.source_id,
                    chunk_index=0,
                    text=synthetic_text,
                    token_count=len(synthetic_text.split()),
                )
                chunks = [synth_chunk]

            # 5. Process Chunks through ChunkProcessor
            all_claims: List[ClaimItem] = []
            all_decisions: List[DecisionItem] = []
            all_events: List[EventItem] = []
            all_entities: List[EntityMentionItem] = []
            all_rationales: List[RationaleItem] = []
            all_relationships: List[RelationshipCandidateItem] = []
            all_evidence: List[EvidenceItem] = []

            for chunk in chunks:
                chunk_res = chunk_processor.process_chunk(
                    chunk=chunk,
                    document_id=document_id,
                    source_id=layer2_output.source_id or doc.source_id,
                    document_title=layer2_output.title or doc.title or "Document",
                    layer2_context=layer2_output,
                )
                all_claims.extend(chunk_res.claims)
                all_decisions.extend(chunk_res.decisions)
                all_events.extend(chunk_res.events)
                all_entities.extend(chunk_res.entities)
                all_rationales.extend(chunk_res.rationales)
                all_relationships.extend(chunk_res.relationships)
                all_evidence.extend(chunk_res.evidence)

            # 6. Idempotent Cleanup: remove prior extractions for this document
            db.query(ExtractedClaim).filter(ExtractedClaim.document_id == document_id).delete(synchronize_session=False)
            db.query(ExtractedDecision).filter(ExtractedDecision.document_id == document_id).delete(synchronize_session=False)
            db.query(ExtractedEvent).filter(ExtractedEvent.document_id == document_id).delete(synchronize_session=False)
            db.query(ExtractedEntityMention).filter(ExtractedEntityMention.document_id == document_id).delete(synchronize_session=False)
            db.query(ExtractedRationale).filter(ExtractedRationale.document_id == document_id).delete(synchronize_session=False)
            db.query(EvidenceRecord).filter(EvidenceRecord.document_id == document_id).delete(synchronize_session=False)
            db.query(ExtractedRelationship).filter(ExtractedRelationship.document_id == document_id).delete(synchronize_session=False)

            # 7. Persist Extracted Records
            # A. Claims
            for c in all_claims:
                db_claim = ExtractedClaim(
                    id=c.claim_id or str(uuid.uuid4()),
                    document_id=document_id,
                    chunk_id=c.chunk_id,
                    extraction_run_id=run.id,
                    original_text=c.original_text,
                    normalized_statement=c.normalized_statement,
                    subject_text=c.subject_text,
                    predicate=c.predicate,
                    object_text=c.object_text,
                    claim_type=c.claim_type.value if hasattr(c.claim_type, "value") else str(c.claim_type),
                    polarity=c.polarity.value if hasattr(c.polarity, "value") else str(c.polarity),
                    modality=c.modality.value if hasattr(c.modality, "value") else str(c.modality),
                    temporal_expression=c.temporal_expression,
                    extracted_entities=c.extracted_entities,
                    extraction_confidence=c.extraction_confidence,
                    evidence_references=[ev.model_dump() for ev in c.evidence_references],
                    extraction_method=c.extraction_method,
                    extraction_model=c.extraction_model or settings.LLM_MODEL,
                    prompt_version=c.prompt_version or settings.EXTRACTION_PROMPT_VERSION,
                    created_at=datetime.now(timezone.utc),
                )
                db.add(db_claim)

            # B. Decisions
            for d in all_decisions:
                db_dec = ExtractedDecision(
                    id=d.decision_record_id or str(uuid.uuid4()),
                    document_id=document_id,
                    chunk_id=d.chunk_id,
                    extraction_run_id=run.id,
                    decision_title=d.decision_title,
                    decision_description=d.decision_description,
                    decision_action=d.decision_action.value if hasattr(d.decision_action, "value") else str(d.decision_action),
                    decision_subject=d.decision_subject,
                    previous_value=d.previous_value,
                    proposed_value=d.proposed_value,
                    resulting_value=d.resulting_value,
                    stated_status=d.stated_status.value if hasattr(d.stated_status, "value") else str(d.stated_status),
                    mentioned_decision_makers=d.mentioned_decision_makers,
                    mentioned_approvers=d.mentioned_approvers,
                    rationale_references=d.rationale_references,
                    related_event_ids=d.related_event_ids,
                    evidence_references=[ev.model_dump() for ev in d.evidence_references],
                    extraction_confidence=d.extraction_confidence,
                    extraction_model=d.extraction_model or settings.LLM_MODEL,
                    prompt_version=d.prompt_version or settings.EXTRACTION_PROMPT_VERSION,
                    created_at=datetime.now(timezone.utc),
                )
                db.add(db_dec)

            # C. Events
            for ev in all_events:
                db_event = ExtractedEvent(
                    id=ev.event_id or str(uuid.uuid4()),
                    document_id=document_id,
                    chunk_id=ev.chunk_id,
                    extraction_run_id=run.id,
                    event_type=ev.event_type.value if hasattr(ev.event_type, "value") else str(ev.event_type),
                    event_title=ev.event_title,
                    event_description=ev.event_description,
                    participants=ev.participants,
                    project_references=ev.project_references,
                    event_time=ev.event_time,
                    event_time_expression=ev.event_time_expression,
                    event_location=ev.event_location,
                    event_status=ev.event_status.value if hasattr(ev.event_status, "value") else str(ev.event_status),
                    related_decision_ids=ev.related_decision_ids,
                    evidence_references=[e.model_dump() for e in ev.evidence_references],
                    extraction_confidence=ev.extraction_confidence,
                    created_at=datetime.now(timezone.utc),
                )
                db.add(db_event)

            # D. Entities
            for ent in all_entities:
                db_ent = ExtractedEntityMention(
                    id=ent.entity_mention_id or str(uuid.uuid4()),
                    document_id=document_id,
                    chunk_id=ent.chunk_id,
                    extraction_run_id=run.id,
                    original_text=ent.original_text,
                    entity_type=ent.entity_type.value if hasattr(ent.entity_type, "value") else str(ent.entity_type),
                    canonical_entity_id=ent.canonical_entity_id,
                    canonical_entity_type=ent.canonical_entity_type,
                    resolution_status=ent.resolution_status,
                    mention_context=ent.mention_context,
                    evidence_references=[e.model_dump() for e in ent.evidence_references],
                    extraction_confidence=ent.extraction_confidence,
                    created_at=datetime.now(timezone.utc),
                )
                db.add(db_ent)

            # E. Rationales
            for r in all_rationales:
                db_rat = ExtractedRationale(
                    id=r.rationale_id or str(uuid.uuid4()),
                    document_id=document_id,
                    chunk_id=r.chunk_id,
                    extraction_run_id=run.id,
                    related_decision_id=r.related_decision_id,
                    rationale_text=r.rationale_text,
                    rationale_type=r.rationale_type.value if hasattr(r.rationale_type, "value") else str(r.rationale_type),
                    supporting_statement=r.supporting_statement,
                    mentioned_constraints=r.mentioned_constraints,
                    mentioned_risks=r.mentioned_risks,
                    mentioned_benefits=r.mentioned_benefits,
                    evidence_references=[e.model_dump() for e in r.evidence_references],
                    extraction_confidence=r.extraction_confidence,
                    created_at=datetime.now(timezone.utc),
                )
                db.add(db_rat)

            # F. Relationships
            for rel in all_relationships:
                db_rel = ExtractedRelationship(
                    id=rel.relationship_id or str(uuid.uuid4()),
                    document_id=document_id,
                    extraction_run_id=run.id,
                    source_record_id=rel.source_record_id,
                    source_record_type=rel.source_record_type,
                    target_record_id=rel.target_record_id,
                    target_record_type=rel.target_record_type,
                    relationship_type=rel.relationship_type.value if hasattr(rel.relationship_type, "value") else str(rel.relationship_type),
                    evidence_references=[e.model_dump() for e in rel.evidence_references],
                    extraction_confidence=rel.extraction_confidence,
                    resolution_status=rel.resolution_status.value if hasattr(rel.resolution_status, "value") else str(rel.resolution_status),
                    created_at=datetime.now(timezone.utc),
                )
                db.add(db_rel)

            # G. Evidence Records
            for ev in all_evidence:
                if ev.chunk_id and ev.chunk_id != "mock-chunk":
                    db_ev = EvidenceRecord(
                        id=str(uuid.uuid4()),
                        document_id=document_id,
                        chunk_id=ev.chunk_id,
                        page_number=ev.page_number,
                        section_title=ev.section_title,
                        start_position=ev.start_position,
                        end_position=ev.end_position,
                        quoted_text=ev.quoted_text,
                        evidence_relation=ev.evidence_relation.value if hasattr(ev.evidence_relation, "value") else str(ev.evidence_relation),
                        created_at=datetime.now(timezone.utc),
                    )
                    db.add(db_ev)

            # 8. Compute Quality Metrics
            duration = time.time() - start_time
            metrics = confidence_engine.compute_quality_metrics(
                claims=all_claims,
                decisions=all_decisions,
                events=all_events,
                entities=all_entities,
                rationales=all_rationales,
                relationships=all_relationships,
                llm_provider=settings.LLM_PROVIDER,
                llm_model=settings.LLM_MODEL,
                prompt_version=settings.EXTRACTION_PROMPT_VERSION,
                tokens_used=100 * (len(all_claims) + len(all_decisions) + len(all_events) + 1),
                duration_seconds=round(duration, 3),
            )

            # 9. Update Run
            run.status = ExtractionRunStatus.COMPLETED.value
            run.quality_metrics = metrics.model_dump()
            run.completed_at = datetime.now(timezone.utc)
            db.commit()

            return DocumentExtractionOutput(
                extraction_run_id=run.id,
                document_id=document_id,
                source_id=layer2_output.source_id or doc.source_id,
                source_type=layer2_output.source_type or doc.source_type,
                title=layer2_output.title or doc.title,
                status=ExtractionRunStatus.COMPLETED,
                claims=all_claims,
                decisions=all_decisions,
                events=all_events,
                entity_mentions=all_entities,
                rationales=all_rationales,
                evidence_records=all_evidence,
                candidate_relationships=all_relationships,
                quality_metrics=metrics,
                created_at=run.created_at,
            )

        except Exception as e:
            db.rollback()
            run.status = ExtractionRunStatus.FAILED.value
            run.error_message = str(e)
            db.commit()
            logger.error(f"Extraction failed for document {document_id}: {str(e)}", exc_info=True)
            raise

    def get_extraction_output(
        self,
        db: Session,
        document_id: str,
        caller_auth: Optional[Dict[str, Any]] = None,
    ) -> DocumentExtractionOutput:
        """Retrieves the latest complete extraction output for a document with access control."""
        doc = db.query(Document).filter(Document.id == document_id).first()
        if not doc:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Document '{document_id}' not found.",
            )

        from backend.app.context.permission_context import permission_resolver
        from backend.app.models.context import DocumentAccessPolicy
        policy = db.query(DocumentAccessPolicy).filter(DocumentAccessPolicy.document_id == document_id).first()
        if policy and not permission_resolver.check_caller_access(policy, caller_auth):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Access denied: document '{document_id}' classification is '{policy.classification}'.",
            )

        run = (
            db.query(ExtractionRun)
            .filter(ExtractionRun.document_id == document_id)
            .order_by(desc(ExtractionRun.created_at))
            .first()
        )
        if not run:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"No extraction run found for document '{document_id}'.",
            )

        # Query items
        claims = db.query(ExtractedClaim).filter(ExtractedClaim.document_id == document_id).all()
        decisions = db.query(ExtractedDecision).filter(ExtractedDecision.document_id == document_id).all()
        events = db.query(ExtractedEvent).filter(ExtractedEvent.document_id == document_id).all()
        entities = db.query(ExtractedEntityMention).filter(ExtractedEntityMention.document_id == document_id).all()
        rationales = db.query(ExtractedRationale).filter(ExtractedRationale.document_id == document_id).all()
        relationships = db.query(ExtractedRelationship).filter(ExtractedRelationship.document_id == document_id).all()
        evidence_recs = db.query(EvidenceRecord).filter(EvidenceRecord.document_id == document_id).all()

        return DocumentExtractionOutput(
            extraction_run_id=run.id,
            document_id=document_id,
            source_id=doc.source_id if doc else "unknown",
            source_type=doc.source_type if doc else "unknown",
            title=doc.title if doc else "Document",
            status=ExtractionRunStatus(run.status),
            claims=[
                ClaimItem(
                    claim_id=c.id,
                    document_id=c.document_id,
                    chunk_id=c.chunk_id,
                    original_text=c.original_text,
                    normalized_statement=c.normalized_statement,
                    subject_text=c.subject_text,
                    predicate=c.predicate,
                    object_text=c.object_text,
                    claim_type=c.claim_type,
                    polarity=c.polarity,
                    modality=c.modality,
                    temporal_expression=c.temporal_expression,
                    extracted_entities=c.extracted_entities or [],
                    extraction_confidence=c.extraction_confidence,
                    evidence_references=[EvidenceItem(**e) for e in (c.evidence_references or [])],
                    extraction_method=c.extraction_method,
                    extraction_model=c.extraction_model,
                    prompt_version=c.prompt_version,
                    created_at=c.created_at,
                )
                for c in claims
            ],
            decisions=[
                DecisionItem(
                    decision_record_id=d.id,
                    document_id=d.document_id,
                    chunk_id=d.chunk_id,
                    decision_title=d.decision_title,
                    decision_description=d.decision_description,
                    decision_action=d.decision_action,
                    decision_subject=d.decision_subject,
                    previous_value=d.previous_value,
                    proposed_value=d.proposed_value,
                    resulting_value=d.resulting_value,
                    stated_status=d.stated_status,
                    mentioned_decision_makers=d.mentioned_decision_makers or [],
                    mentioned_approvers=d.mentioned_approvers or [],
                    rationale_references=d.rationale_references or [],
                    related_event_ids=d.related_event_ids or [],
                    evidence_references=[EvidenceItem(**e) for e in (d.evidence_references or [])],
                    extraction_confidence=d.extraction_confidence,
                    extraction_model=d.extraction_model,
                    prompt_version=d.prompt_version,
                    created_at=d.created_at,
                )
                for d in decisions
            ],
            events=[
                EventItem(
                    event_id=ev.id,
                    document_id=ev.document_id,
                    chunk_id=ev.chunk_id,
                    event_type=ev.event_type,
                    event_title=ev.event_title,
                    event_description=ev.event_description,
                    participants=ev.participants or [],
                    project_references=ev.project_references or [],
                    event_time=ev.event_time,
                    event_time_expression=ev.event_time_expression,
                    event_location=ev.event_location,
                    event_status=ev.event_status,
                    related_decision_ids=ev.related_decision_ids or [],
                    evidence_references=[EvidenceItem(**e) for e in (ev.evidence_references or [])],
                    extraction_confidence=ev.extraction_confidence,
                    created_at=ev.created_at,
                )
                for ev in events
            ],
            entity_mentions=[
                EntityMentionItem(
                    entity_mention_id=ent.id,
                    document_id=ent.document_id,
                    chunk_id=ent.chunk_id,
                    original_text=ent.original_text,
                    entity_type=ent.entity_type,
                    canonical_entity_id=ent.canonical_entity_id,
                    canonical_entity_type=ent.canonical_entity_type,
                    resolution_status=ent.resolution_status,
                    mention_context=ent.mention_context,
                    evidence_references=[EvidenceItem(**e) for e in (ent.evidence_references or [])],
                    extraction_confidence=ent.extraction_confidence,
                )
                for ent in entities
            ],
            rationales=[
                RationaleItem(
                    rationale_id=r.id,
                    document_id=r.document_id,
                    chunk_id=r.chunk_id,
                    related_decision_id=r.related_decision_id,
                    rationale_text=r.rationale_text,
                    rationale_type=r.rationale_type,
                    supporting_statement=r.supporting_statement,
                    mentioned_constraints=r.mentioned_constraints or [],
                    mentioned_risks=r.mentioned_risks or [],
                    mentioned_benefits=r.mentioned_benefits or [],
                    evidence_references=[EvidenceItem(**e) for e in (r.evidence_references or [])],
                    extraction_confidence=r.extraction_confidence,
                )
                for r in rationales
            ],
            evidence_records=[
                EvidenceItem(
                    chunk_id=e.chunk_id,
                    page_number=e.page_number,
                    section_title=e.section_title,
                    start_position=e.start_position,
                    end_position=e.end_position,
                    quoted_text=e.quoted_text,
                    evidence_relation=e.evidence_relation,
                )
                for e in evidence_recs
            ],
            candidate_relationships=[
                RelationshipCandidateItem(
                    relationship_id=rel.id,
                    source_record_id=rel.source_record_id,
                    source_record_type=rel.source_record_type,
                    target_record_id=rel.target_record_id,
                    target_record_type=rel.target_record_type,
                    relationship_type=rel.relationship_type,
                    evidence_references=[EvidenceItem(**e) for e in (rel.evidence_references or [])],
                    extraction_confidence=rel.extraction_confidence,
                    resolution_status=rel.resolution_status,
                    created_at=rel.created_at,
                )
                for rel in relationships
            ],
            quality_metrics=ExtractionQualityMetric(**run.quality_metrics) if run.quality_metrics else ExtractionQualityMetric(),
            created_at=run.created_at,
        )

    def retry_extraction(
        self,
        db: Session,
        run_id: str,
        caller_auth: Optional[Dict[str, Any]] = None,
    ) -> DocumentExtractionOutput:
        """Retries a failed or partial extraction run."""
        run = db.query(ExtractionRun).filter(ExtractionRun.id == run_id).first()
        if not run:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Extraction run '{run_id}' not found.",
            )
        return self.process_document_extraction(
            db=db,
            document_id=run.document_id,
            caller_auth=caller_auth,
        )


extraction_service = ExtractionService()
