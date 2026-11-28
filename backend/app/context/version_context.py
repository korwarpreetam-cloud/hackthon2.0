from typing import Optional, List
from sqlalchemy.orm import Session
from sqlalchemy import desc

from backend.app.models.document import Document
from backend.app.context.schemas import VersionContextOutput


class VersionContextResolver:
    """
    Version Context Resolver.
    Integrates directly with Layer 1's lineage.
    Exposes full version history without assuming the newest version is authoritative.
    """

    def resolve_version_context(self, db: Session, document: Document) -> VersionContextOutput:
        # Find all versions with same source_id
        all_versions: List[Document] = (
            db.query(Document)
            .filter(Document.source_id == document.source_id)
            .order_by(Document.version_number.asc())
            .all()
        )

        total_versions = len(all_versions)
        latest_version_num = max((v.version_number for v in all_versions), default=document.version_number)
        is_latest = document.version_number == latest_version_num

        # Locate previous version record
        previous_version_id = None
        for v in all_versions:
            if v.version_number == document.version_number - 1:
                previous_version_id = v.id
                break

        return VersionContextOutput(
            document_id=document.id,
            source_id=document.source_id,
            version_number=document.version_number,
            parent_document_id=document.parent_document_id,
            content_hash=document.content_hash,
            previous_version_id=previous_version_id or document.parent_document_id,
            total_known_versions=total_versions,
            version_created_at=document.created_at,
            version_recorded_at=document.recorded_at,
            is_latest=is_latest,
        )


version_resolver = VersionContextResolver()
