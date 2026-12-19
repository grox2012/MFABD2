#!/usr/bin/env python3
"""Offline guard for Story_19 slot matching, weekly deduplication and bounded static scans."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
launcher = ROOT / "assets/resource/base/pipeline/Collect_Launcher.json"
nodes = json.loads(launcher.read_text(encoding="utf-8"))
story = nodes["Collect_Pack_Story_19"]
assert story["recognition"] == "And"
match, cooldown = story["all_of"]
assert match["recognition"] == "TemplateMatch"
assert match["roi"] == "[Anchor]PackFrame_Loc"
assert match["template"] == ["Cartridges/Q_sp19.png"]
assert story["box_index"] == 0 and story["anchor"] == "Pack_Click"
assert cooldown["recognition"] == "Custom"
assert cooldown["custom_recognition"] == "CheckCoolDown"
weekly = {"card_name": "Story_19_被遗忘的战争", "cycle_type": "g_weekly"}
assert cooldown["custom_recognition_param"] == weekly
mark = story["custom_action_param"]["patch"]
assert mark["custom_action"] == "MarkComplete"
assert mark["custom_action_param"] == weekly
assert nodes["Collect_Pack_Story_20"]["enabled"] is False

swipe = "Collect_LocatePackFrame_Smart_Swip"
loc = "Collect_LocatePackFrame_Loc1"
tag = "Collect_StaticScan"
gate = nodes["Collect_StaticScan_Gate"]
disable = nodes["Collect_StaticScan_DisableSwip"]
exits = nodes[swipe + "_Recovery"]["on_error"]
assert exits == ["Collect_StaticScan_Gate", "[Anchor]SmartSwipOut", "Global_Null"]
assert {k: v for k, v in gate.items() if k != "desc"} == {
    "recognition": "Custom",
    "custom_recognition": "CheckTag",
    "custom_recognition_param": {"tag": tag, "max": 1},
    "action": "Custom",
    "custom_action": "UpdateTag",
    "custom_action_param": {"tag": tag, "value": 1},
    "next": ["Collect_StaticScan_DisableSwip"],
}
assert disable == {
    "action": "Custom",
    "custom_action": "PatchPipeline",
    "custom_action_param": {
        "target": swipe,
        "patch": {"custom_recognition_param": {"tag": "LocPage_SmartSwip", "max": 0}},
    },
    "next": [loc],
}
navigation = json.loads(launcher.with_name("Collect_Navigation.json").read_text(encoding="utf-8"))
entry = navigation["Collect_OperationsMain_Sandplay"]
assert entry["action"] == "Custom" and entry["custom_action"] == "ResetTag"
tags = entry["custom_action_param"]["tags"]
assert tags == ["LocPage_SmartSwip", "Tab3_OnFoot", "NviMap_Sub_Err", tag]
assert len(tags) == len(set(tags))

# Check both the new edges and the existing story fallback.
assert nodes[swipe]["custom_recognition"] == "CheckTag"
assert nodes[swipe]["on_error"] == [swipe + "_Recovery"]
assert nodes[loc]["anchor"] == "PackFrame_Loc"
hub = "Collect_PackLocation_PassFieldsAndHub"
assert nodes[loc]["next"].index(swipe) < nodes[loc]["next"].index("[JumpBack]" + hub)
assert "Collect_Pack_Story_19" in nodes[hub]["next"]
out = nodes["Collect_StoryPack_SetSimpleSkip"]["anchor"][exits[1].removeprefix("[Anchor]")]
assert nodes[out]["custom_action_param"]["card_name"] == "Pack_Story_SimpleDone"
assert exits[2] in json.loads(launcher.with_name("Dummy.json").read_text(encoding="utf-8"))

manifest = json.loads((ROOT / "patches/manifest.json").read_text(encoding="utf-8"))
patch = next(p for p in manifest["patches"] if p["id"].startswith("collect-story19-static-scan-"))
assert set(patch["files"]) == {"Collect_Launcher.json", "Collect_Navigation.json"}
assert {m["node"] for m in patch["applied_markers"]} == {
    "Collect_Pack_Story_19", swipe + "_Recovery", exits[0], gate["next"][0], "Collect_OperationsMain_Sandplay"
}


def simulate(visible, used=0):
    """Assume static recovery recurs and each entered card gets its weekly mark."""
    counters = {tag: used}
    marked = []
    check = gate["custom_recognition_param"]
    update = gate["custom_action_param"]
    limit = disable["custom_action_param"]["patch"]["custom_recognition_param"]
    # One scan per entered card, one empty scan, then the original exit.
    for scans in range(len(visible) + 2):
        if counters[check["tag"]] >= check["max"]:
            return marked, scans, exits[1:]
        counters[update["tag"]] += update["value"]
        assert counters.get(limit["tag"], 0) >= limit["max"]  # swipe cannot preempt the hub
        for card in visible:
            if card not in marked:
                assert f"Collect_Pack_Story_{card}" in nodes[hub]["next"]
                marked.append(card)
                for name in tags:
                    counters[name] = 0
                break
    raise AssertionError("static scan did not converge")


fallback = ["[Anchor]SmartSwipOut", "Global_Null"]
assert simulate([14, 16, 19]) == ([14, 16, 19], 4, fallback)
assert simulate([]) == ([], 1, fallback)
assert simulate([19], used=1) == ([], 0, fallback)
print("PASS: Story_19 anchor and weekly mark, static scan graph, reset, manifest and bounded exits")
