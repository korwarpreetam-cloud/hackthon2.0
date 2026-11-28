import pytest
import fitz
from backend.app.core.exceptions import CorruptedFileError
from backend.app.ingestion.pdf_parser import pdf_parser
from backend.app.ingestion.docx_parser import docx_parser
from backend.app.ingestion.csv_parser import csv_parser
from backend.app.ingestion.text_parser import text_parser
from backend.app.ingestion.message_parser import message_parser
from backend.app.ingestion.meeting_parser import meeting_parser


def test_pdf_parser_valid(sample_pdf_bytes):
    raw_doc = pdf_parser.parse(sample_pdf_bytes, filename="atlas_plan.pdf")
    assert raw_doc is not None
    assert len(raw_doc.pages) == 2
    assert raw_doc.pages[0].page_number == 1
    assert raw_doc.pages[1].page_number == 2
    assert "Project Atlas Release Plan" in raw_doc.pages[0].text
    assert "Architecture Overview" in raw_doc.pages[1].text
    assert raw_doc.extracted_metadata["title"] == "Project Atlas Release Plan"
    assert raw_doc.extracted_metadata["author"] == "Engineering Architecture Team"
    assert raw_doc.extracted_metadata["page_count"] == 2
    assert raw_doc.is_ocr_needed is False


def test_pdf_parser_corrupted():
    corrupt_bytes = b"%PDF-1.4\nCorrupted content without valid xref or trailer"
    with pytest.raises(CorruptedFileError):
        pdf_parser.parse(corrupt_bytes, filename="bad.pdf")


def test_pdf_parser_scanned_detection():
    # Empty PDF with no text
    doc = fitz.open()
    doc.new_page()
    pdf_bytes = doc.tobytes()
    doc.close()
    
    raw_doc = pdf_parser.parse(pdf_bytes, filename="scanned.pdf")
    assert raw_doc.is_ocr_needed is True
    assert "ocr_notice" in raw_doc.extracted_metadata


def test_docx_parser_valid(sample_docx_bytes):
    raw_doc = docx_parser.parse(sample_docx_bytes, filename="sop.docx")
    assert raw_doc is not None
    assert len(raw_doc.sections) >= 2
    assert any("Engineering Standard Operating Procedures" in s.title for s in raw_doc.sections)
    assert any("Deployment Checklist" in s.title for s in raw_doc.sections)
    assert len(raw_doc.tables) == 1
    assert raw_doc.extracted_metadata["author"] == "Quality Assurance Team"
    assert "Pre-flight" in raw_doc.raw_text
    assert "Canary" in raw_doc.raw_text


def test_csv_parser_valid(sample_csv_bytes):
    raw_doc = csv_parser.parse(sample_csv_bytes, filename="tickets.csv")
    assert raw_doc is not None
    assert raw_doc.extracted_metadata["row_count"] == 3
    assert raw_doc.extracted_metadata["column_count"] == 5
    assert "ticket_id" in raw_doc.extracted_metadata["columns"]
    assert "SEC-101" in raw_doc.raw_text
    assert "OPS-204" in raw_doc.raw_text
    assert "Row 1:" in raw_doc.raw_text


def test_csv_parser_with_missing_values():
    csv_text = "id,name,value\n1,Alpha,\n2,,100\n"
    raw_doc = csv_parser.parse(csv_text.encode("utf-8"), filename="test.csv")
    assert raw_doc.extracted_metadata["row_count"] == 2
    assert "[N/A]" in raw_doc.raw_text


def test_text_parser_valid(sample_txt_bytes):
    raw_doc = text_parser.parse(sample_txt_bytes, filename="postmortem.txt")
    assert raw_doc is not None
    assert "Operational Incident Postmortem" in raw_doc.raw_text
    assert len(raw_doc.sections) >= 2
    assert raw_doc.extracted_metadata["format"] == "TXT"


def test_text_parser_encodings():
    # Latin-1 with accent characters
    content = "Rapport d'activité: Équipe d'ingénierie".encode("latin-1")
    raw_doc = text_parser.parse(content, filename="report_fr.txt")
    assert "ingénierie" in raw_doc.raw_text or "Équipe" in raw_doc.raw_text


def test_message_parser_valid():
    payload = {
        "message_id": "MSG-9988",
        "sender": "alice@company.internal",
        "recipient": "bob@company.internal",
        "channel": "core-platform",
        "thread_id": "TH-123",
        "subject": "DB Migration Window",
        "content": "The database migration has been scheduled for Saturday 02:00 UTC.",
        "extra_metadata": {"client": "Slack"},
    }
    raw_doc = message_parser.parse(payload)
    assert raw_doc is not None
    assert "alice@company.internal" in raw_doc.raw_text
    assert "TH-123" in raw_doc.raw_text
    assert len(raw_doc.sections) == 1
    assert raw_doc.sections[0].metadata["message_id"] == "MSG-9988"
    assert raw_doc.sections[0].metadata["channel"] == "core-platform"


def test_meeting_parser_valid():
    payload = {
        "meeting_title": "Sprint 42 Architecture Review",
        "date": "2026-11-25T10:00:00Z",
        "participants": ["Alice", "Bob", "Charlie"],
        "agenda": "Review Layer 1 document understanding specifications",
        "segments": [
            {"speaker": "Alice", "timestamp": "00:02:15", "text": "Let's ensure the parsers maintain source IDs."},
            {"speaker": "Bob", "timestamp": "00:04:30", "text": "Agreed, chunking must also preserve page provenance."},
        ],
        "notes": "Decision made to use PyMuPDF for high-fidelity extraction.",
        "action_items": [
            "Complete PDF parser unit tests",
            "Validate DOCX table formatting",
        ],
    }
    raw_doc = meeting_parser.parse(payload)
    assert raw_doc is not None
    assert "Sprint 42 Architecture Review" in raw_doc.raw_text
    assert "Alice" in raw_doc.raw_text
    assert "00:02:15" in raw_doc.raw_text
    assert len(raw_doc.sections) >= 3  # Transcript, Notes, Action Items
    assert raw_doc.extracted_metadata["title"] == "Sprint 42 Architecture Review"
