from typing import Dict, Any, Optional
from backend.app.models.document import Document


class MetadataResolver:
    """
    Metadata Resolver.
    Standardizes and enriches raw document metadata for Layer 2 context processing.
    """

    def resolve_document_metadata(self, document: Document) -> Dict[str, Any]:
        meta = document.metadata_json or {}
        source_meta = meta.get("source_metadata", {})
        sys_meta = meta.get("system_metadata", {})
        fs_meta = meta.get("filesystem_metadata", {})

        return {
            "title": document.title,
            "source_id": document.source_id,
            "source_type": document.source_type,
            "content_hash": document.content_hash,
            "version_number": document.version_number,
            "file_size_bytes": document.file_size,
            "mime_type": document.mime_type,
            "original_filename": document.original_filename,
            "page_count": source_meta.get("page_count"),
            "author": source_meta.get("author"),
            "owner": source_meta.get("owner"),
            "project_id": source_meta.get("project_id"),
            "created_at": document.created_at.isoformat() if document.created_at else None,
            "recorded_at": document.recorded_at.isoformat() if document.recorded_at else None,
            "parser_version": sys_meta.get("parser_version"),
            "extra_attributes": source_meta.get("extra_attributes", {}),
        }


metadata_resolver = MetadataResolver()
