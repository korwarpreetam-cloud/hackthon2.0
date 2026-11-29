import re
from datetime import datetime, timezone, timedelta
from typing import Optional, Dict, Any, List, Tuple
from sqlalchemy.orm import Session
from pydantic import BaseModel, Field

from backend.app.temporal.temporal_engine import TemporalQueryEngine
from backend.app.temporal.reconstruction_service import HistoricalReconstructionService
from backend.app.temporal.schemas import TemporalFactDTO, EntityHistoricalStateDTO
from backend.app.models.context import Project
from backend.app.models.knowledge_store import KnowledgeRecord
from backend.app.models.temporal import TemporalFact
from backend.app.knowledge_store.access.knowledge_access_service import KnowledgeAccessService


class HistoricalAnswerDTO(BaseModel):
    query_text: str
    interpreted_valid_date: Optional[datetime] = None
    interpreted_known_at_date: Optional[datetime] = None
    interpretation_mode: str = "VALID_TIME"  # VALID_TIME, KNOWN_AT_TIME, CURRENT_OR_TIMELINE
    subject_entity_id: Optional[str] = None
    predicate: Optional[str] = None
    historical_state: Dict[str, Any] = Field(default_factory=dict)
    conflicting_facts: List[Dict[str, Any]] = Field(default_factory=list)
    clarification_needed: bool = False
    clarification_options: List[str] = Field(default_factory=list)
    answer_text: str
    uncertainty_status: str  # CONFIDENTLY_SUPPORTED, INSUFFICIENT_EVIDENCE, AMBIGUOUS_SUBJECT, UNRESOLVED_SUBJECT, PARTIAL_OR_UNVERIFIED_EVIDENCE, CONFLICTING_EVIDENCE, REVOKED, RETROACTIVE_UPDATE
    citations: List[Dict[str, Any]] = Field(default_factory=list)
    corrections_or_reversals: List[str] = Field(default_factory=list)


