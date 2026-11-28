import fitz  # PyMuPDF
from typing import Optional, Dict, Any
from backend.app.core.exceptions import CorruptedFileError
from backend.app.ingestion.schemas import (
    RawExtractedDocument,
    DocumentPage,
    DocumentSection,
)


class PDFParser:
    """
    Production-grade PDF Parser using PyMuPDF.
    - Preserves exact page numbers
    - Extracts embedded metadata (title, author, creation date)
    - Detects scanned PDFs (empty text with images)
    - OCR-ready extension hook
    """

    def parse(self, content: bytes, filename: str = "document.pdf") -> RawExtractedDocument:
        if not content.startswith(b"%PDF-"):
            raise CorruptedFileError(f"File '{filename}' does not have a valid PDF header.")

        try:
            doc = fitz.open(stream=content, filetype="pdf")
            if not doc.is_pdf or len(doc) == 0:
                raise CorruptedFileError(f"File '{filename}' is empty or not a valid PDF.")
        except Exception as e:
            if isinstance(e, CorruptedFileError):
                raise
            raise CorruptedFileError(f"Failed to open PDF '{filename}': {str(e)}")

        page_records = []
        full_text_parts = []
        total_images = 0
        total_text_len = 0

        # Extract document metadata
        meta = doc.metadata or {}
        extracted_metadata: Dict[str, Any] = {
            "title": meta.get("title") or filename,
            "author": meta.get("author"),
            "subject": meta.get("subject"),
            "keywords": meta.get("keywords"),
            "creator": meta.get("creator"),
            "producer": meta.get("producer"),
            "creation_date": meta.get("creationDate"),
            "mod_date": meta.get("modDate"),
            "page_count": len(doc),
            "format": "PDF",
        }

        for page_num in range(len(doc)):
            page = doc[page_num]
            page_text = page.get_text("text") or ""
            images = page.get_images()
            img_count = len(images)
            total_images += img_count
            total_text_len += len(page_text.strip())

            page_records.append(
                DocumentPage(
                    page_number=page_num + 1,
                    text=page_text,
                    metadata={"image_count": img_count},
                )
            )
            full_text_parts.append(f"--- Page {page_num + 1} ---\n{page_text}")

        # Scanned PDF detection: zero or negligible text but contains images
        is_scanned = total_text_len < 50 and total_images > 0
        is_ocr_needed = is_scanned or (total_text_len == 0 and len(doc) > 0)

        # Fallback or OCR-ready interface hook
        if is_ocr_needed:
            extracted_metadata["ocr_notice"] = "Scanned document or non-extractable text detected. Ready for OCR processing."

        raw_text = "\n\n".join(full_text_parts)

        return RawExtractedDocument(
            raw_text=raw_text,
            pages=page_records,
            sections=[],
            tables=[],
            extracted_metadata=extracted_metadata,
            has_scanned_images=total_images > 0,
            is_ocr_needed=is_ocr_needed,
        )


pdf_parser = PDFParser()
