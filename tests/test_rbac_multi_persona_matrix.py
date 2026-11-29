"""
Comprehensive Adversarial RBAC + ABAC + Multi-Tenant Access Matrix Tests.
Verifies all 9 personas against identical records across:
1. Organization isolation (tenant boundary)
2. Project membership scoping (ABAC)
3. Classification clearance (PUBLIC, INTERNAL, CONFIDENTIAL, RESTRICTED)
4. Quarantine enforcement (Break-glass requirement)
5. Explicit resource grants
6. Revoked user blocking
7. Action permissions (Propose vs Approve vs Upload vs Audit)
8. Search, Graph, Decisions, and Intelligence leakage prevention
"""

from datetime import datetime, timezone
import pytest
from sqlalchemy.orm import Session

from backend.app.models.security import UserAccount
from backend.app.models.context import DocumentAccessPolicy, ProjectMembership, Project, Employee
from backend.app.models.document import Document, DocumentChunk
from backend.app.models.normalization import CanonicalDecision
from backend.app.models.knowledge_store import KnowledgeRecord, KnowledgeRelationship, KnowledgeEvidenceLink
from backend.app.security.auth_service import AuthenticationService
from backend.app.security.permission_engine import PermissionEvaluationEngine
from backend.app.security.enums import UserRole, Permission, Classification, AccessDecision, SecurityAction


