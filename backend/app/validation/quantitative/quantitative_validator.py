from typing import Optional, Tuple, Dict, Any
from backend.app.validation.enums import QuantitativeValidationOutcome


class QuantitativeValidator:
    """
    Validates numerical claims, units, and currency comparisons.
    Enforces strict currency comparison safeguards to prevent unsupported comparisons.
    """

    @staticmethod
    def compare_monetary_values(
        val1: float,
        unit1: Optional[str],
        val2: float,
        unit2: Optional[str],
        fx_rates: Optional[Dict[str, float]] = None,
        rate_metadata: Optional[Dict[str, Any]] = None,
    ) -> Tuple[QuantitativeValidationOutcome, Optional[Dict[str, Any]], str]:
        u1 = (unit1 or "").strip().upper()
        u2 = (unit2 or "").strip().upper()

        if not u1 or not u2:
            # Without units, comparison is ambiguous
            if val1 == val2:
                return QuantitativeValidationOutcome.VALIDATED, None, "Values match numerically without explicit units."
            return QuantitativeValidationOutcome.CALCULATION_MISMATCH, None, f"Numeric mismatch: {val1} vs {val2}."

        # Same currency
        if u1 == u2:
            if abs(val1 - val2) < 0.001:
                return QuantitativeValidationOutcome.VALIDATED, None, f"Values match: {u1} {val1:,.2f}."
            return (
                QuantitativeValidationOutcome.CALCULATION_MISMATCH,
                None,
                f"Discrepancy in {u1}: {val1:,.2f} vs {val2:,.2f}.",
            )

        # Different currencies (e.g. USD vs INR)
        pair = f"{u1}_{u2}"
        inverse_pair = f"{u2}_{u1}"

        if not fx_rates or (pair not in fx_rates and inverse_pair not in fx_rates):
            # Strict safeguard: Never compare without FX conversion basis!
            return (
                QuantitativeValidationOutcome.CURRENCY_COMPARISON_UNAVAILABLE,
                None,
                f"Cannot compare monetary values across currencies {u1} and {u2} without an explicitly selected FX conversion basis.",
            )

        # Apply FX conversion
        rate = fx_rates.get(pair) or (1.0 / fx_rates[inverse_pair])
        converted_val1 = val1 * rate

        meta = {
            "source_currency": u1,
            "target_currency": u2,
            "exchange_rate": rate,
            "rate_provider": (rate_metadata or {}).get("provider", "MANUAL_CONFIG"),
            "rate_timestamp": (rate_metadata or {}).get("timestamp", "HISTORICAL"),
            "converted_value": round(converted_val1, 2),
        }

        if abs(converted_val1 - val2) < 0.05 * val2:  # within 5% tolerance due to rate rounding
            return (
                QuantitativeValidationOutcome.VALIDATED,
                meta,
                f"Values match within FX tolerance: {u1} {val1:,.2f} ≈ {u2} {val2:,.2f} at rate {rate:.4f}.",
            )

        return (
            QuantitativeValidationOutcome.CALCULATION_MISMATCH,
            meta,
            f"Values differ after FX conversion: {u1} {val1:,.2f} = {u2} {converted_val1:,.2f} vs {u2} {val2:,.2f}.",
        )
