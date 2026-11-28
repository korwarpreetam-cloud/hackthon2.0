from enum import Enum
from datetime import datetime
from typing import List, Optional, Dict, Any
from pydantic import BaseModel, Field


class SearchMode(str, Enum):
    HYBRID = "HYBRID"
    KEYWORD = "KEYWORD"
    SEMANTIC = "SEMANTIC"
    ENTITY_AWARE = "ENTITY_AWARE"
    EVIDENCE = "EVIDENCE"
    HISTORICAL = "HISTORICAL"


class SearchSortBy(str, Enum):
    RELEVANCE = "relevance"
    DATE_DESC = "date_desc"
    DATE_ASC = "date_asc"
    AUTHORITY = "authority"


class SearchFiltersDTO(BaseModel):
    # Organizational filters
    project_id: Optional[str] = None
    employee_id: Optional[str] = None
    department: Optional[str] = None
    entity_type: Optional[str] = None
    decision_category: Optional[str] = None

    # Content filters
    document_type: Optional[str] = None
    record_types: Optional[List[str]] = None  # ["DOCUMENT", "DECISION", "CLAIM", "PROJECT", "EMPLOYEE", "EVENT", "EVIDENCE"]
    decision_status: Optional[str] = None
    validation_status: Optional[str] = None

    # Temporal filters
    date_from: Optional[datetime] = None
    date_to: Optional[datetime] = None
    as_of_date: Optional[datetime] = None
    include_superseded: bool = True

    # Quality filters
    verified_only: bool = False
    requires_review_only: bool = False
    has_conflicts_only: bool = False
    insufficient_evidence_only: bool = False


class QueryUnderstandingDTO(BaseModel):
    raw_query: str
    interpreted_intent: str
    keywords: List[str] = Field(default_factory=list)
    named_entities: List[str] = Field(default_factory=list)
    project_references: List[str] = Field(default_factory=list)
    decision_references: List[str] = Field(default_factory=list)
    date_expression: Optional[str] = None
    is_historical: bool = False
    requires_evidence: bool = False
    clarification_suggestions: List[str] = Field(default_factory=list)


class SearchResultItemDTO(BaseModel):
    id: str
    result_type: str  # "DECISION", "CLAIM", "DOCUMENT", "PROJECT", "EMPLOYEE", "EVENT", "KNOWLEDGE_RECORD", "EVIDENCE"
    title: str
    snippet: str
    highlighted_terms: List[str] = Field(default_factory=list)
    relevance_score: float = 1.0
    relevance_explanation: str
    source_document_id: Optional[str] = None
    source_document_name: Optional[str] = None
    source_chunk_id: Optional[str] = None
    page_number: Optional[int] = None
    char_offsets: Optional[Dict[str, int]] = None
    exact_quote: Optional[str] = None
    classification: str = "INTERNAL"
    validation_status: str = "SUPPORTED"
    uncertainty_status: str = "CONFIDENTLY_SUPPORTED"
    has_contradiction: bool = False
    contradiction_summary: Optional[str] = None
    conflicting_record_ids: List[str] = Field(default_factory=list)
    is_superseded: bool = False
    superseded_by_id: Optional[str] = None
    valid_at: Optional[datetime] = None
    asserted_at: Optional[datetime] = None
    connected_entities: List[Dict[str, str]] = Field(default_factory=list)
    authority_status: Optional[str] = None


class ContradictionClusterDTO(BaseModel):
    cluster_id: str
    title: str
    description: str
    records: List[SearchResultItemDTO] = Field(default_factory=list)
    conflict_type: str
    severity: str


class IntelligenceSearchRequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=1000)
    search_mode: SearchMode = SearchMode.HYBRID
    filters: Optional[SearchFiltersDTO] = None
    sort_by: SearchSortBy = SearchSortBy.RELEVANCE
    sort_order: str = Field("desc", pattern="^(asc|desc)$")
    page: int = Field(1, ge=1)
    page_size: int = Field(20, ge=1, le=100)
    as_of_date: Optional[datetime] = None


class IntelligenceSearchResponse(BaseModel):
    search_id: str
    query: str
    search_mode: str
    query_understanding: QueryUnderstandingDTO
    applied_filters: SearchFiltersDTO
    results: List[SearchResultItemDTO] = Field(default_factory=list)
    total_results: int
    page: int
    page_size: int
    total_pages: int
    has_more: bool
    execution_duration_ms: float
    uncertainty_summary: str
    contradictions_detected: List[ContradictionClusterDTO] = Field(default_factory=list)
    suggestions: List[str] = Field(default_factory=list)


class SearchFilterOptionsDTO(BaseModel):
    projects: List[Dict[str, str]] = Field(default_factory=list)
    departments: List[str] = Field(default_factory=list)
    record_types: List[str] = Field(default_factory=list)
    decision_statuses: List[str] = Field(default_factory=list)
    validation_statuses: List[str] = Field(default_factory=list)
    search_modes: List[str] = Field(default_factory=list)


class SearchSuggestionsResponse(BaseModel):
    query: str
    suggestions: List[str] = Field(default_factory=list)
    recommended_mode: str = "HYBRID"


class SavedSearchCreateDTO(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    query_text: str = Field(..., min_length=1, max_length=1000)
    search_mode: SearchMode = SearchMode.HYBRID
    filters: Optional[SearchFiltersDTO] = None
    sharing_scope: str = Field("PRIVATE", pattern="^(PRIVATE|ORGANIZATION)$")


class SavedSearchUpdateDTO(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=255)
    query_text: Optional[str] = Field(None, min_length=1, max_length=1000)
    search_mode: Optional[SearchMode] = None
    filters: Optional[SearchFiltersDTO] = None
    sharing_scope: Optional[str] = Field(None, pattern="^(PRIVATE|ORGANIZATION)$")


class SavedSearchDTO(BaseModel):
    id: str
    owner_user_id: str
    name: str
    query_text: str
    search_mode: str
    filters: Dict[str, Any]
    sharing_scope: str
    created_at: datetime
    updated_at: datetime
