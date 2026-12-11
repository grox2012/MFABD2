#!/usr/bin/env python3
"""Offline regression tests for issue #54.

These tests model only documented/observed list behaviour needed here:
candidates are considered in order, a node at max_hit is skipped, and a
DirectHit candidate is eligible. They do not claim live verification.
"""

import copy
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PIPE = ROOT / "assets/resource/base/pipeline"
PVP = json.loads((PIPE / "PVP.json").read_text(encoding="utf-8"))
BATTLE = json.loads((PIPE / "Battle.json").read_text(encoding="utf-8"))
MANIFEST = json.loads((ROOT / "patches/manifest.json").read_text(encoding="utf-8"))

INIT = "QuickHunt_CollectMap_Initialize"
TY1 = "QuickHunt_CollectMap_Initialize_Out_Ty1"
INIT_FAILED = "QuickHunt_CollectMap_Initialize_Failed"


def validate_pvp(data):
    node = data["PVP_JustUseFree"]
    assert node["next"] == ["[JumpBack]PVP_JustUseFree_To_On", "PVP_JustUseFreeOK"]
    assert node["on_error"] == ["PVP_JustUseFree_Failed"]
    failed = data["PVP_JustUseFree_Failed"]
    assert failed["recognition"] == "DirectHit"
    assert failed["action"] == "StopTask"
    assert "[ERR]" in failed["focus"]


def validate_quickhunt(data):
    start = data["QuickHunt_Start"]
    assert start["action"] == "Custom"
    assert start["custom_action"] == "ClearNodeHitCount"
    assert start["custom_action_param"] == {"node_name": INIT}
    assert start["next"] == ["QuickHunt_Hub"]
    node = data[INIT]
    assert node["max_hit"] == 30
    assert node["next"] == [TY1, INIT, INIT_FAILED]
    failed = data[INIT_FAILED]
    assert failed["recognition"] == "DirectHit"
    assert failed["action"] == "StopTask"
    assert "[ERR]" in failed["focus"]


def simulate_initialize(data, counts, exit_on_execution=None, safety=1000):
    """Enter Initialize once, then repeatedly scan its next list."""
    node = data[INIT]
    max_hit = node.get("max_hit")
    executions = 0
    while executions < safety:
        if max_hit is not None and counts.get(INIT, 0) >= max_hit:
            return "entry-skipped", executions
        counts[INIT] = counts.get(INIT, 0) + 1
        executions += 1
        for candidate in node["next"]:
            if candidate == TY1:
                if exit_on_execution == executions:
                    return TY1, executions
                continue
            if candidate == INIT:
                if max_hit is None or counts[INIT] < max_hit:
                    break
                continue  # at max_hit: list scan skips it
            if candidate == INIT_FAILED:
                return INIT_FAILED, executions
            raise AssertionError(f"unexpected candidate: {candidate}")
        else:
            return "no-candidate", executions
    return "unbounded", executions


class PvpTests(unittest.TestCase):
    def test_success_recognition_unchanged(self):
        node = PVP["PVP_JustUseFree"]
        self.assertEqual(node["recognition"], "ColorMatch")
        self.assertEqual(node["roi"], [895, 252, 37, 20])
        self.assertEqual(node["lower"], [0, 0, 0])
        self.assertEqual(node["upper"], [255, 255, 255])
        self.assertEqual(node["anchor"], "SliderSwitchColor")
        self.assertEqual(node["timeout"], 4000)
        self.assertEqual(PVP["PVP_JustUseFree_To_On"]["all_of"], ["Anc_SliderSwitch_GryOff_Clr"])
        self.assertEqual(PVP["PVP_JustUseFreeOK"]["all_of"], ["Anc_SliderSwitch_YewOn_Clr"])

    def test_settling_is_checked_before_switch(self):
        self.assertEqual(
            PVP["PVP_AutoBattle"]["next"],
            ["PVP_SeasonSettling", "PVP_AutoBattle_SucCK", "PVP_AutoBattle"],
        )
        self.assertEqual(PVP["PVP_AutoBattle_SucCK"]["next"], ["PVP_JustUseFree"])

    def test_both_colours_missing_is_explicit_failure(self):
        validate_pvp(PVP)
        self.assertNotIn("Global_BackToQC1", PVP["PVP_JustUseFree"]["on_error"])
        self.assertNotIn("[JumpBack]Global_ToSandBox", PVP["PVP_JustUseFree"]["on_error"])

    def test_pvp_mutations_are_rejected(self):
        for mutate in (
            lambda d: d["PVP_JustUseFree"].update(on_error=["Global_BackToQC1"]),
            lambda d: d["PVP_JustUseFree_Failed"].update(action="DoNothing"),
            lambda d: d["PVP_JustUseFree"].update(next=["PVP_JustUseFreeOK"]),
        ):
            data = copy.deepcopy(PVP)
            mutate(data)
            with self.assertRaises(AssertionError):
                validate_pvp(data)


