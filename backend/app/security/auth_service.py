import os
import hashlib
import hmac
import base64
import json
from datetime import datetime, timezone, timedelta
from typing import Optional, Dict, Any, Tuple
import jwt
from sqlalchemy.orm import Session

from backend.app.models.security import UserAccount, SecurityAuditLog
from backend.app.security.enums import UserRole, SecurityAction, AccessDecision
from backend.app.core.config import settings


JWT_SECRET_KEY = os.getenv("JWT_SECRET_KEY", "missing-context-super-secret-production-signing-key-2026")
JWT_ALGORITHM = "HS256"
JWT_ISSUER = "missing-context-auth"
JWT_AUDIENCE = "missing-context-app"
TOKEN_EXPIRE_HOURS = 24


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def hash_password(password: str) -> str:
    """PBKDF2 HMAC-SHA256 password hashing with salt."""
    salt = b"missing_context_salt_2026"
    key = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 100000)
    return key.hex()


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verifies a plain password against the stored hex hash."""
    return hmac.compare_digest(hash_password(plain_password), hashed_password)


class AuthenticationService:
    """
    Centralized Authentication and Trusted Identity Service:
    - Issues and verifies cryptographic JWT access tokens.
    - Validates signature, expiration, issuer, and audience.
    - Resolves server-side trusted identities and active statuses.
    - Prevents header-based role spoofing.
    """

    def __init__(self, db: Session):
        self.db = db

    def create_access_token(
        self,
        user: UserAccount,
        expires_delta: Optional[timedelta] = None,
    ) -> str:
        expire = utc_now() + (expires_delta or timedelta(hours=TOKEN_EXPIRE_HOURS))
        payload = {
            "sub": user.id,
            "username": user.username,
            "email": user.email,
            "role": user.role,
            "org_id": user.organization_id,
            "department": user.department,
            "employee_id": user.employee_id,
            "iss": JWT_ISSUER,
            "aud": JWT_AUDIENCE,
            "iat": int(utc_now().timestamp()),
            "exp": int(expire.timestamp()),
        }
        return jwt.encode(payload, JWT_SECRET_KEY, algorithm=JWT_ALGORITHM)

    def verify_access_token(self, token: str) -> Dict[str, Any]:
        """
        Cryptographically validates signed JWT access token.
        Raises jwt.PyJWTError on invalid signature, expiration, or claims.
        """
        return jwt.decode(
            token,
            JWT_SECRET_KEY,
            algorithms=[JWT_ALGORITHM],
            issuer=JWT_ISSUER,
            audience=JWT_AUDIENCE,
        )

    def authenticate_user(
        self,
        username: str,
        password: str,
        ip_address: Optional[str] = None,
    ) -> Tuple[Optional[UserAccount], Optional[str]]:
        user = (
            self.db.query(UserAccount)
            .filter(UserAccount.username == username)
            .first()
        )
        if not user:
            return None, "Invalid username or password"

        if not user.is_active:
            return None, "Account is disabled"

        if not verify_password(password, user.password_hash):
            return None, "Invalid username or password"

        return user, None

    def get_user_by_id(self, user_id: str) -> Optional[UserAccount]:
        return self.db.query(UserAccount).filter(UserAccount.id == user_id).first()

    def get_user_by_username(self, username: str) -> Optional[UserAccount]:
        return self.db.query(UserAccount).filter(UserAccount.username == username).first()

    def seed_initial_users(self) -> Dict[str, UserAccount]:
        """
        Seeds standard baseline users for demonstration and testing:
        - admin_user (ADMIN, org-acme)
        - alex_exec (EXECUTIVE, org-acme, Project Alpha access, high clearance)
        - bob_emp (EMPLOYEE, org-acme, Project Alpha access, internal clearance only)
        - restricted_user (RESTRICTED, org-acme)
        - cross_org_user (EMPLOYEE, org-competitor)
        """
        users_def = [
            {
                "id": "usr-admin-01",
                "username": "admin_user",
                "email": "admin@acme.corp",
                "full_name": "System Administrator",
                "role": UserRole.ADMIN.value,
                "organization_id": "org-acme",
                "department": "Engineering",
                "employee_id": "emp-eng-dir",
            },
            {
                "id": "usr-alex-exec",
                "username": "alex_exec",
                "email": "alex.exec@acme.corp",
                "full_name": "Alex Vance (Executive VP)",
                "role": UserRole.EXECUTIVE.value,
                "organization_id": "org-acme",
                "department": "Executive Leadership",
                "employee_id": "emp-vp-infra",
            },
            {
                "id": "usr-bob-emp",
                "username": "bob_emp",
                "email": "bob.emp@acme.corp",
                "full_name": "Bob Miller (Project Member)",
                "role": UserRole.EMPLOYEE.value,
                "organization_id": "org-acme",
                "department": "Engineering",
                "employee_id": "emp-mgr-alice",
            },
            {
                "id": "usr-restricted-01",
                "username": "restricted_user",
                "email": "restricted@acme.corp",
                "full_name": "Restricted Contractor",
                "role": UserRole.RESTRICTED.value,
                "organization_id": "org-acme",
                "department": "External",
            },
            {
                "id": "usr-cross-org",
                "username": "cross_org_user",
                "email": "spy@competitor.corp",
                "full_name": "External Tenant User",
                "role": UserRole.EMPLOYEE.value,
                "organization_id": "org-competitor",
                "department": "Sales",
            },
        ]

        result: Dict[str, UserAccount] = {}
        for ud in users_def:
            existing = self.db.query(UserAccount).filter(UserAccount.username == ud["username"]).first()
            if not existing:
                u = UserAccount(
                    id=ud["id"],
                    username=ud["username"],
                    email=ud["email"],
                    password_hash=hash_password("MissingContext2026!"),
                    full_name=ud["full_name"],
                    role=ud["role"],
                    organization_id=ud["organization_id"],
                    department=ud.get("department"),
                    employee_id=ud.get("employee_id"),
                    is_active=True,
                    custom_permissions=[],
                    denied_permissions=[],
                    metadata_json={},
                    created_at=utc_now(),
                    updated_at=utc_now(),
                )
                self.db.add(u)
                self.db.commit()
                self.db.refresh(u)
                result[ud["username"]] = u
            else:
                result[ud["username"]] = existing

        return result
