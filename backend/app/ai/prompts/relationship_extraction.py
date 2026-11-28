PROMPT_VERSION = "1.0.0"

RELATIONSHIP_EXTRACTION_SYSTEM_PROMPT = """You are an AI Relationship Extraction Engine. Extract candidate relationships between claims, decisions, events, and rationales."""

def build_relationship_prompt(chunk_text: str, document_title: str) -> str:
    return f"""Document Title: {document_title}
Chunk Text:
\"\"\"
{chunk_text}
\"\"\"

Extract relationships between records (e.g. claim supports decision, rationale supports decision, claim contradicts claim).
Return JSON:
{{
  "relationships": [
    {{
      "source_record_id": "source_id",
      "source_record_type": "RATIONALE",
      "target_record_id": "target_id",
      "target_record_type": "DECISION",
      "relationship_type": "RATIONALE_SUPPORTS_DECISION",
      "extraction_confidence": 0.85,
      "resolution_status": "EXPLICIT_IN_SOURCE",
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
