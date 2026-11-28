import re
import uuid
from datetime import datetime, timezone, timedelta
from typing import List, Optional, Dict, Any, Tuple
from backend.app.models.context import DocumentTemporalContext
from backend.app.models.document import Document, DocumentChunk
from backend.app.context.schemas import ResolutionStatus


class TemporalContextResolver:
    """
    Temporal Context Resolver.
    Distinguishes document_created_at, uploaded_at, recorded_at, event_time,
    and effective dates (effective_from, effective_to).
    Preserves original natural-language date expressions with deterministic validation.
    """

    def __init__(self):
        # Regex for ISO-like dates: 2026-11-20, 2026/11/20
        self.iso_date_regex = re.compile(r'\b(\d{4})[-/](\d{1,2})[-/](\d{1,2})\b')
        # Regex for effective date statements: "effective from 2026-12-01", "effective: next Tuesday", "becomes effective next Tuesday"
        self.effective_regex = re.compile(
            r'\beffective(?:\s+(?:from|date|as of))?[:\s]+([^\n,;.]{3,40})',
            re.IGNORECASE
        )
        # Regex for event/incident dates: "Incident Date: 2026-11-20", "Meeting Date: 2026-11-25"
        self.event_date_regex = re.compile(
            r'(?:incident\s+date|meeting\s+date|event\s+date|date:\s*)([^\n,;.]{4,30})',
            re.IGNORECASE
        )
        # Relative date keywords
        self.relative_days = {
            "tomorrow": 1,
            "yesterday": -1,
            "next monday": 7,
            "next tuesday": 8,
            "next wednesday": 9,
            "next thursday": 10,
            "next friday": 11,
        }

    def parse_datetime_safe(self, val: Any) -> Optional[datetime]:
        """Parse various date string formats to timezone-aware UTC datetime."""
        if not val:
            return None
        if isinstance(val, datetime):
            if val.tzinfo is None:
                return val.replace(tzinfo=timezone.utc)
            return val

        val_str = str(val).strip()
        # Clean PyMuPDF format: "D:20261125100000"
        if val_str.startswith("D:"):
            raw_digits = re.sub(r'\D', '', val_str)
            if len(raw_digits) >= 8:
                try:
                    return datetime(
                        int(raw_digits[:4]),
                        int(raw_digits[4:6]),
                        int(raw_digits[6:8]),
                        int(raw_digits[8:10]) if len(raw_digits) >= 10 else 0,
                        int(raw_digits[10:12]) if len(raw_digits) >= 12 else 0,
                        tzinfo=timezone.utc
                    )
                except Exception:
                    pass

        # Standard ISO parse
        for fmt in [
            "%Y-%m-%dT%H:%M:%S%z",
            "%Y-%m-%dT%H:%M:%SZ",
            "%Y-%m-%d %H:%M:%S",
            "%Y-%m-%d",
            "%Y/%m/%d",
            "%d-%m-%Y",
            "%d/%m/%Y",
        ]:
            try:
                dt = datetime.strptime(val_str.replace("Z", "+0000"), fmt)
                if dt.tzinfo is None:
                    dt = dt.replace(tzinfo=timezone.utc)
                return dt
            except ValueError:
                continue

        return None

    def resolve_temporal_context(
        self,
        document: Document,
        chunks: List[DocumentChunk],
        reference_date: Optional[datetime] = None,
    ) -> DocumentTemporalContext:
        meta = document.metadata_json or {}
        sys_meta = meta.get("system_metadata", {})
        source_meta = meta.get("source_metadata", {})
        fs_meta = meta.get("filesystem_metadata", {})

        # Base reference date for relative date resolution (defaults to document created_at or recorded_at)
        ref_date = reference_date or document.recorded_at or document.created_at or datetime.now(timezone.utc)

        # 1. Uploaded at
        uploaded_at = self.parse_datetime_safe(sys_meta.get("uploaded_at")) or document.created_at

        # 2. Recorded at
        recorded_at = document.recorded_at or self.parse_datetime_safe(source_meta.get("recorded_at"))

        # 3. Document Creation & Modification
        doc_created_at = (
            self.parse_datetime_safe(source_meta.get("creation_date"))
            or self.parse_datetime_safe(source_meta.get("created"))
        )
        doc_modified_at = (
            self.parse_datetime_safe(source_meta.get("modification_date"))
            or self.parse_datetime_safe(source_meta.get("modified"))
        )

        # 4. Extract time expressions and effective / event dates from content
        time_expressions: List[Dict[str, Any]] = []
        effective_from = None
        effective_to = None
        event_time = None

        full_text = document.raw_text or ""

        # Scan for explicit effective date statements
        for m in self.effective_regex.finditer(full_text):
            expr = m.group(1).strip()
            resolved_dt = self._resolve_relative_or_absolute(expr, ref_date)
            time_expressions.append({
                "original_expression": m.group(0),
                "resolved_datetime": resolved_dt.isoformat() if resolved_dt else None,
                "context_type": "EFFECTIVE_DATE",
                "confidence": 0.90 if resolved_dt else 0.40,
            })
            if resolved_dt and effective_from is None:
                effective_from = resolved_dt

        # Scan for event dates (e.g. meeting date or incident date)
        meeting_date = source_meta.get("date")
        if meeting_date:
            event_time = self.parse_datetime_safe(meeting_date)
            if event_time:
                time_expressions.append({
                    "original_expression": f"Meeting date: {meeting_date}",
                    "resolved_datetime": event_time.isoformat(),
                    "context_type": "EVENT",
                    "confidence": 1.0,
                })

        for m in self.event_date_regex.finditer(full_text):
            expr = m.group(1).strip()
            resolved_dt = self.parse_datetime_safe(expr)
            if resolved_dt:
                time_expressions.append({
                    "original_expression": m.group(0),
                    "resolved_datetime": resolved_dt.isoformat(),
                    "context_type": "EVENT",
                    "confidence": 0.95,
                })
                if event_time is None:
                    event_time = resolved_dt

        # Timezone extraction
        extracted_tz = "UTC" if uploaded_at and uploaded_at.tzinfo else None

        return DocumentTemporalContext(
            id=str(uuid.uuid4()),
            document_id=document.id,
            document_created_at=doc_created_at,
            document_modified_at=doc_modified_at,
            uploaded_at=uploaded_at,
            recorded_at=recorded_at,
            event_time=event_time,
            effective_from=effective_from,
            effective_to=effective_to,
            timezone=extracted_tz,
            original_time_expressions=time_expressions,
        )

    def _resolve_relative_or_absolute(self, expr: str, ref_date: datetime) -> Optional[datetime]:
        """Resolves natural language dates deterministically."""
        clean_expr = expr.lower().strip()
        # Direct date parse
        direct_dt = self.parse_datetime_safe(expr)
        if direct_dt:
            return direct_dt

        # Relative matches
        for rel_key, delta_days in self.relative_days.items():
            if rel_key in clean_expr:
                return ref_date + timedelta(days=delta_days)

        # Year quarters: "Q3 2026"
        quarter_match = re.search(r'\bq([1-4])\s+(\d{4})\b', clean_expr)
        if quarter_match:
            q = int(quarter_match.group(1))
            year = int(quarter_match.group(2))
            month = (q - 1) * 3 + 1
            return datetime(year, month, 1, tzinfo=timezone.utc)

        return None


temporal_resolver = TemporalContextResolver()
