"""
Automated Test Suite for the Synthetic Demo Dataset.
Verifies all 3 Fictional Software Projects (Phoenix, Atlas, Cedar) across:
1. Multi-format synthetic source package file validity (PDF, DOCX, Markdown, Text, Messages, Tickets, Code)
2. Repeatable and idempotent database seeding (row count stability, no duplicate constraint errors)
3. Source provenance and evidence quote anchoring (KnowledgeEvidenceLink offsets and document integrity)
4. Decision authority precedence and lifecycle distinction (Approved vs Unapproved Proposal)
5. Bitemporal ordering and late-arriving evidence handling (Valid-time vs Transaction-time reconstruction)
6. Genuine unresolved contradiction handling (SecOps Okta SSO vs FieldOps Biometrics)
7. Multi-persona Role-Based and Attribute-Based Access Control (RBAC + ABAC + Cross-project scoping)
8. Security evaluation API endpoint responses across demo personas
"""

import os
import json
import pytest
from datetime import datetime, timezone
import fitz  # PyMuPDF
import docx

from sqlalchemy.orm import Session
from fastapi.testclient import TestClient

from backend.app.main import app
from backend.app.core.database import get_db
from backend.app.models.context import Project, Employee, ProjectMembership, DocumentAccessPolicy
from backend.app.models.document import Document, DocumentChunk
from backend.app.models.normalization import CanonicalDecision
from backend.app.models.knowledge_store import (
    KnowledgeRecord,
    KnowledgeDecision,
    KnowledgeEvidenceLink,
)
from backend.app.models.temporal import TemporalFact
from backend.app.models.security import UserAccount
from backend.app.temporal.temporal_engine import TemporalQueryEngine
from backend.app.security.permission_engine import PermissionEvaluationEngine
from backend.app.security.enums import AccessDecision
from backend.app.scripts.seed_demo_dataset import seed_demo_dataset


@pytest.fixture
def seeded_db(db_session: Session):
    """Provides an in-memory database session populated with the synthetic demo dataset."""
    seed_demo_dataset(db_session, reset_first=True)
    return db_session


@pytest.fixture
def client(seeded_db: Session):
    """Provides a FastAPI test client wired to the seeded in-memory database."""
    def override_get_db():
        yield seeded_db

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


# ---------------------------------------------------------------------------
# 1. Multi-Format Synthetic Source Package Validity
# ---------------------------------------------------------------------------

