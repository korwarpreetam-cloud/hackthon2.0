import os
import uuid
import logging
from datetime import datetime, timezone
from typing import Optional, List, Dict, Any, Tuple
from sqlalchemy.orm import Session
from sqlalchemy import desc

from backend.app.core.config import settings
from backend.app.core.exceptions import (
    IngestionError,
    FileValidationError,
    DocumentDuplicateError,
)
from backend.app.models.document import Document, DocumentChunk
from backend.app.ingestion.schemas import (
    SourceType,
    ProcessingStatus,
    Layer2DocumentOutput,
    Layer2ChunkOutput,
    DocumentMetadataResponse,
    DocumentChunkResponse,
    DocumentVersionResponse,
    DocumentStatusResponse,
)
from backend.app.ingestion.validator import validate_file, ValidatedFile
from backend.app.ingestion.parser import document_parser
from backend.app.ingestion.cleaner import clean_text
from backend.app.ingestion.chunker import chunker
from backend.app.ingestion.metadata import metadata_extractor, compute_sha256
from backend.app.ingestion.versioning import versioning_manager

logger = logging.getLogger("ingestion.service")


class DocumentService:
    """
    Core Document Ingestion Service for Layer 1.
    Orchestrates the entire document understanding pipeline:
    Validation -> Parsing -> Cleaning -> Chunking -> Metadata -> Versioning -> Persistence.
    Yields standardized output for Layer 2: Context Preparation.
    """

    def _save_file_to_storage(self, content: bytes, filename: str, content_hash: str) -> str:
        """
        Save file to configured storage directory or Supabase Storage.
        Returns the persistent reference path.
        """
        storage_dir = settings.STORAGE_LOCAL_DIR
        os.makedirs(storage_dir, exist_ok=True)
        # Store using content_hash to prevent filename collisions and duplicate storage
        _, ext = os.path.splitext(filename)
        storage_filename = f"{content_hash}{ext}"
        storage_path = os.path.join(storage_dir, storage_filename)
        
        if not os.path.exists(storage_path):
            # Write atomically: concurrent ingestion of the same content must not
            # expose a partially written source file to readers.
            temp_path = f"{storage_path}.{uuid.uuid4().hex}.tmp"
            with open(temp_path, "xb") as f:
                f.write(content)
                f.flush()
                os.fsync(f.fileno())
            try:
                os.replace(temp_path, storage_path)
            finally:
                if os.path.exists(temp_path):
                    os.unlink(temp_path)
                
        return storage_path

    def ingest_document(
        self,
        db: Session,
        content: bytes,
        filename: str,
        source_id: str,
        content_type: Optional[str] = None,
        source_type: Optional[SourceType] = None,
        title: Optional[str] = None,
        owner: Optional[str] = None,
        project_id: Optional[str] = None,
        version_number: Optional[int] = None,
        recorded_at: Optional[datetime] = None,
        allow_duplicate_return: bool = True,
        storage_dir: Optional[str] = None,
        classification: Optional[str] = "INTERNAL",
        uploader_id: Optional[str] = None,
        organization_id: Optional[str] = "org-acme",
    ) -> Layer2DocumentOutput:
        """
        Ingest, understand, chunk, and persist an organizational record.
        """
        start_time = datetime.now(timezone.utc)
        logger.info(f"Starting ingestion for file='{filename}', source_id='{source_id}'")

        # 1. Validation
        validated: ValidatedFile = validate_file(
            content=content,
            filename=filename,
            content_type=content_type,
        )
        resolved_source_type = source_type or validated.source_type
        content_hash = compute_sha256(validated.content)

        # 2. Version and Duplicate Resolution
        resolution = versioning_manager.resolve_version(
            db=db,
            source_id=source_id,
            content_hash=content_hash,
            explicit_version=version_number,
        )

        if resolution.is_exact_duplicate:
            logger.info(f"Exact duplicate detected for source_id='{source_id}', hash='{content_hash}'")
            if not allow_duplicate_return:
                raise DocumentDuplicateError(
                    f"Document with identical content already ingested for source_id '{source_id}' (document_id: {resolution.existing_document.id})."
                )
            return self.get_layer2_output(db, resolution.existing_document.id)

        doc_id = str(uuid.uuid4())
        current_status = ProcessingStatus.VALIDATING

        try:
            # 3. Parsing
            current_status = ProcessingStatus.PARSING
            raw_doc = document_parser.parse(
                content=validated.content,
                source_type=resolved_source_type,
                filename=validated.filename,
            )

            # 4. Text Cleaning
            current_status = ProcessingStatus.CLEANING
            cleaned_text = clean_text(raw_doc.raw_text)

            # 5. Metadata Extraction
            meta_dict = metadata_extractor.extract(
                content=validated.content,
                filename=validated.filename,
                extension=validated.extension,
                mime_type=validated.mime_type,
                source_type=resolved_source_type,
                source_id=source_id,
                raw_doc=raw_doc,
                supplied_title=title,
                owner=owner,
                project_id=project_id,
                version_number=resolution.next_version_number,
                recorded_at=recorded_at,
            )
            cls_upper = (classification or "INTERNAL").upper()
            meta_dict["classification"] = cls_upper
            meta_dict["organization_id"] = organization_id or "org-acme"
            if uploader_id:
                meta_dict["uploader_id"] = uploader_id
            if project_id:
                meta_dict.setdefault("source_metadata", {})["project_id"] = project_id

            # 6. Intelligent Chunking
            current_status = ProcessingStatus.CHUNKING
            chunk_creates = chunker.chunk_document(
                cleaned_text=cleaned_text,
                document_id=doc_id,
                source_id=source_id,
                raw_doc=raw_doc,
                extra_metadata={
                    "source_id": source_id,
                    "source_type": resolved_source_type.value,
                    "title": meta_dict["title"],
                    "version_number": resolution.next_version_number,
                },
            )

            # 7. Persistence (in transaction)
            current_status = ProcessingStatus.PERSISTING
            storage_path = self._save_file_to_storage(
                content=validated.content,
                filename=validated.filename,
                content_hash=content_hash,
            )

            final_status = ProcessingStatus.COMPLETED.value
            if raw_doc.is_ocr_needed:
                # Strip page markers to check if any real text was extracted
                non_marker = cleaned_text.replace("--- Page", "").strip()
                if len(non_marker) < 30:
                    final_status = ProcessingStatus.OCR_REQUIRED.value
                else:
                    final_status = ProcessingStatus.PARTIAL.value

            db_doc = Document(
                id=doc_id,
                source_id=source_id,
                source_type=resolved_source_type.value,
                title=meta_dict["title"],
                original_filename=validated.filename,
                mime_type=validated.mime_type,
                file_size=validated.size,
                content_hash=content_hash,
                version_number=resolution.next_version_number,
                parent_document_id=resolution.parent_document_id,
                raw_text=raw_doc.raw_text,
                cleaned_text=cleaned_text,
                metadata_json=meta_dict,
                recorded_at=recorded_at,
                processing_status=final_status,
                file_storage_path=storage_path,
            )
            db.add(db_doc)
            db.flush()

            # Add chunks
            for chk in chunk_creates:
                db_chunk = DocumentChunk(
                    id=chk.chunk_id or str(uuid.uuid4()),
                    document_id=doc_id,
                    source_id=source_id,
                    chunk_index=chk.chunk_index,
                    text=chk.text,
                    section_title=chk.section_title,
                    page_number=chk.page_number,
                    start_position=chk.start_position,
                    end_position=chk.end_position,
                    token_count=chk.token_count,
                    metadata_json=chk.metadata,
                )
                db.add(db_chunk)

            # Persist DocumentAccessPolicy for RBAC/ABAC enforcement
            from backend.app.models.context import DocumentAccessPolicy, DocumentOwnership
            allowed_roles = ["EMPLOYEE", "DEVELOPER", "TECH_LEAD", "LEAD", "PRODUCT_MANAGER", "ADMIN", "EXECUTIVE"]
            if cls_upper == "CONFIDENTIAL":
                allowed_roles = ["TECH_LEAD", "LEAD", "PRODUCT_MANAGER", "ADMIN", "EXECUTIVE", "SENIOR_ANALYST"]
            elif cls_upper == "RESTRICTED":
                allowed_roles = ["TECH_LEAD", "LEAD", "ADMIN", "EXECUTIVE"]

            pol = DocumentAccessPolicy(
                document_id=doc_id,
                classification=cls_upper,
                allowed_projects=[project_id] if project_id else [],
                allowed_roles=allowed_roles,
                allowed_users=[uploader_id] if uploader_id else [],
                is_quarantined=False,
                policy_source="INGESTION_UPLOAD",
            )
            db.add(pol)

            if uploader_id:
                ownership = DocumentOwnership(
                    document_id=doc_id,
                    ownership_role="UPLOADER",
                    person_id=uploader_id,
                    resolution_status="RESOLVED",
                    confidence=1.0,
                )
                db.add(ownership)

            db.commit()
            db.refresh(db_doc)

            duration = (datetime.now(timezone.utc) - start_time).total_seconds()
            logger.info(f"Successfully ingested document '{doc_id}' in {duration:.2f}s with {len(chunk_creates)} chunks.")

            return self.get_layer2_output(db, doc_id)

        except Exception as e:
            db.rollback()
            logger.error(f"Failed ingestion for source_id='{source_id}' at stage '{current_status}': {str(e)}", exc_info=True)
            if isinstance(e, IngestionError):
                raise
            raise IngestionError(f"Document ingestion failed at stage '{current_status}': {str(e)}")

    def get_layer2_output(self, db: Session, document_id: str) -> Layer2DocumentOutput:
        """
        Generate standardized output contract for Layer 2.
        """
        doc = db.query(Document).filter(Document.id == document_id).first()
        if not doc:
            raise IngestionError(f"Document '{document_id}' not found.")

        chunks = (
            db.query(DocumentChunk)
            .filter(DocumentChunk.document_id == document_id)
            .order_by(DocumentChunk.chunk_index)
            .all()
        )

        layer2_chunks = [
            Layer2ChunkOutput(
                chunk_id=c.id,
                chunk_index=c.chunk_index,
                text=c.text,
                section_title=c.section_title,
                page_number=c.page_number,
                start_position=c.start_position,
                end_position=c.end_position,
                token_count=c.token_count,
                metadata=c.metadata_json or {},
            )
            for c in chunks
        ]

        return Layer2DocumentOutput(
            document_id=doc.id,
            source_id=doc.source_id,
            source_type=doc.source_type,
            title=doc.title,
            version_number=doc.version_number,
            content_hash=doc.content_hash,
            raw_text=doc.raw_text,
            cleaned_text=doc.cleaned_text,
            metadata=doc.metadata_json or {},
            chunks=layer2_chunks,
            processing_status=doc.processing_status,
        )

    def list_documents(
        self,
        db: Session,
        skip: int = 0,
        limit: int = 20,
        source_type: Optional[str] = None,
        source_id: Optional[str] = None,
        include_archived: bool = False,
    ) -> Tuple[List[DocumentMetadataResponse], int]:
        query = db.query(Document)
        if not include_archived:
            query = query.filter(Document.is_archived.is_(False))
        if source_type:
            query = query.filter(Document.source_type == source_type)
        if source_id:
            query = query.filter(Document.source_id == source_id)

        total = query.count()
        docs = query.order_by(desc(Document.created_at)).offset(skip).limit(limit).all()

        results = [
            DocumentMetadataResponse(
                document_id=d.id,
                source_id=d.source_id,
                source_type=d.source_type,
                title=d.title,
                original_filename=d.original_filename,
                mime_type=d.mime_type,
                file_size=d.file_size,
                content_hash=d.content_hash,
                version_number=d.version_number,
                parent_document_id=d.parent_document_id,
                created_at=d.created_at,
                recorded_at=d.recorded_at,
                processing_status=d.processing_status,
                metadata=d.metadata_json or {},
                is_archived=d.is_archived,
            )
            for d in docs
        ]
        return results, total

    def get_document_metadata(self, db: Session, document_id: str) -> DocumentMetadataResponse:
        doc = db.query(Document).filter(Document.id == document_id).first()
        if not doc:
            raise IngestionError(f"Document with ID '{document_id}' not found.")

        return DocumentMetadataResponse(
            document_id=doc.id,
            source_id=doc.source_id,
            source_type=doc.source_type,
            title=doc.title,
            original_filename=doc.original_filename,
            mime_type=doc.mime_type,
            file_size=doc.file_size,
            content_hash=doc.content_hash,
            version_number=doc.version_number,
            parent_document_id=doc.parent_document_id,
            created_at=doc.created_at,
            recorded_at=doc.recorded_at,
            processing_status=doc.processing_status,
            metadata=doc.metadata_json or {},
            is_archived=doc.is_archived,
        )

    def get_document_chunks(self, db: Session, document_id: str) -> List[DocumentChunkResponse]:
        doc = db.query(Document).filter(Document.id == document_id).first()
        if not doc:
            raise IngestionError(f"Document with ID '{document_id}' not found.")

        chunks = (
            db.query(DocumentChunk)
            .filter(DocumentChunk.document_id == document_id)
            .order_by(DocumentChunk.chunk_index)
            .all()
        )

        return [
            DocumentChunkResponse(
                chunk_id=c.id,
                document_id=c.document_id,
                source_id=c.source_id,
                chunk_index=c.chunk_index,
                text=c.text,
                section_title=c.section_title,
                page_number=c.page_number,
                start_position=c.start_position,
                end_position=c.end_position,
                token_count=c.token_count,
                metadata=c.metadata_json or {},
                created_at=c.created_at,
            )
            for c in chunks
        ]

    def get_document_versions(self, db: Session, document_id: str) -> List[DocumentVersionResponse]:
        doc = db.query(Document).filter(Document.id == document_id).first()
        if not doc:
            raise IngestionError(f"Document with ID '{document_id}' not found.")

        # Find all versions with same source_id
        versions = (
            db.query(Document)
            .filter(Document.source_id == doc.source_id)
            .order_by(Document.version_number.asc())
            .all()
        )

        return [
            DocumentVersionResponse(
                document_id=v.id,
                source_id=v.source_id,
                version_number=v.version_number,
                content_hash=v.content_hash,
                title=v.title,
                created_at=v.created_at,
                parent_document_id=v.parent_document_id,
                is_archived=v.is_archived,
            )
            for v in versions
        ]

    def get_processing_status(self, db: Session, document_id: str) -> DocumentStatusResponse:
        doc = db.query(Document).filter(Document.id == document_id).first()
        if not doc:
            raise IngestionError(f"Document with ID '{document_id}' not found.")

        return DocumentStatusResponse(
            document_id=doc.id,
            source_id=doc.source_id,
            processing_status=doc.processing_status,
            error_message=None,
            version_number=doc.version_number,
            updated_at=doc.created_at,
        )

    def soft_delete_document(self, db: Session, document_id: str) -> bool:
        """
        Soft-delete / archive document to preserve historical provenance.
        Never silently destroys historical records.
        """
        doc = db.query(Document).filter(Document.id == document_id).first()
        if not doc:
            raise IngestionError(f"Document with ID '{document_id}' not found.")

        doc.is_archived = True
        doc.processing_status = ProcessingStatus.ARCHIVED.value
        db.commit()
        return True


document_service = DocumentService()
