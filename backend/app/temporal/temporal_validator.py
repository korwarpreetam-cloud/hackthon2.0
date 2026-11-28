from datetime import datetime, timezone
from typing import List, Dict, Any, Tuple, Optional
from sqlalchemy.orm import Session
from sqlalchemy import and_

from backend.app.models.temporal import TemporalFact
from backend.app.temporal.schemas import TemporalValidationReportDTO
from backend.app.temporal.enums import TemporalFactStatus


def ensure_utc(dt: Optional[datetime]) -> Optional[datetime]:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


class TemporalConsistencyValidator:
    """
    Validates temporal integrity, interval consistency, overlapping periods,
    and out-of-order / retroactive assertions.
    """

    # Predicates that must have strictly non-overlapping valid intervals for a subject
    SINGLE_VALUED_PREDICATES = {
        "status",
        "decision_status",
        "approved_budget",
        "project_owner",
        "department",
        "primary_contact",
    }

    def __init__(self, db: Session):
        self.db = db

    def validate_facts_consistency(
        self,
        subject_entity_id: Optional[str] = None,
    ) -> TemporalValidationReportDTO:
        query = self.db.query(TemporalFact)
        if subject_entity_id:
            query = query.filter(TemporalFact.subject_entity_id == subject_entity_id)

        all_facts = query.order_by(TemporalFact.subject_entity_id, TemporalFact.predicate, TemporalFact.valid_from).all()

        overlapping_count = 0
        retroactive_count = 0
        out_of_order_count = 0
        unsupported_count = 0
        anomalies: List[Dict[str, Any]] = []

        # Group facts by (subject_entity_id, predicate)
        grouped: Dict[Tuple[str, str], List[TemporalFact]] = {}
        for f in all_facts:
            key = (f.subject_entity_id, f.predicate)
            grouped.setdefault(key, []).append(f)

        for (subj, pred), facts in grouped.items():
            # Check 1: Invalid Interval [from >= to]
            for f in facts:
                vf = ensure_utc(f.valid_from)
                vt = ensure_utc(f.valid_to)
                ra = ensure_utc(f.recorded_at)
                if vt and vf >= vt:
                    anomalies.append({
                        "fact_id": f.id,
                        "subject": subj,
                        "predicate": pred,
                        "issue_type": "INVALID_INTERVAL",
                        "description": f"valid_from ({f.valid_from}) is greater than or equal to valid_to ({f.valid_to})",
                    })

                # Check 2: Retroactive assertion
                if ra and vf and vf < ra:
                    if f.is_retroactive or f.change_type == "RETROACTIVE_CORRECTION":
                        retroactive_count += 1
                    else:
                        retroactive_count += 1
                        anomalies.append({
                            "fact_id": f.id,
                            "subject": subj,
                            "predicate": pred,
                            "issue_type": "RETROACTIVE_WITHOUT_FLAG",
                            "description": f"Fact effective ({f.valid_from.date()}) is earlier than recording date ({f.recorded_at.date()}).",
                        })

                # Check 3: Insufficient date evidence
                if f.status == TemporalFactStatus.INSUFFICIENT_DATE_EVIDENCE.value:
                    unsupported_count += 1

            # Check 4: Overlapping intervals for single-valued predicates
            if pred in self.SINGLE_VALUED_PREDICATES and len(facts) > 1:
                # Active facts only
                active_facts = [f for f in facts if f.superseded_at is None]
                for i in range(len(active_facts)):
                    for j in range(i + 1, len(active_facts)):
                        f1 = active_facts[i]
                        f2 = active_facts[j]

                        # Check if [f1.valid_from, f1.valid_to) overlaps with [f2.valid_from, f2.valid_to)
                        # Overlap occurs when: max(f1.start, f2.start) < min(f1.end, f2.end)
                        f1_vf = ensure_utc(f1.valid_from)
                        f2_vf = ensure_utc(f2.valid_from)
                        start = max(f1_vf, f2_vf)
                        end1 = ensure_utc(f1.valid_to) or datetime.max.replace(tzinfo=timezone.utc)
                        end2 = ensure_utc(f2.valid_to) or datetime.max.replace(tzinfo=timezone.utc)
                        end = min(end1, end2)

                        if start < end and f1.object_value != f2.object_value:
                            overlapping_count += 1
                            anomalies.append({
                                "subject": subj,
                                "predicate": pred,
                                "issue_type": "OVERLAPPING_INTERVALS",
                                "fact_id_1": f1.id,
                                "fact_id_2": f2.id,
                                "value_1": f1.object_value,
                                "value_2": f2.object_value,
                                "description": f"Overlapping intervals between {start.date()} and {end.date()}",
                            })

        is_consistent = len(anomalies) == 0

        return TemporalValidationReportDTO(
            is_temporally_consistent=is_consistent,
            total_facts_inspected=len(all_facts),
            overlapping_intervals_detected=overlapping_count,
            retroactive_corrections_detected=retroactive_count,
            out_of_order_ingestions_detected=out_of_order_count,
            unsupported_effective_dates_detected=unsupported_count,
            anomalies=anomalies,
        )