class HistoricalIntelligenceService:
    """
    Synthesizes natural-language answers for historical and bitemporal queries.
    Determines facts via the TemporalQueryEngine, refuses to guess ambiguous subjects/dates,
    preserves ties/conflicts, and enforces strict evidence & authorization grounding.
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

    def _extract_date_reference(
        self,
        text: str,
        reference_time: Optional[datetime] = None,
    ) -> Tuple[Optional[datetime], bool, bool]:
        """
        Parses explicit dates (with or without year), ISO dates, and relative dates
        anchored to `reference_time` (defaults to current UTC time).
        Returns: (datetime_or_None, is_known_at, year_was_inferred)
        """
        ref = reference_time or datetime.now(timezone.utc)
        lower = text.lower()
        is_known_at = any(
            phrase in lower
            for phrase in [
                "did the system know", "did we know", "known on", "known at",
                "recorded on", "recorded at", "discovered on", "learned on",
            ]
        )

        # 1. ISO date YYYY-MM-DD
        iso_match = re.search(r"\b(\d{4})-(\d{2})-(\d{2})\b", lower)
        if iso_match:
            y, m, d = int(iso_match.group(1)), int(iso_match.group(2)), int(iso_match.group(3))
            try:
                return datetime(y, m, d, 12, 0, 0, tzinfo=timezone.utc), is_known_at, False
            except ValueError:
                pass

        # 2. Relative terms anchored to reference_time
        if any(w in lower for w in ["today", "currently", "right now", "as of now"]):
            return ref, is_known_at, False
        if "yesterday" in lower:
            return ref - timedelta(days=1), is_known_at, False
        if "last week" in lower:
            return ref - timedelta(days=7), is_known_at, False
        if "last month" in lower:
            return ref - timedelta(days=30), is_known_at, False

        month_pat = "(january|february|march|april|may|june|july|august|september|october|november|december|jan|feb|mar|apr|jun|jul|aug|sep|oct|nov|dec)"

        # 3. Day + Month (+ optional Year): e.g. "3 January 2025" or "3 January"
        match1 = re.search(rf"\b(\d{{1,2}})(?:st|nd|rd|th)?\s+{month_pat}(?:,?\s+(\d{{4}}))?\b", lower)
        if match1:
            day = int(match1.group(1))
            month = self.MONTH_MAP[match1.group(2)]
            year = int(match1.group(3)) if match1.group(3) else ref.year
            try:
                return datetime(year, month, day, 12, 0, 0, tzinfo=timezone.utc), is_known_at, (match1.group(3) is None)
            except ValueError:
                pass

        # 4. Month + Day (+ optional Year): e.g. "January 3, 2025" or "January 3"
        match2 = re.search(rf"\b{month_pat}\s+(\d{{1,2}})(?:st|nd|rd|th)?(?:,?\s+(\d{{4}}))?\b", lower)
        if match2:
            month = self.MONTH_MAP[match2.group(1)]
            day = int(match2.group(2))
            year = int(match2.group(3)) if match2.group(3) else ref.year
            try:
                return datetime(year, month, day, 12, 0, 0, tzinfo=timezone.utc), is_known_at, (match2.group(3) is None)
            except ValueError:
                pass

        # 5. Month only (+ optional Year): e.g. "in January 2025" or "in January"
        match3 = re.search(rf"\bin\s+{month_pat}(?:\s+(\d{{4}}))?\b", lower)
        if match3:
            month = self.MONTH_MAP[match3.group(1)]
            year = int(match3.group(2)) if match3.group(2) else ref.year
            return datetime(year, month, 15, 12, 0, 0, tzinfo=timezone.utc), is_known_at, (match3.group(2) is None)

        return None, is_known_at, False

    def _resolve_subject(
        self,
        query_text: str,
        allowed_classes: List[str],
    ) -> Tuple[Optional[str], List[str]]:
        """
        Deterministically resolves subject entity from authorized Projects, KnowledgeRecords,
        or TemporalFacts without silently falling back to a hardcoded demo project.
        Returns: (resolved_id_or_None, candidate_matches_for_clarification)
        """
        lower = query_text.lower()
        candidates: Dict[str, str] = {}

        # 1. Check Projects
        projects = self.db.query(Project).all()
        for p in projects:
            name_l = (p.canonical_name or "").lower()
            code_l = (p.project_code or "").lower()
            if (name_l and name_l in lower) or (code_l and code_l in lower) or p.id.lower() in lower:
                candidates[p.id] = p.canonical_name
            else:
                # Token overlap for multi-word project names (e.g. "Cloud Migration" or "Phoenix")
                tokens = [t for t in re.split(r"\W+", name_l) if len(t) >= 4 and t not in ("project", "initiative", "system")]
                if any(re.search(rf"\b{re.escape(t)}\b", lower) for t in tokens):
                    candidates[p.id] = p.canonical_name

        # 2. Check authorized KnowledgeRecords
        records = (
            self.db.query(KnowledgeRecord)
            .filter(KnowledgeRecord.classification.in_(allowed_classes))
            .all()
        )
        for r in records:
            if r.record_type == "PROJECT" and r.project_id and r.project_id in candidates:
                continue
            title_l = (r.title or "").lower()
            canon_l = (r.canonical_identifier or "").lower()
            if (title_l and title_l in lower) or (canon_l and canon_l in lower) or r.id.lower() in lower:
                candidates[r.id] = r.title

        # 3. Check authorized TemporalFact subject_entity_ids directly mentioned
        tf_subjects = (
            self.db.query(TemporalFact.subject_entity_id)
            .filter(TemporalFact.classification.in_(allowed_classes))
            .distinct()
            .all()
        )
        for (sid,) in tf_subjects:
            if sid and sid.lower() in lower:
                candidates.setdefault(sid, sid)

        if len(candidates) == 1:
            return next(iter(candidates.keys())), []
        if len(candidates) > 1:
            return None, [f"{cid} ({cname})" for cid, cname in candidates.items()]
        return None, []

    def answer_historical_query(
        self,
        query_text: str,
        subject_entity_id: Optional[str] = None,
        caller_role: Optional[str] = "EMPLOYEE",
        reference_time: Optional[datetime] = None,
    ) -> HistoricalAnswerDTO:
        effective_role = caller_role or "EMPLOYEE"
        allowed_classes = KnowledgeAccessService(self.db).get_allowed_classifications(effective_role)

        extracted_date, is_known_at, year_inferred = self._extract_date_reference(
            query_text, reference_time=reference_time
        )

        valid_at = None if is_known_at else extracted_date
        known_at = extracted_date if is_known_at else None
        interp_mode = "KNOWN_AT_TIME" if is_known_at else ("VALID_TIME" if extracted_date else "CURRENT_OR_TIMELINE")

        # Resolve subject cleanly without guessing
        subj = subject_entity_id
        if not subj:
            subj, ambiguous_candidates = self._resolve_subject(query_text, allowed_classes)
            if ambiguous_candidates:
                return HistoricalAnswerDTO(
                    query_text=query_text,
                    interpreted_valid_date=valid_at,
                    interpreted_known_at_date=known_at,
                    interpretation_mode=interp_mode,
                    subject_entity_id=None,
                    clarification_needed=True,
                    clarification_options=ambiguous_candidates,
                    answer_text=(
                        f"Your query matched multiple possible subjects: {', '.join(ambiguous_candidates)}. "
                        "Please specify which project or entity you are asking about."
                    ),
                    uncertainty_status="AMBIGUOUS_SUBJECT",
                )
            if not subj:
                return HistoricalAnswerDTO(
                    query_text=query_text,
                    interpreted_valid_date=valid_at,
                    interpreted_known_at_date=known_at,
                    interpretation_mode=interp_mode,
                    subject_entity_id=None,
                    clarification_needed=True,
                    answer_text=(
                        "Could not identify a known project or entity in your query, or you lack access to matching records. "
                        "Please specify an explicit project or entity identifier."
                    ),
                    uncertainty_status="UNRESOLVED_SUBJECT",
                )

        # Query bitemporal facts (authorization filtered inside engine)
        facts = self.engine.query_bitemporal(
            valid_at=valid_at,
            known_at=known_at,
            subject_entity_id=subj,
            caller_role=effective_role,
        )

        citations: List[Dict[str, Any]] = []
        corrections: List[str] = []
        grouped_by_pred: Dict[str, List[Any]] = {}

        for f in facts:
            grouped_by_pred.setdefault(f.predicate, []).append(f)
            if f.source_document_id or f.source_evidence_id:
                citations.append({
                    "predicate": f.predicate,
                    "value": f.object_value,
                    "source_document_id": f.source_document_id,
                    "source_document_version": f.source_document_version,
                    "evidence_id": f.source_evidence_id,
                    "chunk_id": f.source_chunk_id,
                    "validation_status": f.validation_status,
                    "valid_from": f.valid_from.isoformat() if f.valid_from else None,
                    "recorded_at": f.recorded_at.isoformat() if f.recorded_at else None,
                })
            if f.change_type in ["CORRECTION", "RETROACTIVE_CORRECTION", "REVOCATION"]:
                corrections.append(f"{f.predicate}: {f.change_reason or f.change_type}")

        # Preserve ties / conflicting values instead of overwriting dictionary keys
        state: Dict[str, Any] = {}
        conflicting_facts: List[Dict[str, Any]] = []
        for pred, pred_facts in grouped_by_pred.items():
            distinct_vals = []
            for pf in pred_facts:
                val = pf.numeric_value if pf.numeric_value is not None else pf.object_value
                if val not in distinct_vals:
                    distinct_vals.append(val)
            if len(distinct_vals) == 1:
                state[pred] = distinct_vals[0]
            else:
                state[pred] = distinct_vals
                conflicting_facts.append({
                    "predicate": pred,
                    "conflicting_values": distinct_vals,
                    "fact_ids": [pf.id for pf in pred_facts],
                })

        date_label = f"as of {extracted_date.strftime('%d %B %Y')}" if extracted_date else "across recorded timeline (no specific date provided)"
        type_label = "System Transaction Knowledge" if is_known_at else ("Valid Organizational State" if extracted_date else "Unfiltered Timeline")

        if not facts:
            ans_text = (
                f"No verified facts were found for {subj} {date_label} ({type_label}). "
                f"The requested historical state was unknown or not yet recorded."
            )
            uncertainty = "INSUFFICIENT_EVIDENCE"
        else:
            lines = [f"Historical Reconstruction for {subj} ({type_label} {date_label}):"]
            if year_inferred:
                lines.append(f"(Note: Year was not specified in query; interpreted using reference year {extracted_date.year}.)")
            for pred, val in state.items():
                if isinstance(val, list):
                    lines.append(f"- {pred.replace('_', ' ').capitalize()}: CONFLICTING VALUES {val}")
                else:
                    unit = " INR" if isinstance(val, (int, float)) and val > 10000 else ""
                    lines.append(f"- {pred.replace('_', ' ').capitalize()}: {val}{unit}")

            if corrections:
                lines.append("\nLifecycle / Reversal Notes:")
                for c in corrections:
                    lines.append(f"• {c}")

            ans_text = "\n".join(lines)

            has_supported_validation = all(
                (f.validation_status or "").upper() in ("SUPPORTED", "VERIFIED", "CONFIRMED")
                for f in facts
            )
            has_citations = len(citations) > 0

            if conflicting_facts:
                uncertainty = "CONFLICTING_EVIDENCE"
            elif any(f.status == "REVOKED" or f.object_value == "REVOKED" for f in facts):
                uncertainty = "REVOKED"
            elif not has_supported_validation or not has_citations:
                uncertainty = "PARTIAL_OR_UNVERIFIED_EVIDENCE"
            elif any(f.is_retroactive for f in facts):
                uncertainty = "RETROACTIVE_UPDATE"
            else:
                uncertainty = "CONFIDENTLY_SUPPORTED"

        return HistoricalAnswerDTO(
            query_text=query_text,
            interpreted_valid_date=valid_at,
            interpreted_known_at_date=known_at,
            interpretation_mode=interp_mode,
            subject_entity_id=subj,
            historical_state=state,
            conflicting_facts=conflicting_facts,
            clarification_needed=(extracted_date is None and len(facts) > 0 and "when" not in query_text.lower()),
            answer_text=ans_text,
            uncertainty_status=uncertainty,
            citations=citations,
            corrections_or_reversals=corrections,
        )
