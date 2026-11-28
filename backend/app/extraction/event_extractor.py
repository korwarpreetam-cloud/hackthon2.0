import uuid
from typing import List, Dict, Any
from pydantic import BaseModel

from backend.app.ai.llm_client import llm_client
from backend.app.ai.prompt_manager import prompt_manager
from backend.app.extraction.schemas import EventItem, EvidenceItem
from backend.app.extraction.evidence_extractor import evidence_extractor
from backend.app.models.document import DocumentChunk


class EventExtractionResult(BaseModel):
    events: List[EventItem]


class EventExtractor:
    """
    Event Extraction Engine.
    Identifies organizational events, meetings, milestones, incidents, and releases.
    Extracts participants, time expressions, locations, and grounds evidence.
    """

    def extract_from_chunk(
        self,
        chunk: DocumentChunk,
        document_id: str,
        source_id: str,
        document_title: str = "Document",
    ) -> List[EventItem]:
        system_prompt, prompt = prompt_manager.get_event_prompt(
            chunk_text=chunk.text or "",
            document_title=document_title,
        )

        result: EventExtractionResult = llm_client.generate_structured(
            prompt=prompt,
            target_schema=EventExtractionResult,
            schema_type="event",
            system_prompt=system_prompt,
        )

        extracted_events: List[EventItem] = []
        for ev in result.events:
            ev.event_id = ev.event_id or str(uuid.uuid4())
            ev.document_id = document_id
            ev.source_id = source_id
            ev.chunk_id = chunk.id

            grounded_ev = []
            for ref in ev.evidence_references:
                ev_item = evidence_extractor.extract_and_ground_evidence(
                    quoted_text=ref.quoted_text,
                    chunk=chunk,
                    evidence_relation=ref.evidence_relation,
                )
                grounded_ev.append(ev_item)

            if not grounded_ev and ev.event_description:
                grounded_ev.append(
                    evidence_extractor.extract_and_ground_evidence(
                        quoted_text=ev.event_description,
                        chunk=chunk,
                    )
                )

            ev.evidence_references = grounded_ev
            extracted_events.append(ev)

        return extracted_events


event_extractor = EventExtractor()
