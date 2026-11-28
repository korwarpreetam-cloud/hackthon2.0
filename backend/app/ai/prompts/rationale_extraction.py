PROMPT_VERSION = "1.0.0"

RATIONALE_EXTRACTION_SYSTEM_PROMPT = """You are an AI Rationale Extraction Engine. Extract reasons, constraints, and justifications."""

def build_rationale_prompt(chunk_text: str, document_title: str) -> str:
    return f"""Document Title: {document_title}
Chunk Text:
\"\"\"
{chunk_text}
\"\"\"

Extract reasons, justifications, technical constraints, risks, and benefits.
Return JSON:
{{
  "rationales": [
    {{
      "rationale_text": "Reason statement",
      "rationale_type": "BUSINESS_JUSTIFICATION",
      "supporting_statement": "Exact statement from text",
      "mentioned_constraints": [],
      "mentioned_risks": [],
      "mentioned_benefits": [],
      "extraction_confidence": 0.90,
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
