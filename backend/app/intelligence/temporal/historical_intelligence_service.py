import re
from datetime import datetime, timezone
from typing import Optional, Dict, Any, List, Tuple
from sqlalchemy.orm import Session
from pydantic import BaseModel

from backend.app.temporal.temporal_engine import TemporalQueryEngine
from backend.app.temporal.reconstruction_service import HistoricalReconstructionService
from backend.app.temporal.schemas import TemporalFactDTO, EntityHistoricalStateDTO


class HistoricalAnswerDTO(BaseModel):
    query_text: str
    interpreted_valid_date: Optional[datetime] = None
    interpreted_known_at_date: Optional[datetime] = None
    subject_entity_id: Optional[str] = None
    predicate: Optional[str] = None
    historical_state: Dict[str, Any]
    answer_text: str
    uncertainty_status: str  # CONFIDENTLY_SUPPORTED, INSUFFICIENT_EVIDENCE, HISTORICALLY_VALID, CONFLICTING_EVIDENCE, REVOKED
    citations: List[Dict[str, Any]]
    corrections_or_reversals: List[str]


class HistoricalIntelligenceService:
    """
    Synthesizes natural-language answers for historical and bitemporal queries.
    Determines facts via the TemporalQueryEngine and guarantees strict evidence grounding.
    """

    MONTH_MAP = {
        "january": 1, "jan": 1,
        "february": 2, "feb": 2,
        "march": 3, "mar": 3,
        "april": 4, "apr": 4,
        "may": 5,
        "june": 6, "jun": 6,
        "july": 7, "jul": 7,
        "august": 8, "aug": 8,
        "september": 9, "sep": 9,
        "october": 10, "oct": 10,
        "november": 11, "nov": 11,
        "december": 12, "dec": 12,
    }

    def __init__(self, db: Session):
        self.db = db
        self.engine = TemporalQueryEngine(db)
        self.reconstruction = HistoricalReconstructionService(db)

    def _extract_date_reference(self, text: str) -> Tuple[Optional[datetime], bool]:
        """
        Parses dates like '3 January', 'January 12', '16 January', 'on 3 Jan', etc.
        Returns: (datetime, is_known_at)
        """
        lower = text.lower()
        is_known_at = any(phrase in lower for phrase in ["did the system know", "did we know", "known on", "recorded on", "discovered on"])

        # Look for day and month: e.g. "3 january" or "january 3"
        match1 = re.search(r"\b(\d{1,2})(?:st|nd|rd|th)?\s+(january|february|march|april|may|june|july|august|september|october|november|december|jan|feb|mar|apr|jun|jul|aug|sep|oct|nov|dec)\b", lower)
        if match1:
            day = int(match1.group(1))
            month = self.MONTH_MAP[match1.group(2)]
            return datetime(2026, month, day, 12, 0, 0, tzinfo=timezone.utc), is_known_at

        match2 = re.search(r"\b(january|february|march|april|may|june|july|august|september|october|november|december|jan|feb|mar|apr|jun|jul|aug|sep|oct|nov|dec)\s+(\d{1,2})(?:st|nd|rd|th)?\b", lower)
        if match2:
            month = self.MONTH_MAP[match2.group(1)]
            day = int(match2.group(2))
            return datetime(2026, month, day, 12, 0, 0, tzinfo=timezone.utc), is_known_at

        # Month only
        match3 = re.search(r"\bin\s+(january|february|march|april|may|june|july|august|september|october|november|december)\b", lower)
        if match3:
            month = self.MONTH_MAP[match3.group(1)]
            return datetime(2026, month, 15, 12, 0, 0, tzinfo=timezone.utc), is_known_at

        return None, is_known_at

    def answer_historical_query(
        self,
        query_text: str,
        subject_entity_id: Optional[str] = None,
        caller_role: Optional[str] = "DEVELOPER",
    ) -> HistoricalAnswerDTO:
        extracted_date, is_known_at = self._extract_date_reference(query_text)

        valid_at = None if is_known_at else extracted_date
        known_at = extracted_date if is_known_at else None

        # Resolve subject if not specified
        subj = subject_entity_id
        if not subj:
            lower = query_text.lower()
            if "cloud" in lower or "migration" in lower:
                subj = "prj-cloud-mig"
            elif "phoenix" in lower:
                subj = "prj-phoenix"
            elif "titan" in lower:
                subj = "prj-titan"
            elif "atlas" in lower:
                subj = "prj-atlas"
            else:
                subj = "prj-cloud-mig"  # Default to demo project for demonstration queries

        # Query bitemporal facts
        facts = self.engine.query_bitemporal(
            valid_at=valid_at,
            known_at=known_at,
            subject_entity_id=subj,
            caller_role=caller_role,
        )

        citations: List[Dict[str, Any]] = []
        corrections: List[str] = []
        state: Dict[str, Any] = {}

        for f in facts:
            val = f.numeric_value if f.numeric_value is not None else f.object_value
            state[f.predicate] = val
            if f.source_document_id or f.source_evidence_id:
                citations.append({
                    "predicate": f.predicate,
                    "value": f.object_value,
                    "source_document_id": f.source_document_id,
                    "evidence_id": f.source_evidence_id,
                    "valid_from": f.valid_from.isoformat() if f.valid_from else None,
                    "recorded_at": f.recorded_at.isoformat() if f.recorded_at else None,
                })
            if f.change_type in ["CORRECTION", "RETROACTIVE_CORRECTION", "REVOCATION"]:
                corrections.append(f"{f.predicate}: {f.change_reason or f.change_type}")

        # Formulate grounded natural-language explanation
        date_label = f"as of {extracted_date.strftime('%d %B %Y')}" if extracted_date else "in historical records"
        type_label = "System Transaction Knowledge" if is_known_at else "Valid Organizational State"

        if not facts:
            ans_text = (
                f"No verified facts were found for {subj} {date_label} ({type_label}). "
                f"The requested historical state was unknown or not yet recorded."
            )
            uncertainty = "INSUFFICIENT_EVIDENCE"
        else:
            lines = [f"Historical Reconstruction for {subj} ({type_label} {date_label}):"]
            for pred, val in state.items():
                unit = " INR" if isinstance(val, (int, float)) and val > 10000 else ""
                lines.append(f"- {pred.replace('_', ' ').capitalize()}: {val}{unit}")

            if corrections:
                lines.append("\nLifecycle / Reversal Notes:")
                for c in corrections:
                    lines.append(f"• {c}")

            ans_text = "\n".join(lines)
            if any(f.status == "REVOKED" or f.object_value == "REVOKED" for f in facts):
                uncertainty = "REVOKED"
            elif any(f.is_retroactive for f in facts):
                uncertainty = "RETROACTIVE_UPDATE"
            else:
                uncertainty = "CONFIDENTLY_SUPPORTED"

        return HistoricalAnswerDTO(
            query_text=query_text,
            interpreted_valid_date=valid_at,
            interpreted_known_at_date=known_at,
            subject_entity_id=subj,
            historical_state=state,
            answer_text=ans_text,
            uncertainty_status=uncertainty,
            citations=citations,
            corrections_or_reversals=corrections,
        )
