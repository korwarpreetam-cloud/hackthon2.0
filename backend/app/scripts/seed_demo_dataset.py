"""
Repeatable, Idempotent Synthetic Demo Dataset Seeder for The Missing Context.
Seeds 3 Fictional Software Projects:
1. Project Phoenix (Customer Portal Release Modernization - PRJ-PHX)
2. Project Atlas (Internal Data Platform Migration - PRJ-ATL)
3. Project Cedar (Enterprise Mobile Application Launch - PRJ-CDR)

Seeds:
- Canonical Projects, Employees, and Project Memberships (ABAC)
- Multi-format Documents (PDF, DOCX, Markdown, Text, Messages, Tickets, Source Code)
- Document Access Policies and Chunks
- Canonical Decisions & Knowledge Decisions (with explicit authority)
- Bitemporal Facts (valid-time vs transaction-time, late-arriving evidence, supersessions)
- Unresolved Contradictions (Okta vs Offline Biometrics)
- Role-Specific Access (Tech Lead vs Junior Analyst vs Cross-Project isolation)
"""

import os
from datetime import datetime, timezone, timedelta
from typing import Dict, Any, List
from sqlalchemy.orm import Session

from backend.app.core.database import SessionLocal, init_db
from backend.app.models.security import UserAccount
from backend.app.security.auth_service import AuthenticationService, hash_password
from backend.app.temporal.reconstruction_service import HistoricalReconstructionService
from backend.app.models.context import Project, Employee, ProjectMembership, DocumentAccessPolicy
from backend.app.models.document import Document, DocumentChunk
from backend.app.models.normalization import CanonicalDecision
from backend.app.models.decision_history import DecisionHistory
from backend.app.models.knowledge_store import (
    KnowledgeRecord,
    KnowledgeDecision,
    KnowledgeEvidenceLink,
    KnowledgeRelationship,
)
from backend.app.models.temporal import TemporalFact
from backend.app.security.enums import UserRole, Classification


def utc(y: int, m: int, d: int, h: int = 0, minute: int = 0) -> datetime:
    return datetime(y, m, d, h, minute, tzinfo=timezone.utc)


