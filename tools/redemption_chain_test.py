"""Offline pipeline regression checks with synthetic inputs only."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PIPE = ROOT / "assets/resource/base/pipeline"
nodes = json.loads((PIPE / "Redemption.json").read_text(encoding="utf-8"))
patches = json.loads((ROOT / "patches/manifest.json").read_text(encoding="utf-8"))["patches"]
for key in [
    "redemption-tower-entry-20261213",
]:
    matches = [p for p in patches if p["id"] == key]
    assert len(matches) == 1 and matches[0]["files"] == ["Redemption.json"]


def inside(roi, x, y):
    left, top, width, height = roi
    return left <= x < left + width and top <= y < top + height


move = nodes["Redemption_Evil_Move"]
assert move["action"] == "LongPress"
assert move["duration"] == 9000 and move["post_delay"] == 4000
roi = nodes["Redemption_Evil_Redemption_In"]["roi"]
assert roi == [500, 360, 260, 140] and inside(roi, 612, 432)
assert inside(roi, 750, 490) and not inside(roi, 760, 490)
print("PASS tower entry")
