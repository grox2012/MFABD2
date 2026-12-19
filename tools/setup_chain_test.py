"""Offline pipeline regression checks with synthetic inputs only."""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PIPE = ROOT / "assets/resource/base/pipeline"
nodes = json.loads((PIPE / "Setup.json").read_text(encoding="utf-8"))
patches = json.loads((ROOT / "patches/manifest.json").read_text(encoding="utf-8"))["patches"]
for key in [
    "setup-swip-guard-20261213",
    "setup-ocr-bounds-20261213",
    "setup-restart-confirm-20261213",
    "setup-equip-more-20261213",
]:
    matches = [p for p in patches if p["id"] == key]
    assert len(matches) == 1 and matches[0]["files"] == ["Setup.json"]


def inside(roi, x, y):
    left, top, width, height = roi
    return left <= x < left + width and top <= y < top + height


swipe = "Setup_Main_Swip"
clear = swipe + "_ClearHit"
bail = swipe + "_Bail"
skip = "Setup_Main_SkipAv"
entry = "Setup_Main_freshRate_Ck"
assert nodes[entry]["next"] == [clear]
assert nodes[clear]["action"] == "Custom"
assert nodes[clear]["custom_action"] == "ClearNodeHitCount"
assert nodes[clear]["custom_action_param"] == {"node_name": [swipe]}
assert nodes[bail]["next"] == ["[Anchor]StartGame_Setup_Change", "Global_ToSandBox"]
for key in (entry, clear, swipe):
    assert nodes[key]["timeout"] == 8000 and nodes[key]["on_error"] == [bail]
assert nodes[clear]["next"] == nodes[swipe]["next"] == [skip, swipe]
assert nodes[swipe]["max_hit"] == 4 and nodes[swipe]["custom_action"] == "SmartAction"
params = nodes[swipe]["custom_action_param"]
assert params["unchanged_streak"] == 3 and params["on_unchanged"] == "error"
assert params["on_changed"] == "next"


def simulate(visible_after=None, fails_at=None):
    """Model next-list selection, action failure and exhausted-list timeout."""
    current = nodes[entry]["next"][0]
    hits = 0
    for _ in range(10):
        node = nodes[current]
        for target in node["next"]:
            if target == skip and hits == visible_after:
                return target, hits
            if target == swipe and hits < nodes[target]["max_hit"]:
                hits += 1
                if hits == fails_at:
                    return nodes[target]["on_error"][0], hits
                current = target
                break
        else:
            return node["on_error"][0], hits
    raise AssertionError("unbounded search")


assert simulate(fails_at=3) == (bail, 3)
assert simulate(fails_at=1) == (bail, 1)
assert simulate(0) == (skip, 0) and simulate(1) == (skip, 1)
assert simulate() == (bail, 4)

for key, word, roi, points in [
    (skip, "关闭", [816, 100, 355, 300], [(995, 341)]),
    ("Setup_Main_Silhouette", "使用", [454, 260, 344, 340], [(627, 317), (627, 514)]),
]:
    assert nodes[key]["roi"] == roi and all(inside(roi, *point) for point in points)
    pattern, = nodes[key]["expected"]
    assert pattern == "^" + word + "$" and re.search(pattern, word)
    assert not re.search(pattern, word + "剪影模式") and not re.search(pattern, "请" + word)
assert not inside([454, 260, 344, 200], 627, 514)

back = "Setup_Main_ExitBack"
popup = "Setup_Main_RestartPopup"
confirm = "Setup_Main_RestartConfirm"
assert nodes["Setup_Main_ClothingChange_Ck"]["next"] == [back, "Global_ToSandBox"]
assert nodes[back]["next"] == [popup, "Global_ToSandBox"]
assert nodes[back]["action"] == "Click" and nodes[back]["post_delay"] == 3000
assert nodes[popup]["roi"] == [430, 325, 420, 60]
assert nodes[popup]["expected"] == ["变更内容将于重启后生效"]
assert nodes[popup]["next"] == [confirm] and nodes[popup]["timeout"] == 10000
button = nodes[confirm]
assert button["action"] == "Click" and button["expected"] == ["^确认$"]
assert button["timeout"] == 240000 and button["post_delay"] == 8000
assert button["roi"] == [640, 380, 160, 80]
assert inside(button["roi"], 720, 420) and not inside(button["roi"], 560, 420)
assert button["next"] == [
    "StartGame_Logo", "StartGame_LoadingPage", "StartGame_TouchStart",
    "Global_ToHomePage_Enter", "Global_ToSandBox_Enter",
]

more = "Setup_EquipDec_More"
assert nodes["Setup_EquipDec_Hub"]["next"] == [
    "Setup_EquipDec", "[JumpBack]" + more, "[JumpBack]Equip_EquipDec",
]
assert nodes[more]["max_hit"] == 2 and nodes[more]["template"] == ["more.png"]
assert nodes[more]["action"] == "Click" and nodes[more]["roi"] == [1001, 646, 55, 28]

catalog = {}
for path in PIPE.glob("*.json"):
    catalog.update(json.loads(path.read_text(encoding="utf-8")))
anchors = [v.get("anchor") for v in catalog.values() if isinstance(v, dict)]
for key in (clear, bail, back, popup, confirm, more):
    for field in ("next", "on_error"):
        for ref in nodes[key].get(field, []):
            if ref.startswith("[Anchor]"):
                assert ref.removeprefix("[Anchor]") in anchors, ref
            else:
                assert ref.removeprefix("[JumpBack]") in catalog, ref
print("PASS guard, OCR bounds, restart, submenu and references")
