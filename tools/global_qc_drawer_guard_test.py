"""Offline checks for the quick cartridge drawer recovery path."""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
pipeline = ROOT / "assets/resource/base/pipeline/Global.json"
nodes = json.loads(pipeline.read_text(encoding="utf-8"))
manifest = json.loads((ROOT / "patches/manifest.json").read_text(encoding="utf-8"))

reset = "Global_ToHomePage_Reset"
menu = "[JumpBack]Global_BackToQC1_Menu"
for name in ("Global_ToHomePage", reset):
    edges = nodes[name]["next"]
    assert edges.count(menu) == edges.count(reset) == 1
    assert edges.index(menu) + 1 == edges.index(reset)
assert "max_hit" not in nodes[reset]

fallback = "Global_BackToQC_Story1_Fallback"
assert nodes["Global_BackToQC_StoryCor"]["on_error"] == [fallback]
guard = nodes[fallback]
assert guard["recognition"] == "Or"
assert guard["any_of"] == ["Global_QuickCart_MenuReset_Ocr"]
assert guard["action"] == "Click" and guard["target"] == [118, 603]
assert guard["anchor"] == {"QCPack_Regress": "", "QCPack": ""}
assert guard["post_delay"] == 4000 and guard["timeout"] == 8000
assert guard["next"] == ["Global_BackToQC_Fin", "[JumpBack]Global_WaitingForLoading"]
for edge in [menu] + guard["any_of"] + guard["next"]:
    assert edge.removeprefix("[JumpBack]") in nodes, edge

patches = [p for p in manifest["patches"] if p["id"] == "global-qc-drawer-guard-20261212"]
assert len(patches) == 1 and patches[0]["files"] == ["Global.json"]
assert len(patches[0]["edits"]) == len(patches[0]["applied_markers"]) == 4
print("Global drawer guard PASS")
