import uuid
from datetime import datetime, timezone, timedelta
from backend.app.core.database import SessionLocal, init_db
from backend.app.models.context import Employee, Project
from backend.app.models.validation import AuthorityPolicy, EvidenceVerification, ValidationRun
from backend.app.models.document import Document, DocumentChunk
from backend.app.models.normalization import CanonicalDecision
from backend.app.models.decision_history import DecisionHistory
from backend.app.decisions.enums import (
    DecisionLifecycleStatus,
    AuthorityValidationOutcome,
    EvidenceClassification,
)
from backend.app.decisions.decision_service import DecisionManagementService
from backend.app.decisions.schemas import (
    DecisionCreateRequest,
    DecisionTransitionRequest,
)

def seed_demo_data():
    init_db()
    db = SessionLocal()
    now = datetime.now(timezone.utc)

    # 1. Projects
    p1 = Project(
        id="prj-cloud-mig",
        project_code="PRJ-CLOUD",
        canonical_name="Cloud Migration 2026",
        department="Infrastructure",
        status="ACTIVE",
    )
    p2 = Project(
        id="prj-phoenix",
        project_code="PRJ-PHOENIX",
        canonical_name="Project Phoenix",
        department="Engineering",
        status="ACTIVE",
    )
    p3 = Project(
        id="prj-titan",
        project_code="PRJ-TITAN",
        canonical_name="Project Titan",
        department="Architecture",
        status="ACTIVE",
    )
    db.merge(p1)
    db.merge(p2)
    db.merge(p3)

    # 2. Employees
    e1 = Employee(
        id="emp-vp-infra",
        employee_id="EMP-VP-01",
        canonical_name="Vikram Mehta",
        email="vikram.mehta@example.com",
        department="Infrastructure",
        role_title="VP of Infrastructure",
    )
    e2 = Employee(
        id="emp-eng-dir",
        employee_id="EMP-DIR-01",
        canonical_name="Elena Rostova",
        email="elena.rostova@example.com",
        department="Engineering",
        role_title="Director of Engineering",
    )
    e3 = Employee(
        id="emp-cfo",
        employee_id="EMP-CFO-01",
        canonical_name="Rajesh Gupta",
        email="rajesh.gupta@example.com",
        department="Finance",
        role_title="Chief Financial Officer",
    )
    e4 = Employee(
        id="emp-mgr-alice",
        employee_id="EMP-MGR-01",
        canonical_name="Alice Smith",
        email="alice.smith@example.com",
        department="Engineering",
        role_title="Engineering Manager",
    )
    db.merge(e1)
    db.merge(e2)
    db.merge(e3)
    db.merge(e4)

    # 3. Authority Policies
    pol1 = AuthorityPolicy(
        id="pol-vp-infra",
        policy_name="Infrastructure VP Authority Policy",
        required_role="VP of Infrastructure",
        department="Infrastructure",
        max_financial_limit=10000000.0,  # ₹1 Crore
        is_active=True,
    )
    pol2 = AuthorityPolicy(
        id="pol-eng-dir",
        policy_name="Engineering Director Policy",
        required_role="Director of Engineering",
        department="Engineering",
        max_financial_limit=2500000.0,  # ₹25 Lakh
        is_active=True,
    )
    pol3 = AuthorityPolicy(
        id="pol-cfo",
        policy_name="Executive Financial Authority Policy",
        required_role="Chief Financial Officer",
        department="Finance",
        max_financial_limit=50000000.0,  # ₹5 Crore
        is_active=True,
    )
    pol4 = AuthorityPolicy(
        id="pol-manager",
        policy_name="Engineering Manager Policy",
        required_role="Engineering Manager",
        department="Engineering",
        max_financial_limit=500000.0,  # ₹5 Lakh
        is_active=True,
    )
    db.merge(pol1)
    db.merge(pol2)
    db.merge(pol3)
    db.merge(pol4)
    db.commit()

    # 4. Documents & Evidence
    doc1 = Document(
        id="doc-cloud-proposal",
        source_id="src-doc-01",
        source_type="MANUAL_UPLOAD",
        title="Cloud Migration Project Proposal.pdf",
        original_filename="cloud_prop.pdf",
        file_size=1024,
        mime_type="application/pdf",
        content_hash="hash_doc1",
        raw_text="We recommend and propose a total budget of ₹50,00,000 for phase 1 cloud migration.",
        cleaned_text="We recommend and propose a total budget of ₹50,00,000 for phase 1 cloud migration.",
    )
    doc2 = Document(
        id="doc-vp-memo",
        source_id="src-doc-02",
        source_type="MANUAL_UPLOAD",
        title="VP Approval Memo Cloud Migration.docx",
        original_filename="vp_memo.docx",
        file_size=2048,
        mime_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        content_hash="hash_doc2",
        raw_text="I hereby formally approve the cloud migration project at the capped budget of ₹40,00,000.",
        cleaned_text="I hereby formally approve the cloud migration project at the capped budget of ₹40,00,000.",
    )
    doc3 = Document(
        id="doc-phoenix-arch",
        source_id="src-doc-03",
        source_type="MANUAL_UPLOAD",
        title="Project Phoenix Architecture Standard.pdf",
        original_filename="phoenix_arch.pdf",
        file_size=3072,
        mime_type="application/pdf",
        content_hash="hash_doc3",
        raw_text="Director of Engineering Elena Rostova has officially confirmed and authorized PostgreSQL 16 standard.",
        cleaned_text="Director of Engineering Elena Rostova has officially confirmed and authorized PostgreSQL 16 standard.",
    )
    db.merge(doc1)
    db.merge(doc2)
    db.merge(doc3)
    db.commit()

    val_run1 = ValidationRun(id="val-run-01", document_id=doc1.id, status="COMPLETED")
    val_run2 = ValidationRun(id="val-run-02", document_id=doc2.id, status="COMPLETED")
    val_run3 = ValidationRun(id="val-run-03", document_id=doc3.id, status="COMPLETED")
    db.merge(val_run1)
    db.merge(val_run2)
    db.merge(val_run3)
    db.commit()

    ev1 = EvidenceVerification(
        id="ev-01-prop",
        validation_run_id=val_run1.id,
        evidence_id="ev-01-prop",
        source_document_id=doc1.id,
        source_chunk_id="chk-01",
        quoted_text="We recommend and propose a total budget of ₹50,00,000 for phase 1 cloud migration.",
        verification_status="SUPPORTED",
        exact_match=True,
        offset_validation_status="EXACT_OFFSET_MATCH",
        comparison_method="EXACT_CHARACTER_VERIFICATION",
        source_integrity_status="INTACT",
        validation_reason="Verified proposal recommendation",
    )
    ev2 = EvidenceVerification(
        id="ev-02-appr",
        validation_run_id=val_run2.id,
        evidence_id="ev-02-appr",
        source_document_id=doc2.id,
        source_chunk_id="chk-02",
        quoted_text="I hereby formally approve the cloud migration project at the capped budget of ₹40,00,000.",
        verification_status="SUPPORTED",
        exact_match=True,
        offset_validation_status="EXACT_OFFSET_MATCH",
        comparison_method="EXACT_CHARACTER_VERIFICATION",
        source_integrity_status="INTACT",
        validation_reason="Verified VP approval",
    )
    ev3 = EvidenceVerification(
        id="ev-03-arch",
        validation_run_id=val_run3.id,
        evidence_id="ev-03-arch",
        source_document_id=doc3.id,
        source_chunk_id="chk-03",
        quoted_text="Director of Engineering Elena Rostova has officially confirmed and authorized PostgreSQL 16 standard.",
        verification_status="SUPPORTED",
        exact_match=True,
        offset_validation_status="EXACT_OFFSET_MATCH",
        comparison_method="EXACT_CHARACTER_VERIFICATION",
        source_integrity_status="INTACT",
        validation_reason="Verified Director authorization",
    )
    db.merge(ev1)
    db.merge(ev2)
    db.merge(ev3)
    db.commit()

    mgmt = DecisionManagementService(db)

    # Decision 1: Cloud Migration (revoked)
    d1 = mgmt.create_decision(
        DecisionCreateRequest(
            title="Cloud Migration Phase 1 Budget",
            description="Budget allocation for phase 1 migration to AWS.",
            category="INFRASTRUCTURE",
            project_id=p1.id,
            department="Infrastructure",
            proposed_amount=5000000.0,
            currency="INR",
            initial_status=DecisionLifecycleStatus.PROPOSED,
            initial_reason="Proposal submitted for review",
            actor_id="lead_architect",
            evidence_ids=[ev1.id],
            source_document_id=doc1.id,
        )
    )
    mgmt.transition_decision_lifecycle(
        d1.id,
        DecisionTransitionRequest(
            target_status=DecisionLifecycleStatus.APPROVED,
            reason="Approved at executive budget review by VP of Infrastructure",
            actor_id=e1.id,
            approver_id=e1.id,
            evidence_id=ev2.id,
            approved_amount=4000000.0,
            currency="INR",
            conditions=["Capped at ₹40 lakh", "Quarterly milestone review"],
        )
    )
    mgmt.transition_decision_lifecycle(
        d1.id,
        DecisionTransitionRequest(
            target_status=DecisionLifecycleStatus.REVOKED,
            reason="Revoked by Executive Committee during Q4 portfolio restructuring",
            actor_id="exec_committee",
        )
    )

    # Decision 2: Project Phoenix Standard (Approved)
    mgmt.create_decision(
        DecisionCreateRequest(
            title="Standardization on PostgreSQL 16 for Project Phoenix",
            description="Elena Rostova formally approved standardizing all primary transactional workloads on PostgreSQL 16.",
            category="ARCHITECTURE",
            project_id=p2.id,
            department="Engineering",
            approver_id=e2.id,
            approved_amount=1500000.0,
            currency="INR",
            decision_status=DecisionLifecycleStatus.APPROVED,
            initial_reason="Architecture review board signoff",
            actor_id=e2.id,
            evidence_ids=[ev3.id],
            source_document_id=doc3.id,
        )
    )

    # Decision 3: GraphQL Adoption (Proposed)
    mgmt.create_decision(
        DecisionCreateRequest(
            title="Adoption of GraphQL for Mobile Client APIs",
            description="We propose and recommend adopting GraphQL for client queries to reduce network payload.",
            category="ARCHITECTURE",
            project_id=p2.id,
            department="Engineering",
            proposed_amount=750000.0,
            currency="INR",
            initial_status=DecisionLifecycleStatus.PROPOSED,
            initial_reason="RFC proposal submitted by frontend guild",
            actor_id="eng_lead_02",
        )
    )

    # Decision 4: Kubernetes Cluster (Conditionally Approved)
    d4 = mgmt.create_decision(
        DecisionCreateRequest(
            title="Enterprise Kubernetes Cluster Expansion",
            description="Proposal to expand production EKS cluster by 20 worker nodes.",
            category="INFRASTRUCTURE",
            project_id=p1.id,
            department="Infrastructure",
            proposed_amount=3500000.0,
            currency="INR",
            initial_status=DecisionLifecycleStatus.PROPOSED,
            initial_reason="SRE capacity forecast request",
            actor_id="sre_lead",
        )
    )
    mgmt.transition_decision_lifecycle(
        d4.id,
        DecisionTransitionRequest(
            target_status=DecisionLifecycleStatus.CONDITIONALLY_APPROVED,
            reason="Approved conditionally pending multi-region DR failover test sign-off",
            actor_id=e1.id,
            approver_id=e1.id,
            approved_amount=3500000.0,
            conditions=["Multi-region DR failover verified", "Budget review by November 30"],
        )
    )

    # Decision 5: AI Workstations (Under Review / Limit Exceeded)
    mgmt.create_decision(
        DecisionCreateRequest(
            title="Procurement of High-Density GPU Workstations",
            description="Engineering manager Alice Smith requested approval for ₹12 Lakh GPU cluster.",
            category="HARDWARE",
            project_id=p3.id,
            department="Engineering",
            approver_id=e4.id,
            proposed_amount=1200000.0,
            currency="INR",
            initial_status=DecisionLifecycleStatus.UNDER_REVIEW,
            initial_reason="Financial limit flag: Requested amount exceeds manager approval limit of ₹5 Lakh",
            actor_id=e4.id,
        )
    )

    db.close()
    print("Demo decisions and organizational policies successfully seeded!")

if __name__ == "__main__":
    seed_demo_data()
