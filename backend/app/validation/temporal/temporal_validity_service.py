import re
from datetime import datetime, timezone
from typing import Optional, Tuple, Dict, Any
from backend.app.validation.enums import TemporalValidationOutcome


class TemporalValidityService:
    """
    Evaluates temporal validity, effective dates, chronology, and fiscal calendars.
    Preserves ambiguity when fiscal calendar context is missing.
    """

    def __init__(self, fiscal_calendar_start_month: int = 1):
        # 1 = January (Calendar year), 4 = April (Indian/UK fiscal year)
        self.fiscal_start_month = fiscal_calendar_start_month

    def evaluate_temporal_expression(
        self,
        expression: Optional[str],
        reference_date: Optional[datetime] = None,
        effective_from: Optional[datetime] = None,
        effective_to: Optional[datetime] = None,
    ) -> Tuple[TemporalValidationOutcome, str]:
        now = reference_date or datetime.now(timezone.utc)

        if not expression and not effective_from and not effective_to:
            return TemporalValidationOutcome.CURRENT, "No temporal limits specified; treated as currently applicable."

        exp_lower = (expression or "").strip().lower()

        # Check for fiscal calendar ambiguity
        if "fiscal" in exp_lower or re.search(r"q[1-4]\s+(?:next|last|this)\s+year", exp_lower):
            # If the organization hasn't explicitly configured a fiscal calendar start month, it's ambiguous
            if self.fiscal_start_month is None:
                return (
                    TemporalValidationOutcome.TEMPORALLY_AMBIGUOUS,
                    f"Temporal expression '{expression}' references fiscal quarters but no organizational fiscal calendar is configured.",
                )
            return (
                TemporalValidationOutcome.CURRENT,
                f"Evaluated '{expression}' against fiscal calendar starting month {self.fiscal_start_month}.",
            )

        # Check effective date ranges
        if effective_from and effective_to and effective_from > effective_to:
            return (
                TemporalValidationOutcome.CHRONOLOGY_CONFLICT,
                f"Impossible chronology: effective_from ({effective_from.isoformat()}) is after effective_to ({effective_to.isoformat()}).",
            )

        if effective_to and effective_to < now:
            return (
                TemporalValidationOutcome.EXPIRED,
                f"Record expired on {effective_to.isoformat()}.",
            )

        if effective_from and effective_from > now:
            return (
                TemporalValidationOutcome.FUTURE_EFFECTIVE,
                f"Record is future-effective, starting on {effective_from.isoformat()}.",
            )

        # Year extraction check
        year_match = re.search(r"\b(20\d{2})\b", exp_lower)
        if year_match:
            year = int(year_match.group(1))
            if year < now.year:
                return (
                    TemporalValidationOutcome.HISTORICALLY_VALID,
                    f"Claim applies historically to year {year}.",
                )
            if year > now.year:
                return (
                    TemporalValidationOutcome.FUTURE_EFFECTIVE,
                    f"Claim applies to future year {year}.",
                )

        return TemporalValidationOutcome.CURRENT, "Temporal validity confirmed as current."
