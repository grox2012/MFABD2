#!/usr/bin/env python3
"""Offline structure tests for the equip skill-page Tap3 gate (issue #91).

Deployed 2026-12-05; fail-closed was live-verified and positive recognition
matched a real field frame, but a full field end-to-end equip segment has
not run yet. These tests pin the shape only and claim nothing more.
"""
import copy
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PIPE = ROOT / "assets/resource/base/pipeline"
EQUIP = json.loads((PIPE / "Equip.json").read_text(encoding="utf-8"))
COLLECT = json.loads((PIPE / "Collect_skills.json").read_text(encoding="utf-8"))
MANIFEST = json.loads((ROOT / "patches/manifest.json").read_text(encoding="utf-8"))


def validate(data):
    call = data["Equip_Skill_Call"]
    assert call["recognition"] == "Or"
    assert call["any_of"] == ["Rec_SandBox_Pin3_Tpl", "Rec_SandBox_Pin_Tpl"]
    assert call["next"] == ["Equip_Skill_Tap3_Enable", "[JumpBack]Equip_Skill_Tap3"]
    assert call["on_error"] == ["Equip_FailStop"], "failure must not loop back to Hub"
    assert call["anchor"] == {"SetSkill": "Equip_Skill", "SkillList_ReLift": "",
                              "SkillList_Right": "Setup_SetSkill_4to5_Swip"}
    enable = data["Equip_Skill_Tap3_Enable"]
    assert enable["recognition"] == "And"
    assert enable["all_of"] == ["Rec_SandBox_Pin3_Tpl", "Sub_SandBox_Pin3_Bright_Clr"]
    assert enable["next"] == ["Equip_Skill", "Setup_SetSkill_Per"]
    tap = data["Equip_Skill_Tap3"]
    assert tap["action"] == "Click" and tap["target"] == [1203, 664, 3, 5]
    stop = data["Equip_FailStop"]
    assert stop["action"] == "StopTask" and "[ERR]" in stop["focus"]


class EquipTap3Tests(unittest.TestCase):
    def test_gate_shape(self):
        validate(EQUIP)

    def test_parity_with_collect(self):
        for mine, theirs in (("Equip_Skill_Tap3", "Collect_Skill_Tap3"),
                             ("Equip_Skill_Tap3_Enable", "Collect_Skill_Tap3_Enable")):
            for field in ("recognition", "any_of", "all_of", "action", "target", "post_delay"):
                if field in COLLECT[theirs] or field in EQUIP[mine]:
                    self.assertEqual(EQUIP[mine].get(field), COLLECT[theirs].get(field),
                                     f"{mine}.{field}")

    def test_all_references_exist(self):
        universe = set()
        for path in PIPE.glob("*.json"):
            universe.update(json.loads(path.read_text(encoding="utf-8")))
        for name in ("Equip_Skill_Call", "Equip_Skill_Tap3",
                     "Equip_Skill_Tap3_Enable", "Equip_FailStop"):
            for field in ("next", "on_error", "all_of", "any_of"):
                for ref in EQUIP[name].get(field) or []:
                    self.assertIn(ref.replace("[JumpBack]", ""), universe, ref)

    def test_manifest_registered(self):
        self.assertIn("equip-skill-tap3-20261205", {p["id"] for p in MANIFEST["patches"]})

    def test_mutations_are_caught(self):
        cases = []
        d = copy.deepcopy(EQUIP)
        d["Equip_Skill_Call"]["on_error"] = ["Global_BackPageHub_Once"]
        cases.append(d)  # Hub loop restored
        d = copy.deepcopy(EQUIP)
        d["Equip_Skill_Call"]["any_of"] = ["Rec_SandBox_Pin3_Tpl"]
        cases.append(d)  # narrow scene premise back
        d = copy.deepcopy(EQUIP)
        d["Equip_Skill_Call"]["next"] = ["Equip_Skill", "Setup_SetSkill_Per"]
        cases.append(d)  # bright-state gate skipped
        d = copy.deepcopy(EQUIP)
        d["Equip_Skill_Tap3_Enable"]["all_of"] = ["Rec_SandBox_Pin3_Tpl"]
        cases.append(d)  # selected-state check dropped
        for i, mutated in enumerate(cases):
            with self.assertRaises((AssertionError, KeyError), msg=f"mutation {i}"):
                validate(mutated)


if __name__ == "__main__":
    unittest.main(verbosity=2)
