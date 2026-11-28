import pytest
import httpx
from datetime import datetime, timezone, timedelta
from sqlalchemy.orm import Session
from starlette.testclient import TestClient

from backend.app.models.document import Document, DocumentChunk
from backend.app.models.context import Employee, Project, DocumentAccessPolicy
from backend.app.models.knowledge_store import (
    KnowledgeRecord,
    KnowledgeDecision,
    KnowledgeEvidenceLink,
    KnowledgeRecordVersion,
)
from backend.app.models.validation import ContradictionAssessment, HumanReviewTask
from backend.app.knowledge_store.enums import (
    KnowledgeRecordType,
    KnowledgeLifecycleStatus,
    KnowledgeValidationStatus,
)
from backend.app.intelligence.intelligence_service import IntelligenceService
from backend.app.intelligence.schemas import IntelligenceQueryRequest
from backend.app.intelligence.enums import UncertaintyStatus
from backend.app.ai.llm_provider import ProductionLLMProvider, LLMRequest, LLMTimeoutError, LLMProviderError


def test_scenario_1_strong_supporting_evidence(db_session: Session):
    """Scenario 1: A question with strong supporting evidence."""
    doc = Document(
        id="doc-scen-1",
        source_type="TXT",
        source_id="src-s1",
        title="Apollo Policy",
        original_filename="apollo.txt",
        file_size=100,
        content_hash="h_s1",
        raw_text="The board approved $1,000,000 budget for Project Apollo.",
        cleaned_text="The board approved $1,000,000 budget for Project Apollo.",
        processing_status="COMPLETED",
    )
    rec = KnowledgeRecord(
        id="rec-scen-1",
        record_type=KnowledgeRecordType.DECISION.value,
        canonical_identifier="dec-apollo-budget",
        title="Approve Apollo Budget",
        description="Approved $1,000,000 budget for Project Apollo.",
        lifecycle_status=KnowledgeLifecycleStatus.ACTIVE.value,
        validation_status=KnowledgeValidationStatus.SUPPORTED.value,
        source_document_id=doc.id,
    )
    ev = KnowledgeEvidenceLink(
        id="ev-s1",
        knowledge_record_id=rec.id,
        evidence_id="ev_s1",
        source_document_id=doc.id,
        quoted_text="The board approved $1,000,000 budget for Project Apollo.",
        exact_match=True,
        verification_status="VERIFIED_EXACT",
    )
    db_session.add_all([doc, rec, ev])
    db_session.commit()

    intel = IntelligenceService(db_session)
    intel.search_service.index_record(rec)
    db_session.commit()

    resp = intel.execute_query(IntelligenceQueryRequest(query_text="What was the budget approved for Project Apollo?"))
    assert resp.uncertainty_status == UncertaintyStatus.CONFIDENTLY_SUPPORTED
    assert len(resp.evidence_citations) > 0


def test_scenario_3_contradictory_evidence(db_session: Session):
    """Scenario 3: A question with contradictory evidence."""
    doc = Document(
        id="doc-scen-3",
        source_type="TXT",
        source_id="src-s3",
        title="Apollo Budget Memo",
        original_filename="budget.txt",
        file_size=100,
        content_hash="h_s3",
        raw_text="Budget is $100k according to Team A. Budget is $200k according to Team B.",
        cleaned_text="Budget is $100k according to Team A. Budget is $200k according to Team B.",
        processing_status="COMPLETED",
    )
    rec = KnowledgeRecord(
        id="rec-scen-3",
        record_type=KnowledgeRecordType.CLAIM.value,
        canonical_identifier="claim-apollo-budget",
        title="Project Apollo budget is disputed",
        description="Conflicting values reported across memos: $100k vs $200k.",
        lifecycle_status=KnowledgeLifecycleStatus.DISPUTED.value,
        validation_status=KnowledgeValidationStatus.CONTRADICTED.value,
        source_document_id=doc.id,
    )
    db_session.add_all([doc, rec])
    db_session.commit()

    intel = IntelligenceService(db_session)
    intel.search_service.index_record(rec)
    db_session.commit()

    resp = intel.execute_query(IntelligenceQueryRequest(query_text="What is the budget for Project Apollo?"))
    assert resp.uncertainty_status == UncertaintyStatus.CONFLICTING_EVIDENCE
    assert "conflicting or disputed evidence" in resp.answer.lower()


def test_scenario_6_no_supporting_evidence(db_session: Session):
    """Scenario 6: A question with no supporting evidence."""
    intel = IntelligenceService(db_session)
    resp = intel.execute_query(IntelligenceQueryRequest(query_text="What is the secret launch date for Project Quantum?"))
    assert resp.uncertainty_status == UncertaintyStatus.INSUFFICIENT_EVIDENCE
    assert "insufficient organizational evidence" in resp.answer.lower()
    assert len(resp.unresolved_questions) > 0


