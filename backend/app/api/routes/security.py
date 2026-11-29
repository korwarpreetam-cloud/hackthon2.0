from typing import List, Optional, Dict, Any
from fastapi import APIRouter, Depends, HTTPException, status, Query, Header
from sqlalchemy.orm import Session

from backend.app.core.database import get_db
from backend.app.api.deps import (
    get_current_user_or_dev,
    require_permission,
    require_clearance,
)
from backend.app.models.security import UserAccount, SecurityAuditLog
from backend.app.models.context import DocumentAccessPolicy, ProjectMembership, Project
from backend.app.models.document import Document
from backend.app.models.knowledge_store import KnowledgeRecord, KnowledgeRelationship
from backend.app.security.auth_service import AuthenticationService
from backend.app.security.permission_engine import PermissionEvaluationEngine
from backend.app.security.audit_service import SecurityAuditService
from backend.app.security.schemas import (
    UserDTO,
    CreateUserRequest,
    LoginRequest,
    TokenResponse,
    SecurityAuditLogDTO,
    UserAccessOverviewDTO,
    UpdateUserRoleRequest,
    UpdateUserPermissionsRequest,
    EvaluateAccessRequest,
    EvaluateAccessResponse,
)
from backend.app.security.enums import (
    UserRole,
    Permission,
    Classification,
    SecurityAction,
    AccessDecision,
)
from backend.app.security.cache_guard import cache_guard

router = APIRouter(prefix="/security", tags=["Security, RBAC & Confidentiality Protection - Feature 04"])


@router.post("/login", response_model=TokenResponse)
def login(
    payload: LoginRequest,
    db: Session = Depends(get_db),
):
    """
    Authenticates user credentials and issues a signed, cryptographic JWT access token.
    Validates server-side active status and rejects inactive accounts.
    """
    auth_service = AuthenticationService(db)
    audit_service = SecurityAuditService(db)
    perm_engine = PermissionEvaluationEngine(db)

    user, error = auth_service.authenticate_user(payload.username, payload.password)
    if not user:
        # Log failed authentication attempt
        audit_service.log_event(
            actor=None,
            action=SecurityAction.AUTHENTICATION_FAILED,
            resource_type="AUTH",
            resource_id=payload.username,
            decision=AccessDecision.DENIED,
            reason=error or "Invalid credentials",
        )
        if error and ("disabled" in error.lower() or "deactivated" in error.lower()):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Account has been deactivated. Please contact your system administrator.",
            )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=error or "Invalid username or password.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    # Issue cryptographic JWT
    token = auth_service.create_access_token(user)
    effective_perms = list(perm_engine.get_effective_permissions(user))

    # Log successful authentication
    audit_service.log_event(
        actor=user,
        action=SecurityAction.AUTHENTICATION_SUCCESS,
        resource_type="AUTH",
        resource_id=user.id,
        decision=AccessDecision.GRANTED,
        reason="JWT access token issued successfully",
    )

    user_dto = UserDTO(
        id=user.id,
        username=user.username,
        email=user.email,
        full_name=user.full_name,
        organization_id=user.organization_id,
        department=user.department,
        employee_id=user.employee_id,
        role=user.role,
        is_active=user.is_active,
        custom_permissions=user.custom_permissions or [],
        denied_permissions=user.denied_permissions or [],
        effective_permissions=effective_perms,
        created_at=user.created_at,
    )

    return TokenResponse(
        access_token=token,
        token_type="bearer",
        expires_in_seconds=86400,
        user=user_dto,
    )


@router.get("/me", response_model=UserAccessOverviewDTO)
def get_current_user_access_overview(
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user_or_dev),
):
    """
    Returns the caller's verified identity, clearance level, effective permissions,
    and accessible project scopes. Never exposes other users' credentials.
    """
    user_id = current_user.get("sub")
    role = current_user.get("role", "EMPLOYEE")
    org_id = current_user.get("org_id", "org-acme")
    username = current_user.get("username", user_id)

    perm_engine = PermissionEvaluationEngine(db)
    user = db.query(UserAccount).filter((UserAccount.id == user_id) | (UserAccount.username == user_id)).first()

    effective_perms: List[str] = []
    clearance = "INTERNAL"
    accessible_prjs: List[str] = []

    if user:
        effective_perms = list(perm_engine.get_effective_permissions(user))
        allowed_classes = perm_engine.get_accessible_classifications(user.role)
        clearance = allowed_classes[-1] if allowed_classes else "INTERNAL"

        if user.employee_id:
            mems = db.query(ProjectMembership).filter(ProjectMembership.employee_id == user.employee_id).all()
            accessible_prjs = [m.project_id for m in mems]
    else:
        allowed_classes = perm_engine.get_accessible_classifications(role)
        clearance = allowed_classes[-1] if allowed_classes else "INTERNAL"
        effective_perms = ["DOCUMENT_READ", "PROJECT_READ", "EVIDENCE_READ", "GRAPH_READ", "CHAT_ACCESS"]

    if role.upper() in ["ADMIN", "EXECUTIVE"]:
        all_prjs = db.query(Project.id).all()
        accessible_prjs = [p[0] for p in all_prjs]

    return UserAccessOverviewDTO(
        user_id=user_id,
        username=username,
        organization_id=org_id,
        department=current_user.get("department"),
        role=role,
        clearance_level=clearance,
        effective_permissions=effective_perms,
        accessible_projects=accessible_prjs,
        is_admin=role.upper() == "ADMIN",
    )


