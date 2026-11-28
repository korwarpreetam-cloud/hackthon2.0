from typing import List, Dict, Any
from backend.app.intelligence.schemas import CitationDTO, EvaluationMetricsDTO


class AnswerQualityEvaluator:
    """
    Evaluates evidence citation fidelity, grounding, and hallucination absence
    in Layer 7 generated responses.
    """

    @staticmethod
    def evaluate(
        answer: str,
        citations: List[CitationDTO],
        latency_seconds: float,
        tokens_used: int = 0,
    ) -> EvaluationMetricsDTO:
        if not citations:
            # If no citations were found, precision and accuracy are zero if answer asserts facts
            precision = 0.0 if len(answer.split()) > 20 else 1.0
            citation_accuracy = 0.0 if len(answer.split()) > 20 else 1.0
            hallucination_score = 1.0 if len(answer.split()) > 20 else 0.0
            return EvaluationMetricsDTO(
                precision=precision,
                citation_accuracy=citation_accuracy,
                hallucination_score=hallucination_score,
                latency_seconds=latency_seconds,
                tokens_used=tokens_used,
            )

        # Check fraction of citations that are exact or verified
        verified_count = sum(
            1 for c in citations
            if c.verification_status in ["VERIFIED_EXACT", "VERIFIED_NORMALIZED_SOURCE"]
        )
        precision = verified_count / len(citations)

        # Hallucination score: 0.0 indicates 100% grounded
        hallucination_score = max(0.0, 1.0 - precision)

        return EvaluationMetricsDTO(
            precision=round(precision, 3),
            citation_accuracy=round(precision, 3),
            hallucination_score=round(hallucination_score, 3),
            latency_seconds=round(latency_seconds, 3),
            tokens_used=tokens_used,
        )
