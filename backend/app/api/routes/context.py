import uuid
from typing import List, Optional, Dict, Any
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from backend.app.core.database import get_db
from backend.app.core.exceptions import IngestionError
from backend.app.api.deps import get_current_user_or_dev
from backend.app.models.context import (
    Employee,
    EmployeeAlias,
    Project,
    ProjectAlias,
    ProjectMembership,
    DocumentAccessPolicy,
)
from backend.app.models.document import Document, DocumentChunk
from backend.app.models.normalization import CanonicalDecision
from sqlalchemy import or_
from backend.app.context.schemas import (
    Layer3DocumentOutput,
    EmployeeMentionOutput,
    ProjectMentionOutput,
    RelationshipOutput,
    AccessContextOutput,
    EmployeeResolveRequest,
    ProjectResolveRequest,
    EmployeeCreate,
    EmployeeRead,
    ProjectCreate,
    ProjectRead,
    ClassificationLabel,
)
from backend.app.context.context_service import context_service
from backend.app.context.employee_resolver import employee_resolver
from backend.app.context.project_resolver import project_resolver

router = APIRouter(prefix="/context", tags=["Context Preparation - Layer 2"])


@router.post(
    "/process/{document_id}",
    response_model=Layer3DocumentOutput,
    status_code=status.HTTP_200_OK,
    summary="Process and enrich document context for Layer 3",
)
def process_document_context(
    document_id: str,
    classification: Optional[ClassificationLabel] = Query(None, description="Explicit classification override"),
    db: Session = Depends(get_db),
    auth: dict = Depends(get_current_user_or_dev),
):
    try:
        return context_service.process_document_context(
            db=db,
            document_id=document_id,
            caller_auth=auth,
            explicit_classification=classification,
        )
    except IngestionError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))


@router.get(
    "/documents/{document_id}",
    response_model=Layer3DocumentOutput,
    summary="Retrieve context-enriched document object",
)
def get_context_document(
    document_id: str,
    db: Session = Depends(get_db),
    auth: dict = Depends(get_current_user_or_dev),
):
    try:
        return context_service.get_context_document(db=db, document_id=document_id, caller_auth=auth)
    except IngestionError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))


@router.get(
    "/documents/{document_id}/employees",
    response_model=List[EmployeeMentionOutput],
    summary="Retrieve resolved employee mentions for document",
)
def get_document_employees(
    document_id: str,
    db: Session = Depends(get_db),
    auth: dict = Depends(get_current_user_or_dev),
):
    try:
        return context_service.get_document_employees(db=db, document_id=document_id, caller_auth=auth)
    except IngestionError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))


@router.get(
    "/documents/{document_id}/projects",
    response_model=List[ProjectMentionOutput],
    summary="Retrieve resolved project associations for document",
)
def get_document_projects(
    document_id: str,
    db: Session = Depends(get_db),
    auth: dict = Depends(get_current_user_or_dev),
):
    try:
        return context_service.get_document_projects(db=db, document_id=document_id, caller_auth=auth)
    except IngestionError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))


@router.get(
    "/documents/{document_id}/relationships",
    response_model=List[RelationshipOutput],
    summary="Retrieve verified relationships for document",
)
def get_document_relationships(
    document_id: str,
    db: Session = Depends(get_db),
    auth: dict = Depends(get_current_user_or_dev),
):
    try:
        return context_service.get_document_relationships(db=db, document_id=document_id, caller_auth=auth)
    except IngestionError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))


@router.get(
    "/documents/{document_id}/permissions",
    response_model=AccessContextOutput,
    summary="Retrieve permission context without exposing document content",
)
def get_document_permissions(
    document_id: str,
    db: Session = Depends(get_db),
    auth: dict = Depends(get_current_user_or_dev),
):
    try:
        return context_service.get_document_permissions(db=db, document_id=document_id, caller_auth=auth)
    except IngestionError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))


@router.post(
    "/resolve/employee",
    summary="Ad-hoc employee resolution",
)
def resolve_employee_ad_hoc(
    request: EmployeeResolveRequest,
    db: Session = Depends(get_db),
    auth: dict = Depends(get_current_user_or_dev),
):
    emp, status_res, method, conf, ev = employee_resolver.resolve_single_query(
        db=db,
        query_text=request.query_text,
        context_text=request.document_context,
        department_hint=request.department_hint,
    )
    return {
        "query_text": request.query_text,
        "employee_id": emp.employee_id if emp else None,
        "canonical_name": emp.canonical_name if emp else None,
        "email": emp.email if emp else None,
        "department": emp.department if emp else None,
        "resolution_status": status_res.value,
        "resolution_method": method.value,
        "confidence": conf,
        "evidence": ev,
    }


