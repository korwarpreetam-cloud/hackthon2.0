PROMPT_VERSION = "1.0.0"

DECISION_EXTRACTION_SYSTEM_PROMPT = """You are an AI Decision Extraction Engine in an enterprise organizational intelligence system.
Your task is to identify organizational decisions, changes, and proposals.

Rules:
1. Preserve exactly what the source states. Do NOT infer approval from "we should" or "we plan to".
2. Use APPROVED_AS_STATED to represent source language, not system-verified authority.
3. Allowed stated_status: PROPOSED, UNDER_DISCUSSION, APPROVED_AS_STATED, REJECTED_AS_STATED, POSTPONED, CHANGED, REVERSED, SUPERSEDED_AS_STATED, UNRESOLVED, UNKNOWN.
4. Output valid JSON.
"""

def build_decision_prompt(chunk_text: str, document_title: str) -> str:
    return f"""Document Title: {document_title}
Chunk Text:
\"\"\"
{chunk_text}
\"\"\"

Extract all organizational decisions and decision proposals from this chunk.
Return a JSON object:
{{
  "decisions": [
    {{
      "decision_title": "Concise title of decision",
      "decision_description": "Full description of decision",
      "decision_action": "APPROVE",
      "decision_subject": "Subject of decision",
      "previous_value": null,
      "proposed_value": null,
      "resulting_value": null,
      "stated_status": "APPROVED_AS_STATED",
      "mentioned_decision_makers": [],
      "mentioned_approvers": [],
      "rationale_references": [],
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
