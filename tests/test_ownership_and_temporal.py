import pytest
from datetime import datetime, timezone
from backend.app.context.ownership_resolver import ownership_resolver
from backend.app.context.temporal_context import temporal_resolver
from backend.app.context.schemas import OwnershipRole, ResolutionStatus
from backend.app.models.document import Document, DocumentChunk


def test_ownership_distinguishes_author_uploader_editor(db_session, seed_org_data):
    """
    Scenario from prompt:
    A document was authored by Alex, uploaded by Priya, last edited by Sam, and belongs to Mobile App.
    System must preserve these distinct roles!
    """
    text = (
        "Mobile App Deployment Checklist.\n"
        "Authored by Alex Morgan.\n"
        "Uploaded by Priya Patel.\n"
        "Last edited by Sam Taylor.\n"
    )

    doc = Document(
        id="doc-own-1",
        source_id="OWN-001",
        source_type="DOCX",
        title="Mobile App SOP",
        original_filename="mobile_sop.docx",
        file_size=1200,
        content_hash="hash_own_1",
        version_number=1,
        raw_text=text,
        cleaned_text=text,
        metadata_json={
            "source_metadata": {
                "author": "Alex Morgan",
                "owner": "Mobile Platform Team",
                "project_id": "PRJ-MOBILE",
            }
        },
    )
    chunk = DocumentChunk(
        id="chk-own-1",
        document_id=doc.id,
        source_id=doc.source_id,
        chunk_index=0,
        text=text,
    )

    ownerships = ownership_resolver.resolve_document_ownership(
        db=db_session,
        document=doc,
        chunks=[chunk],
    )

    roles = {o.ownership_role for o in ownerships}
    assert OwnershipRole.AUTHOR.value in roles
    assert OwnershipRole.UPLOADER.value in roles
    assert OwnershipRole.LAST_EDITOR.value in roles
    assert OwnershipRole.RESPONSIBLE_TEAM.value in roles

    # Author is Alex Morgan (EMP001)
    author_own = next(o for o in ownerships if o.ownership_role == OwnershipRole.AUTHOR.value)
    assert author_own.person_id == seed_org_data["emp_alex_eng"].id

    # Uploader is Priya Patel (EMP003)
    uploader_own = next(o for o in ownerships if o.ownership_role == OwnershipRole.UPLOADER.value)
    assert uploader_own.person_id == seed_org_data["emp_priya"].id

    # Editor is Sam Taylor (EMP004)
    editor_own = next(o for o in ownerships if o.ownership_role == OwnershipRole.LAST_EDITOR.value)
    assert editor_own.person_id == seed_org_data["emp_sam"].id


def test_temporal_context_resolves_effective_and_relative_dates():
    ref_time = datetime(2026, 11, 20, 10, 0, 0, tzinfo=timezone.utc)
    text = (
        "Project Atlas Architecture Directive.\n"
        "The revised release date becomes effective next Tuesday.\n"
        "Event Date: 2026-11-25\n"
    )

    doc = Document(
        id="doc-temp-1",
        source_id="TEMP-001",
        source_type="TXT",
        title="Architecture Directive",
        original_filename="directive.txt",
        file_size=500,
        content_hash="hash_temp_1",
        version_number=1,
        created_at=ref_time,
        raw_text=text,
        cleaned_text=text,
        metadata_json={
            "source_metadata": {
                "created": "2026-11-18T09:00:00Z",
                "date": "2026-11-25T14:00:00Z",
            },
            "system_metadata": {
                "uploaded_at": "2026-11-20T10:00:00Z",
            }
        },
    )
    chunk = DocumentChunk(
        id="chk-temp-1",
        document_id=doc.id,
        source_id=doc.source_id,
        chunk_index=0,
        text=text,
    )

    temporal_ctx = temporal_resolver.resolve_temporal_context(
        document=doc,
        chunks=[chunk],
        reference_date=ref_time,
    )

    # Upload vs Created vs Event vs Effective dates are disentangled
    assert temporal_ctx.uploaded_at is not None
    assert temporal_ctx.document_created_at is not None
    assert temporal_ctx.event_time is not None
    assert temporal_ctx.effective_from is not None

    # Effective date ("next Tuesday" = +8 days from Nov 20, 2026 => Nov 28, 2026)
    assert temporal_ctx.effective_from.day == 28
    assert len(temporal_ctx.original_time_expressions) >= 2
