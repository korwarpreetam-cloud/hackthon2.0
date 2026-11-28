import uuid
import logging
from datetime import datetime, timezone
from typing import Optional, List, Dict, Any, Tuple
from sqlalchemy.orm import Session
from sqlalchemy import desc

from backend.app.core.exceptions import IngestionError
from backend.app.models.document import Document, DocumentChunk
from backend.app.models.context import (
    Employee,
    Project,
    EmployeeMention,
    ProjectMention,
    DocumentOwnership,
    DocumentTemporalContext,
    DocumentAccessPolicy,
    RecordRelationship,
    DocumentContextRecord,
)
from backend.app.context.schemas import (
    Layer3DocumentOutput,
    EmployeeMentionOutput,
    ProjectMentionOutput,
    OwnershipOutput,
    TemporalContextOutput,
    TimeExpressionDetail,
    VersionContextOutput,
    AccessContextOutput,
    RelationshipOutput,
    ResolutionSummary,
    ResolutionStatus,
    ResolutionMethod,
    OwnershipRole,
    RelationshipType,
    RelationshipStatus,
    ClassificationLabel,
    ContextProcessingStatus,
)
from backend.app.context.employee_resolver import employee_resolver
from backend.app.context.project_resolver import project_resolver
from backend.app.context.ownership_resolver import ownership_resolver
from backend.app.context.temporal_context import temporal_resolver
from backend.app.context.version_context import version_resolver
from backend.app.context.permission_context import permission_resolver
from backend.app.context.relationship_context import relationship_resolver
from backend.app.context.metadata_resolver import metadata_resolver

logger = logging.getLogger("context.service")


