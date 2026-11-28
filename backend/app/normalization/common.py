import re
import unicodedata
from difflib import SequenceMatcher
from typing import Optional, Tuple


def normalize_text(text: str) -> str:
    """Normalize text: strip, lowercase, remove excess whitespace and diacritics."""
    if not text:
        return ""
    # Unicode normalize
    text = unicodedata.normalize("NFKD", text)
    # Lowercase
    text = text.lower()
    # Replace punctuation and special characters with single space
    text = re.sub(r"[^\w\s]", " ", text)
    # Collapse multiple whitespaces
    text = re.sub(r"\s+", " ", text).strip()
    return text


def compute_string_similarity(s1: str, s2: str) -> float:
    """
    Compute string similarity using SequenceMatcher and token overlap.
    Returns a score between 0.0 and 1.0.
    """
    n1 = normalize_text(s1)
    n2 = normalize_text(s2)
    if not n1 or not n2:
        return 0.0
    if n1 == n2:
        return 1.0

    seq_score = SequenceMatcher(None, n1, n2).ratio()
    tokens1 = set(n1.split())
    tokens2 = set(n2.split())
    intersection = tokens1.intersection(tokens2)
    union = tokens1.union(tokens2)
    token_score = len(intersection) / len(union) if union else 0.0

    return round(max(seq_score, 0.4 * token_score + 0.6 * seq_score), 4)


def parse_numeric_and_unit(raw_value: str) -> Tuple[Optional[float], Optional[str], Optional[str]]:
    """
    Parse currency, percentages, and quantities from text.
    Handles Indian numbering (lakh, crore) and international formats (million, billion).
    Returns (numeric_value, unit, normalized_str).
    """
    if not raw_value:
        return None, None, None

    text = raw_value.strip().lower()

    # Currency patterns
    currency = None
    if "$" in raw_value or "usd" in text or "dollar" in text:
        currency = "USD"
    elif "₹" in raw_value or "inr" in text or "rs" in text or "rupee" in text:
        currency = "INR"
    elif "€" in raw_value or "eur" in text or "euro" in text:
        currency = "EUR"
    elif "£" in raw_value or "gbp" in text or "pound" in text:
        currency = "GBP"

    # Percentage patterns
    if "%" in text or "percent" in text:
        match = re.search(r"(\d+(?:\.\d+)?)", text)
        if match:
            val = float(match.group(1))
            return val, "PERCENT", f"{val}%"

    # Multipliers
    multiplier = 1.0
    if "crore" in text or "cr" in text.split():
        multiplier = 10_000_000.0
    elif "lakh" in text or "lac" in text:
        multiplier = 100_000.0
    elif "billion" in text or " bn" in text or text.endswith("b"):
        multiplier = 1_000_000_000.0
    elif "million" in text or " mn" in text or text.endswith("m"):
        multiplier = 1_000_000.0
    elif "thousand" in text or " k" in text or text.endswith("k"):
        multiplier = 1_000.0

    # Extract base number
    cleaned = re.sub(r"[^\d\.]", "", text.split()[0] if text else "")
    # Try finding first float in text
    number_match = re.search(r"(\d+(?:,\d+)*(?:\.\d+)?)", text)
    if number_match:
        raw_num_str = number_match.group(1).replace(",", "")
        try:
            val = float(raw_num_str) * multiplier
            unit = currency or ("COUNT" if multiplier > 1 else None)
            norm_str = f"{unit} {val:,.2f}" if unit else f"{val:,.2f}"
            return val, unit, norm_str
        except ValueError:
            pass

    return None, currency, raw_value