def seed_demo_dataset(
    db: Session,
    reset_first: bool = True,
    include_baseline_auth_and_scenario: bool = False,
) -> Dict[str, Any]:
    """
    Idempotent seeding routine for the 3 fictional projects dataset.
    If reset_first=True, cleanly removes only previous records with synthetic IDs.
    """
    init_db()

    synthetic_prj_ids = ["prj-phoenix", "prj-atlas", "prj-cedar"]
    synthetic_doc_prefixes = ["doc-phx-", "doc-atl-", "doc-cdr-"]
    synthetic_rec_prefixes = ["rec-phx-", "rec-atl-", "rec-cdr-"]
    synthetic_fact_prefixes = ["tf-phx-", "tf-atl-", "tf-cdr-"]

    if reset_first:
        # Cleanly delete previously seeded synthetic entities
        db.query(TemporalFact).filter(
            TemporalFact.id.like("tf-phx-%") | TemporalFact.id.like("tf-atl-%") | TemporalFact.id.like("tf-cdr-%")
        ).delete(synchronize_session=False)

        db.query(KnowledgeEvidenceLink).filter(
            KnowledgeEvidenceLink.id.like("ev-phx-%") | KnowledgeEvidenceLink.id.like("ev-atl-%") | KnowledgeEvidenceLink.id.like("ev-cdr-%")
        ).delete(synchronize_session=False)

        db.query(KnowledgeDecision).filter(
            KnowledgeDecision.id.like("kd-phx-%") | KnowledgeDecision.id.like("kd-atl-%") | KnowledgeDecision.id.like("kd-cdr-%")
        ).delete(synchronize_session=False)

        db.query(KnowledgeRelationship).filter(
            KnowledgeRelationship.id.like("rel-phx-%") | KnowledgeRelationship.id.like("rel-atl-%") | KnowledgeRelationship.id.like("rel-cdr-%")
        ).delete(synchronize_session=False)

        db.query(KnowledgeRecord).filter(
            KnowledgeRecord.id.like("rec-phx-%") | KnowledgeRecord.id.like("rec-atl-%") | KnowledgeRecord.id.like("rec-cdr-%")
        ).delete(synchronize_session=False)

        db.query(CanonicalDecision).filter(
            CanonicalDecision.id.like("dec-phx-%") | CanonicalDecision.id.like("dec-atl-%") | CanonicalDecision.id.like("dec-cdr-%")
        ).delete(synchronize_session=False)

        db.query(DocumentAccessPolicy).filter(
            DocumentAccessPolicy.document_id.like("doc-phx-%") | DocumentAccessPolicy.document_id.like("doc-atl-%") | DocumentAccessPolicy.document_id.like("doc-cdr-%")
        ).delete(synchronize_session=False)

        db.query(DocumentChunk).filter(
            DocumentChunk.document_id.like("doc-phx-%") | DocumentChunk.document_id.like("doc-atl-%") | DocumentChunk.document_id.like("doc-cdr-%")
        ).delete(synchronize_session=False)

        db.query(Document).filter(
            Document.id.like("doc-phx-%") | Document.id.like("doc-atl-%") | Document.id.like("doc-cdr-%")
        ).delete(synchronize_session=False)

        db.query(UserAccount).filter(
            UserAccount.id.like("usr-demo-%")
        ).delete(synchronize_session=False)

        db.commit()

    # 0. BASELINE AUTHENTICATION USERS & CLOUD MIGRATION DEMO SCENARIO (IF REQUESTED)
    if include_baseline_auth_and_scenario:
        AuthenticationService(db).seed_initial_users()
        HistoricalReconstructionService(db).seed_demonstration_scenario()

    # --------------------------------------------------------------------------
    # 1. CANONICAL PROJECTS
    # --------------------------------------------------------------------------
    projects_def = [
        {
            "id": "prj-phoenix",
            "project_code": "PRJ-PHX",
            "canonical_name": "Project Phoenix",
            "description": "Customer Portal Modernization & API Gateway",
            "department": "Engineering",
        },
        {
            "id": "prj-atlas",
            "project_code": "PRJ-ATL",
            "canonical_name": "Project Atlas",
            "description": "Internal Data Platform & Lakehouse Migration",
            "department": "Data Analytics",
        },
        {
            "id": "prj-cedar",
            "project_code": "PRJ-CDR",
            "canonical_name": "Project Cedar",
            "description": "Enterprise Mobile Field Inspection Application",
            "department": "Mobile Engineering",
        },
    ]

    for p in projects_def:
        existing = db.query(Project).filter(Project.id == p["id"]).first()
        if not existing:
            db.add(Project(
                id=p["id"],
                project_code=p["project_code"],
                canonical_name=p["canonical_name"],
                description=p["description"],
                department=p["department"],
                status="ACTIVE",
                is_active=True,
            ))
        else:
            existing.canonical_name = p["canonical_name"]
            existing.description = p["description"]
    db.commit()

    # --------------------------------------------------------------------------
    # 2. CANONICAL EMPLOYEES & MEMBERSHIPS (ABAC)
    # --------------------------------------------------------------------------
    employees_def = [
        # Phoenix Team
        {"id": "emp-elena-owner", "code": "EMP-ELENA", "name": "Elena Rostova", "email": "elena.rostova@acme.corp", "dept": "Customer Experience", "prj": "prj-phoenix", "role": "OWNER", "user_role": "EXECUTIVE", "username": "elena_owner"},
        {"id": "emp-tariq-lead", "code": "EMP-TARIQ", "name": "Tariq Vance", "email": "tariq.vance@acme.corp", "dept": "Engineering", "prj": "prj-phoenix", "role": "LEAD", "user_role": "TECH_LEAD", "username": "tariq_lead"},
        {"id": "emp-dave-dev", "code": "EMP-DAVE", "name": "Dave Junior", "email": "dave.junior@acme.corp", "dept": "Engineering", "prj": "prj-phoenix", "role": "CONTRIBUTOR", "user_role": "JUNIOR_DEVELOPER", "username": "dave_dev"},
        {"id": "emp-paula-pm", "code": "EMP-PAULA", "name": "Paula Product", "email": "paula.product@acme.corp", "dept": "Product", "prj": "prj-phoenix", "role": "OWNER", "user_role": "PRODUCT_MANAGER", "username": "paula_pm"},
        {"id": "emp-anna-analyst", "code": "EMP-ANNA", "name": "Anna Analyst", "email": "anna.analyst@acme.corp", "dept": "Analytics", "prj": "prj-phoenix", "role": "MEMBER", "user_role": "JUNIOR_ANALYST", "username": "anna_analyst"},
        # Atlas Team
        {"id": "emp-marcus-owner", "code": "EMP-MARCUS", "name": "Marcus Sterling", "email": "marcus.sterling@acme.corp", "dept": "Data Analytics", "prj": "prj-atlas", "role": "OWNER", "user_role": "EXECUTIVE", "username": "marcus_owner"},
        {"id": "emp-priya-lead", "code": "EMP-PRIYA", "name": "Priya Patel", "email": "priya.patel@acme.corp", "dept": "Data Analytics", "prj": "prj-atlas", "role": "LEAD", "user_role": "TECH_LEAD", "username": "priya_lead"},
        {"id": "emp-sam-analyst", "code": "EMP-SAM", "name": "Sam Scribe", "email": "sam.scribe@acme.corp", "dept": "Analytics", "prj": "prj-atlas", "role": "MEMBER", "user_role": "SENIOR_ANALYST", "username": "sam_analyst"},
        # Cedar Team (Isolated)
        {"id": "emp-diana-owner", "code": "EMP-DIANA", "name": "Diana Prince", "email": "diana.prince@acme.corp", "dept": "Mobile Engineering", "prj": "prj-cedar", "role": "OWNER", "user_role": "PRODUCT_MANAGER", "username": "diana_owner"},
        {"id": "emp-chloe-lead", "code": "EMP-CHLOE", "name": "Chloe Chen", "email": "chloe.chen@acme.corp", "dept": "Mobile Engineering", "prj": "prj-cedar", "role": "LEAD", "user_role": "TECH_LEAD", "username": "chloe_lead"},
        {"id": "emp-ben-cedar", "code": "EMP-BEN", "name": "Ben Cedar", "email": "ben.cedar@acme.corp", "dept": "Mobile Engineering", "prj": "prj-cedar", "role": "MEMBER", "user_role": "DEVELOPER", "username": "ben_cedar"},
    ]

    for ed in employees_def:
        emp = db.query(Employee).filter(Employee.id == ed["id"]).first()
        if not emp:
            emp = Employee(
                id=ed["id"],
                employee_id=ed["code"],
                canonical_name=ed["name"],
                email=ed["email"],
                department=ed["dept"],
                is_active=True,
            )
            db.add(emp)
            db.commit()

        # Project Membership
        mem = db.query(ProjectMembership).filter(
            ProjectMembership.employee_id == ed["id"],
            ProjectMembership.project_id == ed["prj"],
        ).first()
        if not mem:
            db.add(ProjectMembership(
                project_id=ed["prj"],
                employee_id=ed["id"],
                role=ed["role"],
            ))
            db.commit()

        # UserAccount for authentication and RBAC/ABAC tests
        usr_id = f"usr-demo-{ed['id'][4:]}"
        usr = db.query(UserAccount).filter(UserAccount.id == usr_id).first()
        if not usr:
            usr = UserAccount(
                id=usr_id,
                username=ed["username"],
                email=ed["email"],
                password_hash=hash_password("MissingContext2026!"),
                full_name=f"{ed['name']} ({ed['user_role']})",
                role=ed["user_role"],
                organization_id="org-acme",
                department=ed["dept"],
                employee_id=ed["id"],
                is_active=True,
            )
            db.add(usr)
            db.commit()

    # --------------------------------------------------------------------------
    # 3. DOCUMENTS, CHUNKS & ACCESS POLICIES
    # --------------------------------------------------------------------------
    # Helper to create document + chunk + access policy
    def add_doc(doc_id: str, title: str, fname: str, text: str, prj_id: str, stype: str, classification: str, allowed_roles: List[str], allowed_users: List[str] = None):
        doc = db.query(Document).filter(Document.id == doc_id).first()
        if not doc:
            doc = Document(
                id=doc_id,
                source_id=f"src-{doc_id}",
                source_type=stype,
                title=title,
                original_filename=fname,
                file_size=len(text.encode("utf-8")),
                content_hash=f"hash-{doc_id}",
                raw_text=text,
                cleaned_text=text,
                processing_status="COMPLETED",
                metadata_json={"organization_id": "org-acme", "source_metadata": {"project_id": prj_id}},
                recorded_at=utc(2026, 9, 1),
            )
            db.add(doc)
            db.commit()

            chunk = DocumentChunk(
                id=f"chunk-{doc_id}-0",
                document_id=doc_id,
                source_id=doc.source_id,
                chunk_index=0,
                text=text,
                token_count=len(text.split()),
                start_position=0,
                end_position=len(text),
            )
            db.add(chunk)

            pol = DocumentAccessPolicy(
                document_id=doc_id,
                classification=classification,
                allowed_projects=[prj_id],
                allowed_roles=allowed_roles,
                allowed_users=allowed_users or [],
                is_quarantined=False,
            )
            db.add(pol)
            db.commit()

    # Phoenix Documents
    add_doc("doc-phx-charter", "Project Phoenix Official Charter", "phoenix_project_charter.pdf",
            "Project Phoenix Customer Portal Modernization. Engineering proposed launching phase 1 on Friday, October 10, 2026.",
            "prj-phoenix", "PDF", "INTERNAL", ["EMPLOYEE", "DEVELOPER", "TECH_LEAD", "JUNIOR_ANALYST", "PRODUCT_MANAGER", "ADMIN"])

    add_doc("doc-phx-decision-nov17", "Executive Decision: Project Phoenix Release Date", "phoenix_board_decision_release_date.pdf",
            "The Executive Review Board formally approved shifting the Project Phoenix general release date to Tuesday, November 17, 2026. Signed by Elena Rostova.",
            "prj-phoenix", "PDF", "INTERNAL", ["EMPLOYEE", "DEVELOPER", "TECH_LEAD", "JUNIOR_ANALYST", "PRODUCT_MANAGER", "ADMIN"])

    add_doc("doc-phx-slack-wed", "Phoenix Engineering Slack Channel Export", "phoenix_release_slack_channel.json",
            "Dave Junior asked: Can we push the release to Wednesday, November 18? Tariq Vance replied: Wednesday Nov 18 is unapproved. Any change requires formal VP review.",
            "prj-phoenix", "MESSAGE", "INTERNAL", ["EMPLOYEE", "DEVELOPER", "TECH_LEAD", "JUNIOR_ANALYST", "PRODUCT_MANAGER", "ADMIN"])

    add_doc("doc-phx-cve-audit", "Project Phoenix Vulnerability Assessment", "phoenix_cve_security_audit.txt",
            "CRITICAL RESTRICTED: CVE-2026-9099 session validation race condition in cluster auth proxy. Hotfix patch 4.2.1-sec required.",
            "prj-phoenix", "TXT", "RESTRICTED", ["TECH_LEAD", "ADMIN"])

    add_doc("doc-phx-code", "Phoenix Auth Middleware Code", "phoenix_auth_middleware.ts",
            "export async function verifyPhoenixSession(request: FastifyRequest) { const token = authHeader.substring(7); request.userContext = { token, projectScope: 'PRJ-PHX' }; }",
            "prj-phoenix", "TXT", "INTERNAL", ["EMPLOYEE", "DEVELOPER", "TECH_LEAD", "ADMIN"])

    # Atlas Documents
    add_doc("doc-atl-charter", "Project Atlas Lakehouse Charter", "atlas_project_charter.docx",
            "Project Atlas 120 TB Data Warehouse Migration. Initial engineering discussion suggested self-hosted Spark clusters on AWS EMR.",
            "prj-atlas", "DOCX", "INTERNAL", ["EMPLOYEE", "DEVELOPER", "TECH_LEAD", "SENIOR_ANALYST", "ADMIN"])

    add_doc("doc-atl-decision-snowflake", "Architecture Decision: Snowflake & Budget Approval", "atlas_decision_snowflake_budget.pdf",
            "Marcus Sterling formally approved Snowflake + dbt Cloud as the official target platform for Project Atlas with an authorized infrastructure budget of ₹45 Lakhs.",
            "prj-atlas", "PDF", "CONFIDENTIAL", ["TECH_LEAD", "SENIOR_ANALYST", "MANAGER", "ADMIN"])

    add_doc("doc-atl-legacy-spark", "Historical Proposal: Spark on EMR (Late Arrival)", "atlas_legacy_spark_memo.txt",
            "Historical memorandum from July 1, 2026 recommending Apache Spark on AWS EMR with ₹30 Lakhs budget. Uploaded late for archival reference.",
            "prj-atlas", "TXT", "INTERNAL", ["EMPLOYEE", "DEVELOPER", "TECH_LEAD", "SENIOR_ANALYST", "ADMIN"])

    add_doc("doc-atl-compress-zstd", "Ticket: Parquet Compression Update to ZSTD", "atlas_storage_compression_change.json",
            "Priya Patel approved updating historical archive Parquet compression from GZIP to ZSTD algorithm for 35% speed improvement.",
            "prj-atlas", "PROJECT_TICKET", "INTERNAL", ["EMPLOYEE", "DEVELOPER", "TECH_LEAD", "SENIOR_ANALYST", "ADMIN"])

    add_doc("doc-atl-code", "Atlas Lakehouse Daily Transform Pipeline", "atlas_pipeline_transform.py",
            "def execute_atlas_lakehouse_transform(batch_id: str, config: Dict[str, Any]): return {'engine': 'Snowflake', 'compression': 'ZSTD', 'status': 'SUCCESS'}",
            "prj-atlas", "TXT", "INTERNAL", ["EMPLOYEE", "DEVELOPER", "TECH_LEAD", "SENIOR_ANALYST", "ADMIN"])

    # Cedar Documents
    add_doc("doc-cdr-overview", "Project Cedar Mobile Application Charter", "cedar_project_overview.pdf",
            "Project Cedar Enterprise Field Inspection Mobile Application for iOS and Android.",
            "prj-cedar", "PDF", "INTERNAL", ["EMPLOYEE", "DEVELOPER", "TECH_LEAD", "ADMIN"])

    add_doc("doc-cdr-decision-flutter", "Architecture Decision: Flutter Framework", "cedar_framework_decision.pdf",
            "Diana Prince formally approved Flutter 3.x with Dart as the standard development framework for Project Cedar.",
            "prj-cedar", "PDF", "INTERNAL", ["EMPLOYEE", "DEVELOPER", "TECH_LEAD", "ADMIN"])

    add_doc("doc-cdr-auth-secops", "SecOps Policy Memo: Okta SSO Requirement", "cedar_auth_contradiction_secops.txt",
            "All enterprise mobile clients in Project Cedar MUST authenticate strictly through Corporate Okta SSO. Direct offline credential caching is prohibited.",
            "prj-cedar", "TXT", "CONFIDENTIAL", ["TECH_LEAD", "ADMIN"])

    add_doc("doc-cdr-auth-fieldops", "Field Operations Memo: Offline Biometric Requirement", "cedar_auth_contradiction_fieldops.txt",
            "Project Cedar MUST allow technicians to unlock inspection checklists using Local Device Biometrics without requiring real-time Okta SSO network calls.",
            "prj-cedar", "TXT", "CONFIDENTIAL", ["TECH_LEAD", "ADMIN"])

    add_doc("doc-cdr-code", "Cedar Field Authentication Service", "cedar_auth_service.dart",
            "class CedarAuthService { Future<bool> authenticateFieldTechnician() async { /* Pending resolution of SecOps Okta vs Offline Biometrics */ return true; } }",
            "prj-cedar", "TXT", "INTERNAL", ["EMPLOYEE", "DEVELOPER", "TECH_LEAD", "ADMIN"])

    # --------------------------------------------------------------------------
    # 4. CANONICAL & KNOWLEDGE DECISIONS
    # --------------------------------------------------------------------------
    def add_decision(dec_id: str, title: str, text: str, prj_id: str, doc_id: str, approver_id: str, decided_date: datetime, stated_status: str, auth_status: str, classification: str, amount: float = None, quote: str = None):
        # 1. CanonicalDecision
        c_dec = db.query(CanonicalDecision).filter(CanonicalDecision.id == dec_id).first()
        if not c_dec:
            c_dec = CanonicalDecision(
                id=dec_id,
                title=title,
                canonical_decision_text=text,
                project_id=prj_id,
                approver_id=approver_id,
                decided_date=decided_date,
                effective_date=decided_date,
                stated_status=stated_status,
                decision_status=stated_status,
                authority_status=auth_status,
                classification=classification,
                approved_amount=amount,
                source_document_id=doc_id,
                supporting_evidence_ids=[f"ev-{dec_id}"],
            )
            db.add(c_dec)
        else:
            c_dec.source_document_id = doc_id
            c_dec.supporting_evidence_ids = [f"ev-{dec_id}"]
            c_dec.decision_status = stated_status
            c_dec.approver_id = approver_id

        # 1B. Audit History
        existing_h = db.query(DecisionHistory).filter(DecisionHistory.decision_id == dec_id).count()
        if existing_h == 0:
            if stated_status == "APPROVED":
                db.add(DecisionHistory(
                    id=f"h-prop-{dec_id}",
                    decision_id=dec_id,
                    previous_status=None,
                    new_status="PROPOSED",
                    transition_reason="Proposed architectural revision submitted for executive signoff",
                    actor_id=approver_id,
                    actor_role="PROPOSER",
                    authority_status="PROPOSAL_ONLY",
                    evidence_id=f"ev-{dec_id}",
                    source_document_id=doc_id,
                    created_at=decided_date or utc_now(),
                ))
                db.add(DecisionHistory(
                    id=f"h-appr-{dec_id}",
                    decision_id=dec_id,
                    previous_status="PROPOSED",
                    new_status="APPROVED",
                    transition_reason="Formally approved by designated authority following technical review",
                    actor_id=approver_id,
                    actor_role="APPROVER",
                    authority_status=auth_status,
                    evidence_id=f"ev-{dec_id}",
                    source_document_id=doc_id,
                    created_at=decided_date or utc_now(),
                ))
            else:
                db.add(DecisionHistory(
                    id=f"h-prop-{dec_id}",
                    decision_id=dec_id,
                    previous_status=None,
                    new_status="PROPOSED",
                    transition_reason="Unapproved informal suggestion proposed in team communication channel",
                    actor_id=approver_id,
                    actor_role="CONTRIBUTOR",
                    authority_status=auth_status,
                    evidence_id=f"ev-{dec_id}",
                    source_document_id=doc_id,
                    created_at=decided_date or utc_now(),
                ))

        # 2. KnowledgeRecord (DECISION type)
        k_rec = db.query(KnowledgeRecord).filter(KnowledgeRecord.id == f"rec-{dec_id}").first()
        if not k_rec:
            k_rec = KnowledgeRecord(
                id=f"rec-{dec_id}",
                record_type="DECISION",
                canonical_identifier=dec_id.upper(),
                title=title,
                description=text,
                project_id=prj_id,
                source_document_id=doc_id,
                classification=classification,
                lifecycle_status=stated_status,
                validation_status="SUPPORTED" if stated_status == "APPROVED" else "UNVERIFIED",
                confidence_score=0.98 if stated_status == "APPROVED" else 0.45,
                effective_from=decided_date,
                recorded_at=decided_date,
            )
            db.add(k_rec)

        # 3. KnowledgeDecision detail
        kd = db.query(KnowledgeDecision).filter(KnowledgeDecision.id == f"kd-{dec_id}").first()
        if not kd:
            kd = KnowledgeDecision(
                id=f"kd-{dec_id}",
                knowledge_record_id=f"rec-{dec_id}",
                canonical_decision_id=dec_id,
                decision_action="APPROVE" if stated_status == "APPROVED" else "PROPOSE",
                stated_status=stated_status,
                authority_status=auth_status,
                approver_canonical_id=approver_id,
            )
            db.add(kd)

        # 4. Evidence Link
        ev_id = f"ev-{dec_id}"
        ev = db.query(KnowledgeEvidenceLink).filter(KnowledgeEvidenceLink.id == ev_id).first()
        if not ev:
            ev = KnowledgeEvidenceLink(
                id=ev_id,
                knowledge_record_id=f"rec-{dec_id}",
                evidence_id=f"ev-raw-{dec_id}",
                source_document_id=doc_id,
                source_chunk_id=f"chunk-{doc_id}-0",
                quoted_text=quote or text,
                exact_match=True,
                offset_validation_status="VALID",
                verification_status="SUPPORTED" if stated_status == "APPROVED" else "UNVERIFIED",
            )
            db.add(ev)

        db.commit()

    # Phoenix: Nov 17 Approved vs Wednesday Unapproved
    add_decision("dec-phx-release-final", "Project Phoenix Release Date Approval",
                 "The Executive Review Board formally approved shifting Project Phoenix general release date to Tuesday, November 17, 2026.",
                 "prj-phoenix", "doc-phx-decision-nov17", "emp-elena-owner", utc(2026, 9, 28), "APPROVED", "AUTHORIZED_APPROVER", "INTERNAL",
                 quote="The Executive Review Board formally approved shifting the Project Phoenix general release date to Tuesday, November 17, 2026.")

    add_decision("dec-phx-release-wed", "Suggestion: Push Phoenix Release to Wednesday",
                 "Informal suggestion in Slack to delay Phoenix launch to Wednesday, November 18 for extra regression testing.",
                 "prj-phoenix", "doc-phx-slack-wed", "emp-dave-dev", utc(2026, 10, 14), "PROPOSED", "APPROVER_AUTHORITY_UNVERIFIED", "INTERNAL",
                 quote="Can we push the release to Wednesday, November 18? Tariq Vance replied: Wednesday Nov 18 is unapproved.")

    # Atlas: Snowflake Approved ₹45L vs GZIP->ZSTD Supersession
    add_decision("dec-atl-snowflake-45l", "Project Atlas Lakehouse Engine & Budget Approval",
                 "Marcus Sterling formally approved Snowflake + dbt Cloud for Project Atlas with authorized budget of ₹45 Lakhs.",
                 "prj-atlas", "doc-atl-decision-snowflake", "emp-marcus-owner", utc(2026, 8, 15), "APPROVED", "AUTHORIZED_APPROVER", "CONFIDENTIAL", amount=4500000.0,
                 quote="Marcus Sterling formally approved Snowflake + dbt Cloud as the official target platform for Project Atlas with an authorized infrastructure budget of ₹45 Lakhs.")

    add_decision("dec-atl-compress-zstd", "Storage Compression Format Update: ZSTD",
                 "Priya Patel approved updating Parquet archive compression from legacy GZIP to ZSTD algorithm.",
                 "prj-atlas", "doc-atl-compress-zstd", "emp-priya-lead", utc(2026, 11, 1), "APPROVED", "AUTHORIZED_APPROVER", "INTERNAL",
                 quote="Priya Patel approved updating historical archive Parquet compression from GZIP to ZSTD algorithm.")

    # Cedar: Flutter Approved
    add_decision("dec-cdr-flutter", "Project Cedar Mobile Framework Selection",
                 "Diana Prince formally approved Flutter 3.x with Dart for unified iOS and Android development.",
                 "prj-cedar", "doc-cdr-decision-flutter", "emp-diana-owner", utc(2026, 9, 20), "APPROVED", "AUTHORIZED_APPROVER", "INTERNAL",
                 quote="Diana Prince formally approved Flutter 3.x with Dart as the standard development framework for Project Cedar.")

    # 4B. Project Knowledge Records (Root Nodes for Knowledge Graph)
    project_roots = [
        {"id": "rec-prj-phoenix", "code": "PRJ-PHX", "title": "Project Phoenix", "desc": "Customer Portal Modernization & Fastify Gateway", "prj": "prj-phoenix", "doc": "doc-phx-charter"},
        {"id": "rec-prj-atlas", "code": "PRJ-ATL", "title": "Project Atlas", "desc": "120 TB Lakehouse Migration to Snowflake", "prj": "prj-atlas", "doc": "doc-atl-charter"},
        {"id": "rec-prj-cedar", "code": "PRJ-CDR", "title": "Project Cedar", "desc": "Cross-Platform Mobile Field Inspection Client", "prj": "prj-cedar", "doc": "doc-cdr-overview"},
        {"id": "rec-prj-cloud-mig", "code": "PRJ-CLOUD", "title": "Cloud Migration 2026", "desc": "Enterprise Cloud Migration Initiative", "prj": "prj-cloud-mig", "doc": "doc-vp-memo"},
    ]
    for pr in project_roots:
        kr = db.query(KnowledgeRecord).filter(KnowledgeRecord.id == pr["id"]).first()
        if not kr:
            kr = KnowledgeRecord(
                id=pr["id"],
                record_type="PROJECT",
                canonical_identifier=pr["code"],
                title=pr["title"],
                description=pr["desc"],
                project_id=pr["prj"],
                source_document_id=pr["doc"],
                classification="INTERNAL",
                lifecycle_status="ACTIVE",
                validation_status="SUPPORTED",
                confidence_score=1.0,
                effective_from=utc(2026, 1, 1),
                recorded_at=utc(2026, 1, 1),
            )
            db.add(kr)
    db.commit()

    # 4C. Knowledge Graph Relationships
    relationships_def = [
        {
            "id": "rel-phx-01",
            "src": "rec-prj-phoenix", "src_t": "PROJECT",
            "tgt": "rec-dec-phx-release-final", "tgt_t": "DECISION",
            "type": "HAS_DECISION", "status": "CONFIRMED", "conf": 1.0,
            "doc": "doc-phx-decision-nov17",
            "quote": "The Executive Review Board formally approved shifting the Project Phoenix general release date to Tuesday, November 17, 2026.",
        },
        {
            "id": "rel-phx-02",
            "src": "rec-prj-phoenix", "src_t": "PROJECT",
            "tgt": "rec-dec-phx-release-wed", "tgt_t": "DECISION",
            "type": "HAS_PROPOSAL", "status": "CANDIDATE", "conf": 0.5,
            "doc": "doc-phx-slack-wed",
            "quote": "Dave Junior asked: Can we push the release to Wednesday, November 18?",
        },
        {
            "id": "rel-phx-03",
            "src": "rec-dec-phx-release-final", "src_t": "DECISION",
            "tgt": "rec-dec-phx-release-wed", "tgt_t": "DECISION",
            "type": "CONTRADICTED_BY", "status": "DISPUTED", "conf": 0.9,
            "doc": "doc-phx-slack-wed",
            "quote": "Tariq Vance replied: Wednesday Nov 18 is unapproved. Any change requires formal VP review.",
        },
        {
            "id": "rel-atl-01",
            "src": "rec-prj-atlas", "src_t": "PROJECT",
            "tgt": "rec-dec-atl-snowflake-45l", "tgt_t": "DECISION",
            "type": "HAS_DECISION", "status": "CONFIRMED", "conf": 1.0,
            "doc": "doc-atl-decision-snowflake",
            "quote": "Marcus Sterling formally approved Snowflake + dbt Cloud as the official target platform for Project Atlas with an authorized infrastructure budget of ₹45 Lakhs.",
        },
        {
            "id": "rel-atl-02",
            "src": "rec-prj-atlas", "src_t": "PROJECT",
            "tgt": "rec-dec-atl-compress-zstd", "tgt_t": "DECISION",
            "type": "SUPERSEDES", "status": "CONFIRMED", "conf": 1.0,
            "doc": "doc-atl-compress-zstd",
            "quote": "Priya Patel approved updating historical archive Parquet compression from GZIP to ZSTD algorithm.",
        },
        {
            "id": "rel-cdr-01",
            "src": "rec-prj-cedar", "src_t": "PROJECT",
            "tgt": "rec-dec-cdr-flutter", "tgt_t": "DECISION",
            "type": "HAS_DECISION", "status": "CONFIRMED", "conf": 1.0,
            "doc": "doc-cdr-decision-flutter",
            "quote": "Diana Prince formally approved Flutter 3.x with Dart as the standard development framework for Project Cedar.",
        },
    ]

    for rd in relationships_def:
        rel = db.query(KnowledgeRelationship).filter(KnowledgeRelationship.id == rd["id"]).first()
        if not rel:
            rel = KnowledgeRelationship(
                id=rd["id"],
                source_record_id=rd["src"],
                source_node_type=rd["src_t"],
                target_record_id=rd["tgt"],
                target_node_type=rd["tgt_t"],
                relationship_type=rd["type"],
                verification_status=rd["status"],
                confidence_score=rd["conf"],
                source_document_id=rd["doc"],
                exact_quote=rd["quote"],
                organization_id="org-acme",
                evidence_classification="INTERNAL",
            )
            db.add(rel)
    db.commit()

    # --------------------------------------------------------------------------
    # 5. BITEMPORAL FACTS (TemporalQueryEngine)
    # --------------------------------------------------------------------------
    def add_tf(tf_id: str, stable_id: str, prj_id: str, pred: str, val: str, num_val: float, v_from: datetime, rec_at: datetime, sup_at: datetime = None, v_to: datetime = None, status: str = "SUPPORTED", conf: float = 1.0, classification: str = "INTERNAL", doc_id: str = None):
        tf = db.query(TemporalFact).filter(TemporalFact.id == tf_id).first()
        if not tf:
            tf = TemporalFact(
                id=tf_id,
                stable_fact_id=stable_id,
                subject_entity_id=prj_id,
                subject_type="PROJECT",
                predicate=pred,
                object_value=val,
                numeric_value=num_val,
                valid_from=v_from,
                valid_to=v_to,
                recorded_at=rec_at,
                superseded_at=sup_at,
                validation_status=status,
                confidence_score=conf,
                classification=classification,
                source_document_id=doc_id,
            )
            db.add(tf)
        db.commit()

    # Phoenix Facts
    # Original proposal: Friday, Oct 10 (valid Sep 1 to Sep 28)
    add_tf("tf-phx-rel-orig", "fact-phx-release", "prj-phoenix", "release_date", "Friday, October 10, 2026", None,
           v_from=utc(2026, 9, 1), rec_at=utc(2026, 9, 1), sup_at=None, v_to=utc(2026, 9, 28),
           status="SUPERSEDED", conf=0.7, classification="INTERNAL", doc_id="doc-phx-charter")

    # Approved decision: Tuesday, Nov 17 (valid Sep 28 onwards, recorded Sep 28)
    add_tf("tf-phx-rel-final", "fact-phx-release", "prj-phoenix", "release_date", "Tuesday, November 17, 2026", None,
           v_from=utc(2026, 9, 28), rec_at=utc(2026, 9, 28), sup_at=None,
           status="SUPPORTED", conf=1.0, classification="INTERNAL", doc_id="doc-phx-decision-nov17")

    # Restricted security CVE fact
    add_tf("tf-phx-cve", "fact-phx-sec-cve", "prj-phoenix", "security_vulnerability", "CVE-2026-9099 session validation race condition", None,
           v_from=utc(2026, 10, 2), rec_at=utc(2026, 10, 2), sup_at=None,
           status="SUPPORTED", conf=0.99, classification="RESTRICTED", doc_id="doc-phx-cve-audit")

    # Atlas Facts
    # Late-Arriving Evidence: Spark proposed July 1 (valid Jul 1 to Aug 15), recorded late on Nov 20!
    add_tf("tf-atl-spark-late", "fact-atl-engine", "prj-atlas", "lakehouse_engine", "Apache Spark on AWS EMR", 3000000.0,
           v_from=utc(2026, 7, 1), rec_at=utc(2026, 11, 20), sup_at=None, v_to=utc(2026, 8, 15),
           status="SUPERSEDED", conf=0.5, classification="INTERNAL", doc_id="doc-atl-legacy-spark")

    # Authoritative Approved Decision: Snowflake + dbt ₹45L approved Aug 15 onwards
    add_tf("tf-atl-snowflake", "fact-atl-engine", "prj-atlas", "lakehouse_engine", "Snowflake + dbt Cloud", 4500000.0,
           v_from=utc(2026, 8, 15), rec_at=utc(2026, 8, 15), sup_at=None,
           status="SUPPORTED", conf=1.0, classification="CONFIDENTIAL", doc_id="doc-atl-decision-snowflake")

    # Storage compression: GZIP valid Aug 10, superseded Nov 1 by ZSTD
    add_tf("tf-atl-comp-gzip", "fact-atl-compression", "prj-atlas", "storage_compression", "GZIP", None,
           v_from=utc(2026, 8, 10), rec_at=utc(2026, 8, 10), sup_at=None, v_to=utc(2026, 11, 1),
           status="SUPERSEDED", conf=0.8, classification="INTERNAL", doc_id="doc-atl-charter")

    add_tf("tf-atl-comp-zstd", "fact-atl-compression", "prj-atlas", "storage_compression", "ZSTD", None,
           v_from=utc(2026, 11, 1), rec_at=utc(2026, 11, 1), sup_at=None,
           status="SUPPORTED", conf=1.0, classification="INTERNAL", doc_id="doc-atl-compress-zstd")

    # Cedar Facts:
    # Framework decision: Flutter 3.x approved Sep 20
    add_tf("tf-cdr-flutter", "fact-cdr-framework", "prj-cedar", "mobile_framework", "Flutter 3.x with Dart", None,
           v_from=utc(2026, 9, 20), rec_at=utc(2026, 9, 20), sup_at=None,
           status="SUPPORTED", conf=1.0, classification="INTERNAL", doc_id="doc-cdr-decision-flutter")

    # Genuine Unresolved Contradiction: Okta SSO vs Offline Biometrics on same coordinate
    add_tf("tf-cdr-auth-okta", "fact-cdr-auth-method", "prj-cedar", "authentication_method", "Corporate Okta SSO Mandatory", None,
           v_from=utc(2026, 10, 5), rec_at=utc(2026, 10, 5), sup_at=None,
           status="DISPUTED", conf=0.5, classification="CONFIDENTIAL", doc_id="doc-cdr-auth-secops")

    add_tf("tf-cdr-auth-bio", "fact-cdr-auth-method", "prj-cedar", "authentication_method", "Offline Local Device Biometrics Mandatory", None,
           v_from=utc(2026, 10, 5), rec_at=utc(2026, 10, 5), sup_at=None,
           status="DISPUTED", conf=0.5, classification="CONFIDENTIAL", doc_id="doc-cdr-auth-fieldops")

    db.commit()

    return {
        "status": "SUCCESS",
        "projects_seeded": len(projects_def),
        "employees_seeded": len(employees_def),
        "documents_seeded": 15,
        "decisions_seeded": 5,
        "temporal_facts_seeded": 10,
    }


if __name__ == "__main__":
    db = SessionLocal()
    try:
        res = seed_demo_dataset(db, reset_first=True, include_baseline_auth_and_scenario=True)
        print("Demo dataset seeded successfully:", res)
    finally:
        db.close()
