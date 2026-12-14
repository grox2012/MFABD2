#!/usr/bin/env python3
"""Offline guard for Story_19 shelf detection and weekly deduplication."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
launcher = ROOT / "assets/resource/base/pipeline/Collect_Launcher.json"
nodes = json.loads(launcher.read_text(encoding="utf-8"))
story = nodes["Collect_Pack_Story_19"]
assert story["recognition"] == "And"
match, cooldown = story["all_of"]
assert match["recognition"] == "TemplateMatch"
assert match["roi"] == [0, 548, 1280, 114]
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
print("PASS: Story_19 ROI, template, click box, weekly gate/mark; Story_20 disabled")
