"""Pure parsers for the equipment-daily accounting receipt.

Log evidence only.  Nothing here authorizes crafting, enhancing,
dismantling or refining, and nothing here can relax an existing
pipeline guard: an ambiguous or missing read stays ``unconfirmed``.
A refine is only confirmed by an exact before/after powder delta on
the same screen segment, never by a node name, a click, or a price;
the enhance segment only ever records its measured net count change
(``segment_removed``), never a confirmed dismantle count.
"""

import re

_MIN_SCORE = 0.6
_FRACTION = re.compile(r"(?<!\d)(\d{1,5})\s*/\s*(\d{1,5})(?!\d)")
_INT = re.compile(r"(?<![\d.])(\d[\d,]*)(?![\d.])")


def _tokens(tokens):
    out = []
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
        if score >= _MIN_SCORE:
            out.append(text)
    return out


def _ints(raw):
    values = []
    for text in raw:
        for match in _INT.finditer(text):
            values.append(int(match.group(1).replace(",", "")))
    return values


def _unconfirmed(raw, reason, **fields):
    return {"status": "unconfirmed", "reason": reason, "raw": raw, **fields}


def parse_equip_count(tokens):
    """Equipment header ``current/cap``; exactly one distinct fraction."""
    raw = _tokens(tokens)
    found = {}
    for text in raw:
        for m in _FRACTION.finditer(text):
            cur, cap = int(m.group(1)), int(m.group(2))
            key = (cur, cap) if 0 < cap and cur <= cap else ("bad", cur, cap)
            found.setdefault(key, text)
    base = {"current": None, "cap": None}
    if len(found) != 1:
        return _unconfirmed(raw, "no_fraction" if not found else "ambiguous_fraction", **base)
    key = next(iter(found))
    if len(key) != 2:
        return _unconfirmed(raw, "implausible_fraction", **base)
    return {"status": "confirmed", "reason": None, "raw": raw,
            "current": key[0], "cap": key[1]}


def parse_single_int(tokens, field, require=None, maximum=None):
    """Exactly one integer in a narrow ROI, optionally next to a label."""
    raw = _tokens(tokens)
    if require and not any(require in text for text in raw):
        return _unconfirmed(raw, "label_missing", **{field: None})
    values = _ints(raw)
    if len(set(values)) != 1 or len(values) != 1:
        return _unconfirmed(raw, "no_int" if not values else "ambiguous_int",
                            **{field: None})
    if maximum is not None and values[0] > maximum:
        return _unconfirmed(raw, "implausible_int", **{field: None})
    return {"status": "confirmed", "reason": None, "raw": raw, field: values[0]}


def parse_refine_button(tokens):
    # Button shows the gold price (e.g. 精炼 80); it is not powder and
    # not an item count.  Recorded so a price change is visible.
    return parse_single_int(tokens, "gold_price", require="精炼", maximum=100000)


def parse_material(label_tokens, num_tokens=None):
    """Refine material cost: label from the wide ROI, digits from a narrow
    ROI that starts right of the powder icon.

    2026-12-17 real shape: the wide ROI alone merged the icon into the
    digit box ([916,566,82,28], score 0.851665) and read "30" as "430",
    so the exact-delta criterion -- which stays untouched -- could never
    confirm.  Pixel measure on wc2-refine-screen (1280 coords): label
    white 864-923, icon saturated 942-957, digits 975-992, so the digit
    ROI [962,558,90,48] contains no icon.  A layout shift could still
    push the icon in, hence the geometry guard: a clean digit token runs
    about 13px per digit (wc2 box ~26px for two), the merged token ran
    82px for three.  Width over 18*digits+6, or a missing box, stays
    unconfirmed -- the parser never strips a leading digit to go green.
    """
    raw = _tokens(label_tokens)
    if not any("材料" in text for text in raw):
        return _unconfirmed(raw, "label_missing", material=None)
    if num_tokens is None:
        return _unconfirmed(raw, "material_num_missing", material=None)
    kept = []
    for token in num_tokens or []:
        if not isinstance(token, dict):
            continue
        text = str(token.get("text") or "").strip()
        try:
            score = float(token.get("score", 1.0))
        except (TypeError, ValueError):
            continue
        if text and score >= _MIN_SCORE:
            kept.append((text, token.get("box") or []))
    num_raw = [t for t, _ in kept]
    hits = [(t, b, m) for t, b in kept for m in _INT.finditer(t)]
    if len(hits) != 1:
        return _unconfirmed(raw + num_raw,
                            "no_int" if not hits else "ambiguous_int",
                            material=None)
    text, box, match = hits[0]
    digits = match.group(1).replace(",", "")
    if len(box) != 4 or not all(isinstance(v, (int, float)) for v in box):
        return _unconfirmed(raw + num_raw, "material_box_missing", material=None)
    if box[2] > 18 * len(digits) + 6:
        return _unconfirmed(raw + num_raw, "icon_merge_suspect", material=None)
    value = int(digits)
    if value > 100000:
        return _unconfirmed(raw + num_raw, "implausible_int", material=None)
    return {"status": "confirmed", "reason": None, "raw": raw + num_raw,
            "material": value}


