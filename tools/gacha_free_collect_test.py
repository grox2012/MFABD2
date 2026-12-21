#!/usr/bin/env python3
"""Offline structure tests for the GachaFree collection chain (issue #89).

The chain ran in the deployed build since 2026-10-10 (manifest v1-v6) but
never reached the source tree. These tests pin the v6 shape: absence is
decided by the parent timeout budget plus parent on_error, because inverse
candidates are silently dropped from next lists at runtime. The orphaned
v2/v3/v5 nodes stay on purpose, as the record of why.
"""
import copy
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PIPE = ROOT / "assets/resource/base/pipeline"
GACHA = json.loads((PIPE / "GACHA_ADV.json").read_text(encoding="utf-8"))

CHAIN = ["GachaFree_Enter", "GachaFree_OnCostume", "GachaFree_QuickCostume",
         "GachaFree_Confirm", "GachaFree_Briefing", "GachaFree_ToGear",
         "GachaFree_QuickGear", "GachaFree_Confirm2", "GachaFree_Briefing2",
         "GachaFree_Finish", "GachaFree_Abort"]
ORPHANS = ["GachaFree_Enter2", "GachaFree_OnCostume2", "GachaFree_NoQuickCostume",
           "GachaFree_NoQuickGear", "GachaFree_QuickBtnRec"]


def validate(data):
    for name in CHAIN + ORPHANS:
        assert name in data, name
    assert data["GachaADV_Start"]["next"] == [
        "GachaFree_Enter", "GachaADV_HomePage_Enter", "[JumpBack]Global_ToHomePage"]
    # v6 absence routing: parent budget, parent on_error, sole candidate
    on_costume = data["GachaFree_OnCostume"]
    assert on_costume["next"] == ["GachaFree_QuickCostume"]
    assert on_costume["timeout"] == 20000
    assert on_costume["on_error"] == ["GachaFree_ToGear"]
    to_gear = data["GachaFree_ToGear"]
    assert to_gear["next"] == ["GachaFree_QuickGear"]
    assert to_gear["timeout"] == 20000
    assert to_gear["on_error"] == ["GachaFree_Finish"]
    # page anchors are the v2 Or pair, not the unreliable single anchor
    for name in ("GachaFree_OnCostume", "GachaFree_ToGear", "GachaFree_Finish"):
        assert data[name]["any_of"] == ["GachaADV_PageEnter_1#", "GachaADV_GachaPage2"], name
    # collection and hand-back
    assert data["GachaFree_QuickCostume"]["next"] == ["GachaFree_Confirm"]
    assert data["GachaFree_QuickGear"]["next"] == ["GachaFree_Confirm2"]
    assert data["GachaFree_Finish"]["next"] == ["GachaADV_HomePage_Enter"]
    assert data["GachaFree_Finish"]["on_error"] == ["GachaFree_Abort"]
    assert data["GachaFree_Abort"]["next"][0] == "GachaADV_HomePage_Enter"
    # no inverse candidate in any live next list of the chain
    for name in CHAIN:
        for ref in data[name].get("next") or []:
            assert "NoQuick" not in ref, (name, ref)


def references(target):
    hits = []
    for path in sorted(PIPE.glob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        for name, node in data.items():
            if not isinstance(node, dict):
                continue
            for field in ("next", "on_error", "all_of", "any_of"):
                for ref in node.get(field) or []:
                    if isinstance(ref, str) and ref.replace("[JumpBack]", "") == target:
                        hits.append(name)
    return hits


class GachaFreeTests(unittest.TestCase):
    def test_chain_shape(self):
        validate(GACHA)

    def test_orphans_stay_orphaned(self):
        # Enter2 and the NoQuick pair have no entry at all; OnCostume2 and
        # QuickBtnRec are reachable only from other orphans.
        self.assertEqual(references("GachaFree_Enter2"), [])
        self.assertEqual(references("GachaFree_NoQuickCostume"), [])
        self.assertEqual(references("GachaFree_NoQuickGear"), [])
        self.assertEqual(references("GachaFree_OnCostume2"), ["GachaFree_Enter2"])
        self.assertEqual(sorted(references("GachaFree_QuickBtnRec")),
                         ["GachaFree_NoQuickCostume", "GachaFree_NoQuickGear"])

    def test_all_references_exist_and_no_paid_nodes(self):
        universe = set()
        for path in PIPE.glob("*.json"):
            universe.update(json.loads(path.read_text(encoding="utf-8")))
        for name in CHAIN + ORPHANS + ["GachaADV_Start"]:
            for field in ("next", "on_error", "all_of", "any_of"):
                for ref in GACHA[name].get(field) or []:
                    base = ref.replace("[JumpBack]", "")
                    self.assertIn(base, universe, ref)
                    self.assertNotIn("Paid", base, f"chain must not touch paid pulls: {ref}")

    def test_quick_buttons_are_free_only(self):
        for name in ("GachaFree_QuickCostume", "GachaFree_QuickGear"):
            self.assertEqual(GACHA[name]["expected"], "所有免费抽抽乐")
            self.assertEqual(GACHA[name]["roi"], [183, 596, 183, 76])

    def test_original_badge_gate_untouched(self):
        self.assertEqual(GACHA["GachaADV_HomePage_Enter"]["next"],
                         ["GachaADV_PageEnter_1#", "GachaADV_GachaRed_HaveNot",
                          "[JumpBack]GachaADV_GachaRed_Have"])

    def test_mutations_are_caught(self):
        cases = []
        d = copy.deepcopy(GACHA)
        d["GachaADV_Start"]["next"].remove("GachaFree_Enter")
        cases.append(d)  # chain unhooked again
        d = copy.deepcopy(GACHA)
        d["GachaFree_OnCostume"]["next"].append("GachaFree_NoQuickCostume")
        cases.append(d)  # inverse candidate resurrected
        d = copy.deepcopy(GACHA)
        del d["GachaFree_OnCostume"]["on_error"]
        cases.append(d)  # absence has no exit
        d = copy.deepcopy(GACHA)
        d["GachaFree_ToGear"]["any_of"] = ["GachaADV_PageEnter_1#"]
        cases.append(d)  # back to the unreliable single anchor
        d = copy.deepcopy(GACHA)
        del d["GachaFree_QuickBtnRec"]
        cases.append(d)  # history cleaned away
        for i, mutated in enumerate(cases):
            with self.assertRaises((AssertionError, KeyError), msg=f"mutation {i}"):
                validate(mutated)


if __name__ == "__main__":
    unittest.main(verbosity=2)
