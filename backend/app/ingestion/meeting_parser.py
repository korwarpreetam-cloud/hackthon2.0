import json
import re
from typing import Dict, Any, List, Union
from backend.app.core.exceptions import CorruptedFileError
from backend.app.ingestion.schemas import (
    RawExtractedDocument,
    DocumentSection,
    MeetingPayload,
)


class MeetingParser:
    """
    Parser for meeting notes and transcripts.
    Supports both structured JSON payloads and unstructured transcript text
    (e.g., "[10:00] Alice: We decided to deploy on Friday.").
    Preserves speaker attribution and timestamps.
    """

    def parse(
        self,
        content: Union[bytes, str, Dict[str, Any]],
        filename: str = "meeting.json",
    ) -> RawExtractedDocument:
        # Check if JSON format
        data = None
        if isinstance(content, bytes):
            try:
                decoded = content.decode("utf-8")
                data = json.loads(decoded)
            except (json.JSONDecodeError, UnicodeDecodeError):
                data = None
        elif isinstance(content, dict):
            data = content

        if data and isinstance(data, dict) and ("meeting_title" in data or "segments" in data or "participants" in data):
            return self._parse_structured_meeting(data)

        # Fallback to parsing transcript text
        text = content.decode("utf-8", errors="replace") if isinstance(content, bytes) else str(content)
        return self._parse_transcript_text(text, filename)

    def _parse_structured_meeting(self, data: Dict[str, Any]) -> RawExtractedDocument:
        meeting = MeetingPayload.model_validate(data)
        date_str = meeting.date.isoformat() if meeting.date else None

        sections: List[DocumentSection] = []
        body_parts = []

        header = f"# Meeting: {meeting.meeting_title}"
        if date_str:
            header += f"\nDate: {date_str}"
        if meeting.participants:
            header += f"\nParticipants: {', '.join(meeting.participants)}"
        if meeting.agenda:
            header += f"\nAgenda: {meeting.agenda}"

        body_parts.append(header)

        # Transcripts / Speaker segments
        if meeting.segments:
            segment_lines = []
            for seg in meeting.segments:
                prefix = f"[{seg.timestamp}] " if seg.timestamp else ""
                line = f"{prefix}{seg.speaker}: {seg.text}"
                segment_lines.append(line)

            transcript_text = "\n".join(segment_lines)
            sections.append(
                DocumentSection(
                    title="Transcript",
                    level=2,
                    text=transcript_text,
                    metadata={"segment_count": len(meeting.segments)},
                )
            )
            body_parts.append("## Transcript\n" + transcript_text)

        # Notes
        if meeting.notes:
            sections.append(
                DocumentSection(
                    title="Notes",
                    level=2,
                    text=meeting.notes,
                )
            )
            body_parts.append("## Notes\n" + meeting.notes)

        # Action Items
        if meeting.action_items:
            actions_text = "\n".join(f"- [ ] {act}" for act in meeting.action_items)
            sections.append(
                DocumentSection(
                    title="Action Items",
                    level=2,
                    text=actions_text,
                )
            )
            body_parts.append("## Action Items\n" + actions_text)

        raw_text = "\n\n".join(body_parts)

        extracted_metadata: Dict[str, Any] = {
            "title": meeting.meeting_title,
            "date": date_str,
            "participants": meeting.participants,
            "format": "MEETING",
            **meeting.extra_metadata,
        }
        extracted_metadata = {k: v for k, v in extracted_metadata.items() if v is not None}

        return RawExtractedDocument(
            raw_text=raw_text,
            pages=[],
            sections=sections,
            tables=[],
            extracted_metadata=extracted_metadata,
        )

    def _parse_transcript_text(self, text: str, filename: str) -> RawExtractedDocument:
        # Regex for speaker lines like: [00:15:20] Alice: ... or Alice (00:15): ... or Alice: ...
        speaker_regex = re.compile(
            r'^(?:\[?(\d{1,2}:\d{2}(?::\d{2})?)\]?\s+)?([A-Z][a-zA-Z0-9_\s]{1,30}):\s+(.+)$',
            re.MULTILINE
        )

        matches = list(speaker_regex.finditer(text))
        sections: List[DocumentSection] = []

        if matches:
            for match in matches:
                timestamp, speaker, utterance = match.groups()
                speaker_clean = speaker.strip()
                sec_text = f"[{timestamp}] {speaker_clean}: {utterance.strip()}" if timestamp else f"{speaker_clean}: {utterance.strip()}"
                
                meta = {"speaker": speaker_clean}
                if timestamp:
                    meta["timestamp"] = timestamp

                sections.append(
                    DocumentSection(
                        title=f"{speaker_clean}'s Statement",
                        level=2,
                        text=sec_text,
                        metadata=meta,
                    )
                )

        extracted_metadata: Dict[str, Any] = {
            "title": filename,
            "format": "MEETING",
            "utterance_count": len(matches),
        }

        return RawExtractedDocument(
            raw_text=text,
            pages=[],
            sections=sections,
            tables=[],
            extracted_metadata=extracted_metadata,
        )


meeting_parser = MeetingParser()
