"""Pure parser for the Redemption tower key counter.

The tower header shows free keys as ``current/cap`` with an optional
separate ``+N`` bonus counter.  This module is log-evidence only: it
never authorizes a battle, a purchase, or touching the bonus counter.
Anything ambiguous stays ``unconfirmed`` instead of guessing.
"""

import re

_FRACTION = re.compile(r"(?<!\d)(\d{1,2})\s*/\s*(\d{1,2})(?!\d)")
_BONUS = re.compile(r"\+\s*(\d{1,2})(?!\d)")
_MIN_SCORE = 0.5


def parse_tower_keys(tokens):
    """Parse OCR tokens into a receipt dict.

    ``tokens`` is an iterable of dicts with ``text`` and optional
    ``score``/``box``.  A confirmed receipt needs exactly one distinct
    plausible ``current/cap`` fraction (duplicates of the same value
    are fine) and at most one distinct bonus value.  Low-score tokens
    are ignored.  A clock such as ``18:43`` has no slash and never
    matches; a large season fraction cannot enter the narrow ROI and
    would also fail the two-digit bound.
    """
    raw = []
    fractions = {}
    bonuses = {}
    for token in tokens or []:
        if not isinstance(token, dict):
            continue
        text = str(token.get("text") or "").strip()
        if not text:
            continue
        try:
            score = float(token.get("score", 1.0))
        except (TypeError, ValueError):
            continue
        if score < _MIN_SCORE:
            continue
        raw.append(text)
        for match in _FRACTION.finditer(text):
            current, cap = int(match.group(1)), int(match.group(2))
            if cap <= 0 or current > cap:
                fractions.setdefault(("implausible", current, cap), text)
            else:
                fractions.setdefault((current, cap), text)
        for match in _BONUS.finditer(text):
            bonuses.setdefault(int(match.group(1)), text)

    base = {"raw": raw, "free_current": None, "free_cap": None,
            "bonus": None}
    if len(fractions) != 1:
        return {**base, "status": "unconfirmed",
                "reason": "no_fraction" if not fractions else "ambiguous_fraction"}
    fraction = next(iter(fractions))
    if len(fraction) != 2:
        return {**base, "status": "unconfirmed", "reason": "implausible_fraction"}
    if len(bonuses) > 1:
        return {**base, "status": "unconfirmed", "reason": "ambiguous_bonus"}
    return {**base, "status": "confirmed", "reason": None,
            "free_current": fraction[0], "free_cap": fraction[1],
            "bonus": next(iter(bonuses)) if bonuses else None}
