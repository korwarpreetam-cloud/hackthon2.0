import os
import re
from typing import Optional, Tuple
from dataclasses import dataclass
from backend.app.core.config import settings
from backend.app.core.exceptions import (
    FileValidationError,
    FileSizeLimitError,
    UnsupportedFormatError,
    CorruptedFileError,
)
from backend.app.ingestion.schemas import SourceType


@dataclass
class ValidatedFile:
    filename: str
    extension: str
    source_type: SourceType
    mime_type: str
    size: int
    content: bytes


# Magic number checks for file types
MAGIC_SIGNATURES = {
    b"%PDF-": (SourceType.PDF, "application/pdf"),
    b"PK\x03\x04": (SourceType.DOCX, "application/vnd.openxmlformats-officedocument.wordprocessingml.document"),
}

MIME_TO_SOURCE_TYPE = {
    "application/pdf": SourceType.PDF,
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": SourceType.DOCX,
    "application/msword": SourceType.DOCX,
    "text/csv": SourceType.CSV,
    "text/plain": SourceType.TXT,
    "text/markdown": SourceType.TXT,
    "application/json": SourceType.MESSAGE,
}

EXT_TO_SOURCE_TYPE = {
    "pdf": SourceType.PDF,
    "docx": SourceType.DOCX,
    "doc": SourceType.DOCX,
    "csv": SourceType.CSV,
    "txt": SourceType.TXT,
    "text": SourceType.TXT,
    "md": SourceType.TXT,
    "json": SourceType.MESSAGE,
    "log": SourceType.TXT,
}


def sanitize_filename(filename: str) -> str:
    """
    Sanitize filename to prevent directory traversal and remove unsafe chars.
    """
    if not filename:
        return "untitled_document"
    # Take basename
    base = os.path.basename(filename)
    # Strip dangerous characters
    clean = re.sub(r'[^a-zA-Z0-9_.\-\(\)\s]', '_', base)
    clean = clean.strip()
    return clean or "untitled_document"


def detect_encoding(content: bytes) -> str:
    """
    Detect text encoding from common candidates.
    """
    # Check UTF-8 BOM
    if content.startswith(b'\xef\xbb\xbf'):
        return "utf-8-sig"
    # Check UTF-16 BOM
    if content.startswith(b'\xff\xfe') or content.startswith(b'\xfe\xff'):
        return "utf-16"
    
    # Try standard decodings
    for enc in ["utf-8", "latin-1", "cp1252", "ascii"]:
        try:
            content.decode(enc)
            return enc
        except UnicodeDecodeError:
            continue
    return "latin-1"  # Fallback that won't raise


def validate_file(
    content: bytes,
    filename: str,
    content_type: Optional[str] = None,
    max_size: Optional[int] = None,
) -> ValidatedFile:
    """
    Validate uploaded file content, size, extension, and format.
    Never trusts the file extension alone.
    """
    if not content or len(content) == 0:
        raise FileValidationError(f"File '{filename}' is empty (0 bytes).")

    limit = max_size or settings.MAX_FILE_SIZE_BYTES
    size = len(content)
    if size > limit:
        raise FileSizeLimitError(
            f"File '{filename}' exceeds maximum allowed size of {limit / (1024 * 1024):.1f}MB (got {size / (1024 * 1024):.1f}MB)."
        )

    clean_filename = sanitize_filename(filename)
    parts = clean_filename.rsplit(".", 1)
    extension = parts[1].lower() if len(parts) > 1 else ""

    if not extension:
        raise UnsupportedFormatError(f"File '{clean_filename}' has no extension.")

    if extension not in settings.ALLOWED_EXTENSIONS:
        raise UnsupportedFormatError(
            f"File extension '.{extension}' is not supported. Allowed extensions: {', '.join(settings.ALLOWED_EXTENSIONS)}"
        )

    # Determine source type and mime type
    detected_source_type: Optional[SourceType] = None
    detected_mime: str = content_type or "application/octet-stream"

    # Check magic signatures
    for magic, (st, mime) in MAGIC_SIGNATURES.items():
        if content.startswith(magic):
            detected_source_type = st
            detected_mime = mime
            break

    # If magic header didn't match, check extension-based mapping
    if not detected_source_type:
        if extension in EXT_TO_SOURCE_TYPE:
            detected_source_type = EXT_TO_SOURCE_TYPE[extension]
            if extension == "csv":
                detected_mime = "text/csv"
            elif extension in ["txt", "md", "log"]:
                detected_mime = "text/plain"
            elif extension == "json":
                detected_mime = "application/json"

    if not detected_source_type:
        raise UnsupportedFormatError(f"Unable to determine supported document format for '{clean_filename}'.")

    # Extension vs Content mismatch validation
    if extension == "pdf" and not content.startswith(b"%PDF-"):
        raise CorruptedFileError(f"File '{clean_filename}' has .pdf extension but lacks a valid PDF header.")

    if extension == "docx" and not content.startswith(b"PK\x03\x04"):
        raise CorruptedFileError(f"File '{clean_filename}' has .docx extension but is not a valid zip/docx archive.")

    return ValidatedFile(
        filename=clean_filename,
        extension=extension,
        source_type=detected_source_type,
        mime_type=detected_mime,
        size=size,
        content=content,
    )
