import json
import re
from typing import Type, TypeVar, Optional, Any, Dict
from pydantic import BaseModel, ValidationError
from backend.app.extraction.exceptions import SchemaValidationError

T = TypeVar("T", bound=BaseModel)


def clean_json_markdown(text: str) -> str:
    """Strip markdown code fence blocks if LLM wraps JSON response in ```json ... ```"""
    stripped = text.strip()
    match = re.search(r'```(?:json)?\s*([\s\S]*?)\s*```', stripped, re.IGNORECASE)
    if match:
        return match.group(1).strip()
    return stripped


def parse_and_validate_structured_output(
    raw_response: str,
    target_schema: Type[T],
) -> T:
    """
    Parses raw LLM string output into target Pydantic schema with thorough error diagnostics.
    """
    clean_json_str = clean_json_markdown(raw_response)

    try:
        data = json.loads(clean_json_str)
    except json.JSONDecodeError as e:
        raise SchemaValidationError(f"LLM output could not be parsed as valid JSON: {str(e)}\nRaw output preview: {clean_json_str[:200]}")

    try:
        return target_schema.model_validate(data)
    except ValidationError as e:
        raise SchemaValidationError(f"LLM output failed Pydantic schema validation for {target_schema.__name__}: {str(e)}")
