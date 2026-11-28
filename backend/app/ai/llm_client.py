import logging
from typing import Type, TypeVar, Optional, Dict, Any
from pydantic import BaseModel

from backend.app.core.config import settings
from backend.app.ai.schemas import LLMRequest, LLMResponse
from backend.app.ai.llm_provider import BaseLLMProvider, MockLLMProvider, ProductionLLMProvider
from backend.app.ai.retry_handler import execute_with_retry
from backend.app.ai.structured_output import parse_and_validate_structured_output

logger = logging.getLogger("ai.client")

T = TypeVar("T", bound=BaseModel)


class LLMClient:
    """
    Unified LLM Client.
    Handles provider selection, retries, token accounting, and schema validation.
    """

    def __init__(self, provider: Optional[BaseLLMProvider] = None):
        self._custom_provider = provider

    @property
    def provider(self) -> BaseLLMProvider:
        if self._custom_provider:
            return self._custom_provider
        if settings.LLM_PROVIDER in ["gemini", "openai"] and settings.LLM_API_KEY:
            return ProductionLLMProvider(
                api_key=settings.LLM_API_KEY,
                model=settings.LLM_MODEL,
                provider_type=settings.LLM_PROVIDER,
                timeout=float(settings.LLM_TIMEOUT_SECONDS),
            )
        return MockLLMProvider()

    def generate_structured(
        self,
        prompt: str,
        target_schema: Type[T],
        schema_type: str = "general",
        system_prompt: Optional[str] = None,
        temperature: float = 0.0,
    ) -> T:
        """
        Executes an extraction request with retry and returns validated Pydantic object.
        """
        request = LLMRequest(
            prompt=prompt,
            system_prompt=system_prompt,
            temperature=temperature,
            expected_schema=schema_type,
        )

        def call():
            return self.provider.generate(request)

        response: LLMResponse = execute_with_retry(
            operation=call,
            max_retries=settings.LLM_MAX_RETRIES,
        )

        if response.structured_data:
            return target_schema.model_validate(response.structured_data)

        return parse_and_validate_structured_output(response.raw_text, target_schema)


llm_client = LLMClient()
