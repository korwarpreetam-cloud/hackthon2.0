from dataclasses import dataclass
from typing import Optional, List
from sqlalchemy.orm import Session
from backend.app.models.document import Document


@dataclass
class VersionResolution:
    is_exact_duplicate: bool
    is_new_version: bool
    is_initial_version: bool
    next_version_number: int
    parent_document_id: Optional[str]
    existing_document: Optional[Document]


class DocumentVersioningManager:
    """
    Manages document identity, duplicate detection, and version lineage.
    Ensures:
    - Exact duplicate uploads are identified by content hash
    - Multiple versions of the same logical source_id are tracked linearly or hierarchically
    - Historical versions are preserved without mutation
    - No automatic approval or supersede inference
    """

    def resolve_version(
        self,
        db: Session,
        source_id: str,
        content_hash: str,
        explicit_version: Optional[int] = None,
    ) -> VersionResolution:
        # 1. Check for exact duplicate under this source_id
        exact_doc = (
            db.query(Document)
            .filter(
                Document.source_id == source_id,
                Document.content_hash == content_hash,
                Document.is_archived.is_(False),
            )
            .first()
        )

        if exact_doc:
            return VersionResolution(
                is_exact_duplicate=True,
                is_new_version=False,
                is_initial_version=False,
                next_version_number=exact_doc.version_number,
                parent_document_id=exact_doc.parent_document_id,
                existing_document=exact_doc,
            )

        # Also check if same content_hash exists under another source_id (optional global deduplication hint)
        # Note: user might have same content with different source_id; we check source_id lineage primarily
        existing_versions: List[Document] = (
            db.query(Document)
            .filter(
                Document.source_id == source_id,
                Document.is_archived.is_(False),
            )
            .order_by(Document.version_number.desc())
            .all()
        )

        if not existing_versions:
            # First time seeing this source_id
            return VersionResolution(
                is_exact_duplicate=False,
                is_new_version=False,
                is_initial_version=True,
                next_version_number=explicit_version or 1,
                parent_document_id=None,
                existing_document=None,
            )

        # Previous version exists, and content is different => New Version
        latest_version = existing_versions[0]
        next_ver = (
            explicit_version
            if explicit_version and explicit_version > latest_version.version_number
            else latest_version.version_number + 1
        )

        return VersionResolution(
            is_exact_duplicate=False,
            is_new_version=True,
            is_initial_version=False,
            next_version_number=next_ver,
            parent_document_id=latest_version.id,
            existing_document=latest_version,
        )


versioning_manager = DocumentVersioningManager()
