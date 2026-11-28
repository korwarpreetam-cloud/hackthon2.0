import hashlib
import json
from typing import Dict, Any, Optional
from datetime import datetime, timezone, timedelta


class PermissionAwareCache:
    """
    In-memory and Redis-ready permission-aware cache manager:
    - Generates user-, tenant-, and role-scoped cache keys.
    - Prevents cross-user and cross-tenant cache leakage.
    - Invalidates cache entries on permission or role changes.
    """

    def __init__(self, default_ttl_seconds: int = 300):
        self._store: Dict[str, Dict[str, Any]] = {}
        self.default_ttl = default_ttl_seconds

    def generate_scoped_key(
        self,
        namespace: str,
        user_id: str,
        organization_id: str,
        role: str,
        query_identifier: str,
    ) -> str:
        raw = f"{namespace}:{organization_id}:{user_id}:{role}:{query_identifier}"
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()

    def get(
        self,
        key: str,
        user_id: str,
        organization_id: str,
    ) -> Optional[Any]:
        entry = self._store.get(key)
        if not entry:
            return None

        # Expiration check
        if datetime.now(timezone.utc) > entry["expires_at"]:
            del self._store[key]
            return None

        # Security context verification: ensure matching tenant and user
        if entry["user_id"] != user_id or entry["organization_id"] != organization_id:
            return None

        return entry["data"]

    def set(
        self,
        key: str,
        data: Any,
        user_id: str,
        organization_id: str,
        ttl_seconds: Optional[int] = None,
    ) -> None:
        ttl = ttl_seconds or self.default_ttl
        self._store[key] = {
            "data": data,
            "user_id": user_id,
            "organization_id": organization_id,
            "expires_at": datetime.now(timezone.utc) + timedelta(seconds=ttl),
        }

    def invalidate_user(self, user_id: str) -> int:
        """Purges all cached data for a user following a role or permission change."""
        keys_to_delete = [k for k, v in self._store.items() if v["user_id"] == user_id]
        for k in keys_to_delete:
            del self._store[k]
        return len(keys_to_delete)

    def clear(self) -> None:
        self._store.clear()


# Global shared permission-aware cache instance
cache_guard = PermissionAwareCache()