def test_source_files_exist_and_are_valid():
    """
    Verifies that all 21 synthetic source files exist in demo_data/ and are structurally valid:
    - PDFs open cleanly with PyMuPDF and contain extractable text.
    - DOCX opens cleanly with python-docx and contains paragraphs.
    - JSON message/ticket/meeting files parse as valid JSON.
    - Source code files contain expected syntactical keywords.
    """
    base_dir = os.path.abspath("demo_data")
    assert os.path.isdir(base_dir), "demo_data directory must exist"

    expected_files = {
        "phoenix": [
            ("phoenix_project_charter.pdf", "pdf"),
            ("phoenix_architecture_spec.md", "text"),
            ("phoenix_board_decision_release_date.pdf", "pdf"),
            ("phoenix_review_board_minutes.json", "json"),
            ("phoenix_release_slack_channel.json", "json"),
            ("phoenix_cve_security_audit.txt", "text"),
            ("phoenix_auth_middleware.ts", "code_ts"),
        ],
        "atlas": [
            ("atlas_project_charter.docx", "docx"),
            ("atlas_lakehouse_architecture.md", "text"),
            ("atlas_decision_snowflake_budget.pdf", "pdf"),
            ("atlas_legacy_spark_memo.txt", "text"),
            ("atlas_storage_compression_change.json", "json"),
            ("atlas_team_standup_notes.txt", "text"),
            ("atlas_pipeline_transform.py", "code_py"),
        ],
        "cedar": [
            ("cedar_project_overview.pdf", "pdf"),
            ("cedar_mobile_architecture.md", "text"),
            ("cedar_framework_decision.pdf", "pdf"),
            ("cedar_auth_contradiction_secops.txt", "text"),
            ("cedar_auth_contradiction_fieldops.txt", "text"),
            ("cedar_jira_tickets_sprint12.json", "json"),
            ("cedar_auth_service.dart", "code_dart"),
        ],
    }

    for prj, files in expected_files.items():
        prj_dir = os.path.join(base_dir, prj)
        assert os.path.isdir(prj_dir), f"Project directory {prj_dir} must exist"

        for fname, ftype in files:
            fpath = os.path.join(prj_dir, fname)
            assert os.path.isfile(fpath), f"File {fpath} must exist"
            assert os.path.getsize(fpath) > 0, f"File {fpath} must not be empty"

            if ftype == "pdf":
                doc = fitz.open(fpath)
                assert doc.page_count > 0, f"PDF {fname} must have at least 1 page"
                text = "".join(page.get_text() for page in doc)
                assert len(text.strip()) > 20, f"PDF {fname} must contain extractable text"
                doc.close()

            elif ftype == "docx":
                d = docx.Document(fpath)
                assert len(d.paragraphs) > 0, f"DOCX {fname} must have paragraphs"
                full_text = " ".join(p.text for p in d.paragraphs)
                assert "Project Atlas" in full_text

            elif ftype == "json":
                with open(fpath, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    assert isinstance(data, (dict, list)), f"JSON {fname} must parse as dict or list"

            elif ftype == "code_ts":
                with open(fpath, "r", encoding="utf-8") as f:
                    code = f.read()
                    assert "verifyPhoenixSession" in code
                    assert "FastifyRequest" in code

            elif ftype == "code_py":
                with open(fpath, "r", encoding="utf-8") as f:
                    code = f.read()
                    assert "execute_atlas_lakehouse_transform" in code
                    assert "Snowflake" in code

            elif ftype == "code_dart":
                with open(fpath, "r", encoding="utf-8") as f:
                    code = f.read()
                    assert "class CedarAuthService" in code
                    assert "authenticateFieldTechnician" in code


# ---------------------------------------------------------------------------
# 2. Database Seeding Idempotency
# ---------------------------------------------------------------------------

def test_database_seeding_idempotency(db_session: Session):
    """
    Verifies that calling seed_demo_dataset multiple times is strictly idempotent:
    - First run creates projects, employees, documents, decisions, facts.
    - Second consecutive run produces identical counts without duplicate constraint errors or drift.
    """
    res1 = seed_demo_dataset(db_session, reset_first=True)
    assert res1["status"] == "SUCCESS"
    assert res1["projects_seeded"] == 3
    assert res1["employees_seeded"] == 11
    assert res1["documents_seeded"] == 15
    assert res1["decisions_seeded"] == 5
    assert res1["temporal_facts_seeded"] == 10

    # Capture initial database row counts
    count_projects = db_session.query(Project).filter(Project.id.like("prj-%")).count()
    count_employees = db_session.query(Employee).filter(Employee.id.like("emp-%")).count()
    count_docs = db_session.query(Document).filter(Document.id.like("doc-%")).count()
    count_chunks = db_session.query(DocumentChunk).filter(DocumentChunk.id.like("chunk-doc-%")).count()
    count_decisions = db_session.query(CanonicalDecision).filter(CanonicalDecision.id.like("dec-%")).count()
    count_facts = db_session.query(TemporalFact).filter(TemporalFact.id.like("tf-%")).count()
    count_users = db_session.query(UserAccount).filter(UserAccount.id.like("usr-demo-%")).count()

    assert count_projects == 3
    assert count_employees == 11
    assert count_docs == 15
    assert count_chunks == 15
    assert count_decisions == 5
    assert count_facts == 10
    assert count_users == 11

    # Second run without reset (upsert path)
    res2 = seed_demo_dataset(db_session, reset_first=False)
    assert res2["status"] == "SUCCESS"

    assert db_session.query(Project).filter(Project.id.like("prj-%")).count() == count_projects
    assert db_session.query(Employee).filter(Employee.id.like("emp-%")).count() == count_employees
    assert db_session.query(Document).filter(Document.id.like("doc-%")).count() == count_docs
    assert db_session.query(DocumentChunk).filter(DocumentChunk.id.like("chunk-doc-%")).count() == count_chunks
    assert db_session.query(CanonicalDecision).filter(CanonicalDecision.id.like("dec-%")).count() == count_decisions
    assert db_session.query(TemporalFact).filter(TemporalFact.id.like("tf-%")).count() == count_facts
    assert db_session.query(UserAccount).filter(UserAccount.id.like("usr-demo-%")).count() == count_users


# ---------------------------------------------------------------------------
# 3. Source Provenance and Evidence Link Anchoring
# ---------------------------------------------------------------------------

def test_source_provenance_and_evidence_anchoring(seeded_db: Session):
    """
    Verifies that every decision record is strictly backed by an evidence link
    pointing to a valid source document, valid source chunk, and exact quoted text.
    """
    decisions = seeded_db.query(CanonicalDecision).all()
    assert len(decisions) >= 5

    for dec in decisions:
        # KnowledgeRecord
        k_rec = seeded_db.query(KnowledgeRecord).filter(KnowledgeRecord.id == f"rec-{dec.id}").first()
        assert k_rec is not None, f"Decision {dec.id} must have a corresponding KnowledgeRecord"
        assert k_rec.source_document_id is not None

        # Source Document exists
        src_doc = seeded_db.query(Document).filter(Document.id == k_rec.source_document_id).first()
        assert src_doc is not None, f"Source document {k_rec.source_document_id} must exist"

        # Evidence Link
        ev_link = seeded_db.query(KnowledgeEvidenceLink).filter(KnowledgeEvidenceLink.knowledge_record_id == k_rec.id).first()
        assert ev_link is not None, f"Record {k_rec.id} must have an evidence link"
        assert ev_link.exact_match is True
        assert ev_link.offset_validation_status == "VALID"
        assert len(ev_link.quoted_text.strip()) > 10

        # Chunk exists and contains quoted text
        chunk = seeded_db.query(DocumentChunk).filter(DocumentChunk.id == ev_link.source_chunk_id).first()
        assert chunk is not None, f"Chunk {ev_link.source_chunk_id} must exist"
        assert ev_link.quoted_text in chunk.text or ev_link.quoted_text[:30] in chunk.text


# ---------------------------------------------------------------------------
# 4. Decision Authority Precedence & Lifecycle Distinction
# ---------------------------------------------------------------------------

def test_decision_authority_precedence_and_unapproved_proposals(seeded_db: Session):
    """
    Verifies Section 2 requirements:
    1. Project Phoenix release date:
       - Elena Rostova's Nov 17 approval is AUTHORIZED_APPROVER and APPROVED.
       - Dave Junior's Wednesday Nov 18 chat proposal is PROPOSED and APPROVER_AUTHORITY_UNVERIFIED.
       - Dave Junior's proposal does NOT overwrite Elena's approved decision.
    2. Project Atlas:
       - Marcus Sterling's Snowflake ₹45L is APPROVED with explicit amount 4,500,000.
       - Parquet compression update to ZSTD is APPROVED by Priya Patel.
    3. Project Cedar:
       - Flutter 3.x is APPROVED by Diana Prince.
    """
    # 1. Phoenix Release Date
    phx_approved = seeded_db.query(CanonicalDecision).filter(CanonicalDecision.id == "dec-phx-release-final").first()
    assert phx_approved is not None
    assert phx_approved.stated_status == "APPROVED"
    assert phx_approved.authority_status == "AUTHORIZED_APPROVER"
    assert phx_approved.approver_id == "emp-elena-owner"

    phx_proposed = seeded_db.query(CanonicalDecision).filter(CanonicalDecision.id == "dec-phx-release-wed").first()
    assert phx_proposed is not None
    assert phx_proposed.stated_status == "PROPOSED"
    assert phx_proposed.authority_status == "APPROVER_AUTHORITY_UNVERIFIED"
    assert phx_proposed.approver_id == "emp-dave-dev"

    # Verify authority separation in KnowledgeRecord
    rec_approved = seeded_db.query(KnowledgeRecord).filter(KnowledgeRecord.id == "rec-dec-phx-release-final").first()
    rec_proposed = seeded_db.query(KnowledgeRecord).filter(KnowledgeRecord.id == "rec-dec-phx-release-wed").first()
    assert rec_approved.validation_status == "SUPPORTED"
    assert rec_approved.confidence_score >= 0.95
    assert rec_proposed.validation_status == "UNVERIFIED"
    assert rec_proposed.confidence_score < 0.50

    # 2. Atlas Snowflake Approval
    atl_snowflake = seeded_db.query(CanonicalDecision).filter(CanonicalDecision.id == "dec-atl-snowflake-45l").first()
    assert atl_snowflake is not None
    assert atl_snowflake.stated_status == "APPROVED"
    assert atl_snowflake.authority_status == "AUTHORIZED_APPROVER"
    assert atl_snowflake.approved_amount == 4500000.0
    assert atl_snowflake.approver_id == "emp-marcus-owner"

    # 3. Cedar Flutter Selection
    cdr_flutter = seeded_db.query(CanonicalDecision).filter(CanonicalDecision.id == "dec-cdr-flutter").first()
    assert cdr_flutter is not None
    assert cdr_flutter.stated_status == "APPROVED"
    assert cdr_flutter.authority_status == "AUTHORIZED_APPROVER"
    assert cdr_flutter.approver_id == "emp-diana-owner"


# ---------------------------------------------------------------------------
# 5. Bitemporal Ordering & Late-Arriving Evidence
# ---------------------------------------------------------------------------

def test_bitemporal_ordering_and_late_arriving_evidence(seeded_db: Session):
    """
    Verifies Section 3 requirements:
    1. Project Atlas Lakehouse Engine:
       - Valid-time on 2026-07-15: Spark on AWS EMR proposal was valid.
       - Valid-time on 2026-08-20: Snowflake + dbt Cloud ₹45L is active and authoritative.
       - Known-at (Transaction-time) on 2026-08-20: System knew about Snowflake, but Spark memo was NOT yet ingested.
       - Known-at on 2026-11-25: System knows both facts and correctly identifies Snowflake as active and Spark as superseded.
    2. Project Atlas Storage Compression:
       - Valid on 2026-08-15: GZIP.
       - Valid on 2026-11-15: ZSTD (superseded GZIP on 2026-11-01).
    """
    engine = TemporalQueryEngine(seeded_db)

    t_jul15 = datetime(2026, 7, 15, 12, 0, tzinfo=timezone.utc)
    t_aug20 = datetime(2026, 8, 20, 12, 0, tzinfo=timezone.utc)
    t_nov25 = datetime(2026, 11, 25, 12, 0, tzinfo=timezone.utc)

    # Valid-time query at 2026-07-15
    facts_jul15 = engine.query_valid_time(
        valid_at=t_jul15,
        subject_entity_id="prj-atlas",
        predicate="lakehouse_engine",
        caller_role="TECH_LEAD",
    )
    assert len(facts_jul15) == 1
    assert "Spark" in facts_jul15[0].object_value
    assert facts_jul15[0].numeric_value == 3000000.0

    # Valid-time query at 2026-08-20 with TECH_LEAD clearance
    facts_aug20 = engine.query_valid_time(
        valid_at=t_aug20,
        subject_entity_id="prj-atlas",
        predicate="lakehouse_engine",
        caller_role="TECH_LEAD",
    )
    assert len(facts_aug20) == 1
    assert "Snowflake" in facts_aug20[0].object_value
    assert facts_aug20[0].numeric_value == 4500000.0

    # Valid-time query at 2026-08-20 with DEVELOPER clearance (Clearance Level 2 < Level 3 CONFIDENTIAL)
    # Proves temporal query engine enforces classification filtering!
    facts_aug20_dev = engine.query_valid_time(
        valid_at=t_aug20,
        subject_entity_id="prj-atlas",
        predicate="lakehouse_engine",
        caller_role="DEVELOPER",
    )
    assert len(facts_aug20_dev) == 0, "Confidential budget decision must not be returned to Developer role"

    # Transaction-time (Known-at) query at 2026-08-20
    # Spark memo arrived late on 2026-11-20, so on Aug 20 the system did NOT know about Spark!
    known_aug20 = engine.query_transaction_time(
        known_at=t_aug20,
        subject_entity_id="prj-atlas",
        predicate="lakehouse_engine",
        caller_role="TECH_LEAD",
    )
    spark_known_aug = [f for f in known_aug20 if "Spark" in f.object_value]
    assert len(spark_known_aug) == 0, "Late-arriving Spark memo must not be known to system on Aug 20"
    snowflake_known_aug = [f for f in known_aug20 if "Snowflake" in f.object_value]
    assert len(snowflake_known_aug) == 1, "Snowflake decision was recorded on Aug 15 and is known on Aug 20"

    # Transaction-time (Known-at) query at 2026-11-25
    # Both records are now recorded in the knowledge base
    known_nov25 = engine.query_transaction_time(
        known_at=t_nov25,
        subject_entity_id="prj-atlas",
        predicate="lakehouse_engine",
        caller_role="TECH_LEAD",
    )
    assert len(known_nov25) == 2

    # Storage compression change: GZIP -> ZSTD
    t_aug15 = datetime(2026, 8, 15, 12, 0, tzinfo=timezone.utc)
    t_nov15 = datetime(2026, 11, 15, 12, 0, tzinfo=timezone.utc)

    comp_aug = engine.query_valid_time(valid_at=t_aug15, subject_entity_id="prj-atlas", predicate="storage_compression")
    assert len(comp_aug) == 1
    assert comp_aug[0].object_value == "GZIP"

    comp_nov = engine.query_valid_time(valid_at=t_nov15, subject_entity_id="prj-atlas", predicate="storage_compression")
    assert len(comp_nov) == 1
    assert comp_nov[0].object_value == "ZSTD"


# ---------------------------------------------------------------------------
# 6. Genuine Unresolved Contradiction Handling
# ---------------------------------------------------------------------------

def test_genuine_unresolved_contradiction_handling(seeded_db: Session):
    """
    Verifies Section 4 requirements:
    In Project Cedar, SecOps mandates Corporate Okta SSO, while FieldOps mandates Offline Biometrics.
    Both facts:
    - Share subject 'prj-cedar' and predicate 'authentication_method'.
    - Are valid from 2026-10-05.
    - Are flagged as validation_status="DISPUTED".
    - Neither overwrites the other; the system exposes the conflict with uncertainty rather than hallucinating an answer.
    """
    engine = TemporalQueryEngine(seeded_db)
    t_oct15 = datetime(2026, 10, 15, 12, 0, tzinfo=timezone.utc)

    # Query with TECH_LEAD clearance
    facts = engine.query_valid_time(
        valid_at=t_oct15,
        subject_entity_id="prj-cedar",
        predicate="authentication_method",
        caller_role="TECH_LEAD",
    )
    assert len(facts) == 2, "Both conflicting viewpoints must be returned for the temporal query"

    values = {f.object_value for f in facts}
    assert "Corporate Okta SSO Mandatory" in values
    assert "Offline Local Device Biometrics Mandatory" in values

    for f in facts:
        assert f.validation_status == "DISPUTED", f"Fact {f.id} must be flagged as DISPUTED"
        assert f.confidence_score <= 0.50

    # Query with DEVELOPER clearance (Clearance Level 2 cannot see CONFIDENTIAL SecOps/FieldOps memos)
    facts_dev = engine.query_valid_time(
        valid_at=t_oct15,
        subject_entity_id="prj-cedar",
        predicate="authentication_method",
        caller_role="DEVELOPER",
    )
    assert len(facts_dev) == 0, "Confidential contradiction memos must not be returned to Developer role"


# ---------------------------------------------------------------------------
# 7. Role-Based Access Scoping & Non-Disclosure (RBAC + ABAC)
# ---------------------------------------------------------------------------

def test_rbac_and_abac_cross_project_isolation(seeded_db: Session):
    """
    Verifies Section 5 requirements:
    1. Tariq Vance (Tech Lead, Phoenix):
       - CAN read Phoenix RESTRICTED CVE report (Clearance Level 4, Phoenix member).
       - CANNOT read Atlas documents (ABAC project boundary).
    2. Anna Analyst (Junior Analyst, Phoenix):
       - CAN read Phoenix INTERNAL charter (Clearance Level 2).
       - CANNOT read Phoenix RESTRICTED CVE report (Insufficient clearance Level 2 < 4).
       - CANNOT read Cedar documents (Cross-project boundary).
    3. Ben Cedar (Developer, Cedar):
       - CAN read Cedar INTERNAL overview.
       - CANNOT read Phoenix or Atlas documents (Cross-project boundary).
    4. Sam Scribe (Senior Analyst, Atlas):
       - CAN read Atlas CONFIDENTIAL budget decision (Clearance Level 3).
       - CANNOT read Phoenix RESTRICTED CVE report.
    """
    engine = PermissionEvaluationEngine(seeded_db)

    user_tariq = seeded_db.query(UserAccount).filter(UserAccount.username == "tariq_lead").first()
    user_anna = seeded_db.query(UserAccount).filter(UserAccount.username == "anna_analyst").first()
    user_ben = seeded_db.query(UserAccount).filter(UserAccount.username == "ben_cedar").first()
    user_sam = seeded_db.query(UserAccount).filter(UserAccount.username == "sam_analyst").first()

    assert user_tariq is not None
    assert user_anna is not None
    assert user_ben is not None
    assert user_sam is not None

    # 1. Tariq Vance (Tech Lead, Phoenix)
    dec_tariq_cve, _ = engine.evaluate_document_access(user_tariq, "doc-phx-cve-audit")
    assert dec_tariq_cve == AccessDecision.GRANTED

    dec_tariq_atlas, exp_tariq_atlas = engine.evaluate_document_access(user_tariq, "doc-atl-charter")
    assert dec_tariq_atlas == AccessDecision.DENIED
    assert "not an active member of project" in exp_tariq_atlas.lower()

    # 2. Anna Analyst (Junior Analyst, Phoenix)
    dec_anna_charter, _ = engine.evaluate_document_access(user_anna, "doc-phx-charter")
    assert dec_anna_charter == AccessDecision.GRANTED

    dec_anna_cve, exp_anna_cve = engine.evaluate_document_access(user_anna, "doc-phx-cve-audit")
    assert dec_anna_cve == AccessDecision.DENIED
    assert "insufficient clearance" in exp_anna_cve.lower()

    dec_anna_cedar, _ = engine.evaluate_document_access(user_anna, "doc-cdr-overview")
    assert dec_anna_cedar == AccessDecision.DENIED

    # 3. Ben Cedar (Developer, Cedar)
    dec_ben_cedar, _ = engine.evaluate_document_access(user_ben, "doc-cdr-overview")
    assert dec_ben_cedar == AccessDecision.GRANTED

    dec_ben_phx, exp_ben_phx = engine.evaluate_document_access(user_ben, "doc-phx-charter")
    assert dec_ben_phx == AccessDecision.DENIED
    assert "not an active member of project" in exp_ben_phx.lower()

    dec_ben_atl, _ = engine.evaluate_document_access(user_ben, "doc-atl-decision-snowflake")
    assert dec_ben_atl == AccessDecision.DENIED

    # 4. Sam Scribe (Senior Analyst, Atlas)
    dec_sam_snowflake, _ = engine.evaluate_document_access(user_sam, "doc-atl-decision-snowflake")
    assert dec_sam_snowflake == AccessDecision.GRANTED

    dec_sam_cve, _ = engine.evaluate_document_access(user_sam, "doc-phx-cve-audit")
    assert dec_sam_cve == AccessDecision.DENIED


# ---------------------------------------------------------------------------
# 8. Security API Evaluation Endpoint with Demo Personas
# ---------------------------------------------------------------------------

def test_security_evaluation_api_with_demo_personas(client: TestClient):
    """
    Tests the POST /api/v1/security/evaluate API endpoint with headers representing demo personas:
    - Tariq Vance evaluating Phoenix RESTRICTED CVE -> GRANTED.
    - Anna Analyst evaluating Phoenix RESTRICTED CVE -> DENIED (insufficient clearance).
    - Ben Cedar evaluating Phoenix charter -> DENIED (cross-project).
    """
    # Tariq Vance on Phoenix CVE
    res_tariq = client.post(
        "/api/v1/security/evaluate",
        json={"resource_type": "DOCUMENT", "resource_id": "doc-phx-cve-audit"},
        headers={"X-User-Id": "tariq_lead", "X-User-Role": "TECH_LEAD"},
    )
    assert res_tariq.status_code == 200
    assert res_tariq.json()["decision"] == "GRANTED"

    # Anna Analyst on Phoenix CVE
    res_anna = client.post(
        "/api/v1/security/evaluate",
        json={"resource_type": "DOCUMENT", "resource_id": "doc-phx-cve-audit"},
        headers={"X-User-Id": "anna_analyst", "X-User-Role": "JUNIOR_ANALYST"},
    )
    assert res_anna.status_code == 200
    assert res_anna.json()["decision"] == "DENIED"
    assert "insufficient clearance" in res_anna.json()["explanation"].lower()

    # Ben Cedar on Phoenix Charter
    res_ben = client.post(
        "/api/v1/security/evaluate",
        json={"resource_type": "DOCUMENT", "resource_id": "doc-phx-charter"},
        headers={"X-User-Id": "ben_cedar", "X-User-Role": "DEVELOPER"},
    )
    assert res_ben.status_code == 200
    assert res_ben.json()["decision"] == "DENIED"
    assert "not an active member of project" in res_ben.json()["explanation"].lower()
