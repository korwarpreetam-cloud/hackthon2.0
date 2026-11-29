import json
import re
import time
import logging
from abc import ABC, abstractmethod
from typing import Dict, Any, Optional, Type, TypeVar
import httpx
from pydantic import BaseModel

from backend.app.core.config import settings
from backend.app.ai.schemas import LLMRequest, LLMResponse
from backend.app.ai.token_manager import token_manager
from backend.app.ai.structured_output import clean_json_markdown, parse_and_validate_structured_output
from backend.app.extraction.exceptions import LLMProviderError, LLMTimeoutError

logger = logging.getLogger("ai.provider")

T = TypeVar("T", bound=BaseModel)


class BaseLLMProvider(ABC):
    @abstractmethod
    def generate(self, request: LLMRequest) -> LLMResponse:
        pass


class MockLLMProvider(BaseLLMProvider):
    """
    Deterministic Mock LLM Provider for testing and local development.
    Extracts structured, ground-truth-grounded information from prompt text
    without needing an external network connection or paid API key.
    """

    def generate(self, request: LLMRequest) -> LLMResponse:
        start_time = time.time()
        prompt_text = request.prompt
        schema_type = request.expected_schema or "general"

        # Deterministic extraction heuristic based on prompt content
        mock_output: Dict[str, Any] = self._generate_mock_output(prompt_text, schema_type)
        raw_json = json.dumps(mock_output, indent=2)

        p_tokens = token_manager.estimate_tokens(prompt_text)
        c_tokens = token_manager.estimate_tokens(raw_json)
        token_manager.record_usage(p_tokens, c_tokens)

        duration = time.time() - start_time
        return LLMResponse(
            raw_text=raw_json,
            structured_data=mock_output,
            provider="mock",
            model="mock-deterministic-v1",
            prompt_tokens=p_tokens,
            completion_tokens=c_tokens,
            total_tokens=p_tokens + c_tokens,
            duration_seconds=duration,
            is_mock=True,
        )

    def _generate_mock_output(self, text: str, schema_type: str) -> Dict[str, Any]:
        """Produce structured payload matching requested extraction target."""
        import re
        if '"""' in text:
            parts = text.split('"""')
            if len(parts) >= 3:
                chunk_content = parts[1].strip()
            else:
                chunk_content = parts[-1].strip()
        elif "Chunk Text:" in text:
            chunk_content = text.split("Chunk Text:")[1].strip()
        elif "from:\n" in text:
            chunk_content = text.split("from:\n")[1].strip()
        else:
            chunk_content = text.strip()

        raw_sentences = [s.strip() for s in re.split(r'(?<=[.!?])\s+|\n+', chunk_content) if s.strip()]
        lines = [
            s for s in raw_sentences
            if not s.lower().startswith("document title:")
            and not s.lower().startswith("output strict json")
            and not s.lower().startswith("instructions:")
            and not s.lower().startswith("extract all named")
            and not s.lower().startswith("you are an enterprise")
            and not s.strip().startswith('"""')
        ]
        if not lines:
            lines = [line.strip() for line in chunk_content.split("\n") if line.strip() and not line.strip().startswith('"""')]

        if schema_type == "claim":
            claims = []
            for line in lines:
                if any(w in line.lower() for w in ["scheduled", "completed", "identified", "increased", "requested", "plan", "approved", "verified"]):
                    claims.append({
                        "original_text": line,
                        "normalized_statement": line.rstrip("."),
                        "subject_text": line.split()[0] if line.split() else "Subject",
                        "predicate": "asserts",
                        "object_text": line,
                        "claim_type": "QUANTITATIVE" if any(c.isdigit() for c in line) else "FACTUAL",
                        "polarity": "NEGATIVE" if any(neg in line.lower() for neg in ["not", "never", "no", "failed"]) else "POSITIVE",
                        "modality": "CERTAIN",
                        "extraction_confidence": 0.95,
                        "evidence_references": [{
                            "chunk_id": "mock-chunk",
                            "quoted_text": line,
                            "evidence_relation": "SUPPORTS"
                        }]
                    })
            if not claims and lines:
                claims.append({
                    "original_text": lines[0],
                    "normalized_statement": lines[0].rstrip("."),
                    "claim_type": "FACTUAL",
                    "polarity": "POSITIVE",
                    "modality": "CERTAIN",
                    "extraction_confidence": 0.85,
                    "evidence_references": [{"chunk_id": "mock-chunk", "quoted_text": lines[0], "evidence_relation": "SUPPORTS"}]
                })
            return {"claims": claims}

        elif schema_type == "decision":
            decisions = []
            for line in lines:
                if any(w in line.lower() for w in ["approved", "rejected", "decided", "postponed", "moving", "rescheduled", "change", "reverse", "reversed", "rollback"]):
                    status = "APPROVED_AS_STATED"
                    if "reject" in line.lower():
                        status = "REJECTED_AS_STATED"
                    elif "reverse" in line.lower() or "rollback" in line.lower():
                        status = "REVERSED"
                    elif "postpone" in line.lower() or "reschedule" in line.lower() or "moving" in line.lower():
                        status = "CHANGED"

                    decisions.append({
                        "decision_title": f"Decision: {line[:50]}",
                        "decision_description": line,
                        "decision_action": "MODIFY" if status == "CHANGED" else "APPROVE",
                        "decision_subject": "Release Schedule" if "release" in line.lower() else "Project Scope",
                        "previous_value": "Friday" if "friday" in line.lower() else None,
                        "proposed_value": "Tuesday" if "tuesday" in line.lower() else None,
                        "resulting_value": "Tuesday" if "tuesday" in line.lower() else None,
                        "stated_status": status,
                        "mentioned_decision_makers": ["Alex"] if "alex" in line.lower() else [],
                        "mentioned_approvers": ["Alex"] if "approved" in line.lower() and "alex" in line.lower() else [],
                        "rationale_references": ["Additional testing required"] if "testing" in line.lower() else [],
                        "extraction_confidence": 0.95,
                        "evidence_references": [{
                            "chunk_id": "mock-chunk",
                            "quoted_text": line,
                            "evidence_relation": "SUPPORTS"
                        }]
                    })
            return {"decisions": decisions}

        elif schema_type == "event":
            events = []
            for line in lines:
                if any(w in line.lower() for w in ["review", "meeting", "release", "kickoff", "incident", "migration"]):
                    ev_type = "MEETING" if "meeting" in line.lower() or "review" in line.lower() else "RELEASE"
                    events.append({
                        "event_type": ev_type,
                        "event_title": f"Event: {line[:40]}",
                        "event_description": line,
                        "participants": ["Alex"] if "alex" in line.lower() else [],
                        "project_references": ["PRJ-ATLAS"] if "atlas" in line.lower() else [],
                        "event_status": "COMPLETED",
                        "extraction_confidence": 0.90,
                        "evidence_references": [{
                            "chunk_id": "mock-chunk",
                            "quoted_text": line,
                            "evidence_relation": "SUPPORTS"
                        }]
                    })
            return {"events": events}

        elif schema_type == "rationale":
            rationales = []
            for line in lines:
                if any(w in line.lower() for w in ["because", "due to", "as", "required", "vulnerabilities", "testing"]):
                    rationales.append({
                        "rationale_text": line,
                        "rationale_type": "SECURITY_CONSIDERATION" if "security" in line.lower() or "vulnerabilit" in line.lower() else "TECHNICAL_CONSTRAINT",
                        "supporting_statement": line,
                        "mentioned_constraints": ["Additional testing"] if "testing" in line.lower() else [],
                        "mentioned_risks": ["Vulnerabilities identified"] if "vulnerabilit" in line.lower() else [],
                        "mentioned_benefits": ["Stability"],
                        "extraction_confidence": 0.92,
                        "evidence_references": [{
                            "chunk_id": "mock-chunk",
                            "quoted_text": line,
                            "evidence_relation": "SUPPORTS"
                        }]
                    })
            return {"rationales": rationales}

        elif schema_type == "relationship":
            relationships = []
            for line in lines:
                if "because" in line.lower() or "due to" in line.lower():
                    relationships.append({
                        "source_record_id": "rec-claim-001",
                        "source_record_type": "RATIONALE",
                        "target_record_id": "rec-dec-001",
                        "target_record_type": "DECISION",
                        "relationship_type": "RATIONALE_SUPPORTS_DECISION",
                        "extraction_confidence": 0.90,
                        "resolution_status": "EXPLICIT_IN_SOURCE",
                        "evidence_references": [{
                            "chunk_id": "mock-chunk",
                            "quoted_text": line,
                            "evidence_relation": "SUPPORTS"
                        }]
                    })
            return {"relationships": relationships}

        elif schema_type == "entity":
            entities = []
            for line in lines:
                words = line.split()
                for word in words:
                    cleaned_w = word.strip(",.:;()[]\"'")
                    if cleaned_w and cleaned_w[0].isupper() and len(cleaned_w) > 2:
                        ent_type = "EMPLOYEE" if cleaned_w.lower() in ["alex", "sarah", "john", "david", "elena", "maria"] else "ORGANIZATION"
                        if "project" in line.lower() or cleaned_w.startswith("PRJ"):
                            ent_type = "PROJECT"
                        entities.append({
                            "original_text": cleaned_w,
                            "entity_type": ent_type,
                            "canonical_entity_id": f"ENT-{cleaned_w.upper()}",
                            "canonical_entity_type": ent_type,
                            "resolution_status": "RESOLVED",
                            "mention_context": line[:100],
                            "extraction_confidence": 0.88,
                            "evidence_references": [{
                                "chunk_id": "mock-chunk",
                                "quoted_text": cleaned_w,
                                "evidence_relation": "SUPPORTS"
                            }]
                        })
            return {"entities": entities}

        return {"result": lines[0] if lines else ""}


