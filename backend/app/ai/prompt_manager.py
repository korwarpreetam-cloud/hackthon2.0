from backend.app.ai.prompts.claim_extraction import CLAIM_EXTRACTION_SYSTEM_PROMPT, build_claim_prompt
from backend.app.ai.prompts.decision_extraction import DECISION_EXTRACTION_SYSTEM_PROMPT, build_decision_prompt
from backend.app.ai.prompts.event_extraction import EVENT_EXTRACTION_SYSTEM_PROMPT, build_event_prompt
from backend.app.ai.prompts.rationale_extraction import RATIONALE_EXTRACTION_SYSTEM_PROMPT, build_rationale_prompt
from backend.app.ai.prompts.relationship_extraction import RELATIONSHIP_EXTRACTION_SYSTEM_PROMPT, build_relationship_prompt


class PromptManager:
    """Manages versioned prompts for AI extraction modules."""

    def get_claim_prompt(self, chunk_text: str, document_title: str):
        return CLAIM_EXTRACTION_SYSTEM_PROMPT, build_claim_prompt(chunk_text, document_title)

    def get_decision_prompt(self, chunk_text: str, document_title: str):
        return DECISION_EXTRACTION_SYSTEM_PROMPT, build_decision_prompt(chunk_text, document_title)

    def get_event_prompt(self, chunk_text: str, document_title: str):
        return EVENT_EXTRACTION_SYSTEM_PROMPT, build_event_prompt(chunk_text, document_title)

    def get_rationale_prompt(self, chunk_text: str, document_title: str):
        return RATIONALE_EXTRACTION_SYSTEM_PROMPT, build_rationale_prompt(chunk_text, document_title)

    def get_relationship_prompt(self, chunk_text: str, document_title: str):
        return RELATIONSHIP_EXTRACTION_SYSTEM_PROMPT, build_relationship_prompt(chunk_text, document_title)


prompt_manager = PromptManager()