def parse_powder(tokens):
    return parse_single_int(tokens, "powder")


def parse_enhance_result(tokens):
    """One-key enhance result dialog: label, confirm, one total cost."""
    raw = _tokens(tokens)
    joined = "".join(raw)
    if "总消耗费用" not in joined or "确认" not in joined:
        return _unconfirmed(raw, "label_missing", total_cost=None)
    return parse_single_int(tokens, "total_cost")


def enhance_segment_summary(pre, result, post):
    """Net count change across the enhance segment; never a dismantle count.

    The screen only proves a net decrease between the two count reads:
    it does not prove the decrease was all dismantling (enhancing may
    itself consume equipment, the slider label is not OCRed, and the
    result dialog shows no item count).  So ``dismantle_items`` stays
    ``None`` and the dismantle status stays ``unconfirmed`` always;
    the measured net is recorded only as ``count_delta`` /
    ``segment_removed`` (``segment_status="measured"``) when the count
    was read on both sides of the same segment with the same cap, the
    result dialog was read, and the count did not grow.  A dismantle
    count needs dismantle-specific evidence this hook does not have.
    """
    base = {"dismantle_items": None, "segment_removed": None,
            "count_delta": None, "segment_status": "unconfirmed"}
    if not pre or pre.get("status") != "confirmed":
        return {"status": "unconfirmed", "reason": "count_pre_unconfirmed", **base}
    if not post or post.get("status") != "confirmed":
        return {"status": "unconfirmed", "reason": "count_post_unconfirmed", **base}
    if pre["cap"] != post["cap"]:
        return {"status": "unconfirmed", "reason": "cap_changed", **base}
    delta = post["current"] - pre["current"]
    base["count_delta"] = delta
    if delta > 0:
        return {"status": "unconfirmed", "reason": "count_grew", **base}
    if not result or result.get("status") != "confirmed":
        return {"status": "unconfirmed", "reason": "result_unconfirmed", **base}
    return {"status": "unconfirmed", "reason": "dismantle_attribution_unproven",
            "dismantle_items": None, "segment_removed": -delta,
            "count_delta": delta, "segment_status": "measured"}


def refine_summary(pre, post):
    """One refine operation, confirmed only by the exact powder delta.

    ``pre``/``post`` carry powder totals read on the refine screen;
    ``pre`` also carries the displayed material cost and button price.
    The chain opens one item detail and clicks confirm once, so an
    exact ``-material`` powder delta accounts for one operation on
    that one item.  A still-visible button, a score badge, or the
    click itself confirms nothing.
    """
    base = {"refine_operations": None, "items_refined": None, "powder_delta": None}
    for name, part in (("pre", pre), ("post", post)):
        if not part or part.get("powder", {}).get("status") != "confirmed":
            return {"status": "unconfirmed", "reason": f"powder_{name}_unconfirmed", **base}
    if pre.get("material", {}).get("status") != "confirmed":
        return {"status": "unconfirmed", "reason": "material_unconfirmed", **base}
    if pre.get("button", {}).get("status") != "confirmed":
        return {"status": "unconfirmed", "reason": "button_unconfirmed", **base}
    material = pre["material"]["material"]
    delta = post["powder"]["powder"] - pre["powder"]["powder"]
    base["powder_delta"] = delta
    if material <= 0 or delta != -material:
        return {"status": "unconfirmed", "reason": "powder_delta_mismatch", **base}
    return {"status": "confirmed", "reason": None, "refine_operations": 1,
            "items_refined": 1, "powder_delta": delta}
