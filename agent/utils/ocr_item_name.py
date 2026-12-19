"""Resolve OCR item names against the shared catalog, without changing config names."""

from functools import lru_cache
import json
from pathlib import Path
import re
import unicodedata

from .ocr_score import select_best_ocr


def clean(text):
    return re.sub(r"\s+", "", unicodedata.normalize("NFKC", text or ""))


def is_category_label(text):
    """Ignore exact list headings, including native decorative bullet prefixes.

    Do not use substring matching: a truncated item name such as 茶 must remain
    unconfirmed, so the sale search cannot incorrectly conclude zero inventory.
    """
    return clean(text).lstrip('◆◇■□●○▲▼△▽★☆•·') in {
        '食物', '食材', '材料', '料理', '料理食材', '售罄', '已售完',
        '装备材料', '裝備材料', '装備材料', '裝备材料', '圣石', '聖石',
    }


@lru_cache(maxsize=1)
def item_aliases():
    data = Path(__file__).resolve().parents[1] / "data"
    items = json.loads((data / "bd2_item_names_i18n.json").read_text(encoding="utf-8"))
    allowed = {item["cn"] for item in items if item.get("category") in
               {"Ingredients", "Recipe", "CraftingMaterials", "MagicCrystals"}}
    # Shop shelves also contain skill books and other non-ingredient goods.
    # Recognize those before deciding they are not on the purchase list.
    shops = json.loads((data / "arbitrage_shop_catalog.json").read_text(encoding="utf-8"))
    allowed.update(name for shop in shops["cartridges"].values() for name in shop["items"])
    aliases = {clean(item[key]): item["cn"] for item in items if item.get("cn") in allowed
               for key in ("cn", "tw") if item.get(key)}
    aliases.update({clean(k): v for k, v in json.loads(
        (data / "bd2_name_norm_tw2cn.json").read_text(encoding="utf-8")).items() if v in allowed})
    return aliases


def name_candidates(text, aliases=None):
    aliases = item_aliases() if aliases is None else aliases
    text = clean(text)
    if text in aliases:
        return {aliases[text]}, "exact"
    if len(text) < 2:
        return set(), "short_unknown"
    # Collapse spelling aliases before deciding whether the item is unique.
    candidates = {canonical for alias, canonical in aliases.items() if len(alias) == len(text)
                  and sum(a != b for a, b in zip(alias, text)) == 1}
    return candidates, "one_character" if len(text) >= 3 else "short_candidate"


def resolve_ocr_name(text, score=1.0, reread=None, *, aliases=None, min_score=0.6):
    """Use a unique full-name match; bounded rereads handle ambiguity/weak OCR.

    The caller owns the image and crop geometry. This function never rewrites
    arbitrary user configuration or learns mutable aliases from an observation.
    """
    candidates, basis = name_candidates(text, aliases)
    result = {"raw": text, "name": clean(text), "confirmed": False,
              "basis": basis, "candidates": sorted(candidates)}
    if len(candidates) == 1 and score >= min_score and basis != "short_candidate":
        result.update(name=next(iter(candidates)), confirmed=True)
        return result
    if reread is not None:
        recovered = set()
        short_hits = {}
        for value, confidence in reread():
            choices, method = name_candidates(value, aliases)
            # A second fuzzy guess must not settle competing initial names.
            if confidence >= min_score and len(choices) == 1 and (
                    method == "exact" or not candidates):
                recovered.update(choices)
            elif confidence >= min_score and method == "short_candidate" and len(choices) == 1 and choices == candidates:
                name = next(iter(choices))
                short_hits[name] = short_hits.get(name, 0) + 1
        recovered.update(name for name, hits in short_hits.items() if hits >= 2)
        if len(recovered) == 1 and (not candidates or recovered <= candidates):
            result.update(name=next(iter(recovered)), confirmed=True, basis="local_reread")
    if not result["confirmed"]:
        result["basis"] = "unconfirmed_name"
    return result


