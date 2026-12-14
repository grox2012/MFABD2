#!/usr/bin/env python3
import copy
import json
import pathlib
import subprocess
import unittest

R = pathlib.Path(__file__).resolve().parents[1]
PIPELINE = "assets/resource/base/pipeline/EventBattle.json"
# Pin the reviewed frontier v3 fixture, independent of the checkout branch.
BASE = "ce958353a614e0322a4431e9b242a14cfbc64829"
OLD = json.loads(subprocess.check_output(["git", "show", f"{BASE}:{PIPELINE}"], cwd=R))
NEW = json.loads((R / PIPELINE).read_text(encoding="utf-8"))

# interface difficulty cases: whole-list replacement of Battle_Start.next
OVERRIDE = {"auto": "anchor", "normal": "normal", "challenge": "challenge"}

def simulate(d, mode, start):
    """Both difficulties cleared+enabled; gate confirm/divert loop only."""
    page, confirmed, divert = start, set(), 0
    for _ in range(30):
        confirmed.add(page)
        other = "challenge" if page == "normal" else "normal"
        if other in confirmed:
            return ("Enable", page, divert)
        if divert >= 6:
            return ("fail-closed", page, divert)
        divert += 1
        tab = "Event_QB_TabTo_Challenge" if other == "challenge" else "Event_QB_TabTo_Nomarl"
        first = d[tab]["next"][0]
        if first == "SeasonEvent_Battle_Start":
            page = other if OVERRIDE[mode] == "anchor" else OVERRIDE[mode]
        elif first == "Event_QB_Hub_ToChallenge":
            assert d[first]["next"] == ["SeasonEvent_EnterlBattle_Challenge"]
            page = "challenge"
        elif first == "Event_QB_Hub_ToNormal":
            assert d[first]["next"] == ["SeasonEvent_EnterlBattle_Normal"]
            page = "normal"
        else:
            raise AssertionError(first)
    raise AssertionError("no convergence")

class Season(unittest.TestCase):
    def test_old_normal_mode_reproduces_20261211(self):
        self.assertEqual(simulate(OLD, "normal", "normal"), ("fail-closed", "normal", 6))
    def test_old_challenge_mode_symmetric(self):
        self.assertEqual(simulate(OLD, "challenge", "challenge"), ("fail-closed", "challenge", 6))
    def test_old_auto_mode_was_only_working_case(self):
        self.assertEqual(simulate(OLD, "auto", "normal")[0], "Enable")
    def test_new_all_modes_both_starts_enable(self):
        for mode in OVERRIDE:
            for start in ("normal", "challenge"):
                kind, page, divert = simulate(NEW, mode, start)
                self.assertEqual((kind, divert), ("Enable", 1), (mode, start))
                self.assertNotEqual(page, start)
    def test_hub_guard_same_recognition_as_battle_start(self):
        for n in ("Event_QB_Hub_ToChallenge", "Event_QB_Hub_ToNormal"):
            self.assertEqual(NEW[n]["recognition"], "And")
            self.assertEqual(NEW[n]["all_of"], OLD["SeasonEvent_Battle_Start"]["all_of"])
        self.assertEqual(NEW["SeasonEvent_Battle_Start"], OLD["SeasonEvent_Battle_Start"])
    def test_100001_first_candidate_on_consumption_clicks(self):
        for n in ("Event_TouchNormalBattle", "Event_Battle_TabAutoBattle_Battle",
                  "Event_Battle_TabAutoBattle_Battle_ButChallenge"):
            self.assertEqual(NEW[n]["next"][0], "Event_Error100001", n)
            self.assertEqual(NEW[n]["next"][1:], OLD[n]["next"], n)
    def test_100001_chain_stops_never_retries_consumption(self):
        self.assertEqual(NEW["Event_Error100001"]["expected"], ["100001"])
        self.assertEqual(NEW["Event_Error100001_Stop"]["action"], "StopTask")
        chain = json.dumps({k: NEW[k] for k in NEW if k.startswith("Event_Error100001")})
        for bad in ("Event_TouchNormalBattle", "Event_NormalBattleMAX",
                    "Event_Battle_BattleStatus_Enable", "TabAutoBattle_Battle"):
            self.assertNotIn(bad, chain)
        self.assertEqual(NEW["Event_Error100001"]["on_error"], ["Event_Error100001_Stop"])
    def test_roi_covers_measured_dialog(self):
        # measured 1920 text x813-1101 y500-521 -> 1280 x542-734 y333-347
        x, y, w, h = NEW["Event_Error100001"]["roi"]
        self.assertTrue(x <= 542 and y <= 333 and x + w >= 734 and y + h >= 347)
        x, y, w, h = NEW["Event_Error100001_Confirm"]["roi"]
        self.assertTrue(x <= 600 and y <= 390 and x + w >= 680 and y + h >= 415)
    def test_unrelated_nodes_unchanged(self):
        changed = {k for k in OLD if OLD[k] != NEW.get(k)}
        self.assertEqual(changed, {"Event_QB_TabTo_Challenge", "Event_QB_TabTo_Nomarl",
            "Event_TouchNormalBattle", "Event_Battle_TabAutoBattle_Battle",
            "Event_Battle_TabAutoBattle_Battle_ButChallenge"})
        self.assertEqual(set(NEW) - set(OLD), {"Event_QB_Hub_ToChallenge",
            "Event_QB_Hub_ToNormal", "Event_Error100001",
            "Event_Error100001_Confirm", "Event_Error100001_Stop"})
    def test_mutation_reverting_router_fails_normal_mode(self):
        m = copy.deepcopy(NEW)
        m["Event_QB_TabTo_Challenge"]["next"][0] = "SeasonEvent_Battle_Start"
        self.assertEqual(simulate(m, "normal", "normal")[0], "fail-closed")

if __name__ == "__main__":
    unittest.main(verbosity=2)