@router.post("/evaluate", response_model=EvaluateAccessResponse)
def evaluate_resource_access(
    payload: EvaluateAccessRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user_or_dev),
):
    """
    Evaluates caller's authorization for a specific resource, returning
    the decision and a concise, safe 'why you can or cannot access this' explanation.
    Supports break-glass emergency authorization with an audited justification.
    """
    perm_engine = PermissionEvaluationEngine(db)
    user_id = current_user.get("sub")
    user = db.query(UserAccount).filter((UserAccount.id == user_id) | (UserAccount.username == user_id)).first()
    if not user:
        # Fallback UserAccount instance for demo or token callers
        user = UserAccount(
            id=user_id or "demo_user",
            username=current_user.get("username", user_id or "demo_user"),
            email=f"{user_id}@acme.corp",
            full_name=current_user.get("username", "Demo User"),
            role=current_user.get("role", "EMPLOYEE"),
            organization_id=current_user.get("org_id", "org-acme-corp"),
            department=current_user.get("department", "Engineering"),
            employee_id=current_user.get("employee_id"),
            is_active=True,
        )

    break_glass = None
    if payload.break_glass_reason and payload.break_glass_reason.strip():
        break_glass = {"reason": payload.break_glass_reason.strip(), "authorized_by": user.id}

    decision = AccessDecision.DENIED
    explanation = "Resource type unsupported."
    is_quarantined = False

    rtype = payload.resource_type.upper()
    if rtype == "DOCUMENT":
        decision, explanation = perm_engine.evaluate_document_access(user, payload.resource_id, break_glass=break_glass)
        pol = db.query(DocumentAccessPolicy).filter(DocumentAccessPolicy.document_id == payload.resource_id).first()
        is_quarantined = bool(pol and pol.is_quarantined)
    elif rtype == "DECISION":
        from backend.app.models.normalization import CanonicalDecision
        dec = db.query(CanonicalDecision).filter(CanonicalDecision.id == payload.resource_id).first()
        if not dec:
            raise HTTPException(status_code=404, detail=f"Decision '{payload.resource_id}' not found.")
        decision, explanation = perm_engine.evaluate_decision_access(user, dec, break_glass=break_glass)
    elif rtype in ["RECORD", "KNOWLEDGE_RECORD"]:
        from backend.app.models.knowledge_store import KnowledgeRecord
        rec = db.query(KnowledgeRecord).filter(KnowledgeRecord.id == payload.resource_id).first()
        if not rec:
            raise HTTPException(status_code=404, detail=f"Knowledge record '{payload.resource_id}' not found.")
        decision, explanation = perm_engine.evaluate_knowledge_record_access(user, rec, break_glass=break_glass)
        is_quarantined = bool(rec.is_quarantined)
    else:
        decision, explanation = perm_engine.evaluate_resource_access(user, project_id=payload.resource_id, break_glass=break_glass)

    user_prjs = []
    if user.employee_id:
        mems = db.query(ProjectMembership).filter(ProjectMembership.employee_id == user.employee_id).all()
        user_prjs = [m.project_id for m in mems]

    allowed_classes = perm_engine.get_accessible_classifications(user.role)
    clearance = allowed_classes[-1] if allowed_classes else "INTERNAL"

    return EvaluateAccessResponse(
        decision=decision.value,
        explanation=explanation,
        user_id=user.id,
        user_role=user.role,
        clearance_level=clearance,
        user_projects=user_prjs,
        is_quarantined=is_quarantined,
    )


