import io
from typing import Dict, Any, List
import docx
from backend.app.core.exceptions import CorruptedFileError
from backend.app.ingestion.schemas import (
    RawExtractedDocument,
    DocumentSection,
)


class DOCXParser:
    """
    Parser for Microsoft Word (.docx) documents.
    Extracts paragraphs, headings, tables, and logical sections in order.
    """

    def parse(self, content: bytes, filename: str = "document.docx") -> RawExtractedDocument:
        try:
            doc = docx.Document(io.BytesIO(content))
        except Exception as e:
            raise CorruptedFileError(f"Failed to parse DOCX document '{filename}': {str(e)}")

        sections: List[DocumentSection] = []
        full_text_parts: List[str] = []
        tables_data: List[Dict[str, Any]] = []

        current_heading = "Introduction"
        current_level = 1
        current_paragraphs: List[str] = []

        # Iterate over block elements (paragraphs and tables)
        for element in doc.element.body:
            if element.tag.endswith('p'):
                # Paragraph
                p = docx.text.paragraph.Paragraph(element, doc)
                text = p.text.strip()
                if not text:
                    continue

                style_name = p.style.name if p.style else ""
                if style_name.startswith("Heading"):
                    # Flush current section
                    if current_paragraphs:
                        section_text = "\n\n".join(current_paragraphs)
                        sections.append(
                            DocumentSection(
                                title=current_heading,
                                level=current_level,
                                text=section_text,
                            )
                        )
                        full_text_parts.append(f"## {current_heading}\n{section_text}")
                        current_paragraphs = []

                    current_heading = text
                    try:
                        current_level = int(style_name.replace("Heading", "").strip())
                    except ValueError:
                        current_level = 1
                else:
                    current_paragraphs.append(text)

            elif element.tag.endswith('tbl'):
                # Table
                tbl = docx.table.Table(element, doc)
                table_rows = []
                for row in tbl.rows:
                    row_cells = [cell.text.strip() for cell in row.cells]
                    table_rows.append(row_cells)

                if table_rows:
                    tables_data.append({"rows": table_rows})
                    # Format table as markdown pipe table
                    col_count = len(table_rows[0])
                    header = " | ".join(table_rows[0])
                    sep = " | ".join(["---"] * col_count)
                    body_lines = [" | ".join(r) for r in table_rows[1:]]
                    table_str = f"| {header} |\n| {sep} |\n" + "\n".join(f"| {b} |" for b in body_lines)
                    current_paragraphs.append(table_str)

        # Flush final section
        if current_paragraphs:
            section_text = "\n\n".join(current_paragraphs)
            sections.append(
                DocumentSection(
                    title=current_heading,
                    level=current_level,
                    text=section_text,
                )
            )
            full_text_parts.append(f"## {current_heading}\n{section_text}")

        raw_text = "\n\n".join(full_text_parts)

        # Extract core document properties
        props = doc.core_properties
        extracted_metadata: Dict[str, Any] = {
            "title": props.title or filename,
            "author": props.author,
            "subject": props.subject,
            "created": str(props.created) if props.created else None,
            "modified": str(props.modified) if props.modified else None,
            "revision": props.revision,
            "format": "DOCX",
            "section_count": len(sections),
            "table_count": len(tables_data),
        }

        return RawExtractedDocument(
            raw_text=raw_text,
            pages=[],
            sections=sections,
            tables=tables_data,
            extracted_metadata=extracted_metadata,
        )


docx_parser = DOCXParser()