class ProductionLLMProvider(BaseLLMProvider):
    """
    Production-grade LLM Provider for Google Gemini or OpenAI compatible endpoints.
    Uses HTTPX with configurable timeouts and authentication.
    """

    def __init__(self, api_key: str, model: str = "gemini-2.5-flash", provider_type: str = "gemini", timeout: float = 60.0):
        self.api_key = api_key
        self.model = model
        self.provider_type = provider_type.lower()
        self.timeout = timeout

    def generate(self, request: LLMRequest) -> LLMResponse:
        if not self.api_key:
            raise LLMProviderError("LLM API Key is missing. Configure LLM_API_KEY environment variable.")

        start_time = time.time()

        if self.provider_type == "openai":
            url = "https://api.openai.com/v1/chat/completions"
            headers = {
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
            }
            messages = []
            if request.system_prompt:
                messages.append({"role": "system", "content": request.system_prompt})
            messages.append({"role": "user", "content": request.prompt})
            payload = {
                "model": self.model if "gpt" in self.model else "gpt-4o-mini",
                "messages": messages,
                "temperature": request.temperature,
                "max_tokens": request.max_tokens,
                "response_format": {"type": "json_object"},
            }
        else:
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{self.model}:generateContent?key={self.api_key}"
            headers = {"Content-Type": "application/json"}
            payload = {
                "contents": [{"parts": [{"text": request.prompt}]}],
                "generationConfig": {
                    "temperature": request.temperature,
                    "maxOutputTokens": request.max_tokens,
                    "responseMimeType": "application/json",
                }
            }

        try:
            with httpx.Client(timeout=self.timeout) as client:
                res = client.post(url, headers=headers, json=payload)
                if res.status_code == 429:
                    from backend.app.extraction.exceptions import LLMRateLimitError
                    raise LLMRateLimitError("LLM rate limit reached (HTTP 429).")
                if res.status_code != 200:
                    raise LLMProviderError(f"LLM API request failed with code {res.status_code}: {res.text}")

                data = res.json()
                if self.provider_type == "openai":
                    raw_text = data["choices"][0]["message"]["content"]
                else:
                    raw_text = data["candidates"][0]["content"]["parts"][0]["text"]

                clean_json_str = clean_json_markdown(raw_text)
                structured = json.loads(clean_json_str)

                duration = time.time() - start_time
                p_tokens = token_manager.estimate_tokens(request.prompt)
                c_tokens = token_manager.estimate_tokens(raw_text)
                token_manager.record_usage(p_tokens, c_tokens)

                return LLMResponse(
                    raw_text=raw_text,
                    structured_data=structured,
                    provider=self.provider_type,
                    model=self.model,
                    prompt_tokens=p_tokens,
                    completion_tokens=c_tokens,
                    total_tokens=p_tokens + c_tokens,
                    duration_seconds=duration,
                    is_mock=False,
                )
        except httpx.TimeoutException:
            raise LLMTimeoutError(f"LLM call timed out after {self.timeout}s.")
        except (httpx.ConnectError, httpx.NetworkError):
            logger.error("Live LLM network unreachable. Raising explicit LLMProviderError.")
            raise LLMProviderError("Production LLM provider connection failed.")
        except Exception as e:
            if isinstance(e, (LLMProviderError, LLMTimeoutError)):
                raise
            # Never leak API keys or raw URLs in error messages
            safe_msg = str(e).replace(self.api_key, "[REDACTED]") if self.api_key else str(e)
            raise LLMProviderError(f"Unexpected error in LLM execution: {safe_msg}")