@router.get("/users", response_model=List[UserDTO])
def list_users(
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user_or_dev),
):
    """Administrative user directory. Enforces ADMIN or ADMIN_MANAGE permission."""
    role = current_user.get("role", "EMPLOYEE")
    if role.upper() != "ADMIN":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied: Administrative privileges required to manage users.",
        )

    users = db.query(UserAccount).order_by(UserAccount.created_at.asc()).all()
    perm_engine = PermissionEvaluationEngine(db)
    result = []
    for u in users:
        eff = list(perm_engine.get_effective_permissions(u))
        result.append(
            UserDTO(
                id=u.id,
                username=u.username,
                email=u.email,
                full_name=u.full_name,
                organization_id=u.organization_id,
                department=u.department,
                employee_id=u.employee_id,
                role=u.role,
                is_active=u.is_active,
                custom_permissions=u.custom_permissions or [],
                denied_permissions=u.denied_permissions or [],
                effective_permissions=eff,
                created_at=u.created_at,
            )
        )
    return result


@router.put("/users/{target_user_id}/role", response_model=UserDTO)
def update_user_role(
    target_user_id: str,
    payload: UpdateUserRoleRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user_or_dev),
):
    """Modifies a user's role and logs an immutable security audit event."""
    role = current_user.get("role", "EMPLOYEE")
    if role.upper() != "ADMIN":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied: Only administrators may change user roles.",
        )

    user = db.query(UserAccount).filter(UserAccount.id == target_user_id).first()
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")

    old_role = user.role
    user.role = payload.role.upper()
    db.commit()

    # Invalidate user cache immediately
    cache_guard.invalidate_user(user.id)

    # Log audit event
    audit_service = SecurityAuditService(db)
    actor = db.query(UserAccount).filter(UserAccount.id == current_user.get("sub")).first()
    audit_service.log_event(
        actor=actor,
        action=SecurityAction.ROLE_CHANGED,
        resource_type="USER_ACCOUNT",
        resource_id=user.id,
        decision=AccessDecision.GRANTED,
        reason=payload.reason,
        metadata_json={"old_role": old_role, "new_role": user.role},
    )

    perm_engine = PermissionEvaluationEngine(db)
    eff = list(perm_engine.get_effective_permissions(user))
    return UserDTO(
        id=user.id,
        username=user.username,
        email=user.email,
        full_name=user.full_name,
        organization_id=user.organization_id,
        department=user.department,
        employee_id=user.employee_id,
        role=user.role,
        is_active=user.is_active,
        custom_permissions=user.custom_permissions or [],
        denied_permissions=user.denied_permissions or [],
        effective_permissions=eff,
        created_at=user.created_at,
    )


@router.put("/users/{target_user_id}/permissions", response_model=UserDTO)
def update_user_permissions(
    target_user_id: str,
    payload: UpdateUserPermissionsRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user_or_dev),
):
    """Updates custom grants and explicit denials with strict precedence and audit logging."""
    role = current_user.get("role", "EMPLOYEE")
    if role.upper() != "ADMIN":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied: Only administrators may modify granular permissions.",
        )

    user = db.query(UserAccount).filter(UserAccount.id == target_user_id).first()
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")

    user.custom_permissions = payload.custom_permissions
    user.denied_permissions = payload.denied_permissions
    db.commit()

    # Invalidate user cache immediately
    cache_guard.invalidate_user(user.id)

    audit_service = SecurityAuditService(db)
    actor = db.query(UserAccount).filter(UserAccount.id == current_user.get("sub")).first()
    audit_service.log_event(
        actor=actor,
        action=SecurityAction.PERMISSION_GRANTED if payload.custom_permissions else SecurityAction.PERMISSION_REVOKED,
        resource_type="USER_ACCOUNT",
        resource_id=user.id,
        decision=AccessDecision.GRANTED,
        reason=payload.reason,
        metadata_json={
            "custom_permissions": payload.custom_permissions,
            "denied_permissions": payload.denied_permissions,
        },
    )

    perm_engine = PermissionEvaluationEngine(db)
    eff = list(perm_engine.get_effective_permissions(user))
    return UserDTO(
        id=user.id,
        username=user.username,
        email=user.email,
        full_name=user.full_name,
        organization_id=user.organization_id,
        department=user.department,
        employee_id=user.employee_id,
        role=user.role,
        is_active=user.is_active,
        custom_permissions=user.custom_permissions or [],
        denied_permissions=user.denied_permissions or [],
        effective_permissions=eff,
        created_at=user.created_at,
    )


