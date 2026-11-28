import csv
import io
from typing import Dict, Any, List
from backend.app.core.exceptions import CorruptedFileError
from backend.app.ingestion.validator import detect_encoding
from backend.app.ingestion.schemas import (
    RawExtractedDocument,
    DocumentSection,
)


class CSVParser:
    """
    Parser for CSV files.
    Preserves column headers, row associations, handles missing values,
    and structures rows into coherent, contextual units.
    """

    def parse(self, content: bytes, filename: str = "data.csv") -> RawExtractedDocument:
        encoding = detect_encoding(content)
        try:
            text = content.decode(encoding)
        except Exception as e:
            raise CorruptedFileError(f"Failed to decode CSV '{filename}' with detected encoding '{encoding}': {str(e)}")

        f = io.StringIO(text)
        try:
            reader = csv.reader(f)
            rows = list(reader)
        except Exception as e:
            raise CorruptedFileError(f"Malformed CSV content in '{filename}': {str(e)}")

        if not rows:
            return RawExtractedDocument(
                raw_text="",
                pages=[],
                sections=[],
                tables=[],
                extracted_metadata={"row_count": 0, "column_count": 0, "format": "CSV"},
            )

        headers = [col.strip() for col in rows[0]]
        data_rows = rows[1:]

        # Format as row-associated records
        row_descriptions: List[str] = []
        structured_records: List[Dict[str, Any]] = []

        for i, row in enumerate(data_rows, start=1):
            record = {}
            parts = []
            for col_idx, col_name in enumerate(headers):
                val = row[col_idx].strip() if col_idx < len(row) else ""
                record[col_name] = val if val else None
                if val:
                    parts.append(f"{col_name}: {val}")
                else:
                    parts.append(f"{col_name}: [N/A]")

            structured_records.append(record)
            row_descriptions.append(f"Row {i}: {', '.join(parts)}")

        # Construct markdown table representation
        md_table_lines = [
            "| " + " | ".join(headers) + " |",
            "| " + " | ".join(["---"] * len(headers)) + " |",
        ]
        for row in data_rows[:100]:  # Up to first 100 rows for markdown preview
            padded_row = [row[c].strip() if c < len(row) else "" for c in range(len(headers))]
            md_table_lines.append("| " + " | ".join(padded_row) + " |")

        full_text = "\n\n".join([
            f"CSV Document: {filename} ({len(data_rows)} rows, {len(headers)} columns)",
            "\n".join(row_descriptions),
        ])

        sections = [
            DocumentSection(
                title=f"CSV Records - {filename}",
                level=1,
                text="\n".join(row_descriptions),
                metadata={"total_rows": len(data_rows), "columns": headers},
            )
        ]

        extracted_metadata: Dict[str, Any] = {
            "title": filename,
            "row_count": len(data_rows),
            "column_count": len(headers),
            "columns": headers,
            "encoding": encoding,
            "format": "CSV",
        }

        return RawExtractedDocument(
            raw_text=full_text,
            pages=[],
            sections=sections,
            tables=[{"headers": headers, "records_sample": structured_records[:20]}],
            extracted_metadata=extracted_metadata,
        )


csv_parser = CSVParser()