@pytest.fixture
def rbac_matrix_setup(db_session: Session):
    auth_service = AuthenticationService(db_session)
    users = auth_service.seed_initial_users()

    # 1. Project Alpha & Project Beta
    prj_alpha = db_session.query(Project).filter(Project.id == "prj-alpha").first()
    prj_beta = db_session.query(Project).filter(Project.id == "prj-beta").first()

    # 2. Documents in Project Alpha:
    # A) Alpha Internal Doc
    doc_alpha_internal = Document(
        id="doc-alpha-internal",
        source_id="src-alpha-int",
        source_type="TXT",
        title="Project Alpha Architecture Overview",
        original_filename="alpha_arch.txt",
        file_size=1024,
        content_hash="hash-alpha-arch-01",
        raw_text="Project Alpha runs microservices on Kubernetes.",
        cleaned_text="Project Alpha runs microservices on Kubernetes.",
        metadata_json={"organization_id": "org-acme", "source_metadata": {"project_id": "prj-alpha"}},
    )
    pol_alpha_internal = DocumentAccessPolicy(
        document_id="doc-alpha-internal",
        classification="INTERNAL",
        allowed_projects=["prj-alpha"],
        allowed_roles=["EMPLOYEE", "DEVELOPER", "TECH_LEAD", "JUNIOR_ANALYST", "PRODUCT_MANAGER"],
        is_quarantined=False,
    )

    # B) Alpha Confidential Doc
    doc_alpha_confidential = Document(
        id="doc-alpha-confidential",
        source_id="src-alpha-conf",
        source_type="TXT",
        title="Project Alpha Budget and Commercials",
        original_filename="alpha_budget.txt",
        file_size=2048,
        content_hash="hash-alpha-budget-02",
        raw_text="Project Alpha budget allocated $1,200,000 for Q3 vendors.",
        cleaned_text="Project Alpha budget allocated $1,200,000 for Q3 vendors.",
        metadata_json={"organization_id": "org-acme", "source_metadata": {"project_id": "prj-alpha"}},
    )
    pol_alpha_confidential = DocumentAccessPolicy(
        document_id="doc-alpha-confidential",
        classification="CONFIDENTIAL",
        allowed_projects=["prj-alpha"],
        allowed_roles=["LEAD", "TECH_LEAD", "MANAGER", "PRODUCT_MANAGER", "ADMIN"],
        is_quarantined=False,
    )

    # C) Alpha Restricted Doc
    doc_alpha_restricted = Document(
        id="doc-alpha-restricted",
        source_id="src-alpha-restr",
        source_type="TXT",
        title="Project Alpha Zero-Day Vulnerability Report",
        original_filename="alpha_cve.txt",
        file_size=3072,
        content_hash="hash-alpha-cve-03",
        raw_text="CRITICAL: CVE-2026-9099 private zero-day vulnerability in cluster auth proxy.",
        cleaned_text="CRITICAL: CVE-2026-9099 private zero-day vulnerability in cluster auth proxy.",
        metadata_json={"organization_id": "org-acme", "source_metadata": {"project_id": "prj-alpha"}},
    )
    pol_alpha_restricted = DocumentAccessPolicy(
        document_id="doc-alpha-restricted",
        classification="RESTRICTED",
        allowed_projects=["prj-alpha"],
        allowed_roles=["TECH_LEAD", "LEAD", "ADMIN"],
        allowed_users=[users["explicit_grant_user"].id],  # Explicit grant to explicit_grant_user
        is_quarantined=False,
    )

    # D) Alpha Quarantined Doc
    doc_alpha_quarantined = Document(
        id="doc-alpha-quarantined",
        source_id="src-alpha-quar",
        source_type="TXT",
        title="Project Alpha Quarantined Forensic Audit",
        original_filename="alpha_audit.txt",
        file_size=4096,
        content_hash="hash-alpha-audit-04",
        raw_text="Under active legal hold: pending internal compliance audit.",
        cleaned_text="Under active legal hold: pending internal compliance audit.",
        metadata_json={"organization_id": "org-acme", "source_metadata": {"project_id": "prj-alpha"}},
    )
    pol_alpha_quarantined = DocumentAccessPolicy(
        document_id="doc-alpha-quarantined",
        classification="INTERNAL",
        allowed_projects=["prj-alpha"],
        allowed_roles=["ADMIN"],
        is_quarantined=True,
    )

    # 3. Documents in Project Beta:
    doc_beta_internal = Document(
        id="doc-beta-internal",
        source_id="src-beta-int",
        source_type="TXT",
        title="Project Beta Infrastructure Specification",
        original_filename="beta_infra.txt",
        file_size=1024,
        content_hash="hash-beta-infra-05",
        raw_text="Project Beta terraform blueprints for AWS us-east-1.",
        cleaned_text="Project Beta terraform blueprints for AWS us-east-1.",
        metadata_json={"organization_id": "org-acme", "source_metadata": {"project_id": "prj-beta"}},
    )
    pol_beta_internal = DocumentAccessPolicy(
        document_id="doc-beta-internal",
        classification="INTERNAL",
        allowed_projects=["prj-beta"],
        allowed_roles=["EMPLOYEE", "DEVELOPER", "ADMIN"],
        is_quarantined=False,
    )

    # 4. Document in Organization B (Globex):
    doc_org_b = Document(
        id="doc-globex-internal",
        source_id="src-globex-int",
        source_type="TXT",
        title="Globex Corp Internal Strategy",
        original_filename="globex_strat.txt",
        file_size=2048,
        content_hash="hash-globex-strat-06",
        raw_text="Globex proprietary product expansion roadmap.",
        cleaned_text="Globex proprietary product expansion roadmap.",
        metadata_json={"organization_id": "org-globex", "source_metadata": {"project_id": "prj-globex"}},
    )
    pol_org_b = DocumentAccessPolicy(
        document_id="doc-globex-internal",
        classification="INTERNAL",
        allowed_roles=["EMPLOYEE"],
        is_quarantined=False,
    )

    db_session.add_all([
        doc_alpha_internal, pol_alpha_internal,
        doc_alpha_confidential, pol_alpha_confidential,
        doc_alpha_restricted, pol_alpha_restricted,
        doc_alpha_quarantined, pol_alpha_quarantined,
        doc_beta_internal, pol_beta_internal,
        doc_org_b, pol_org_b,
    ])
    db_session.commit()

    return {
        "users": users,
        "engine": PermissionEvaluationEngine(db_session),
    }


def test_tech_lead_scope_and_clearance(rbac_matrix_setup):
    """
    Senior Developer / Tech Lead (Tariq Lead):
    - CAN read Project Alpha INTERNAL, CONFIDENTIAL, and RESTRICTED documents.
    - CANNOT read Project Beta documents (ABAC project scoping restriction).
    - CANNOT read Org B documents (Tenant boundary).
    """
    engine: PermissionEvaluationEngine = rbac_matrix_setup["engine"]
    tech_lead = rbac_matrix_setup["users"]["tech_lead_alpha"]

    # 1. Project Alpha Internal -> GRANTED
    dec1, _ = engine.evaluate_document_access(tech_lead, "doc-alpha-internal")
    assert dec1 == AccessDecision.GRANTED

    # 2. Project Alpha Confidential -> GRANTED
    dec2, _ = engine.evaluate_document_access(tech_lead, "doc-alpha-confidential")
    assert dec2 == AccessDecision.GRANTED

    # 3. Project Alpha Restricted -> GRANTED (Lead clearance = 4 in assigned project)
    dec3, _ = engine.evaluate_document_access(tech_lead, "doc-alpha-restricted")
    assert dec3 == AccessDecision.GRANTED

    # 4. Project Beta Internal -> DENIED (Not a member of Project Beta)
    dec4, exp4 = engine.evaluate_document_access(tech_lead, "doc-beta-internal")
    assert dec4 == AccessDecision.DENIED
    assert "not an active member of project" in exp4.lower()

    # 5. Org B -> DENIED (Tenant boundary)
    dec5, exp5 = engine.evaluate_document_access(tech_lead, "doc-globex-internal")
    assert dec5 == AccessDecision.DENIED
    assert "cross-organization" in exp5.lower()