@router.post(
    "/resolve/project",
    summary="Ad-hoc project resolution",
)
def resolve_project_ad_hoc(
    request: ProjectResolveRequest,
    db: Session = Depends(get_db),
    auth: dict = Depends(get_current_user_or_dev),
):
    prj, status_res, method, conf, ev = project_resolver.resolve_single_query(
        db=db,
        query_text=request.query_text,
        context_text=request.document_context,
        department_hint=request.department_hint,
    )
    return {
        "query_text": request.query_text,
        "project_id": prj.id if prj else None,
        "project_code": prj.project_code if prj else None,
        "canonical_name": prj.canonical_name if prj else None,
        "department": prj.department if prj else None,
        "resolution_status": status_res.value,
        "resolution_method": method.value,
        "confidence": conf,
        "evidence": ev,
    }


@router.get(
    "/status/{document_id}",
    summary="Retrieve context preparation status",
)
def get_context_status(
    document_id: str,
    db: Session = Depends(get_db),
    auth: dict = Depends(get_current_user_or_dev),
):
    return context_service.get_context_status(db=db, document_id=document_id)


# --- Canonical Entity Management Endpoints ---
@router.post(
    "/employees",
    response_model=EmployeeRead,
    status_code=status.HTTP_201_CREATED,
    summary="Register canonical employee",
)
def create_employee(
    emp_in: EmployeeCreate,
    db: Session = Depends(get_db),
    auth: dict = Depends(get_current_user_or_dev),
):
    existing = db.query(Employee).filter(
        (Employee.employee_id == emp_in.employee_id) | (Employee.email == emp_in.email)
    ).first()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Employee with ID '{emp_in.employee_id}' or email '{emp_in.email}' already exists.",
        )

    emp = Employee(
        id=str(uuid.uuid4()),
        employee_id=emp_in.employee_id,
        canonical_name=emp_in.canonical_name,
        email=emp_in.email,
        department=emp_in.department,
        role_title=emp_in.role_title,
        metadata_json=emp_in.metadata_json,
    )
    db.add(emp)
    db.flush()

    for a in emp_in.aliases:
        alias_record = EmployeeAlias(
            id=str(uuid.uuid4()),
            employee_id=emp.id,
            alias=a,
            alias_type="nickname",
        )
        db.add(alias_record)

    db.commit()
    db.refresh(emp)

    return EmployeeRead(
        id=emp.id,
        employee_id=emp.employee_id,
        canonical_name=emp.canonical_name,
        email=emp.email,
        department=emp.department,
        role_title=emp.role_title,
        is_active=emp.is_active,
        created_at=emp.created_at,
        metadata_json=emp.metadata_json,
        aliases=[a.alias for a in emp.aliases],
    )


