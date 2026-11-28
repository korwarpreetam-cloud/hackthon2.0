import hashlib
from typing import Optional
from backend.app.normalization.common import normalize_text


def compute_claim_fingerprint(
    subject_canonical_id: Optional[str],
    predicate: str,
    object_canonical_id: Optional[str] = None,
    object_value: Optional[str] = None,
    object_unit: Optional[str] = None,
    temporal_anchor: Optional[str] = None,
) -> str:
    """
    Computes deterministic SHA-256 fingerprint for a normalized claim.
    Claims with identical fingerprints are exact semantic duplicates.
    """
    norm_sub = subject_canonical_id or "NONE"
    norm_pred = normalize_text(predicate)
    norm_obj = object_canonical_id or normalize_text(object_value or "")
    norm_unit = (object_unit or "").upper()
    norm_temp = normalize_text(temporal_anchor or "")

    key = f"{norm_sub}:{norm_pred}:{norm_obj}:{norm_unit}:{norm_temp}"
    return hashlib.sha256(key.encode("utf-8")).hexdigest()
