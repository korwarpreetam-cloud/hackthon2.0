import pytest
from backend.app.ingestion.document_service import document_service
from backend.app.context.context_service import context_service
from backend.app.context.schemas import (
    Layer3DocumentOutput,
    ResolutionStatus,
    RelationshipType,
    ContextProcessingStatus,
)
from backend.app.models.context import (
    EmployeeMention,
    ProjectMention,
    DocumentOwnership,
    RecordRelationship,
    DocumentContextRecord,
)


def test_layer1_to_layer2_handoff_and_layer3_contract(
    db_session,
    seed_org_data,
    sample_pdf_bytes,
):
    # 1. Ingest document via Layer 1
    l1_output = document_service.ingest_document(
        db=db_session,
        content=sample_pdf_bytes,
        filename="atlas_plan.pdf",
        source_id="DOC-ATLAS-L2",
        title="Project Atlas Architecture Specification",
        owner="Alex Morgan",
        project_id="PRJ-ATLAS",
    )
    doc_id = l1_output.document_id

    # 2. Process Context via Layer 2
    l2_output: Layer3DocumentOutput = context_service.process_document_context(
        db=db_session,
        document_id=doc_id,
        caller_auth={"sub": "admin_user", "role": "admin"},
    )

    # 3. Strict Layer 3 Output Contract Validation
    assert isinstance(l2_output, Layer3DocumentOutput)
    assert l2_output.document_id == doc_id
    assert l2_output.source_id == "DOC-ATLAS-L2"
    assert l2_output.title == "Project Atlas Architecture Specification"
    assert l2_output.processing_status == ContextProcessingStatus.COMPLETED

    # Verify Project Association
    assert len(l2_output.project_associations) >= 1
    prj_assoc = l2_output.project_associations[0]
    assert prj_assoc.project_code == "PRJ-ATLAS"
    assert prj_assoc.resolution_status == ResolutionStatus.RESOLVED

    # Verify Ownership
    assert len(l2_output.ownership) >= 1
    author_or_owner = next(
        (o for o in l2_output.ownership if o.person_name == "Alex Morgan"),
        None,
    )
    assert author_or_owner is not None

    # Verify Temporal Context
    assert l2_output.temporal_context is not None
    assert l2_output.temporal_context.uploaded_at is not None

    # Verify Version Context
    assert l2_output.version_context.version_number == 1
    assert l2_output.version_context.is_latest is True

    # Verify Access Context
    assert l2_output.access_context.is_accessible_to_caller is True

    # Verify Relationships
    assert len(l2_output.related_records) >= 1
    rel_types = {r.relationship_type for r in l2_output.related_records}
    assert RelationshipType.BELONGS_TO_PROJECT in rel_types or RelationshipType.OWNED_BY in rel_types

    # Verify DB Persistence
    ctx_rec = db_session.query(DocumentContextRecord).filter(DocumentContextRecord.document_id == doc_id).first()
    assert ctx_rec is not None
    assert ctx_rec.processing_status == "COMPLETED"


def test_context_processing_idempotency(db_session, seed_org_data, sample_txt_bytes):
    # Ingest document
    l1_out = document_service.ingest_document(
        db=db_session,
        content=sample_txt_bytes,
        filename="memo.txt",
        source_id="IDEM-01",
        title="Project Atlas Memo",
        owner="Alex Morgan",
        project_id="PRJ-ATLAS",
    )
    doc_id = l1_out.document_id

    # Run context preparation First Time
    run1 = context_service.process_document_context(db=db_session, document_id=doc_id)
    emp_count_1 = db_session.query(EmployeeMention).filter(EmployeeMention.document_id == doc_id).count()
    prj_count_1 = db_session.query(ProjectMention).filter(ProjectMention.document_id == doc_id).count()
    own_count_1 = db_session.query(DocumentOwnership).filter(DocumentOwnership.document_id == doc_id).count()
    rel_count_1 = db_session.query(RecordRelationship).filter(RecordRelationship.source_document_id == doc_id).count()

    # Run context preparation Second Time (Retry)
    run2 = context_service.process_document_context(db=db_session, document_id=doc_id)
    emp_count_2 = db_session.query(EmployeeMention).filter(EmployeeMention.document_id == doc_id).count()
    prj_count_2 = db_session.query(ProjectMention).filter(ProjectMention.document_id == doc_id).count()
    own_count_2 = db_session.query(DocumentOwnership).filter(DocumentOwnership.document_id == doc_id).count()
    rel_count_2 = db_session.query(RecordRelationship).filter(RecordRelationship.source_document_id == doc_id).count()

    # Exact same counts, zero duplicates created!
    assert emp_count_1 == emp_count_2
    assert prj_count_1 == prj_count_2
    assert own_count_1 == own_count_2
    assert rel_count_1 == rel_count_2
    assert run1.resolution_summary == run2.resolution_summary