@router.post(
    "/projects",
    response_model=ProjectRead,
    status_code=status.HTTP_201_CREATED,
    summary="Register canonical project",
)
def create_project(
    prj_in: ProjectCreate,
    db: Session = Depends(get_db),
    auth: dict = Depends(get_current_user_or_dev),
):
    caller_role = (auth.get("role") or "EMPLOYEE").upper()
    if caller_role not in ["ADMIN", "SYSTEM_ADMIN", "SECURITY_ADMIN"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only administrators can create new projects.",
        )

    caller_org = auth.get("organization_id") or "org-acme"
    canonical_name = (prj_in.canonical_name or "").strip()
    project_code = (prj_in.project_code or "").strip().upper()

    if len(canonical_name) < 2:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Project canonical name must be at least 2 characters.",
        )
    if len(project_code) < 2:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Project code must be at least 2 characters.",
        )

    # Check for duplicates within this organization
    all_existing = db.query(Project).filter(
        or_(Project.project_code == project_code, Project.canonical_name.ilike(canonical_name))
    ).all()
    for ex in all_existing:
        ex_org = (ex.metadata_json or {}).get("organization_id", "org-acme")
        if ex_org == caller_org:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Project with code '{project_code}' or name '{canonical_name}' already exists in your organization.",
            )

    meta = dict(prj_in.metadata_json or {})
    # Server-side organization assignment: never trust a client-supplied organization ID
    meta["organization_id"] = caller_org
    meta["created_by_user_id"] = auth.get("sub") or auth.get("id")

    prj = Project(
        id=str(uuid.uuid4()),
        project_code=project_code,
        canonical_name=canonical_name,
        description=prj_in.description,
        department=prj_in.department,
        status=prj_in.status or "ACTIVE",
        metadata_json=meta,
    )
    db.add(prj)
    db.flush()

    for a in prj_in.aliases:
        alias_record = ProjectAlias(
            id=str(uuid.uuid4()),
            project_id=prj.id,
            alias=a,
            alias_type="alias",
        )
        db.add(alias_record)

    # Register initial membership / owner if specified or creator employee exists
    target_lead_id = (
        getattr(prj_in, "lead_employee_id", None)
        or getattr(prj_in, "owner_employee_id", None)
        or auth.get("employee_id")
    )
    lead_name = None
    if target_lead_id:
        emp = db.query(Employee).filter(Employee.id == target_lead_id).first()
        if emp:
            lead_membership = ProjectMembership(
                id=str(uuid.uuid4()),
                project_id=prj.id,
                employee_id=emp.id,
                role="OWNER",
            )
            db.add(lead_membership)
            lead_name = emp.canonical_name

    db.commit()
    db.refresh(prj)

    return ProjectRead(
        id=prj.id,
        project_code=prj.project_code,
        canonical_name=prj.canonical_name,
        name=prj.canonical_name,
        description=prj.description,
        department=prj.department,
        status=prj.status,
        is_active=prj.is_active,
        created_at=prj.created_at,
        metadata_json=prj.metadata_json,
        aliases=[a.alias for a in prj.aliases],
        lead_name=lead_name,
        resource_count=0,
        decision_count=0,
    )


@router.get(
    "/projects",
    response_model=List[ProjectRead],
    summary="List accessible projects",
)
def list_projects(
    db: Session = Depends(get_db),
    auth: dict = Depends(get_current_user_or_dev),
):
    caller_role = (auth.get("role") or "EMPLOYEE").upper()
    caller_org = auth.get("organization_id") or "org-acme"
    emp_id = auth.get("employee_id")

    # Retrieve active projects strictly scoped to caller's organization
    all_projects = db.query(Project).filter(Project.is_active == True).order_by(Project.project_code).all()
    org_projects = [
        p for p in all_projects
        if (p.metadata_json or {}).get("organization_id", "org-acme") == caller_org
    ]

    # Admin access is tenant-wide within their own organization
    if caller_role in ["ADMIN", "SYSTEM_ADMIN", "SECURITY_ADMIN", "EXECUTIVE", "SYSTEM"]:
        accessible = org_projects
    else:
        # Non-admins: check project memberships in this organization
        memberships = db.query(ProjectMembership).filter(ProjectMembership.employee_id == emp_id).all() if emp_id else []
        member_prj_ids = {m.project_id for m in memberships}
        accessible = [
            p for p in org_projects
            if p.id in member_prj_ids or p.project_code in member_prj_ids
        ]

    results = []
    for prj in accessible:
        # Lead lookup
        lead = db.query(ProjectMembership).filter(
            ProjectMembership.project_id == prj.id,
            ProjectMembership.role.in_(["LEAD", "OWNER"])
        ).first()
        lead_name = lead.employee.canonical_name if lead and lead.employee else None

        # Resource count from DocumentAccessPolicy or Document metadata
        matching_doc_ids = set()
        policies = db.query(DocumentAccessPolicy).all()
        for pol in policies:
            allowed = pol.allowed_projects or []
            if prj.id in allowed or prj.project_code in allowed:
                matching_doc_ids.add(pol.document_id)

        docs_by_meta = db.query(Document).filter(Document.is_archived == False).all()
        for d in docs_by_meta:
            src_meta = (d.metadata_json or {}).get("source_metadata", {})
            if src_meta.get("project_id") in [prj.id, prj.project_code]:
                matching_doc_ids.add(d.id)

        # Decision count
        dec_count = db.query(CanonicalDecision).filter(
            or_(CanonicalDecision.project_id == prj.id, CanonicalDecision.project_id == prj.project_code)
        ).count()

        results.append(
            ProjectRead(
                id=prj.id,
                project_code=prj.project_code,
                canonical_name=prj.canonical_name,
                name=prj.canonical_name,
                description=prj.description,
                department=prj.department,
                status=prj.status,
                is_active=prj.is_active,
                created_at=prj.created_at,
                metadata_json=prj.metadata_json,
                aliases=[a.alias for a in prj.aliases],
                lead_name=lead_name,
                resource_count=len(matching_doc_ids),
                decision_count=dec_count,
            )
        )
    return results


