from backend.app.ingestion.cleaner import clean_text
from backend.app.ingestion.chunker import IntelligentChunker
from backend.app.ingestion.schemas import RawExtractedDocument, DocumentPage, DocumentSection


def test_cleaner_removes_artifacts_and_preserves_structure():
    raw = (
        "Project Atlas Roadmap\r\n"
        "Page 1 of 12\r\n\r\n"
        "Section 1: Requirements\r\n\r\n\r\n\r\n"
        "Here is a table:\n"
        "| ID | Feature | Status |\n"
        "|---|---|---|\n"
        "| 1 | Ingestion | Done |\n\n"
        "Contact: https://github.com/org/repo or admin@company.org\n"
        "--- 2 ---\n"
    )
    cleaned = clean_text(raw)
    
    # Page artifacts removed
    assert "Page 1 of 12" not in cleaned
    assert "--- 2 ---" not in cleaned
    
    # Line endings normalized
    assert "\r\n" not in cleaned
    assert "\r" not in cleaned
    
    # Meaningful content preserved
    assert "Project Atlas Roadmap" in cleaned
    assert "Section 1: Requirements" in cleaned
    assert "| ID | Feature | Status |" in cleaned
    assert "https://github.com/org/repo" in cleaned
    assert "admin@company.org" in cleaned
    
    # Excessive blank lines collapsed
    assert "\n\n\n\n" not in cleaned


def test_chunker_page_aware_provenance():
    chunker = IntelligentChunker(chunk_size=500, chunk_overlap=50)
    raw_doc = RawExtractedDocument(
        raw_text="",
        pages=[
            DocumentPage(page_number=1, text="Page 1 text: Introduction to Layer 1 Document Understanding."),
            DocumentPage(page_number=2, text="Page 2 text: Context Preparation details for Layer 2."),
        ]
    )

    chunks = chunker.chunk_document(
        cleaned_text="Combined text",
        document_id="doc-123",
        source_id="DOC-PAGE-01",
        raw_doc=raw_doc,
    )

    assert len(chunks) == 2
    assert chunks[0].page_number == 1
    assert "Page 1 text" in chunks[0].text
    assert chunks[0].chunk_index == 0
    assert chunks[0].metadata["page_number"] == 1

    assert chunks[1].page_number == 2
    assert "Page 2 text" in chunks[1].text
    assert chunks[1].chunk_index == 1
    assert chunks[1].metadata["page_number"] == 2


def test_chunker_section_aware_provenance():
    chunker = IntelligentChunker(chunk_size=500, chunk_overlap=50)
    raw_doc = RawExtractedDocument(
        raw_text="",
        sections=[
            DocumentSection(title="Security Architecture", level=1, text="All API requests require secure credentials."),
            DocumentSection(title="Database Schema", level=2, text="The database consists of documents and document_chunks."),
        ]
    )

    chunks = chunker.chunk_document(
        cleaned_text="Combined text",
        document_id="doc-456",
        source_id="DOC-SEC-01",
        raw_doc=raw_doc,
    )

    assert len(chunks) == 2
    assert chunks[0].section_title == "Security Architecture"
    assert chunks[1].section_title == "Database Schema"
    assert chunks[0].token_count > 0
    assert chunks[1].token_count > 0


def test_chunker_sentence_splitting_for_long_paragraphs():
    chunker = IntelligentChunker(chunk_size=120, chunk_overlap=20)
    
    long_text = (
        "The first sentence explains the core architecture and ingestion pipeline. "
        "The second sentence provides details regarding file validation and sanitization. "
        "The third sentence describes the intelligent chunking algorithm and boundary preservation."
    )

    chunks = chunker.chunk_document(
        cleaned_text=long_text,
        document_id="doc-789",
        source_id="DOC-LONG-01",
    )

    # Should have been split into multiple chunks without losing sentences
    assert len(chunks) >= 2
    for c in chunks:
        assert len(c.text) <= 150
        assert c.chunk_id is not None
        assert c.start_position is not None
        assert c.end_position is not None