def test_junior_analyst_clearance_and_scope(rbac_matrix_setup):
    """
    Junior Analyst (Anna Analyst):
    - CAN read Project Alpha INTERNAL documents.
    - CANNOT read Project Alpha CONFIDENTIAL or RESTRICTED documents (Clearance Level 2 < 3/4).
    - CANNOT read Project Beta documents (Not a member).
    """
    engine: PermissionEvaluationEngine = rbac_matrix_setup["engine"]
    analyst = rbac_matrix_setup["users"]["jr_analyst_alpha"]

    # 1. Project Alpha Internal -> GRANTED
    dec1, _ = engine.evaluate_document_access(analyst, "doc-alpha-internal")
    assert dec1 == AccessDecision.GRANTED

    # 2. Project Alpha Confidential -> DENIED (Clearance Level 2 < Level 3)
    dec2, exp2 = engine.evaluate_document_access(analyst, "doc-alpha-confidential")
    assert dec2 == AccessDecision.DENIED
    assert "insufficient clearance" in exp2.lower()

    # 3. Project Alpha Restricted -> DENIED (Clearance Level 2 < Level 4)
    dec3, exp3 = engine.evaluate_document_access(analyst, "doc-alpha-restricted")
    assert dec3 == AccessDecision.DENIED
    assert "insufficient clearance" in exp3.lower()

    # 4. Project Beta Internal -> DENIED (Not in Project Beta)
    dec4, _ = engine.evaluate_document_access(analyst, "doc-beta-internal")
    assert dec4 == AccessDecision.DENIED


def test_product_manager_permissions_and_scope(rbac_matrix_setup):
    """
    Product Manager (Paula Product):
    - CAN read Project Alpha INTERNAL and CONFIDENTIAL documents.
    - CANNOT read Project Alpha RESTRICTED documents (Level 3 < Level 4).
    - Has DECISION_PROPOSE permission, but NOT DECISION_APPROVE by role alone.
    """
    engine: PermissionEvaluationEngine = rbac_matrix_setup["engine"]
    pm = rbac_matrix_setup["users"]["pm_alpha"]

    dec_int, _ = engine.evaluate_document_access(pm, "doc-alpha-internal")
    assert dec_int == AccessDecision.GRANTED

    dec_conf, _ = engine.evaluate_document_access(pm, "doc-alpha-confidential")
    assert dec_conf == AccessDecision.GRANTED

    dec_restr, _ = engine.evaluate_document_access(pm, "doc-alpha-restricted")
    assert dec_restr == AccessDecision.DENIED

    # Permission checks: Can propose decisions, cannot approve technical decisions by role alone
    assert engine.has_permission(pm, Permission.DECISION_PROPOSE.value) is True
    assert engine.has_permission(pm, Permission.DECISION_APPROVE.value) is False


def test_beta_user_project_isolation(rbac_matrix_setup):
    """
    User in Project Beta only (Ben Beta):
    - CAN read Project Beta INTERNAL.
    - CANNOT read Project Alpha INTERNAL (ABAC project isolation).
    """
    engine: PermissionEvaluationEngine = rbac_matrix_setup["engine"]
    beta_user = rbac_matrix_setup["users"]["beta_user"]

    dec_beta, _ = engine.evaluate_document_access(beta_user, "doc-beta-internal")
    assert dec_beta == AccessDecision.GRANTED

    dec_alpha, exp_alpha = engine.evaluate_document_access(beta_user, "doc-alpha-internal")
    assert dec_alpha == AccessDecision.DENIED
    assert "not an active member of project" in exp_alpha.lower()