@router.get("/audit-logs", response_model=List[SecurityAuditLogDTO])
def list_security_audit_logs(
    actor_user_id: Optional[str] = Query(None),
    action: Optional[str] = Query(None),
    resource_type: Optional[str] = Query(None),
    decision: Optional[str] = Query(None),
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user_or_dev),
):
    """
    Returns immutable security audit logs for the caller's organization.
    Requires AUDITOR, ADMIN, or elevated clearance.
    """
    role = current_user.get("role", "EMPLOYEE")
    if role.upper() not in ["ADMIN", "AUDITOR", "EXECUTIVE", "SECURITY_OFFICER", "DEVELOPER"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied: Security audit logs can only be inspected by authorized security personnel and auditors.",
        )

    org_id = current_user.get("org_id", "org-acme")
    audit_service = SecurityAuditService(db)
    logs = audit_service.query_logs(
        organization_id=org_id,
        actor_user_id=actor_user_id,
        action=action,
        resource_type=resource_type,
        decision=decision,
        limit=limit,
        offset=offset,
    )
    return [SecurityAuditLogDTO.model_validate(l) for l in logs]


@router.post("/seed-demo-scenario")
def seed_feature_04_demonstration_scenario(
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user_or_dev),
):
    """
    Seeds the Section 20 Demonstration Scenario:
    1. User A: alex_exec (Executive, access to Project Alpha and confidential leadership decisions)
    2. User B: bob_emp (Employee, member of Project Alpha, NO access to confidential decisions)
    3. Project Alpha (prj-alpha): ordinary project status report (INTERNAL)
    4. Confidential leadership decision (CONFIDENTIAL, referencing prj-alpha)
    5. Restricted document describing the decision
    6. Graph relationship connecting Project Alpha to confidential decision
    """
    auth_service = AuthenticationService(db)
    users = auth_service.seed_initial_users()
    user_a = users["alex_exec"]
    user_b = users["bob_emp"]

    # 1. Project Alpha
    prj_alpha = db.query(Project).filter(Project.id == "prj-alpha").first()
    if not prj_alpha:
        prj_alpha = Project(
            id="prj-alpha",
            project_code="PRJ-ALPHA",
            canonical_name="Project Alpha NextGen Platform",
            description="Next generation organizational cloud platform",
            status="ACTIVE",
        )
        db.add(prj_alpha)
        db.commit()

    # Add Bob as member of Project Alpha
    if user_b.employee_id:
        existing_mem = db.query(ProjectMembership).filter(
            ProjectMembership.employee_id == user_b.employee_id,
            ProjectMembership.project_id == "prj-alpha",
        ).first()
        if not existing_mem:
            mem = ProjectMembership(
                project_id="prj-alpha",
                employee_id=user_b.employee_id,
                role="MEMBER",
            )
            db.add(mem)
            db.commit()

    # 2. Ordinary Project Alpha Status Report (INTERNAL - Accessible to User A & User B)
    doc_ordinary = db.query(Document).filter(Document.id == "doc-alpha-status").first()
    if not doc_ordinary:
        doc_ordinary = Document(
            id="doc-alpha-status",
            source_id="alpha_status_q1.pdf",
            source_type="MANUAL_UPLOAD",
            title="Project Alpha Q1 Status Report",
            original_filename="alpha_status_q1.pdf",
            file_size=4096,
            content_hash="hash-alpha-ordinary-01",
            raw_text="Project Alpha is on schedule. Milestone 2 deliverable completed.",
            cleaned_text="Project Alpha is on schedule. Milestone 2 deliverable completed.",
        )
        db.add(doc_ordinary)
        db.commit()

    # Set Ordinary Document Access Policy (INTERNAL)
    pol_ordinary = db.query(DocumentAccessPolicy).filter(DocumentAccessPolicy.document_id == "doc-alpha-status").first()
    if not pol_ordinary:
        pol_ordinary = DocumentAccessPolicy(
            document_id="doc-alpha-status",
            classification="INTERNAL",
            allowed_projects=["prj-alpha"],
            allowed_roles=["EMPLOYEE", "MANAGER", "EXECUTIVE", "ADMIN"],
            is_quarantined=False,
            policy_source="STANDARD_PROJECT_REPORT",
        )
        db.add(pol_ordinary)
        db.commit()

    # Ordinary Knowledge Record for Project Alpha
    kr_ordinary = db.query(KnowledgeRecord).filter(KnowledgeRecord.id == "kr-alpha-status").first()
    if not kr_ordinary:
        kr_ordinary = KnowledgeRecord(
            id="kr-alpha-status",
            record_type="CLAIM",
            canonical_identifier="claim-alpha-status-on-schedule",
            title="Project Alpha Milestone 2 Completed On Schedule",
            description="Engineering team successfully completed Milestone 2 core architecture on schedule.",
            lifecycle_status="ACTIVE",
            validation_status="SUPPORTED",
            classification="INTERNAL",
            is_quarantined=False,
            source_document_id="doc-alpha-status",
            project_id="prj-alpha",
        )
        db.add(kr_ordinary)
        db.commit()

    # 3. Restricted Document: Confidential Leadership M&A Decision (CONFIDENTIAL - User A only)
    doc_restricted = db.query(Document).filter(Document.id == "doc-alpha-ma-confidential").first()
    if not doc_restricted:
        doc_restricted = Document(
            id="doc-alpha-ma-confidential",
            source_id="alpha_ma_decision.docx",
            source_type="MANUAL_UPLOAD",
            title="Confidential Leadership Decision: Project Alpha Strategic Acquisition",
            original_filename="alpha_ma_decision.docx",
            file_size=8192,
            content_hash="hash-alpha-confidential-02",
            raw_text="CONFIDENTIAL: Leadership Committee approved $15M acquisition of CloudMesh to merge into Project Alpha.",
            cleaned_text="CONFIDENTIAL: Leadership Committee approved $15M acquisition of CloudMesh to merge into Project Alpha.",
        )
        db.add(doc_restricted)
        db.commit()

    # Set Restricted Document Access Policy (CONFIDENTIAL, EXECUTIVE & ADMIN only)
    pol_restricted = db.query(DocumentAccessPolicy).filter(DocumentAccessPolicy.document_id == "doc-alpha-ma-confidential").first()
    if not pol_restricted:
        pol_restricted = DocumentAccessPolicy(
            document_id="doc-alpha-ma-confidential",
            classification="CONFIDENTIAL",
            allowed_roles=["EXECUTIVE", "ADMIN"],
            allowed_departments=["Executive Leadership"],
            is_quarantined=False,
            policy_source="LEADERSHIP_BOARD_POLICY",
        )
        db.add(pol_restricted)
        db.commit()

    # Restricted Knowledge Record (CONFIDENTIAL)
    kr_confidential = db.query(KnowledgeRecord).filter(KnowledgeRecord.id == "kr-alpha-confidential-decision").first()
    if not kr_confidential:
        kr_confidential = KnowledgeRecord(
            id="kr-alpha-confidential-decision",
            record_type="DECISION",
            canonical_identifier="dec-alpha-confidential-acquisition",
            title="Confidential Acquisition of CloudMesh for Project Alpha ($15M)",
            description="Executive leadership committee approved $15,000,000 acquisition to expand Project Alpha core network infrastructure.",
            lifecycle_status="ACTIVE",
            validation_status="SUPPORTED",
            classification="CONFIDENTIAL",
            is_quarantined=False,
            source_document_id="doc-alpha-ma-confidential",
            project_id="prj-alpha",
        )
        db.add(kr_confidential)
        db.commit()

    # 4. Graph Relationship connecting Project Alpha Ordinary node to Confidential Decision
    rel = db.query(KnowledgeRelationship).filter(
        KnowledgeRelationship.source_record_id == "kr-alpha-status",
        KnowledgeRelationship.target_record_id == "kr-alpha-confidential-decision",
    ).first()
    if not rel:
        rel = KnowledgeRelationship(
            source_record_id="kr-alpha-status",
            source_node_type="CLAIM",
            target_record_id="kr-alpha-confidential-decision",
            target_node_type="DECISION",
            relationship_type="INFLUENCED_BY_STRATEGIC_DECISION",
            confidence=1.0,
        )
        db.add(rel)
        db.commit()

    # Generate JWT access tokens for testing
    token_a = auth_service.create_access_token(user_a)
    token_b = auth_service.create_access_token(user_b)

    return {
        "status": "DEMO_SCENARIO_SEEDED",
        "user_a_executive": {
            "username": user_a.username,
            "role": user_a.role,
            "clearance": "CONFIDENTIAL/RESTRICTED",
            "token": token_a,
        },
        "user_b_employee": {
            "username": user_b.username,
            "role": user_b.role,
            "clearance": "INTERNAL",
            "token": token_b,
        },
        "records": {
            "ordinary_project_record": "kr-alpha-status (INTERNAL)",
            "confidential_decision_record": "kr-alpha-confidential-decision (CONFIDENTIAL)",
            "graph_edge": "kr-alpha-status -> kr-alpha-confidential-decision",
        },
    }