@router.get(
    "/projects/{project_id}/documents",
    summary="List resources and documents associated with a project",
)
def get_project_documents(
    project_id: str,
    db: Session = Depends(get_db),
    auth: dict = Depends(get_current_user_or_dev),
):
    from backend.app.models.security import UserAccount
    from backend.app.security.permission_engine import PermissionEvaluationEngine, AccessDecision

    prj = db.query(Project).filter(
        or_(Project.id == project_id, Project.project_code == project_id.upper())
    ).first()
    if not prj:
        raise HTTPException(status_code=404, detail=f"Project '{project_id}' not found.")

    caller_role = (auth.get("role") or "EMPLOYEE").upper()
    caller_org = auth.get("organization_id") or "org-acme"
    prj_org = (prj.metadata_json or {}).get("organization_id", "org-acme")

    # Tenant isolation: non-revealing 404 if project belongs to another tenant
    if caller_org != prj_org and caller_role not in ["SYSTEM"]:
        raise HTTPException(status_code=404, detail=f"Project '{project_id}' not found.")

    emp_id = auth.get("employee_id")
    user_id = auth.get("sub")

    # Scope check: non-admins must be members of the target project
    if caller_role not in ["ADMIN", "SYSTEM_ADMIN", "SECURITY_ADMIN", "EXECUTIVE", "SYSTEM"]:
        membership = db.query(ProjectMembership).filter(
            ProjectMembership.employee_id == emp_id,
            ProjectMembership.project_id.in_([prj.id, prj.project_code]),
        ).first()
        if not membership:
            raise HTTPException(
                status_code=403,
                detail=f"Access denied: You are not a member of project '{prj.canonical_name}'.",
            )

    # Find documents associated with this project
    matching_doc_ids = set()
    policies = db.query(DocumentAccessPolicy).all()
    for pol in policies:
        allowed = pol.allowed_projects or []
        if prj.id in allowed or prj.project_code in allowed:
            matching_doc_ids.add(pol.document_id)

    docs_by_meta = db.query(Document).filter(Document.is_archived == False).all()
    for d in docs_by_meta:
        src_meta = (d.metadata_json or {}).get("source_metadata", {})
        if src_meta.get("project_id") in [prj.id, prj.project_code]:
            matching_doc_ids.add(d.id)

    docs = db.query(Document).filter(Document.id.in_(matching_doc_ids)).order_by(Document.created_at.desc()).all()
    user = db.query(UserAccount).filter((UserAccount.id == user_id) | (UserAccount.username == auth.get("username"))).first()
    perm_engine = PermissionEvaluationEngine(db)

    items = []
    for d in docs:
        pol = db.query(DocumentAccessPolicy).filter(DocumentAccessPolicy.document_id == d.id).first()
        classification = pol.classification if pol else (d.metadata_json or {}).get("classification", "INTERNAL")

        has_access = True
        if user:
            dec, _ = perm_engine.evaluate_document_access(user, d.id)
            has_access = (dec == AccessDecision.GRANTED)

        items.append({
            "id": d.id,
            "source_id": d.source_id,
            "title": d.title,
            "original_filename": d.original_filename,
            "file_name": d.original_filename,
            "source_type": d.source_type,
            "file_format": d.source_type,
            "file_size": d.file_size,
            "file_size_bytes": d.file_size,
            "classification": classification,
            "processing_status": d.processing_status or "PARSED",
            "version_number": d.version_number,
            "chunk_count": len(d.chunks),
            "created_at": d.created_at.isoformat() if d.created_at else None,
            "has_access": has_access,
        })

    return items


@router.get(
    "/projects/{project_id}/decisions",
    summary="List decisions associated with a project",
)
def get_project_decisions(
    project_id: str,
    db: Session = Depends(get_db),
    auth: dict = Depends(get_current_user_or_dev),
):
    from backend.app.decisions.decision_service import DecisionManagementService
    svc = DecisionManagementService(db)
    caller_role = auth.get("role", "INTERNAL_USER")
    return svc.get_project_decisions(project_id=project_id, caller_role=caller_role)