def resolve_item_ocr(context, node, image, match):
    """Resolve a replaced OCR candidate, with two bounded local rereads if needed.

    The whole item catalog decides identity; the requested item is deliberately
    not an argument. All rereads use the same frame, so the click box and quantity
    evidence still describe the same screen.
    """
    candidate = select_best_ocr([match])
    if candidate is None:
        return {"raw": "", "name": "", "confirmed": False, "basis": "invalid_candidate",
                "candidates": []}

    def reread():
        shape = getattr(image, "shape", ())
        if len(shape) < 2:
            return
        height, width = shape[:2]
        x, y, w, h = candidate["box"]
        pad = max(1, round(h * .12))
        for delta in (0, pad):
            if getattr(getattr(context, "tasker", None), "stopping", False):
                return
            left, top = max(0, x - pad), max(0, y - pad + delta)
            right, bottom = min(width, x + w + pad), min(height, y + h + pad + delta)
            if right <= left or bottom <= top:
                continue
            result = context.run_recognition(node, image, {node: {
                "roi": [left, top, right - left, bottom - top], "roi_offset": [0, 0, 0, 0],
                "expected": [], "only_rec": True}})
            for item in getattr(result, "filtered_results", None) or []:
                value = select_best_ocr([item])
                if value is not None:
                    yield value["text"], value["score"]

    return resolve_ocr_name(candidate["text"], candidate["score"], reread)


def has_unconfirmed_item_name(detail):
    """Find item-name uncertainty through native Or/Custom detail wrappers."""
    if isinstance(detail, dict):
        return bool(detail.get("unconfirmed_names") or detail.get("name_read_failed")) or any(
            has_unconfirmed_item_name(value) for value in detail.values())
    if isinstance(detail, list):
        return any(has_unconfirmed_item_name(value) for value in detail)
    return False


@lru_cache(maxsize=1)
def recipe_names():
    data = Path(__file__).resolve().parents[1] / "data"
    items = json.loads((data / "bd2_item_names_i18n.json").read_text(encoding="utf-8"))
    return frozenset(item["cn"] for item in items if item.get("category") == "Recipe")


# Sell-list premium labels sit left of the card name (observed OCR:
# "83%套" box [392,222,71,17], the card's confirmed name
# 三文鱼芥末寿司 at [477,223,116,20]). OCR may glue one stray CJK glyph to
# the percent. Such a token is a label only when that same card already
# has a confirmed name in the same row; otherwise it stays unconfirmed
# and the caller must fail closed. A trailing catalog name (米/虾/盐)
# or two-plus CJK characters are never treated as a label.
_PREMIUM_LABEL = re.compile(r"^[+\-↓↑◆▲▼]*\d{1,4}(?:\.\d+)?%(?P<tail>[一-龥])?$")


def is_premium_label(token, confirmed, *, scale=1.0, aliases=None):
    """True only for a percent token geometrically bound to a named card."""
    match = _PREMIUM_LABEL.fullmatch(clean(token.get("text", "")))
    box = token.get("box") or []
    if not match or len(box) != 4:
        return False
    tail = match.group("tail")
    if tail and tail in (item_aliases() if aliases is None else aliases):
        return False
    x, y, w, _h = box
    for entry in confirmed:
        name_box = entry.get("box") or []
        if len(name_box) != 4 or not entry.get("confirmed"):
            continue
        nx, ny = name_box[0], name_box[1]
        if (abs(ny - y) <= 12 * scale and 60 * scale <= nx - x <= 110 * scale
                and x + w <= nx):
            return True
    return False


def sell_list_receipt(entries, tokens, *, scale=1.0, recipes=None):
    """Per-recipe receipt from one sell-list frame; log evidence only.

    Quantity is the unique numeric token under the card icon (left of
    the name column, below the name row; calibrated against confirmed
    sell-list cards, all with the token right edge 13-15px left of the
    name at 1280px width). The right-edge band matters: a dropped-digit
    OCR read was observed with a 26px gap, so such a token must come
    out unconfirmed rather than as a truncated quantity. Anything not
    unique or outside the band is the explicit string "unconfirmed".
    This receipt never authorizes a sale or supplies a sell quantity; the
    quantity window remains the only source for that.
    """
    recipes = recipe_names() if recipes is None else recipes
    rows = []
    for entry in entries:
        if not entry.get("confirmed") or entry.get("name") not in recipes:
            continue
        box = entry.get("box") or []
        quantity = "unconfirmed"
        if len(box) == 4:
            nx, ny = box[0], box[1]
            found = []
            for token in tokens:
                tbox = token.get("box") or []
                text = clean(token.get("text", ""))
                if (len(tbox) == 4 and re.fullmatch(r"\d{1,7}", text)
                        and float(token.get("score", 0)) >= 0.6
                        and nx - 110 * scale <= tbox[0]
                        and 8 * scale <= nx - (tbox[0] + tbox[2]) <= 22 * scale
                        and 35 * scale <= tbox[1] - ny <= 70 * scale):
                    found.append(int(text))
            if len(found) == 1:
                quantity = found[0]
        rows.append({"name": entry["name"], "quantity": quantity,
                     "box": list(box), "score": entry.get("score")})
    return rows


