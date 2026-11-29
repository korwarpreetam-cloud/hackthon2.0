from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class SourceType(str, Enum):
    PDF = "PDF"
    DOCX = "DOCX"
    CSV = "CSV"
    TXT = "TXT"
    MESSAGE = "MESSAGE"
    MEETING = "MEETING"
    PROJECT_TICKET = "PROJECT_TICKET"
    OTHER = "OTHER"


class ProcessingStatus(str, Enum):
    UPLOADED = "UPLOADED"
    VALIDATING = "VALIDATING"
    PARSING = "PARSING"
    CLEANING = "CLEANING"
    CHUNKING = "CHUNKING"
    PERSISTING = "PERSISTING"
    COMPLETED = "COMPLETED"
    PARTIAL = "PARTIAL"
    OCR_REQUIRED = "OCR_REQUIRED"
    FAILED = "FAILED"
    ARCHIVED = "ARCHIVED"


class DocumentPage(BaseModel):
    page_number: int
    text: str
    metadata: Dict[str, Any] = Field(default_factory=dict)


class DocumentSection(BaseModel):
    title: Optional[str] = None
    level: int = 1
    text: str
    metadata: Dict[str, Any] = Field(default_factory=dict)


class RawExtractedDocument(BaseModel):
    raw_text: str
    pages: List[DocumentPage] = Field(default_factory=list)
    sections: List[DocumentSection] = Field(default_factory=list)
    tables: List[Dict[str, Any]] = Field(default_factory=list)
    extracted_metadata: Dict[str, Any] = Field(default_factory=dict)
    has_scanned_images: bool = False
    is_ocr_needed: bool = False


class DocumentChunkCreate(BaseModel):
    chunk_id: Optional[str] = None
    chunk_index: int
    text: str
    section_title: Optional[str] = None
    page_number: Optional[int] = None
    start_position: Optional[int] = None
    end_position: Optional[int] = None
    token_count: Optional[int] = None
    metadata: Dict[str, Any] = Field(default_factory=dict)


# Standardized Output Contract for Layer 2: Context Preparation
class Layer2ChunkOutput(BaseModel):
    chunk_id: str
    chunk_index: int
    text: str
    section_title: Optional[str] = None
    page_number: Optional[int] = None
    start_position: Optional[int] = None
    end_position: Optional[int] = None
    token_count: Optional[int] = None
    metadata: Dict[str, Any] = Field(default_factory=dict)


class Layer2DocumentOutput(BaseModel):
    document_id: str
    source_id: str
    source_type: str
    title: str
    version_number: int
    content_hash: str
    raw_text: str
    cleaned_text: str
    metadata: Dict[str, Any] = Field(default_factory=dict)
    chunks: List[Layer2ChunkOutput] = Field(default_factory=list)
    processing_status: str


class DocumentMetadataResponse(BaseModel):
    document_id: str
    source_id: str
    source_type: str
    title: str
    original_filename: str
    mime_type: Optional[str] = None
    file_size: int
    content_hash: str
    version_number: int
    parent_document_id: Optional[str] = None
    created_at: datetime
    recorded_at: Optional[datetime] = None
    processing_status: str
    metadata: Dict[str, Any] = Field(default_factory=dict)
    is_archived: bool = False


class DocumentChunkResponse(BaseModel):
    chunk_id: str
    document_id: str
    source_id: str
    chunk_index: int
    text: str
    section_title: Optional[str] = None
    page_number: Optional[int] = None
    start_position: Optional[int] = None
    end_position: Optional[int] = None
    token_count: Optional[int] = None
    metadata: Dict[str, Any] = Field(default_factory=dict)
    created_at: datetime


class DocumentVersionResponse(BaseModel):
    document_id: str
    source_id: str
    version_number: int
    content_hash: str
    title: str
    created_at: datetime
    parent_document_id: Optional[str] = None
    is_archived: bool = False


class DocumentStatusResponse(BaseModel):
    document_id: str
    source_id: str
    processing_status: str
    error_message: Optional[str] = None
    version_number: int
    updated_at: datetime


# Structured payloads for Message and Meeting inputs
class MessagePayload(BaseModel):
    message_id: str
    sender: str
    recipient: Optional[str] = None
    channel: Optional[str] = None
    thread_id: Optional[str] = None
    timestamp: Optional[datetime] = None
    content: str
    subject: Optional[str] = None
    extra_metadata: Dict[str, Any] = Field(default_factory=dict)


class MeetingSpeakerSegment(BaseModel):
    speaker: str
    timestamp: Optional[str] = None
    text: str


class MeetingPayload(BaseModel):
    meeting_title: str
    date: Optional[datetime] = None
    participants: List[str] = Field(default_factory=list)
    agenda: Optional[str] = None
    segments: List[MeetingSpeakerSegment] = Field(default_factory=list)
    notes: Optional[str] = None
    action_items: List[str] = Field(default_factory=list)
    extra_metadata: Dict[str, Any] = Field(default_factory=dict)


class BatchIngestItemResponse(BaseModel):
    filename: str
    source_id: str
    document_id: Optional[str] = None
    status: str
    error: Optional[str] = None


class BatchIngestResponse(BaseModel):
    total: int
    successful: int
    failed: int
    results: List[BatchIngestItemResponse]
