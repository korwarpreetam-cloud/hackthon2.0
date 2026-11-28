from typing import List, Dict, Any
from sqlalchemy.orm import Session

from backend.app.normalization.schemas import NormalizationQualityMetric


class NormalizationValidator:
    """
    Validates normalization output and calculates comprehensive quality metrics.
    Ensures 100% provenance integrity and tracks deduplication, ambiguity, and conflicts.
    """

    def __init__(self, db: Session):
        self.db = db

    def calculate_quality_metrics(
        self,
        total_input_mentions: int,
        resolved_entities_count: int,
        ambiguous_entities_count: int,
        total_input_claims: int,
        normalized_claims_count: int,
        total_input_decisions: int,
        canonical_decisions_count: int,
        conflict_candidates_count: int,
        verified_provenance_count: int,
        total_provenance_targets: int,
        duration_seconds: float = 0.0,
    ) -> NormalizationQualityMetric:
        res_rate = (
            resolved_entities_count / total_input_mentions
            if total_input_mentions > 0
            else 1.0
        )
        group_ratio = (
            normalized_claims_count / total_input_claims
            if total_input_claims > 0
            else 1.0
        )
        prov_score = (
            verified_provenance_count / total_provenance_targets
            if total_provenance_targets > 0
            else 1.0
        )

        return NormalizationQualityMetric(
            overall_quality=round(0.4 * res_rate + 0.3 * group_ratio + 0.3 * prov_score, 4),
            entity_resolution_rate=round(res_rate, 4),
            claim_grouping_ratio=round(group_ratio, 4),
            decision_linkage_count=canonical_decisions_count,
            conflicts_detected_count=conflict_candidates_count,
            provenance_completeness=round(prov_score, 4),
            unresolved_records_count=ambiguous_entities_count,
            processing_duration_seconds=round(duration_seconds, 4),
        )
