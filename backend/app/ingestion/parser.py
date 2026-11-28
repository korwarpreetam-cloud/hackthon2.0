from typing import Dict, Any, Union
from backend.app.core.exceptions import UnsupportedFormatError
from backend.app.ingestion.schemas import SourceType, RawExtractedDocument
from backend.app.ingestion.pdf_parser import pdf_parser
from backend.app.ingestion.docx_parser import docx_parser
from backend.app.ingestion.csv_parser import csv_parser
from backend.app.ingestion.text_parser import text_parser
from backend.app.ingestion.message_parser import message_parser
from backend.app.ingestion.meeting_parser import meeting_parser


class DocumentParserRegistry:
    """
    Unified parser dispatcher. Selects and executes the appropriate parser
    based on document SourceType.
    """

    def parse(
        self,
        content: Union[bytes, str, Dict[str, Any]],
        source_type: SourceType,
        filename: str = "document",
    ) -> RawExtractedDocument:
        if source_type == SourceType.PDF:
            if not isinstance(content, bytes):
                raise ValueError("PDF parser requires raw bytes.")
            return pdf_parser.parse(content, filename=filename)

        elif source_type == SourceType.DOCX:
            if not isinstance(content, bytes):
                raise ValueError("DOCX parser requires raw bytes.")
            return docx_parser.parse(content, filename=filename)

        elif source_type == SourceType.CSV:
            if isinstance(content, str):
                content = content.encode("utf-8")
            return csv_parser.parse(content, filename=filename)

        elif source_type == SourceType.TXT:
            if isinstance(content, str):
                content = content.encode("utf-8")
            return text_parser.parse(content, filename=filename)

        elif source_type == SourceType.MESSAGE:
            return message_parser.parse(content, filename=filename)

        elif source_type == SourceType.MEETING:
            return meeting_parser.parse(content, filename=filename)

        elif source_type == SourceType.PROJECT_TICKET:
            # Project tickets can be structured json or text
            if isinstance(content, (dict, list)) or (isinstance(content, (bytes, str)) and (str(content).strip().startswith("{") or str(content).strip().startswith("["))):
                return message_parser.parse(content, filename=filename)
            raw_bytes = content if isinstance(content, bytes) else str(content).encode("utf-8")
            return text_parser.parse(raw_bytes, filename=filename)

        else:
            raise UnsupportedFormatError(f"No parser registered for source type '{source_type}'.")


document_parser = DocumentParserRegistry()
