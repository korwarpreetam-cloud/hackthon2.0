import pytest
from backend.app.context.project_resolver import project_resolver
from backend.app.context.schemas import ResolutionStatus, ResolutionMethod
from backend.app.models.document import DocumentChunk


def test_resolve_exact_project_code(db_session, seed_org_data):
    prj, status, method, conf, ev = project_resolver.resolve_single_query(
        db=db_session,
        query_text="PRJ-ATLAS",
    )
    assert prj is not None
    assert prj.project_code == "PRJ-ATLAS"
    assert prj.canonical_name == "Project Atlas"
    assert status == ResolutionStatus.RESOLVED
    assert method == ResolutionMethod.EXACT_ID
    assert conf == 1.0


def test_resolve_canonical_project_name(db_session, seed_org_data):
    prj, status, method, conf, ev = project_resolver.resolve_single_query(
        db=db_session,
        query_text="Project Atlas",
    )
    assert prj is not None
    assert prj.project_code == "PRJ-ATLAS"
    assert status == ResolutionStatus.RESOLVED
    assert method == ResolutionMethod.CANONICAL_NAME
    assert conf >= 0.95


def test_resolve_project_alias(db_session, seed_org_data):
    prj, status, method, conf, ev = project_resolver.resolve_single_query(
        db=db_session,
        query_text="Mobile Client",
    )
    assert prj is not None
    assert prj.project_code == "PRJ-MOBILE"
    assert status == ResolutionStatus.RESOLVED
    assert method == ResolutionMethod.ALIAS
    assert conf >= 0.90


def test_resolve_unknown_project(db_session, seed_org_data):
    prj, status, method, conf, ev = project_resolver.resolve_single_query(
        db=db_session,
        query_text="PRJ-UNKNOWN-SECRET",
    )
    assert prj is None
    assert status == ResolutionStatus.UNRESOLVED
    assert conf == 0.0


def test_resolve_document_projects_multiple(db_session, seed_org_data):
    text = (
        "This architectural review applies to PRJ-ATLAS. "
        "Integration endpoints are shared with the Mobile App."
    )
    chunk = DocumentChunk(
        id="chk-prj-1",
        document_id="doc-prj-test",
        source_id="SRC-PRJ",
        chunk_index=0,
        text=text,
        start_position=0,
        end_position=len(text),
    )

    mentions = project_resolver.resolve_document_projects(
        db=db_session,
        document_id="doc-prj-test",
        full_text=text,
        chunks=[chunk],
    )

    resolved_codes = {
        m.project.project_code if m.project else None
        for m in mentions
        if m.resolution_status == ResolutionStatus.RESOLVED.value
    }
    assert "PRJ-ATLAS" in resolved_codes
    assert "PRJ-MOBILE" in resolved_codes
