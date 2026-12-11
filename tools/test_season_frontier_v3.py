#!/usr/bin/env python3
import copy
import json
import pathlib
import unittest

D = pathlib.Path(__file__).resolve().parent.parent
BASE = json.loads((D / "tools/fixtures/eventbattle_before_frontier_v3.json").read_text())
P = json.loads((D / "assets/resource/base/pipeline/EventBattle.json").read_text())


class FrontierV3(unittest.TestCase):
    def recognize(self, name, s):
        node = P.get(name, {})
        if name == "Sub_Event_QB_OnNormal":
            return s["page"] == "normal"
        if name == "Sub_Event_QB_OnChallenge":
            return s["page"] == "challenge"
        if name == "Anc_Ocr_Enable_Clr":
            return s["enabled"]
        if name == "Anc_Ocr_Unable_Clr":
            return s["grey"]
        if name == "Sub_Event_QB_NormalNotConfirmed":
            return s["normal"] < 1
        if name == "Sub_Event_QB_ChallengeNotConfirmed":
            return s["challenge"] < 1
        if name == "Sub_Event_QB_DivertAvailable":
            return s["divert"] < 6
        if node.get("recognition") == "And":
            return all(self.recognize(x, s) for x in node["all_of"])
        if node.get("recognition") == "Or":
            return any(self.recognize(x, s) for x in node["any_of"])
        raise AssertionError(f"simulator does not know {name}: {node}")

    def route(self, state):
        """Execute Confirm loops, then return terminal route and state."""
        s = copy.deepcopy(state)
        for _ in range(5):
            chosen = next(
                n for n in P["Event_FastNormalBattle"]["next"]
                if self.recognize(n, s)
            )
            if chosen == "Event_QB_Confirm_OnNormal":
                s["normal"] += 1
                continue
            if chosen == "Event_QB_Confirm_OnChallenge":
                s["challenge"] += 1
                continue
            if chosen.startswith("Event_QB_Enabled_"):
                terminal = next(
                    n for n in P[chosen]["next"] if self.recognize(n, s)
                )
                if terminal.startswith("Event_QB_Divert_"):
                    s["divert"] += 1
                return terminal, s
            return chosen, s
        self.fail("confirm loop did not converge")

    def test_production_case_bright_and_grey_diverts_to_challenge(self):
        # 2026-12-10: normal page, bright count 2627 and grey count 344.
        terminal, s = self.route({
            "page": "normal", "enabled": True, "grey": True,
            "normal": 0, "challenge": 0, "divert": 0,
        })
        self.assertEqual(terminal, "Event_QB_Divert_ToChallenge")
        self.assertEqual((s["normal"], s["challenge"], s["divert"]), (1, 0, 1))

    def test_symmetric_challenge_to_normal(self):
        terminal, s = self.route({
            "page": "challenge", "enabled": True, "grey": True,
            "normal": 0, "challenge": 0, "divert": 0,
        })
        self.assertEqual(terminal, "Event_QB_Divert_ToNormal")
        self.assertEqual((s["normal"], s["challenge"], s["divert"]), (0, 1, 1))

    def test_enable_only_after_both_confirmed(self):
        for page in ("normal", "challenge"):
            terminal, _ = self.route({
                "page": page, "enabled": True, "grey": True,
                "normal": 1, "challenge": 1, "divert": 0,
            })
            self.assertEqual(terminal, "Event_Battle_BattleStatus_Enable")
        # Current confirmation in this same pass also completes the pair.
        terminal, _ = self.route({
            "page": "normal", "enabled": True, "grey": True,
            "normal": 0, "challenge": 1, "divert": 0,
        })
        self.assertEqual(terminal, "Event_Battle_BattleStatus_Enable")

    def test_budget_exhaustion_fails_closed_not_max_or_unable(self):
        cases = [
            ("normal", 1, 0, "Event_QB_Blocked_ChallengeUnconfirmed"),
            ("challenge", 0, 1, "Event_QB_Blocked_NormalUnconfirmed"),
        ]
        for page, normal, challenge, expected in cases:
            terminal, _ = self.route({
                "page": page, "enabled": True, "grey": True,
                "normal": normal, "challenge": challenge, "divert": 6,
            })
            self.assertEqual(terminal, expected)
            self.assertNotIn("Event_NormalBattleMAX", P[terminal]["next"])
            self.assertNotIn("Event_Battle_TabAutoBattle", P[terminal]["next"])

    def test_genuinely_disabled_still_reaches_unable(self):
        terminal, _ = self.route({
            "page": "normal", "enabled": False, "grey": True,
            "normal": 0, "challenge": 0, "divert": 0,
        })
        self.assertEqual(terminal, "Event_Battle_BattleStatus_Unable")

    def test_no_inverse_subconditions_and_no_direct_enable(self):
        self.assertFalse([k for k, v in P.items() if v.get("inverse")])
        self.assertNotIn(
            "Event_Battle_BattleStatus_Enable", P["Event_FastNormalBattle"]["next"]
        )
        incoming = []
        for name, node in P.items():
            for target in node.get("next", []) + node.get("on_error", []):
                if target.removeprefix("[JumpBack]") == "Event_Battle_BattleStatus_Enable":
                    incoming.append(name)
        self.assertEqual(
            sorted(incoming),
            ["Event_QB_Enabled_OnChallenge", "Event_QB_Enabled_OnNormal"],
        )

    def test_switch_returns_to_hub_before_battle_start(self):
        for name, anchor in [
            ("Event_QB_TabTo_Challenge", "SeasonEvent_EnterlBattle_Challenge"),
            ("Event_QB_TabTo_Nomarl", "SeasonEvent_EnterlBattle_Normal"),
        ]:
            self.assertEqual(P[name]["anchor"], {"Auto_Battle": anchor})
            self.assertEqual(
                P[name]["next"],
                ["SeasonEvent_Battle_Start", "[JumpBack]Global_BackPageHub_Once"],
            )
            self.assertNotIn("max_hit", P[name])

    def test_identity_nodes_are_pure_and_unrelated_nodes_unchanged(self):
        for name in ("Sub_Event_QB_OnNormal", "Sub_Event_QB_OnChallenge"):
            self.assertNotIn("anchor", P[name])
            self.assertNotIn("max_hit", P[name])
            self.assertNotIn("next", P[name])
        changed = {
            k for k in BASE.keys() & P.keys() if BASE[k] != P[k]
        }
        self.assertEqual(changed, {
            "Event_Battle_BattleStatus_Enable", "Event_FastNormalBattle",
            "Event_QB_Confirm_OnChallenge", "Event_QB_Confirm_OnNormal",
            "Event_QB_TabTo_Challenge", "Event_QB_TabTo_Nomarl",
        })


if __name__ == "__main__":
    unittest.main(verbosity=2)
