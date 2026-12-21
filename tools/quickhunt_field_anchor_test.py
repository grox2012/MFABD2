#!/usr/bin/env python3
"""Offline structure tests for the quick-hunt field-anchor gate (issue #87).

The deployed fix (2026-12-05, live-verified 2026-12-06) makes "no red dot"
reachable only after the field scene anchor matched. These tests pin that
shape in the source tree; they do not claim live verification.
"""
import copy
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PIPE = ROOT / "assets/resource/base/pipeline"
BATTLE = json.loads((PIPE / "Battle.json").read_text(encoding="utf-8"))
MANIFEST = json.loads((ROOT / "patches/manifest.json").read_text(encoding="utf-8"))


def validate(data):
    gate = data["QuickHunt_At_Field"]
    assert gate["recognition"] == "Or"
    assert gate["any_of"] == ["Rec_SandBox_Pin3_Tpl"], "gate must be Pin3 only"
    assert gate["next"] == ["QuickHunt_TouchCollect"]
    assert gate["on_error"] == [
        "[JumpBack]QuickHunt_TouchCollect_Retry",
        "QuickHunt_CollectNoDot",
    ]
    sandbox = data["QuickHunt_At_Sandbox"]
    assert sandbox["any_of"] == ["Rec_SandBox_Pin3_Tpl", "Rec_SandBox_Run_Tpl"]
    assert sandbox["next"] == ["QuickHunt_At_Field"], "must pass the gate first"
    assert sandbox["on_error"] == [
        "[JumpBack]QuickHunt_Try_Click",
        "QuickHunt_Field_Panic",
    ], "not-in-scene must not end as no-dot"
    panic = data["QuickHunt_Field_Panic"]
    assert panic["action"] == "StopTask" and "[ERR]" in panic["focus"]
    retry = data["QuickHunt_TouchCollect_Retry"]
    assert retry["max_hit"] == 1 and retry["post_delay"] == 2000
    nodot = data["QuickHunt_CollectNoDot"]
    assert nodot["action"] == "StopTask"
    assert "[ERR]" in nodot["focus"] and "[WRN]" not in nodot["focus"]


def references(pipe, target):
    hits = []
    for path in sorted(pipe.glob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        for name, node in data.items():
            if not isinstance(node, dict):
                continue
            for field in ("next", "on_error"):
                for ref in node.get(field) or []:
                    if isinstance(ref, str) and ref.replace("[JumpBack]", "") == target:
                        hits.append((path.name, name, field))
    return hits


class FieldAnchorTests(unittest.TestCase):
    def test_gate_shape(self):
        validate(BATTLE)

    def test_no_dot_only_reachable_through_gate(self):
        self.assertEqual(
            references(PIPE, "QuickHunt_CollectNoDot"),
            [("Battle.json", "QuickHunt_At_Field", "on_error")],
        )

    def test_panic_and_retry_entry_points(self):
        self.assertEqual(
            references(PIPE, "QuickHunt_Field_Panic"),
            [("Battle.json", "QuickHunt_At_Sandbox", "on_error")],
        )
        self.assertEqual(
            references(PIPE, "QuickHunt_TouchCollect_Retry"),
            [("Battle.json", "QuickHunt_At_Field", "on_error")],
        )

    def test_red_dot_recognition_unchanged(self):
        node = BATTLE["QuickHunt_TouchCollect"]
        self.assertEqual(node["custom_recognition"], "RedDotDetector")
        self.assertEqual(node["roi"], [100, 163, 45, 44])
        self.assertEqual(BATTLE["QuickHunt_Try_Click"]["max_hit"], 2)

    def test_all_references_exist(self):
        universe = set()
        for path in PIPE.glob("*.json"):
            universe.update(json.loads(path.read_text(encoding="utf-8")))
        for name in ("QuickHunt_At_Field", "QuickHunt_At_Sandbox",
                     "QuickHunt_Field_Panic", "QuickHunt_TouchCollect_Retry"):
            for field in ("next", "on_error", "any_of", "all_of"):
                for ref in BATTLE[name].get(field) or []:
                    self.assertIn(ref.replace("[JumpBack]", ""), universe, ref)

    def test_manifest_registered(self):
        entries = {p["id"]: p for p in MANIFEST["patches"]}
        self.assertIn("quickhunt-field-anchor-20261205", entries)

    def test_mutations_are_caught(self):
        cases = []
        d = copy.deepcopy(BATTLE)
        d["QuickHunt_At_Sandbox"]["next"] = ["QuickHunt_TouchCollect"]
        cases.append(d)  # bypass the gate
        d = copy.deepcopy(BATTLE)
        d["QuickHunt_At_Sandbox"]["on_error"][-1] = "QuickHunt_CollectNoDot"
        cases.append(d)  # fake-green exit restored
        d = copy.deepcopy(BATTLE)
        d["QuickHunt_At_Field"]["any_of"].append("Rec_SandBox_Run_Tpl")
        cases.append(d)  # gate widened beyond the field
        d = copy.deepcopy(BATTLE)
        del d["QuickHunt_TouchCollect_Retry"]["max_hit"]
        cases.append(d)  # unbounded re-evaluation
        d = copy.deepcopy(BATTLE)
        d["QuickHunt_CollectNoDot"]["focus"] = "[WRN]狩猎场红点不存在,终止任务"
        cases.append(d)  # failure downgraded to warning
        for i, mutated in enumerate(cases):
            with self.assertRaises((AssertionError, KeyError), msg=f"mutation {i}"):
                validate(mutated)


if __name__ == "__main__":
    unittest.main(verbosity=2)
