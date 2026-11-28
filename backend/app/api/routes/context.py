import uuid
from typing import List, Optional, Dict, Any
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from backend.app.core.database import get_db
from backend.app.core.exceptions import IngestionError
from backend.app.api.deps import get_current_user_or_dev
from backend.app.models.context import Employee, EmployeeAlias, Project, ProjectAlias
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
    existing = db.query(Project).filter(
        (Project.project_code == prj_in.project_code) | (Project.canonical_name == prj_in.canonical_name)
    ).first()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Project with code '{prj_in.project_code}' or name '{prj_in.canonical_name}' already exists.",
        )

    prj = Project(
        id=str(uuid.uuid4()),
        project_code=prj_in.project_code,
        canonical_name=prj_in.canonical_name,
        description=prj_in.description,
        department=prj_in.department,
        status=prj_in.status,
        metadata_json=prj_in.metadata_json,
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

    db.commit()
    db.refresh(prj)

    return ProjectRead(
        id=prj.id,
        project_code=prj.project_code,
        canonical_name=prj.canonical_name,
        description=prj.description,
        department=prj.department,
        status=prj.status,
        is_active=prj.is_active,
        created_at=prj.created_at,
        metadata_json=prj.metadata_json,
        aliases=[a.alias for a in prj.aliases],
    )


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

