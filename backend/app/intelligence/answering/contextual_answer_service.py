import time
from typing import List, Dict, Any, Tuple
from sqlalchemy.orm import Session

from backend.app.models.knowledge_store import KnowledgeRecord
from backend.app.intelligence.enums import QueryIntent, UncertaintyStatus
from backend.app.intelligence.schemas import CitationDTO
from backend.app.intelligence.orchestration.context_builder import ContextBuilder
from backend.app.ai.llm_provider import get_llm_provider
from backend.app.ai.schemas import LLMRequest


class ContextualAnswerService:
    """
    Synthesizes evidence-grounded natural language answers.
    Enforces strict citation grounding and explicit uncertainty statuses.
    """

    def __init__(self, db: Session):
        self.db = db

    def generate_answer(
        self,
        query_text: str,
        records: List[KnowledgeRecord],
        citations: List[CitationDTO],
        intent: QueryIntent,
    ) -> Tuple[str, UncertaintyStatus, List[str]]:
        """
        Synthesizes an evidence-grounded answer.
        Returns:
            (answer_text, uncertainty_status, unresolved_questions)
        """
        # 1. Check for Insufficient Evidence
        if not records:
            return (
                "Insufficient organizational evidence available in Knowledge Store to answer this question. "
                "No verified records matching your query were found.",
                UncertaintyStatus.INSUFFICIENT_EVIDENCE,
                ["No supporting evidence or verified knowledge records found in the system."],
            )

        # 2. Check for Conflicts / Contradictions
        has_conflicts = any(
            r.lifecycle_status in ["DISPUTED", "UNRESOLVED"] or r.validation_status == "CONTRADICTED"
            for r in records
        )
        if has_conflicts:
            disputed_titles = [r.title for r in records if r.lifecycle_status == "DISPUTED"]
            explanation = (
                f"The organizational knowledge store contains conflicting or disputed evidence regarding this topic. "
                f"Specifically, competing assertions exist across: {', '.join(disputed_titles[:2])}."
            )
            return (
                explanation,
                UncertaintyStatus.CONFLICTING_EVIDENCE,
                ["Competing claims exist across documents with unaligned effective dates or values."],
            )

        # 3. Check for Historical vs Current
        all_historical = all(
            r.lifecycle_status in ["HISTORICAL", "SUPERSEDED", "REVERSED"]
            for r in records
        )
        if all_historical:
            status = UncertaintyStatus.HISTORICALLY_VALID
        else:
            status = UncertaintyStatus.CONFIDENTLY_SUPPORTED

        # 4. Synthesize Grounded Answer
        context_text, included_ids = ContextBuilder.build_context_block(records)
        unresolved: List[str] = []

        # Grounded answer synthesis
        lines = [f"Based on verified organizational memory for query '{query_text}':"]
        for r in records[:5]:
            val_note = f"[Validation: {r.validation_status}]"
            lines.append(f"- {r.title} ({val_note}): {r.description}")

        if citations:
            lines.append("\nSupporting Citations:")
            for c in citations[:3]:
                lines.append(f"  • Source {c.source_document_id}: \"{c.quoted_text}\" (Outcome: {c.verification_status})")

        answer_text = "\n".join(lines)
        return answer_text, status, unresolved
