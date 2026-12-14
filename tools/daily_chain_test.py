"""Offline pipeline regression checks with synthetic inputs only."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PIPE = ROOT / "assets/resource/base/pipeline"
nodes = json.loads((PIPE / "Daily.json").read_text(encoding="utf-8"))
patches = json.loads((ROOT / "patches/manifest.json").read_text(encoding="utf-8"))["patches"]
for key in [
    "daily-square-done-20261213",
]:
    matches = [p for p in patches if p["id"] == key]
    assert len(matches) == 1 and matches[0]["files"] == ["Daily.json"]

square = nodes["Daily_FantasiaSquare"]
assert square["timeout"] == 15000
assert square["on_error"] == ["Daily_Square_End"]
assert square["next"] == ["Daily_Pray", "Daily_DailyIco_1", "Daily_DailyIco_2"]
end = nodes["Daily_Square_End"]
assert end["action"] == "Custom" and end["custom_action"] == "MarkComplete"
assert end["custom_action_param"] == {"card_name": "Daily_Square", "cycle_type": "g_daily"}
print("PASS square completion")
