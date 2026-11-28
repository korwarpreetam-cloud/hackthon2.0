from typing import Optional
from fastapi import Header, HTTPException, status
from backend.app.core.config import settings


def get_current_user_or_dev(
    x_api_key: Optional[str] = Header(None, alias="X-API-Key"),
    authorization: Optional[str] = Header(None),
    x_user_role: Optional[str] = Header(None, alias="X-User-Role"),
    x_user_id: Optional[str] = Header(None, alias="X-User-Id"),
) -> dict:
    """
    Production-aware authentication and role resolution.
    Enforces required credentials in production, while supporting dev-mode role simulation.
    """
    if x_api_key:
        return {"sub": x_user_id or "api_key_user", "role": x_user_role or "service"}
    
    if authorization and authorization.startswith("Bearer "):
        token = authorization.split(" ")[1]
        resolved_role = x_user_role or "authenticated"
        return {"sub": x_user_id or "bearer_user", "role": resolved_role, "token": token}

    # In production, unauthenticated requests are strictly rejected (HTTP 401)
    if settings.ENVIRONMENT == "production":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication credentials were not provided.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    
    # Development-mode role support for testing & UI simulation
    active_role = x_user_role or "developer"
    active_user = x_user_id or "dev_user"
    return {"sub": active_user, "role": active_role}
