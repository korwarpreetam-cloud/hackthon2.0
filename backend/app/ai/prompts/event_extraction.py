PROMPT_VERSION = "1.0.0"

EVENT_EXTRACTION_SYSTEM_PROMPT = """You are an AI Event Extraction Engine. Extract organizational events and milestones."""

def build_event_prompt(chunk_text: str, document_title: str) -> str:
    return f"""Document Title: {document_title}
Chunk Text:
\"\"\"
{chunk_text}
\"\"\"

Extract events, meetings, milestones, and releases.
Return JSON:
{{
  "events": [
    {{
      "event_type": "MEETING",
      "event_title": "Event title",
      "event_description": "Event description",
      "participants": [],
      "project_references": [],
      "event_time": null,
      "event_status": "COMPLETED",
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
