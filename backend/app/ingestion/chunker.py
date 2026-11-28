import re
import uuid
from typing import List, Optional, Dict, Any
from backend.app.core.config import settings
from backend.app.ingestion.schemas import (
    DocumentChunkCreate,
    RawExtractedDocument,
    DocumentPage,
    DocumentSection,
)


class IntelligentChunker:
    """
    Intelligent context-aware chunking engine that handles:
    - Heading and section boundaries
    - Paragraph and sentence boundaries
    - Page-aware tracking
    - Tables and structured row records
    - Speaker attribution and message threads
    """

    def __init__(
        self,
        chunk_size: Optional[int] = None,
        chunk_overlap: Optional[int] = None,
    ):
        self.chunk_size = chunk_size or settings.DEFAULT_CHUNK_SIZE
        self.chunk_overlap = chunk_overlap or settings.DEFAULT_CHUNK_OVERLAP
        # Sentence splitting pattern
        self.sentence_regex = re.compile(r'(?<=[.!?])\s+(?=[A-Z0-9"\'])')
        self.heading_regex = re.compile(r'^(#{1,6}\s+.*|[A-Z0-9\s\-_:]{3,60}:?\s*)$', re.MULTILINE)

    def estimate_tokens(self, text: str) -> int:
        """Heuristic token count: ~4 characters per token in English."""
        if not text:
            return 0
        words = text.split()
        return max(len(words), len(text) // 4)

    def chunk_document(
        self,
        cleaned_text: str,
        document_id: str,
        source_id: str,
        raw_doc: Optional[RawExtractedDocument] = None,
        extra_metadata: Optional[Dict[str, Any]] = None,
    ) -> List[DocumentChunkCreate]:
        """
        Split document into structured, contextual chunks with provenance.
        """
        chunks: List[DocumentChunkCreate] = []
        extra_metadata = extra_metadata or {}

        # Case 1: If document has page-level decomposition (e.g. PDF), chunk per page with page tracking
        if raw_doc and raw_doc.pages:
            chunks = self._chunk_pages(
                pages=raw_doc.pages,
                document_id=document_id,
                source_id=source_id,
                extra_metadata=extra_metadata,
            )
        # Case 2: If document has section breakdown (e.g. DOCX), chunk per section
        elif raw_doc and raw_doc.sections:
            chunks = self._chunk_sections(
                sections=raw_doc.sections,
                document_id=document_id,
                source_id=source_id,
                extra_metadata=extra_metadata,
            )
        # Case 3: Standard text chunking
        else:
            chunks = self._chunk_text(
                text=cleaned_text,
                document_id=document_id,
                source_id=source_id,
                extra_metadata=extra_metadata,
            )

        # Ensure non-empty chunk sequence
        if not chunks and cleaned_text:
            chunks.append(
                DocumentChunkCreate(
                    chunk_id=str(uuid.uuid4()),
                    chunk_index=0,
                    text=cleaned_text,
                    section_title=None,
                    page_number=1 if raw_doc and raw_doc.pages else None,
                    start_position=0,
                    end_position=len(cleaned_text),
                    token_count=self.estimate_tokens(cleaned_text),
                    metadata=dict(extra_metadata),
                )
            )

        return chunks

    def _chunk_pages(
        self,
        pages: List[DocumentPage],
        document_id: str,
        source_id: str,
        extra_metadata: Dict[str, Any],
    ) -> List[DocumentChunkCreate]:
        chunks: List[DocumentChunkCreate] = []
        chunk_idx = 0

        for page in pages:
            page_text = page.text.strip()
            if not page_text:
                continue

            page_chunks = self._split_text_into_windows(page_text)
            char_offset = 0

            for sub_text, sec_title in page_chunks:
                start_pos = page_text.find(sub_text, char_offset)
                if start_pos == -1:
                    start_pos = char_offset
                end_pos = start_pos + len(sub_text)
                char_offset = end_pos

                meta = {
                    **extra_metadata,
                    **page.metadata,
                    "page_number": page.page_number,
                }

                chunks.append(
                    DocumentChunkCreate(
                        chunk_id=str(uuid.uuid4()),
                        chunk_index=chunk_idx,
                        text=sub_text,
                        section_title=sec_title,
                        page_number=page.page_number,
                        start_position=start_pos,
                        end_position=end_pos,
                        token_count=self.estimate_tokens(sub_text),
                        metadata=meta,
                    )
                )
                chunk_idx += 1

        return chunks

    def _chunk_sections(
        self,
        sections: List[DocumentSection],
        document_id: str,
        source_id: str,
        extra_metadata: Dict[str, Any],
    ) -> List[DocumentChunkCreate]:
        chunks: List[DocumentChunkCreate] = []
        chunk_idx = 0

        for section in sections:
            sec_text = section.text.strip()
            if not sec_text:
                continue

            sec_chunks = self._split_text_into_windows(sec_text, default_title=section.title)
            char_offset = 0

            for sub_text, title in sec_chunks:
                start_pos = sec_text.find(sub_text, char_offset)
                if start_pos == -1:
                    start_pos = char_offset
                end_pos = start_pos + len(sub_text)
                char_offset = end_pos

                meta = {
                    **extra_metadata,
                    **section.metadata,
                    "section_level": section.level,
                }

                chunks.append(
                    DocumentChunkCreate(
                        chunk_id=str(uuid.uuid4()),
                        chunk_index=chunk_idx,
                        text=sub_text,
                        section_title=title or section.title,
                        page_number=section.metadata.get("page_number"),
                        start_position=start_pos,
                        end_position=end_pos,
                        token_count=self.estimate_tokens(sub_text),
                        metadata=meta,
                    )
                )
                chunk_idx += 1

        return chunks

    def _chunk_text(
        self,
        text: str,
        document_id: str,
        source_id: str,
        extra_metadata: Dict[str, Any],
    ) -> List[DocumentChunkCreate]:
        chunks: List[DocumentChunkCreate] = []
        chunk_idx = 0
        text_windows = self._split_text_into_windows(text)
        char_offset = 0

        for sub_text, sec_title in text_windows:
            start_pos = text.find(sub_text, char_offset)
            if start_pos == -1:
                start_pos = char_offset
            end_pos = start_pos + len(sub_text)
            char_offset = end_pos

            chunks.append(
                DocumentChunkCreate(
                    chunk_id=str(uuid.uuid4()),
                    chunk_index=chunk_idx,
                    text=sub_text,
                    section_title=sec_title,
                    page_number=None,
                    start_position=start_pos,
                    end_position=end_pos,
                    token_count=self.estimate_tokens(sub_text),
                    metadata=dict(extra_metadata),
                )
            )
            chunk_idx += 1

        return chunks

    def _split_text_into_windows(
        self,
        text: str,
        default_title: Optional[str] = None,
    ) -> List[tuple[str, Optional[str]]]:
        """
        Split a block of text using paragraph, sentence, and size boundaries.
        Returns tuples of (chunk_text, section_title).
        """
        if len(text) <= self.chunk_size:
            return [(text, default_title)]

        paragraphs = text.split("\n\n")
        windows: List[tuple[str, Optional[str]]] = []
        current_paras: List[str] = []
        current_len = 0
        current_title = default_title

        for para in paragraphs:
            para = para.strip()
            if not para:
                continue

            # Check if paragraph looks like a heading
            if len(para) < 80 and (para.startswith("#") or para.endswith(":") or para.isupper()):
                candidate_title = para.lstrip("#").strip()
                if candidate_title:
                    current_title = candidate_title

            para_len = len(para)

            # If a single paragraph is larger than chunk_size, split by sentences
            if para_len > self.chunk_size:
                # Flush pending paragraphs first
                if current_paras:
                    merged = "\n\n".join(current_paras)
                    windows.append((merged, current_title))
                    current_paras = []
                    current_len = 0

                # Split long paragraph by sentence
                sentences = self.sentence_regex.split(para)
                sent_accum: List[str] = []
                sent_len = 0

                for sent in sentences:
                    sent = sent.strip()
                    if not sent:
                        continue
                    if sent_len + len(sent) > self.chunk_size and sent_accum:
                        windows.append((" ".join(sent_accum), current_title))
                        sent_accum = [sent]
                        sent_len = len(sent)
                    else:
                        sent_accum.append(sent)
                        sent_len += len(sent) + 1

                if sent_accum:
                    windows.append((" ".join(sent_accum), current_title))

            elif current_len + para_len > self.chunk_size:
                # Chunk boundary reached
                merged = "\n\n".join(current_paras)
                windows.append((merged, current_title))
                
                # Overlap logic: keep last paragraph if it fits within overlap
                if current_paras and len(current_paras[-1]) <= self.chunk_overlap:
                    current_paras = [current_paras[-1], para]
                    current_len = len(current_paras[0]) + para_len + 2
                else:
                    current_paras = [para]
                    current_len = para_len
            else:
                current_paras.append(para)
                current_len += para_len + 2

        if current_paras:
            merged = "\n\n".join(current_paras)
            windows.append((merged, current_title))

        return windows


chunker = IntelligentChunker()
