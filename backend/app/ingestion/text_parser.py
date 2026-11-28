from typing import Dict, Any, List
from backend.app.core.exceptions import CorruptedFileError
from backend.app.ingestion.validator import detect_encoding
from backend.app.ingestion.schemas import (
    RawExtractedDocument,
    DocumentSection,
)


class TextParser:
    """
    Parser for plain text, Markdown, and log files.
    Detects encoding, preserves paragraphs, and identifies headers.
    """

    def parse(self, content: bytes, filename: str = "document.txt") -> RawExtractedDocument:
        encoding = detect_encoding(content)
        try:
            text = content.decode(encoding)
        except Exception as e:
            raise CorruptedFileError(f"Failed to decode text document '{filename}' with '{encoding}': {str(e)}")

        lines = text.split("\n")
        sections: List[DocumentSection] = []
        current_title = "Document Content"
        current_lines: List[str] = []

        for line in lines:
            stripped = line.strip()
            if stripped.startswith("#"):
                if current_lines and "\n".join(current_lines).strip():
                    sections.append(
                        DocumentSection(
                            title=current_title,
                            level=1,
                            text="\n".join(current_lines).strip(),
                        )
                    )
                    current_lines = []
                current_title = stripped.lstrip("#").strip()
            else:
                current_lines.append(line)

        if current_lines and "\n".join(current_lines).strip():
            sections.append(
                DocumentSection(
                    title=current_title,
                    level=1,
                    text="\n".join(current_lines).strip(),
                )
            )

        paragraphs = [p.strip() for p in text.split("\n\n") if p.strip()]

        extracted_metadata: Dict[str, Any] = {
            "title": filename,
            "encoding": encoding,
            "paragraph_count": len(paragraphs),
            "format": "TXT",
        }

        return RawExtractedDocument(
            raw_text=text,
            pages=[],
            sections=sections,
            tables=[],
            extracted_metadata=extracted_metadata,
        )


text_parser = TextParser()
