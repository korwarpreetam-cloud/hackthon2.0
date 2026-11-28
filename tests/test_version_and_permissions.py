import pytest
from datetime import datetime, timezone
from backend.app.context.version_context import version_resolver
from backend.app.context.permission_context import permission_resolver
from backend.app.context.schemas import ClassificationLabel
from backend.app.models.document import Document
from backend.app.models.context import DocumentAccessPolicy


def test_version_context_lineage(db_session):
    # v1
    v1 = Document(
        id="doc-v1-id",
        source_id="LINEAGE-01",
        source_type="PDF",
        title="Lineage Doc v1",
        original_filename="doc_v1.pdf",
        file_size=100,
        content_hash="hash_v1",
        version_number=1,
        parent_document_id=None,
        raw_text="v1",
        cleaned_text="v1",
    )
    # v2
    v2 = Document(
        id="doc-v2-id",
        source_id="LINEAGE-01",
        source_type="PDF",
        title="Lineage Doc v2",
        original_filename="doc_v2.pdf",
        file_size=120,
        content_hash="hash_v2",
        version_number=2,
        parent_document_id="doc-v1-id",
        raw_text="v2",
        cleaned_text="v2",
    )
    db_session.add_all([v1, v2])
    db_session.commit()

    ver_output = version_resolver.resolve_version_context(db=db_session, document=v2)
    assert ver_output.document_id == "doc-v2-id"
    assert ver_output.version_number == 2
    assert ver_output.parent_document_id == "doc-v1-id"
    assert ver_output.total_known_versions == 2
    assert ver_output.is_latest is True

    # Check v1
    ver_v1 = version_resolver.resolve_version_context(db=db_session, document=v1)
    assert ver_v1.version_number == 1
    assert ver_v1.is_latest is False


def test_permission_denies_unauthenticated_and_respects_roles(db_session):
    doc = Document(
        id="doc-sec-1",
        source_id="SEC-DOC-01",
        source_type="TXT",
        title="Salary & Security Incident Report (Confidential)",
        original_filename="confidential.txt",
        file_size=500,
        content_hash="hash_sec_1",
        version_number=1,
        raw_text="Confidential security incident details.",
        cleaned_text="Confidential security incident details.",
    )
    db_session.add(doc)
    db_session.commit()

    policy = permission_resolver.resolve_access_policy(db_session, doc)
    assert policy.classification == ClassificationLabel.CONFIDENTIAL.value

    # 1. Unauthenticated caller denied
    assert permission_resolver.check_caller_access(policy, None) is False

    # 2. General unprivileged user without role denied
    unprivileged_user = {"sub": "user_xyz", "role": "intern", "department": "Marketing"}
    assert permission_resolver.check_caller_access(policy, unprivileged_user) is False

    # 3. Privileged admin / lead allowed
    lead_user = {"sub": "user_lead", "role": "lead", "department": "Engineering"}
    assert permission_resolver.check_caller_access(policy, lead_user) is True

    admin_user = {"sub": "admin_1", "role": "admin"}
    assert permission_resolver.check_caller_access(policy, admin_user) is True


def test_quarantined_document_accessible_only_to_admin(db_session):
    policy = DocumentAccessPolicy(
        id="pol-quar",
        document_id="doc-quar-1",
        classification=ClassificationLabel.RESTRICTED.value,
        is_quarantined=True,
    )
    # Normal user denied
    user = {"sub": "user_1", "role": "employee"}
    assert permission_resolver.check_caller_access(policy, user) is False

    # Admin allowed to inspect quarantine
    admin = {"sub": "admin_1", "role": "admin"}
    assert permission_resolver.check_caller_access(policy, admin) is True