class ContextService:
    """
    Context Preparation Service for Layer 2.
    Enriches Layer 1 documents with verified organizational context.
    Produces the official Context-Enriched Document Object for Layer 3.
    """

    def process_document_context(
        self,
        db: Session,
        document_id: str,
        caller_auth: Optional[Dict[str, Any]] = None,
        explicit_classification: Optional[ClassificationLabel] = None,
    ) -> Layer3DocumentOutput:
        """
        Main workflow orchestrator for Layer 2 Context Preparation.
        Idempotent: cleans previous context for this document on re-processing.
        """
        # 1. Retrieve Layer 1 document
        doc: Optional[Document] = db.query(Document).filter(Document.id == document_id).first()
        if not doc:
            raise IngestionError(f"Document '{document_id}' not found.")

        if doc.is_archived:
            raise IngestionError(f"Document '{document_id}' is archived and cannot be processed for context.")

        chunks: List[DocumentChunk] = (
            db.query(DocumentChunk)
            .filter(DocumentChunk.document_id == document_id)
            .order_by(DocumentChunk.chunk_index)
            .all()
        )

        full_text = doc.cleaned_text or doc.raw_text or ""

        # 2. Clear old context records for idempotency
        self._clear_previous_context(db, document_id)

        try:
            # 3. Resolve Employee Mentions
            emp_mentions = employee_resolver.resolve_document_mentions(
                db=db,
                document_id=doc.id,
                full_text=full_text,
                chunks=chunks,
                document_metadata=doc.metadata_json,
            )
            for em in emp_mentions:
                db.add(em)

            # 4. Resolve Project Mentions
            prj_mentions = project_resolver.resolve_document_projects(
                db=db,
                document_id=doc.id,
                full_text=full_text,
                chunks=chunks,
                document_metadata=doc.metadata_json,
            )
            for pm in prj_mentions:
                db.add(pm)

            # 5. Resolve Ownership
            ownerships = ownership_resolver.resolve_document_ownership(
                db=db,
                document=doc,
                chunks=chunks,
            )
            for own in ownerships:
                db.add(own)

            # 6. Resolve Temporal Context
            temporal_ctx = temporal_resolver.resolve_temporal_context(
                document=doc,
                chunks=chunks,
            )
            db.add(temporal_ctx)

            # 7. Resolve Version Context
            ver_ctx = version_resolver.resolve_version_context(db=db, document=doc)

            # 8. Resolve Access Policy
            access_policy = permission_resolver.resolve_access_policy(
                db=db,
                document=doc,
                caller_auth=caller_auth,
                explicit_classification=explicit_classification,
            )

            # 9. Resolve Relationships
            relationships = relationship_resolver.resolve_document_relationships(
                db=db,
                document=doc,
                ownerships=ownerships,
                employee_mentions=emp_mentions,
                project_mentions=prj_mentions,
            )
            for rel in relationships:
                db.add(rel)

            # 10. Compute Resolution Summary
            resolved_emps = [e for e in emp_mentions if e.resolution_status == ResolutionStatus.RESOLVED.value]
            ambig_emps = [e for e in emp_mentions if e.resolution_status == ResolutionStatus.AMBIGUOUS.value]
            resolved_prjs = [p for p in prj_mentions if p.resolution_status == ResolutionStatus.RESOLVED.value]
            ambig_prjs = [p for p in prj_mentions if p.resolution_status == ResolutionStatus.AMBIGUOUS.value]

            summary = ResolutionSummary(
                total_employees_mentioned=len(emp_mentions),
                resolved_employees_count=len(resolved_emps),
                ambiguous_employees_count=len(ambig_emps),
                total_projects_mentioned=len(prj_mentions),
                resolved_projects_count=len(resolved_prjs),
                ambiguous_projects_count=len(ambig_prjs),
                ownership_assignments_count=len(ownerships),
                temporal_expressions_count=len(temporal_ctx.original_time_expressions or []),
                relationships_count=len(relationships),
                is_quarantined=access_policy.is_quarantined,
            )

            # 11. Build Layer 3 Output Contract
            doc_metadata = metadata_resolver.resolve_document_metadata(doc)
            access_output = permission_resolver.build_access_context_output(access_policy, caller_auth)

            layer3_output = self._construct_layer3_output(
                doc=doc,
                doc_metadata=doc_metadata,
                emp_mentions=emp_mentions,
                prj_mentions=prj_mentions,
                ownerships=ownerships,
                temporal_ctx=temporal_ctx,
                ver_ctx=ver_ctx,
                access_output=access_output,
                relationships=relationships,
                summary=summary,
                status=ContextProcessingStatus.COMPLETED,
            )

            # 12. Record Context Status Record
            ctx_record = DocumentContextRecord(
                id=str(uuid.uuid4()),
                document_id=doc.id,
                processing_status=ContextProcessingStatus.COMPLETED.value,
                resolution_summary=summary.model_dump(),
                enriched_payload=layer3_output.model_dump(mode="json"),
            )
            db.add(ctx_record)

            db.commit()
            return layer3_output

        except Exception as e:
            db.rollback()
            logger.error(f"Context processing failed for document '{document_id}': {str(e)}", exc_info=True)
            raise IngestionError(f"Context preparation failed for document '{document_id}': {str(e)}")

    def _clear_previous_context(self, db: Session, document_id: str):
        """Ensures idempotency by removing previous context artifacts before reprocessing."""
        db.query(EmployeeMention).filter(EmployeeMention.document_id == document_id).delete(synchronize_session=False)
        db.query(ProjectMention).filter(ProjectMention.document_id == document_id).delete(synchronize_session=False)
        db.query(DocumentOwnership).filter(DocumentOwnership.document_id == document_id).delete(synchronize_session=False)
        db.query(DocumentTemporalContext).filter(DocumentTemporalContext.document_id == document_id).delete(synchronize_session=False)
        db.query(RecordRelationship).filter(RecordRelationship.source_document_id == document_id).delete(synchronize_session=False)
        db.query(DocumentContextRecord).filter(DocumentContextRecord.document_id == document_id).delete(synchronize_session=False)
        db.commit()

    def _construct_layer3_output(
        self,
        doc: Document,
        doc_metadata: Dict[str, Any],
        emp_mentions: List[EmployeeMention],
        prj_mentions: List[ProjectMention],
        ownerships: List[DocumentOwnership],
        temporal_ctx: DocumentTemporalContext,
        ver_ctx: VersionContextOutput,
        access_output: AccessContextOutput,
        relationships: List[RecordRelationship],
        summary: ResolutionSummary,
        status: ContextProcessingStatus,
    ) -> Layer3DocumentOutput:
        # Convert entities to schema outputs
        emp_outputs = []
        for em in emp_mentions:
            emp = em.employee if hasattr(em, "employee") else None
            emp_outputs.append(
                EmployeeMentionOutput(
                    mention_id=em.id,
                    original_text=em.original_text,
                    employee_id=emp.employee_id if emp else None,
                    canonical_name=emp.canonical_name if emp else None,
                    email=emp.email if emp else None,
                    department=emp.department if emp else None,
                    chunk_id=em.chunk_id,
                    resolution_status=ResolutionStatus(em.resolution_status),
                    resolution_method=ResolutionMethod(em.resolution_method),
                    confidence=em.confidence,
                    evidence=em.evidence or {},
                    created_at=em.created_at,
                )
            )

        prj_outputs = []
        for pm in prj_mentions:
            prj = pm.project if hasattr(pm, "project") else None
            prj_outputs.append(
                ProjectMentionOutput(
                    project_mention_id=pm.id,
                    original_text=pm.original_text,
                    project_id=prj.id if prj else None,
                    project_code=prj.project_code if prj else None,
                    canonical_name=prj.canonical_name if prj else None,
                    department=prj.department if prj else None,
                    chunk_id=pm.chunk_id,
                    resolution_status=ResolutionStatus(pm.resolution_status),
                    resolution_method=ResolutionMethod(pm.resolution_method),
                    confidence=pm.confidence,
                    evidence=pm.evidence or {},
                    created_at=pm.created_at,
                )
            )

        ownership_outputs = []
        for own in ownerships:
            p = own.person if hasattr(own, "person") else None
            ownership_outputs.append(
                OwnershipOutput(
                    ownership_id=own.id,
                    resource_id=own.document_id,
                    resource_type="DOCUMENT",
                    person_id=p.employee_id if p else None,
                    person_name=p.canonical_name if p else None,
                    team_name=own.team_name,
                    ownership_role=OwnershipRole(own.ownership_role),
                    source_document_id=own.document_id,
                    source_chunk_id=own.chunk_id,
                    resolution_status=ResolutionStatus(own.resolution_status),
                    evidence=own.evidence or {},
                    confidence=own.confidence,
                    recorded_at=own.recorded_at,
                )
            )

        temporal_output = TemporalContextOutput(
            document_created_at=temporal_ctx.document_created_at,
            document_modified_at=temporal_ctx.document_modified_at,
            uploaded_at=temporal_ctx.uploaded_at,
            recorded_at=temporal_ctx.recorded_at,
            event_time=temporal_ctx.event_time,
            effective_from=temporal_ctx.effective_from,
            effective_to=temporal_ctx.effective_to,
            timezone=temporal_ctx.timezone,
            time_expressions=[
                TimeExpressionDetail(
                    original_expression=t["original_expression"],
                    resolved_datetime=datetime.fromisoformat(t["resolved_datetime"]) if t.get("resolved_datetime") else None,
                    context_type=t.get("context_type", "EVENT"),
                    confidence=t.get("confidence", 1.0),
                )
                for t in (temporal_ctx.original_time_expressions or [])
            ],
            resolution_status=ResolutionStatus.RESOLVED,
        )

        rel_outputs = [
            RelationshipOutput(
                relationship_id=r.id,
                source_record_id=r.source_record_id,
                source_record_type=r.source_record_type,
                target_record_id=r.target_record_id,
                target_record_type=r.target_record_type,
                relationship_type=RelationshipType(r.relationship_type),
                source_document_id=r.source_document_id,
                source_chunk_id=r.source_chunk_id,
                evidence=r.evidence or {},
                confidence=r.confidence,
                resolution_method=r.resolution_method,
                resolution_status=RelationshipStatus(r.resolution_status),
                created_at=r.created_at,
            )
            for r in relationships
        ]

        return Layer3DocumentOutput(
            document_id=doc.id,
            source_id=doc.source_id,
            source_type=doc.source_type,
            title=doc.title,
            document_metadata=doc_metadata,
            raw_text=doc.raw_text,
            cleaned_text=doc.cleaned_text,
            employee_mentions=emp_outputs,
            project_associations=prj_outputs,
            ownership=ownership_outputs,
            temporal_context=temporal_output,
            version_context=ver_ctx,
            access_context=access_output,
            related_records=rel_outputs,
            resolution_summary=summary,
            processing_status=status,
        )

    def get_context_document(
        self,
        db: Session,
        document_id: str,
        caller_auth: Optional[Dict[str, Any]] = None,
    ) -> Layer3DocumentOutput:
        """
        Retrieves the enriched context document while enforcing permission gates.
        """
        doc = db.query(Document).filter(Document.id == document_id).first()
        if not doc:
            raise IngestionError(f"Document '{document_id}' not found.")

        policy = db.query(DocumentAccessPolicy).filter(DocumentAccessPolicy.document_id == document_id).first()
        if not policy:
            policy = permission_resolver.resolve_access_policy(db, doc, caller_auth)

        # Security check: Never leak restricted content to unauthorized callers
        if not permission_resolver.check_caller_access(policy, caller_auth):
            from fastapi import HTTPException, status
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Access denied: document '{document_id}' classification is '{policy.classification}'.",
            )

        # Check if already processed
        ctx_record = db.query(DocumentContextRecord).filter(DocumentContextRecord.document_id == document_id).first()
        if not ctx_record:
            return self.process_document_context(db, document_id, caller_auth=caller_auth)

        # Return cached / regenerated payload
        return Layer3DocumentOutput.model_validate(ctx_record.enriched_payload)

    def get_document_employees(
        self,
        db: Session,
        document_id: str,
        caller_auth: Optional[Dict[str, Any]] = None,
    ) -> List[EmployeeMentionOutput]:
        doc_ctx = self.get_context_document(db, document_id, caller_auth)
        return doc_ctx.employee_mentions

    def get_document_projects(
        self,
        db: Session,
        document_id: str,
        caller_auth: Optional[Dict[str, Any]] = None,
    ) -> List[ProjectMentionOutput]:
        doc_ctx = self.get_context_document(db, document_id, caller_auth)
        return doc_ctx.project_associations

    def get_document_relationships(
        self,
        db: Session,
        document_id: str,
        caller_auth: Optional[Dict[str, Any]] = None,
    ) -> List[RelationshipOutput]:
        doc_ctx = self.get_context_document(db, document_id, caller_auth)
        return doc_ctx.related_records

    def get_document_permissions(
        self,
        db: Session,
        document_id: str,
        caller_auth: Optional[Dict[str, Any]] = None,
    ) -> AccessContextOutput:
        doc = db.query(Document).filter(Document.id == document_id).first()
        if not doc:
            raise IngestionError(f"Document '{document_id}' not found.")

        policy = db.query(DocumentAccessPolicy).filter(DocumentAccessPolicy.document_id == document_id).first()
        if not policy:
            policy = permission_resolver.resolve_access_policy(db, doc, caller_auth)

        return permission_resolver.build_access_context_output(policy, caller_auth)

    def get_context_status(self, db: Session, document_id: str) -> Dict[str, Any]:
        ctx_record = db.query(DocumentContextRecord).filter(DocumentContextRecord.document_id == document_id).first()
        if not ctx_record:
            return {"document_id": document_id, "processing_status": "NOT_PROCESSED"}
        return {
            "document_id": document_id,
            "processing_status": ctx_record.processing_status,
            "resolution_summary": ctx_record.resolution_summary,
            "updated_at": ctx_record.updated_at.isoformat() if ctx_record.updated_at else None,
        }


context_service = ContextService()