class QuickHuntTests(unittest.TestCase):
    def test_structure_and_clear_action_registration(self):
        validate_quickhunt(BATTLE)
        action = (ROOT / "agent/action/clear_node_hit_count.py").read_text(encoding="utf-8")
        init = (ROOT / "agent/action/__init__.py").read_text(encoding="utf-8")
        self.assertIn('custom_action("ClearNodeHitCount")', action)
        self.assertIn("from .clear_node_hit_count import *", init)

    def test_normal_exit_remains_first_and_immediate(self):
        counts = {}
        self.assertEqual(simulate_initialize(BATTLE, counts, exit_on_execution=1), (TY1, 1))
        self.assertEqual(counts[INIT], 1)

    def test_transient_misses_can_still_exit(self):
        counts = {}
        self.assertEqual(simulate_initialize(BATTLE, counts, exit_on_execution=6), (TY1, 6))

    def test_wrong_page_stops_after_exactly_30_resets(self):
        counts = {}
        self.assertEqual(simulate_initialize(BATTLE, counts), (INIT_FAILED, 30))
        self.assertEqual(counts[INIT], 30)

    def test_entry_clear_prevents_cross_run_inheritance(self):
        counts = {INIT: 30}
        # QuickHunt_Start clears this exact node before QuickHunt_Hub.
        counts[BATTLE["QuickHunt_Start"]["custom_action_param"]["node_name"]] = 0
        self.assertEqual(simulate_initialize(BATTLE, counts, exit_on_execution=1), (TY1, 1))

    def test_unproven_navigation_click_is_not_removed(self):
        self.assertEqual(
            BATTLE["QuickHunt_Try_Click"],
            {"max_hit": 2, "action": "Click", "target": [1200, 660, 5, 5], "post_delay": 3000},
        )
        self.assertEqual(BATTLE[INIT]["target"], [139, 197])
        self.assertEqual(BATTLE[INIT]["post_delay"], 800)
        self.assertEqual(BATTLE[INIT]["timeout"], 3000)

    def test_quickhunt_mutations_are_rejected(self):
        mutations = (
            lambda d: d[INIT].pop("max_hit"),
            lambda d: d[INIT].update(next=[TY1, INIT]),
            lambda d: d[INIT].update(next=[INIT, TY1, INIT_FAILED]),
            lambda d: d["QuickHunt_Start"].pop("custom_action"),
            lambda d: d[INIT_FAILED].update(action="DoNothing"),
        )
        for mutate in mutations:
            data = copy.deepcopy(BATTLE)
            mutate(data)
            with self.assertRaises((AssertionError, KeyError)):
                validate_quickhunt(data)

    def test_old_unbounded_shape_would_not_terminate(self):
        data = copy.deepcopy(BATTLE)
        data[INIT].pop("max_hit")
        data[INIT]["next"] = [TY1, INIT]
        self.assertEqual(simulate_initialize(data, {}, safety=246), ("unbounded", 246))


class ManifestTests(unittest.TestCase):
    def test_both_patches_registered_for_issue_54(self):
        by_id = {p["id"]: p for p in MANIFEST["patches"]}
        pvp = by_id["pvp-justusefree-fail-closed-20261211"]
        hunt = by_id["quickhunt-initialize-bounded-20261211"]
        self.assertEqual(pvp["files"], ["PVP.json"])
        self.assertEqual(hunt["files"], ["Battle.json"])
        self.assertTrue(pvp["issue"].endswith("/issues/54"))
        self.assertTrue(hunt["issue"].endswith("/issues/54"))
        self.assertEqual(len(pvp["edits"]), 1)
        self.assertEqual(len(hunt["edits"]), 4)
        self.assertIn("实机未执行", pvp["verify"])
        self.assertIn("实机未执行", hunt["verify"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
