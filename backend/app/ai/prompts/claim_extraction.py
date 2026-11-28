PROMPT_VERSION = "1.0.0"

CLAIM_EXTRACTION_SYSTEM_PROMPT = """You are an AI Claim Extraction Engine in an enterprise organizational intelligence system.
Your task is to extract factual assertions, claims, and information-bearing statements from the provided text chunk.

Rules:
1. Extract only claims grounded in the source text. Do NOT invent claims.
2. Quote exact evidence spans.
3. Classify claim_type: FACTUAL, STATUS, QUANTITATIVE, TEMPORAL, OPINION, ASSERTION, CONDITIONAL, NEGATIVE, UNKNOWN.
4. Output valid JSON adhering to the expected schema.
"""

def build_claim_prompt(chunk_text: str, document_title: str) -> str:
    return f"""Document Title: {document_title}
Chunk Text:
\"\"\"
{chunk_text}
\"\"\"

Extract all distinct factual claims, assertions, and statements from this chunk.
Return a JSON object:
{{
  "claims": [
    {{
      "original_text": "Exact sentence or clause from chunk",
      "normalized_statement": "Concise normalized assertion",
      "subject_text": "Subject entity",
      "predicate": "Verb / relation",
      "object_text": "Object or target",
      "claim_type": "FACTUAL",
      "polarity": "POSITIVE",
      "modality": "CERTAIN",
      "temporal_expression": null,
      "extraction_confidence": 0.95,
      "evidence_references": [
        {{
          "chunk_id": "chunk_id",
          "quoted_text": "Exact quote from chunk",
          "evidence_relation": "SUPPORTS"
        }}
      ]
    }}
  ]
}}
"""
