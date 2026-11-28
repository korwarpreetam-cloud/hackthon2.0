import pytest
from backend.app.context.employee_resolver import employee_resolver
from backend.app.context.schemas import ResolutionStatus, ResolutionMethod
from backend.app.models.document import Document, DocumentChunk


def test_resolve_exact_employee_id(db_session, seed_org_data):
    emp, status, method, conf, ev = employee_resolver.resolve_single_query(
        db=db_session,
        query_text="EMP001",
    )
    assert emp is not None
    assert emp.employee_id == "EMP001"
    assert emp.canonical_name == "Alex Morgan"
    assert status == ResolutionStatus.RESOLVED
    assert method == ResolutionMethod.EXACT_ID
    assert conf == 1.0


def test_resolve_exact_email(db_session, seed_org_data):
    emp, status, method, conf, ev = employee_resolver.resolve_single_query(
        db=db_session,
        query_text="alex.johnson@company.internal",
    )
    assert emp is not None
    assert emp.employee_id == "EMP002"
    assert emp.canonical_name == "Alex Johnson"
    assert status == ResolutionStatus.RESOLVED
    assert method == ResolutionMethod.EXACT_EMAIL
    assert conf >= 0.95


def test_resolve_canonical_name(db_session, seed_org_data):
    emp, status, method, conf, ev = employee_resolver.resolve_single_query(
        db=db_session,
        query_text="Priya Patel",
    )
    assert emp is not None
    assert emp.employee_id == "EMP003"
    assert status == ResolutionStatus.RESOLVED
    assert method == ResolutionMethod.CANONICAL_NAME
    assert conf >= 0.95


def test_resolve_verified_alias(db_session, seed_org_data):
    emp, status, method, conf, ev = employee_resolver.resolve_single_query(
        db=db_session,
        query_text="alexm",
    )
    assert emp is not None
    assert emp.employee_id == "EMP001"
    assert status == ResolutionStatus.RESOLVED
    assert method == ResolutionMethod.ALIAS
    assert conf >= 0.90


def test_resolve_ambiguous_employee_without_context(db_session, seed_org_data):
    # Both Alex Morgan (Engineering) and Alex Johnson (Marketing) match "Alex"
    emp, status, method, conf, ev = employee_resolver.resolve_single_query(
        db=db_session,
        query_text="Alex",
        context_text="Alex reviewed the document.",
    )
    # Ambiguity preserved! Never blindly guess.
    assert emp is None
    assert status == ResolutionStatus.AMBIGUOUS
    assert "candidates" in ev
    assert "EMP001" in ev["candidates"]
    assert "EMP002" in ev["candidates"]


def test_resolve_context_assisted_disambiguation(db_session, seed_org_data):
    # Context contains "engineering team", which matches Alex Morgan's department
    emp, status, method, conf, ev = employee_resolver.resolve_single_query(
        db=db_session,
        query_text="Alex",
        context_text="Alex from the engineering team reviewed the pull request.",
    )
    assert emp is not None
    assert emp.employee_id == "EMP001"
    assert emp.canonical_name == "Alex Morgan"
    assert status == ResolutionStatus.RESOLVED
    assert method == ResolutionMethod.CONTEXT_ASSISTED
    assert conf >= 0.80


def test_resolve_unknown_employee_never_invents(db_session, seed_org_data):
    emp, status, method, conf, ev = employee_resolver.resolve_single_query(
        db=db_session,
        query_text="Dr. Nonexistent Stranger",
    )
    assert emp is None
    assert status == ResolutionStatus.UNRESOLVED
    assert conf == 0.0


def test_resolve_document_mentions_multiple(db_session, seed_org_data):
    text = (
        "Meeting notes: Alex Morgan (EMP001) presented the platform updates. "
        "Priya Patel approved the staging rollout. "
        "Questions were sent to sam.taylor@company.internal."
    )
    chunk = DocumentChunk(
        id="chk-1",
        document_id="doc-test-1",
        source_id="SRC-1",
        chunk_index=0,
        text=text,
        start_position=0,
        end_position=len(text),
    )

    mentions = employee_resolver.resolve_document_mentions(
        db=db_session,
        document_id="doc-test-1",
        full_text=text,
        chunks=[chunk],
    )

    resolved_ids = {m.employee_id for m in mentions if m.resolution_status == ResolutionStatus.RESOLVED.value}
    # Alex Morgan (emp-001-id), Priya Patel (emp-003-id), Sam Taylor (emp-004-id)
    assert len(resolved_ids) >= 3
    assert seed_org_data["emp_alex_eng"].id in resolved_ids
    assert seed_org_data["emp_priya"].id in resolved_ids
    assert seed_org_data["emp_sam"].id in resolved_ids