def get_llm_provider() -> BaseLLMProvider:
    """
    Returns configured LLM provider instance.
    Production strictly forbids MockLLMProvider and fails closed if API key is missing.
    Explicitly configured real providers fail clearly if LLM_API_KEY is absent.
    """
    is_prod = settings.ENVIRONMENT.lower() == "production"
    provider_name = (settings.LLM_PROVIDER or "").lower()

    if is_prod:
        if settings.USE_MOCK_LLM or provider_name == "mock":
            raise LLMProviderError("MockLLMProvider is forbidden in production.")
        if provider_name not in ["gemini", "openai"] or not settings.LLM_API_KEY:
            raise LLMProviderError("Production LLM configuration invalid: valid LLM_PROVIDER and LLM_API_KEY are required.")
        return ProductionLLMProvider(
            api_key=settings.LLM_API_KEY,
            model=settings.LLM_MODEL,
            provider_type=provider_name,
            timeout=float(settings.LLM_TIMEOUT_SECONDS),
        )

    if provider_name == "mock" or settings.USE_MOCK_LLM:
        return MockLLMProvider()

    if provider_name in ["gemini", "openai"]:
        if not settings.LLM_API_KEY:
            raise LLMProviderError(f"LLM_API_KEY is missing for configured provider '{provider_name}'.")
        return ProductionLLMProvider(
            api_key=settings.LLM_API_KEY,
            model=settings.LLM_MODEL,
            provider_type=provider_name,
            timeout=float(settings.LLM_TIMEOUT_SECONDS),
        )

    raise LLMProviderError(f"Unsupported LLM_PROVIDER: '{settings.LLM_PROVIDER}'.")