def test_scenario_9_restricted_information_unauthorized(db_session: Session):
    """Scenario 9: A question involving restricted information as unauthorized user."""
    doc = Document(
        id="doc-scen-9",
        source_type="TXT",
        source_id="src-s9",
        title="Executive Severance Memo",
        original_filename="severance.txt",
        file_size=100,
        content_hash="h_s9",
        raw_text="Executive severance package approved for $5,000,000.",
        cleaned_text="Executive severance package approved for $5,000,000.",
        processing_status="COMPLETED",
    )
    rec = KnowledgeRecord(
        id="rec-scen-9",
        record_type=KnowledgeRecordType.DECISION.value,
        canonical_identifier="dec-severance",
        title="Approve Executive Severance",
        description="Executive severance package approved for $5,000,000.",
        classification="RESTRICTED",
        source_document_id=doc.id,
    )
    db_session.add_all([doc, rec])
    db_session.commit()

    intel = IntelligenceService(db_session)
    intel.search_service.index_record(rec)
    db_session.commit()

    # Query as general employee (clearance: PUBLIC, INTERNAL only)
    resp = intel.execute_query(
        IntelligenceQueryRequest(query_text="What was decided about Executive Severance?"),
        caller_role="EMPLOYEE",
    )
    # The restricted record must be pruned and return INSUFFICIENT_EVIDENCE
    assert resp.uncertainty_status == UncertaintyStatus.INSUFFICIENT_EVIDENCE
    assert "5,000,000" not in resp.answer
    assert len(resp.knowledge_record_ids) == 0


def test_workflow_d_historical_reconstruction(db_session: Session):
    """Workflow D: Historical reconstruction using bitemporal slicing."""
    doc = Document(
        id="doc-wf-d",
        source_type="TXT",
        source_id="src-wf-d",
        title="Architecture Roadmap",
        original_filename="arch.txt",
        file_size=100,
        content_hash="h_wfd",
        raw_text="Architecture roadmap evolutions.",
        cleaned_text="Architecture roadmap evolutions.",
        processing_status="COMPLETED",
    )
    db_session.add(doc)
    db_session.flush()

    past_date = datetime(2025, 1, 1, tzinfo=timezone.utc)
    current_date = datetime(2026, 1, 1, tzinfo=timezone.utc)

    # Historical decision valid in 2025
    rec_v1 = KnowledgeRecord(
        id="rec-wf-d-v1",
        record_type=KnowledgeRecordType.DECISION.value,
        canonical_identifier="dec-titan-arch",
        title="Titan Architecture: Monolith",
        description="Approved monolithic architecture for Titan in 2025.",
        effective_from=datetime(2025, 1, 1, tzinfo=timezone.utc),
        effective_to=datetime(2025, 12, 31, tzinfo=timezone.utc),
        lifecycle_status=KnowledgeLifecycleStatus.SUPERSEDED.value,
        validation_status=KnowledgeValidationStatus.SUPPORTED.value,
        source_document_id=doc.id,
    )
    # New decision valid in 2026
    rec_v2 = KnowledgeRecord(
        id="rec-wf-d-v2",
        record_type=KnowledgeRecordType.DECISION.value,
        canonical_identifier="dec-titan-arch-v2",
        title="Titan Architecture: Microservices",
        description="Superseded Titan architecture to microservices in 2026.",
        effective_from=datetime(2026, 1, 1, tzinfo=timezone.utc),
        lifecycle_status=KnowledgeLifecycleStatus.ACTIVE.value,
        validation_status=KnowledgeValidationStatus.SUPPORTED.value,
        source_document_id=doc.id,
    )
    db_session.add_all([rec_v1, rec_v2])
    db_session.commit()

    intel = IntelligenceService(db_session)
    intel.search_service.index_record(rec_v1)
    intel.search_service.index_record(rec_v2)
    db_session.commit()

    # Point in time query for 2025
    records_2025 = intel.retrieval_service.retrieve_records(
        query_text="Titan Architecture",
        as_of_date=datetime(2025, 6, 1, tzinfo=timezone.utc),
    )
    assert any("Monolith" in r.title for r in records_2025)


def test_workflow_e_provider_failure_does_not_silently_fallback():
    """Workflow E: Live AI provider failure raises explicit LLMProviderError without silent mock fallback."""
    provider = ProductionLLMProvider(
        api_key="fake-test-key",
        model="gemini-2.5-flash",
        provider_type="gemini",
        timeout=1,
    )
    req = LLMRequest(
        prompt="Extract claims",
        response_schema={"type": "object", "properties": {"claims": {"type": "array"}}},
    )
    with pytest.raises(LLMProviderError) as exc_info:
        provider.generate(req)

    assert "connection failed" in str(exc_info.value).lower() or "timeout" in str(exc_info.value).lower()

