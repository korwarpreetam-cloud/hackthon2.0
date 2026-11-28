import pytest
from pydantic import BaseModel
from typing import List

from backend.app.ai.structured_output import clean_json_markdown, parse_and_validate_structured_output
from backend.app.ai.retry_handler import execute_with_retry
from backend.app.ai.token_manager import token_manager
from backend.app.ai.llm_provider import MockLLMProvider
from backend.app.ai.llm_client import LLMClient
from backend.app.ai.schemas import LLMRequest
from backend.app.extraction.exceptions import SchemaValidationError, LLMTimeoutError


class SampleItem(BaseModel):
    name: str
    count: int


class SampleResult(BaseModel):
    items: List[SampleItem]


def test_clean_json_markdown():
    raw_md = "```json\n{\"items\": [{\"name\": \"test\", \"count\": 5}]}\n```"
    cleaned = clean_json_markdown(raw_md)
    assert cleaned == "{\"items\": [{\"name\": \"test\", \"count\": 5}]}"


def test_structured_output_validation():
    raw_json = "{\"items\": [{\"name\": \"item1\", \"count\": 10}]}"
    validated = parse_and_validate_structured_output(raw_json, SampleResult)
    assert isinstance(validated, SampleResult)
    assert len(validated.items) == 1
    assert validated.items[0].name == "item1"

    # Invalid JSON raises SchemaValidationError
    with pytest.raises(SchemaValidationError):
        parse_and_validate_structured_output("not valid json", SampleResult)

    # Invalid schema raises SchemaValidationError
    with pytest.raises(SchemaValidationError):
        parse_and_validate_structured_output("{\"items\": [{\"name\": 123}]}", SampleResult)


def test_token_manager_tracking():
    initial_tokens = token_manager.total_tokens
    estimated = token_manager.estimate_tokens("Hello world from testing")
    assert estimated > 0
    token_manager.record_usage(estimated, 0)
    assert token_manager.total_tokens == initial_tokens + estimated


def test_retry_handler_success_and_failure():
    # Successful execution
    res = execute_with_retry(lambda: 42, max_retries=2)
    assert res == 42

    # Retrying on failure
    attempts = 0
    def flaky():
        nonlocal attempts
        attempts += 1
        if attempts < 2:
            raise LLMTimeoutError("Temporary timeout")
        return "success"

    flaky_res = execute_with_retry(flaky, max_retries=3, initial_delay=0.01)
    assert flaky_res == "success"
    assert attempts == 2


def test_mock_llm_provider_offline():
    provider = MockLLMProvider()
    req = LLMRequest(
        prompt="The team completed the migration on time.",
        expected_schema="claim",
    )
    resp = provider.generate(req)
    assert resp.raw_text != ""
    assert "claims" in resp.structured_data
    assert len(resp.structured_data["claims"]) >= 1
