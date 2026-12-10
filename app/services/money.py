"""Integer currency parsing and formatting helpers in bani (1 RON = 100 bani)."""

from __future__ import annotations

from decimal import Decimal, InvalidOperation


def parse_ron_to_bani(raw: str) -> int:
    """Parse a decimal RON string into exact non-negative integer bani."""
    cleaned = raw.strip()
    if not cleaned:
        raise ValueError("Amount cannot be empty")
    try:
        dec = Decimal(cleaned)
    except InvalidOperation as exc:
        raise ValueError(f"Invalid RON amount: {raw!r}") from exc

    if dec < 0:
        raise ValueError("Amount cannot be negative")

    exponent = dec.as_tuple().exponent
    if isinstance(exponent, int) and exponent < -2:
        raise ValueError("Amount cannot have more than 2 decimal places")

    return int(dec * 100)


def format_bani(amount_bani: int) -> str:
    """Format an integer amount in bani as a human-readable RON string."""
    sign = "-" if amount_bani < 0 else ""
    abs_val = abs(amount_bani)
    return f"{sign}{abs_val // 100}.{abs_val % 100:02d} RON"
