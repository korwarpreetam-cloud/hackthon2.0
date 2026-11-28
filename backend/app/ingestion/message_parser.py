import json
from typing import Dict, Any, List, Union
from backend.app.core.exceptions import CorruptedFileError
from backend.app.ingestion.schemas import (
    RawExtractedDocument,
    DocumentSection,
    MessagePayload,
)


class MessageParser:
    """
    Parser for message, email, and chat thread exports.
    Preserves sender, recipient, timestamp, channel, thread_id, and message_id.
    Never fabricates missing metadata.
    """

    def parse(
        self,
        content: Union[bytes, str, Dict[str, Any], List[Dict[str, Any]]],
        filename: str = "messages.json",
    ) -> RawExtractedDocument:
        if isinstance(content, bytes):
            try:
                decoded = content.decode("utf-8")
                data = json.loads(decoded)
            except Exception as e:
                raise CorruptedFileError(f"Invalid JSON message format in '{filename}': {str(e)}")
        elif isinstance(content, str):
            try:
                data = json.loads(content)
            except Exception as e:
                raise CorruptedFileError(f"Invalid JSON message string: {str(e)}")
        else:
            data = content

        messages_list = data if isinstance(data, list) else [data]
        sections: List[DocumentSection] = []
        text_lines: List[str] = []

        for idx, item in enumerate(messages_list):
            msg = MessagePayload.model_validate(item)
            time_str = msg.timestamp.isoformat() if msg.timestamp else None
            
            header_parts = []
            if msg.sender:
                header_parts.append(f"From: {msg.sender}")
            if msg.recipient:
                header_parts.append(f"To: {msg.recipient}")
            if time_str:
                header_parts.append(f"Time: {time_str}")
            if msg.channel:
                header_parts.append(f"Channel: #{msg.channel}")
            if msg.thread_id:
                header_parts.append(f"Thread: {msg.thread_id}")

            msg_header = " | ".join(header_parts)
            msg_body = msg.content

            msg_full_text = f"[{msg_header}]\nSubject: {msg.subject}\n{msg_body}" if msg.subject else f"[{msg_header}]\n{msg_body}"
            text_lines.append(msg_full_text)

            meta = {
                "message_id": msg.message_id,
                "sender": msg.sender,
                "recipient": msg.recipient,
                "channel": msg.channel,
                "thread_id": msg.thread_id,
                "timestamp": time_str,
                **msg.extra_metadata,
            }
            # Remove None values
            meta = {k: v for k, v in meta.items() if v is not None}

            sections.append(
                DocumentSection(
                    title=f"Message {msg.message_id} ({msg.sender})",
                    level=1,
                    text=msg_full_text,
                    metadata=meta,
                )
            )

        raw_text = "\n\n---\n\n".join(text_lines)

        first_sender = messages_list[0].get("sender") if messages_list else "Unknown"
        title = f"Messages export - {filename}" if len(messages_list) > 1 else f"Message from {first_sender}"

        extracted_metadata: Dict[str, Any] = {
            "title": title,
            "message_count": len(messages_list),
            "format": "MESSAGE",
        }

        return RawExtractedDocument(
            raw_text=raw_text,
            pages=[],
            sections=sections,
            tables=[],
            extracted_metadata=extracted_metadata,
        )


message_parser = MessageParser()
