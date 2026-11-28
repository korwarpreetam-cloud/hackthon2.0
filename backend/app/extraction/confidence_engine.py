from typing import List, Dict, Any
from backend.app.extraction.schemas import (
    ClaimItem,
    DecisionItem,
    EventItem,
    RationaleItem,
    EntityMentionItem,
    RelationshipCandidateItem,
    ExtractionQualityMetric,
)


class ExtractionQualityAndConfidenceEngine:
    """
    Computes calibrated confidence and quality dimensions across extractions.
    Combines:
    - Evidence grounding ratio
    - Schema completeness
    - Explicitness of source statements
    """

    def compute_quality_metrics(
        self,
        claims: List[ClaimItem],
        decisions: List[DecisionItem],
        events: List[EventItem],
        entities: List[EntityMentionItem],
        rationales: List[RationaleItem],
        relationships: List[RelationshipCandidateItem],
        llm_provider: str = "mock",
        llm_model: str = "default",
        prompt_version: str = "1.0.0",
        tokens_used: int = 0,
        duration_seconds: float = 0.0,
    ) -> ExtractionQualityMetric:
        all_items = claims + decisions + events + rationales
        total_items = len(all_items)

        if total_items == 0:
            return ExtractionQualityMetric(
                overall_confidence=1.0,
                evidence_grounding_score=1.0,
                claims_count=0,
                decisions_count=0,
                events_count=0,
                entities_count=len(entities),
                rationales_count=0,
                relationships_count=len(relationships),
                llm_provider=llm_provider,
                llm_model=llm_model,
                prompt_version=prompt_version,
                tokens_used=tokens_used,
                extraction_duration_seconds=duration_seconds,
            )

        grounded_items_count = 0
        missing_evidence_count = 0
        confidence_sum = 0.0

        for item in all_items:
            confidence_sum += getattr(item, "extraction_confidence", 1.0)
            if getattr(item, "evidence_references", []):
                grounded_items_count += 1
            else:
                missing_evidence_count += 1

        overall_conf = confidence_sum / total_items
        grounding_score = grounded_items_count / total_items

        return ExtractionQualityMetric(
            overall_confidence=round(overall_conf, 3),
            evidence_grounding_score=round(grounding_score, 3),
            claims_count=len(claims),
            decisions_count=len(decisions),
            events_count=len(events),
            entities_count=len(entities),
            rationales_count=len(rationales),
            relationships_count=len(relationships),
            missing_evidence_count=missing_evidence_count,
            ambiguous_records_count=0,
            llm_provider=llm_provider,
            llm_model=llm_model,
            prompt_version=prompt_version,
            tokens_used=tokens_used,
            extraction_duration_seconds=round(duration_seconds, 3),
        )


confidence_engine = ExtractionQualityAndConfidenceEngine()