def find_sell_receipt(detail):
    """Find the sell_receipt dict through native Or/Custom wrappers."""
    if isinstance(detail, dict):
        if isinstance(detail.get("sell_receipt"), dict):
            return detail["sell_receipt"]
        for value in detail.values():
            found = find_sell_receipt(value)
            if found is not None:
                return found
    elif isinstance(detail, list):
        for value in detail:
            found = find_sell_receipt(value)
            if found is not None:
                return found
    return None

# A card badge can OCR as one stray CJK glyph between the premium
# percent and an already-confirmed card name. Ignore it only when every
# guard holds: one non-catalog character, score below the name threshold,
# same row as a premium percent on its left, and immediately left of a
# confirmed card. Anything else stays unconfirmed and blocks zero.
_PERCENT_TOKEN = re.compile(r"^[+\-↓↑◆▲▼]*[\d.]+%")


def is_badge_glyph(entry, confirmed, tokens, *, scale=1.0, aliases=None):
    text = clean(entry.get("raw", ""))
    box = entry.get("box") or []
    if (len(text) != 1 or not re.fullmatch(r"[一-龥]", text)
            or text in (item_aliases() if aliases is None else aliases)
            or float(entry.get("score", 1.0)) >= 0.6 or len(box) != 4):
        return False
    x, y, w, _h = box
    if not any(len(t.get("box") or []) == 4
               and _PERCENT_TOKEN.match(clean(t.get("text", "")))
               and abs(t["box"][1] - y) <= 12 * scale
               and t["box"][0] + t["box"][2] <= x + 4 * scale
               for t in tokens):
        return False
    for card in confirmed:
        name_box = card.get("box") or []
        if len(name_box) != 4 or not card.get("confirmed"):
            continue
        nx, ny = name_box[0], name_box[1]
        if abs(ny - y) <= 12 * scale and 0 <= nx - (x + w) <= 40 * scale:
            return True
    return False

# Missing receipt quantities get one bounded OCR reread of the icon crop.
# Acceptance still goes through sell_list_receipt, so its geometry band
# and uniqueness rules do not loosen. This is log evidence only; a
# recovered quantity never authorizes a sale or supplies a sell amount.
def sell_quantity_roi(box, *, scale=1.0):
    nx, ny = box[0], box[1]
    return [round(nx - 100 * scale), round(ny + 32 * scale),
            round(95 * scale), round(52 * scale)]


def reread_missing_quantities(context, node, image, entries, rows, tokens,
                              *, scale=1.0, recipes=None):
    by_name = {}
    for entry in entries:
        if entry.get("confirmed"):
            by_name.setdefault(entry.get("name"), []).append(entry)
    out = []
    for row in rows:
        if row.get("quantity") != "unconfirmed" or len(row.get("box") or []) != 4:
            out.append(row)
            continue
        extra = []
        try:
            if not getattr(getattr(context, "tasker", None), "stopping", False):
                roi = sell_quantity_roi(row["box"], scale=scale)
                result = context.run_recognition(node, image, {node: {
                    "roi": roi, "roi_offset": [0, 0, 0, 0], "expected": []}})
                for item in getattr(result, "filtered_results", None) or []:
                    value = select_best_ocr([item])
                    if value is not None:
                        extra.append(value)
        except Exception:
            extra = []
        recovered = row
        for entry in by_name.get(row.get("name"), []):
            if list(entry.get("box") or []) != list(row["box"]):
                continue
            redo = sell_list_receipt([entry], list(tokens) + extra,
                                     scale=scale, recipes=recipes)
            if redo and redo[0]["quantity"] != "unconfirmed":
                recovered = {**redo[0], "quantity_source": "crop_reread"}
        out.append(recovered)
    return out