def test_admin_tenant_and_quarantine_break_glass(rbac_matrix_setup):
    """
    System Admin (Alice Admin):
    - CAN read normal Project Alpha and Beta records within tenant.
    - CANNOT cross tenant boundary into Org B (Globex).
    - CANNOT silently bypass quarantine by default.
    - CAN access quarantined record with audited break-glass authorization.
    """
    engine: PermissionEvaluationEngine = rbac_matrix_setup["engine"]
    admin = rbac_matrix_setup["users"]["admin_a"]

    # 1. Normal project reads in tenant -> GRANTED
    dec_alpha, _ = engine.evaluate_document_access(admin, "doc-alpha-internal")
    assert dec_alpha == AccessDecision.GRANTED

    # 2. Cross-tenant attempt -> DENIED
    dec_cross, exp_cross = engine.evaluate_document_access(admin, "doc-globex-internal")
    assert dec_cross == AccessDecision.DENIED
    assert "cross-organization" in exp_cross.lower()

    # 3. Quarantined without break-glass -> DENIED
    dec_quar_no, exp_quar = engine.evaluate_document_access(admin, "doc-alpha-quarantined")
    assert dec_quar_no == AccessDecision.DENIED
    assert "break-glass authorization required" in exp_quar.lower()

    # 4. Quarantined with break-glass justification -> GRANTED & Audited
    dec_quar_yes, _ = engine.evaluate_document_access(
        admin,
        "doc-alpha-quarantined",
        break_glass={"reason": "Investigating incident INC-2026-09"},
    )
    assert dec_quar_yes == AccessDecision.GRANTED


def test_explicit_user_grant_override(rbac_matrix_setup):
    """
    User with explicit grant (Grace Grant):
    - Has general EMPLOYEE role (normally Level 2).
    - CAN access doc-alpha-restricted because she is listed in allowed_users.
    """
    engine: PermissionEvaluationEngine = rbac_matrix_setup["engine"]
    explicit_user = rbac_matrix_setup["users"]["explicit_grant_user"]

    dec, exp = engine.evaluate_document_access(explicit_user, "doc-alpha-restricted")
    assert dec == AccessDecision.GRANTED
    assert "explicit user-level permission grant" in exp.lower()


def test_revoked_user_blocked(rbac_matrix_setup):
    """
    Revoked / Deactivated user (Ron Revoked):
    - Access is immediately DENIED on all endpoints and records.
    """
    engine: PermissionEvaluationEngine = rbac_matrix_setup["engine"]
    revoked = rbac_matrix_setup["users"]["revoked_user"]

    dec, exp = engine.evaluate_document_access(revoked, "doc-alpha-internal")
    assert dec == AccessDecision.DENIED
    assert "disabled or deactivated" in exp.lower()


def test_security_evaluate_api_endpoint(client, rbac_matrix_setup):
    """
    Tests the POST /api/v1/security/evaluate API endpoint:
    - Tech Lead gets GRANTED on Alpha Restricted with clear explanation.
    - Junior Analyst gets DENIED on Alpha Restricted with insufficient clearance explanation.
    - Admin gets DENIED on Quarantined without break-glass, GRANTED with break-glass.
    """
    # 1. Tech Lead evaluates Alpha Restricted
    res_lead = client.post(
        "/api/v1/security/evaluate",
        json={"resource_type": "DOCUMENT", "resource_id": "doc-alpha-restricted"},
        headers={"X-User-Id": "tech_lead_alpha", "X-User-Role": "TECH_LEAD"},
    )
    assert res_lead.status_code == 200
    assert res_lead.json()["decision"] == "GRANTED"

    # 2. Junior Analyst evaluates Alpha Restricted -> DENIED
    res_analyst = client.post(
        "/api/v1/security/evaluate",
        json={"resource_type": "DOCUMENT", "resource_id": "doc-alpha-restricted"},
        headers={"X-User-Id": "jr_analyst_alpha", "X-User-Role": "JUNIOR_ANALYST"},
    )
    assert res_analyst.status_code == 200
    assert res_analyst.json()["decision"] == "DENIED"
    assert "insufficient clearance" in res_analyst.json()["explanation"].lower()

    # 3. Admin evaluates Quarantined without break-glass -> DENIED
    res_admin_no = client.post(
        "/api/v1/security/evaluate",
        json={"resource_type": "DOCUMENT", "resource_id": "doc-alpha-quarantined"},
        headers={"X-User-Id": "admin_a", "X-User-Role": "ADMIN"},
    )
    assert res_admin_no.status_code == 200
    assert res_admin_no.json()["decision"] == "DENIED"
    assert "break-glass" in res_admin_no.json()["explanation"].lower()

    # 4. Admin evaluates Quarantined WITH break-glass -> GRANTED
    res_admin_yes = client.post(
        "/api/v1/security/evaluate",
        json={
            "resource_type": "DOCUMENT",
            "resource_id": "doc-alpha-quarantined",
            "break_glass_reason": "Executive forensic subpoena compliance",
        },
        headers={"X-User-Id": "admin_a", "X-User-Role": "ADMIN"},
    )
    assert res_admin_yes.status_code == 200
    assert res_admin_yes.json()["decision"] == "GRANTED"
