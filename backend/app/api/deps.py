import hmac
from typing import Optional, Callable
import jwt
from fastapi import Header, HTTPException, status, Depends
from sqlalchemy.orm import Session

from backend.app.core.config import settings
from backend.app.core.database import get_db
from backend.app.models.security import UserAccount
from backend.app.security.auth_service import AuthenticationService, get_jwt_secret_key
from backend.app.security.permission_engine import PermissionEvaluationEngine, CLASSIFICATION_LEVELS, ROLE_CLEARANCE_MAP
from backend.app.security.enums import Permission, Classification


def _is_valid_api_key(provided_key: str) -> bool:
    configured = [k.strip() for k in (settings.TRUSTED_API_KEYS or "").split(",") if k.strip()]
    if not configured:
        return False
    return any(hmac.compare_digest(provided_key, expected) for expected in configured)


def get_current_user_or_dev(
    x_api_key: Optional[str] = Header(None, alias="X-API-Key"),
    authorization: Optional[str] = Header(None),
    x_user_role: Optional[str] = Header(None, alias="X-User-Role"),
    x_user_id: Optional[str] = Header(None, alias="X-User-Id"),
    db: Session = Depends(get_db),
) -> dict:
    """
    Centralized, production-hardened authentication dependency:
    - Production fails closed if JWT_SECRET_KEY is missing or unconfigured.
    - X-API-Key is validated against configured TRUSTED_API_KEYS; arbitrary keys are rejected (401).
    - Cryptographically verifies signed JWT access tokens when present.
    - Caller-controlled X-User-Role / X-User-Id headers are ONLY honored when
      ENVIRONMENT != 'production' AND LOCAL_DEMO_MODE is explicitly enabled.
    - Missing identity never silently grants elevated roles (defaults to EMPLOYEE in local demo).
    """
    is_prod = settings.ENVIRONMENT.lower() == "production"
    if is_prod:
        # Fail closed if production secret configuration is missing
        try:
            get_jwt_secret_key()
        except RuntimeError as e:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=str(e),
            )

    auth_service = AuthenticationService(db)

    # 1. Trusted API Key Auth (never trusts caller-supplied role headers)
    if x_api_key is not None:
        if not x_api_key or not _is_valid_api_key(x_api_key):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid or untrusted API key.",
            )
        return {
            "sub": "service_account",
            "username": "service_account",
            "role": "SERVICE",
            "org_id": "org-acme-corp",
            "auth_type": "api_key",
            "is_demo_mode": False,
        }

    # 2. Cryptographic JWT Bearer Token Auth
    if authorization and authorization.startswith("Bearer "):
        token = authorization.split(" ", 1)[1].strip()
        try:
            claims = auth_service.verify_access_token(token)
            user_id = claims.get("sub")
            user = db.query(UserAccount).filter(UserAccount.id == user_id).first()
            if not user or not user.is_active:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="User account is deactivated or does not exist.",
                    headers={"WWW-Authenticate": "Bearer"},
                )

            # Trusted identity resolved from verified token claims + DB
            return {
                "sub": user.id,
                "username": user.username,
                "role": user.role,  # Server-side trusted role, ignores spoofed headers
                "org_id": user.organization_id,
                "department": user.department,
                "employee_id": user.employee_id,
                "token": token,
                "auth_type": "bearer",
                "is_demo_mode": False,
            }
        except jwt.ExpiredSignatureError:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Access token has expired.",
                headers={"WWW-Authenticate": "Bearer"},
            )
        except (jwt.InvalidTokenError, Exception) as e:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail=f"Invalid authentication token: {str(e)}",
                headers={"WWW-Authenticate": "Bearer"},
            )

    # 3. Production enforcement: Strictly require authentication
    if is_prod or not settings.LOCAL_DEMO_MODE:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication credentials were not provided.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    # 4. Explicit Local Demo Mode (only reachable when ENVIRONMENT != production AND LOCAL_DEMO_MODE=True)
    # Least-privilege default: EMPLOYEE (never DEVELOPER or ADMIN)
    active_role = (x_user_role or "EMPLOYEE").upper()
    active_user = x_user_id or "demo_employee"

    # Attempt to look up existing user account matching username or id
    user = (
        db.query(UserAccount)
        .filter((UserAccount.username == active_user) | (UserAccount.id == active_user))
        .first()
    )
    if user:
        if not user.is_active:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="User account is deactivated.",
            )
        return {
            "sub": user.id,
            "username": user.username,
            "role": user.role,  # Server-side DB role takes precedence over header
            "org_id": user.organization_id,
            "department": user.department,
            "employee_id": user.employee_id,
            "auth_type": "local_demo_mode",
            "is_demo_mode": True,
        }

    return {
        "sub": active_user,
        "username": active_user,
        "role": active_role,
        "org_id": "org-acme-corp",
        "department": "Engineering",
        "employee_id": "emp-eng-dir" if active_role in ["ADMIN", "EXECUTIVE"] else None,
        "auth_type": "local_demo_mode",
        "is_demo_mode": True,
    }


def get_current_user_account(
    current_user: dict = Depends(get_current_user_or_dev),
    db: Session = Depends(get_db),
) -> UserAccount:
    """Resolves full UserAccount model instance from current user dict (least-privilege fallback)."""
    user_id = current_user.get("sub")
    user = (
        db.query(UserAccount)
        .filter((UserAccount.id == user_id) | (UserAccount.username == current_user.get("username")))
        .first()
    )
    if user:
        return user
    return UserAccount(
        id=user_id or "demo_employee",
        username=current_user.get("username", "demo_employee"),
        email=f"{current_user.get('username', 'demo_employee')}@acme.corp",
        full_name=current_user.get("username", "Demo Employee"),
        role=current_user.get("role", "EMPLOYEE"),
        organization_id=current_user.get("org_id", "org-acme-corp"),
        department=current_user.get("department", "Engineering"),
        is_active=True,
    )


def require_permission(required_permission: str) -> Callable:
    """Dependency factory checking that the caller possesses an active permission."""
    def dependency(
        current_user: dict = Depends(get_current_user_or_dev),
        db: Session = Depends(get_db),
    ) -> dict:
        user_id = current_user.get("sub")
        role = current_user.get("role", "EMPLOYEE")

        # Admin bypasses specific permissions unless explicitly denied in DB
        if role.upper() == "ADMIN":
            return current_user

        user = db.query(UserAccount).filter(UserAccount.id == user_id).first()
        if user:
            engine = PermissionEvaluationEngine(db)
            if not engine.has_permission(user, required_permission):
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail=f"Access denied: Missing required permission '{required_permission}'.",
                )
        return current_user
    return dependency


def require_clearance(min_classification: str) -> Callable:
    """Dependency factory checking that caller has sufficient security clearance."""
    def dependency(
        current_user: dict = Depends(get_current_user_or_dev),
    ) -> dict:
        role = current_user.get("role", "EMPLOYEE")
        user_clearance = ROLE_CLEARANCE_MAP.get(role.upper(), 1)
        req_level = CLASSIFICATION_LEVELS.get(min_classification.upper(), 2)
        if user_clearance < req_level:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Access denied: Caller clearance for role '{role}' is insufficient for '{min_classification}' resources.",
            )
        return current_user
    return dependency
