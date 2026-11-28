"""
Layer 3 — AI Extraction Layer
Extracts claims, decisions, events, rationales, entity mentions, evidence records,
and candidate relationships with calibrated extraction confidence and grounding.
"""

from backend.app.extraction.enums import (
    ClaimType,
    Polarity,
    Modality,
    DecisionStatus,
    DecisionAction,
    EventType,
    EventStatus,
    EntityType,
    RationaleType,
    EvidenceRelation,
    ExtractedRelationshipType,
    ExtractedRelationshipStatus,
    ExtractionRunStatus,
)
from backend.app.extraction.schemas import (
    EvidenceItem,
    ClaimItem,
    DecisionItem,
    EventItem,
    EntityMentionItem,
    RationaleItem,
    RelationshipCandidateItem,
    ExtractionQualityMetric,
    DocumentExtractionOutput,
)
from backend.app.extraction.exceptions import (
    ExtractionError,
    LLMProviderError,
    LLMTimeoutError,
    LLMRateLimitError,
    SchemaValidationError,
    EvidenceMismatchError,
)
from backend.app.extraction.evidence_extractor import evidence_extractor
from backend.app.extraction.extraction_validator import extraction_validator
from backend.app.extraction.confidence_engine import confidence_engine
from backend.app.extraction.claim_extractor import claim_extractor
from backend.app.extraction.decision_extractor import decision_extractor
from backend.app.extraction.event_extractor import event_extractor
from backend.app.extraction.entity_extractor import entity_extractor
from backend.app.extraction.rationale_extractor import rationale_extractor
from backend.app.extraction.relationship_extractor import relationship_extractor
from backend.app.extraction.chunk_processor import chunk_processor
from backend.app.extraction.extraction_service import extraction_service

__all__ = [
    "ClaimType",
    "Polarity",
    "Modality",
    "DecisionStatus",
    "DecisionAction",
    "EventType",
    "EventStatus",
    "EntityType",
    "RationaleType",
    "EvidenceRelation",
    "ExtractedRelationshipType",
    "ExtractedRelationshipStatus",
    "ExtractionRunStatus",
    "EvidenceItem",
    "ClaimItem",
    "DecisionItem",
    "EventItem",
    "EntityMentionItem",
    "RationaleItem",
    "RelationshipCandidateItem",
    "ExtractionQualityMetric",
    "DocumentExtractionOutput",
    "ExtractionError",
    "LLMProviderError",
    "LLMTimeoutError",
    "LLMRateLimitError",
    "SchemaValidationError",
    "EvidenceMismatchError",
    "evidence_extractor",
    "extraction_validator",
    "confidence_engine",
    "claim_extractor",
    "decision_extractor",
    "event_extractor",
    "entity_extractor",
    "rationale_extractor",
    "relationship_extractor",
    "chunk_processor",
    "extraction_service",
]
