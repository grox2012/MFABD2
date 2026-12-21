#!/usr/bin/env python3
"""Regression tests for the intimacy Pass2 inverse fix.

Semantics under test are the production ones, not the intended ones:
* MaaFramework ignores `inverse` on nodes referenced from And all_of
  (2026-12-10: Up_Any succeeded 3x at Intimacy_Pass2 (0/1); frontier v2
  failed the mirror-image way).
* CheckTag is `current < max`; UpdateTag adds `value` (negative allowed)
  -- agent/recognition/counter.py, identical live v4.4.4 / staged v4.5.0.
The simulator therefore deliberately does NOT apply inverse inside And.
"""
import json
import pathlib
import unittest

D2 = pathlib.Path(__file__).resolve().parent.parent
BASE = json.loads((D2 / "tools/fixtures/daily_before_intimacy_pass2.json").read_text())
P = json.loads((D2 / "assets/resource/base/pipeline/Daily.json").read_text())


def check_tag(tags, param):
    return tags.get(param["tag"], 0) < param.get("max", 1)


class Sim:
    def __init__(self, pipeline, number=True, lv=False):
        self.d, self.tags = pipeline, {}
        self.number, self.lv = number, lv

    def recognize(self, name, in_and=False):
        if name == "Sub_Intimacy_Number":
            return self.number
        if name == "Sub_Intimacy_LV":
            return self.lv
        node = self.d[name]
        if node.get("recognition") == "And":
            return all(self.recognize(x, in_and=True) for x in node["all_of"])
        if node.get("custom_recognition") == "CheckTag":
            out = check_tag(self.tags, node["custom_recognition_param"])
            if node.get("inverse") and not in_and:
                out = not out
            return out
        raise AssertionError(f"simulator does not know {name}")

    def run_gate_chain(self):
        """Run Pass2Gate recognition+action and its tag-only successors."""
        gate = self.d["Daily_Intimacy_Pass2Gate"]
        if not self.recognize("Daily_Intimacy_Pass2Gate"):
            return False
        node = gate
        for _ in range(5):
            if node.get("custom_action") == "UpdateTag":
                p = node["custom_action_param"]
                self.tags[p["tag"]] = self.tags.get(p["tag"], 0) + p["value"]
            nxt = (node.get("next") or [None])[0]
            if nxt != "Daily_Intimacy_Pass2Open":
                return True
            node = self.d[nxt]
        raise AssertionError("gate chain did not converge")


class IntimacyPass2(unittest.TestCase):
    def test_baseline_reproduces_production_fault(self):
        # 2026-12-10: pass 1, talkable, level fence not met -> Up_Any fired.
        s = Sim(BASE, number=True, lv=False)
        self.assertFalse(s.recognize("Daily_Intimacy_Up"))
        self.assertTrue(s.recognize("Daily_Intimacy_Up_Any"))

    def test_pass1_up_any_closed_fenced_up_unchanged(self):
        s = Sim(P, number=True, lv=False)
        self.assertFalse(s.recognize("Daily_Intimacy_Up_Any"))
        s.lv = True
        self.assertTrue(s.recognize("Daily_Intimacy_Up"))

    def test_gate_opens_pass2_exactly_once_then_fail_closed(self):
        s = Sim(P, number=True, lv=False)
        self.assertTrue(s.run_gate_chain())
        self.assertEqual(s.tags["Intimacy_Pass2"], 1)
        self.assertEqual(s.tags["Intimacy_Pass2_Open"], -1)
        self.assertTrue(s.recognize("Daily_Intimacy_Up_Any"))
        # Roster exhausted again: gate recognition fails -> on_error path.
        self.assertFalse(s.run_gate_chain())
        self.assertEqual(
            P["Daily_Intimacy_Pass2Gate"]["on_error"],
            ["Daily_Intimacy_AllCapped_Unfinished"],
        )

    def test_pass2_still_requires_talkable_target(self):
        s = Sim(P, number=False, lv=False)
        self.assertTrue(s.run_gate_chain())
        self.assertFalse(s.recognize("Daily_Intimacy_Up_Any"))

    def test_no_inverse_in_any_and_subreference(self):
        bad = []
        for name, node in P.items():
            for ref in node.get("all_of", []):
                sub = P.get(ref, {}) if isinstance(ref, str) else ref
                if isinstance(sub, dict) and sub.get("inverse"):
                    bad.append((name, ref if isinstance(ref, str) else "<inline>"))
        self.assertEqual(bad, [])
        self.assertNotIn("inverse", P["Sub_Intimacy_Pass2"])

    def test_routing_and_unrelated_nodes_unchanged(self):
        self.assertEqual(
            P["Daily_Intimacy_CatalogCard"], BASE["Daily_Intimacy_CatalogCard"]
        )
        self.assertEqual(
            P["Daily_Intimacy_LinesOverlay"], BASE["Daily_Intimacy_LinesOverlay"]
        )
        self.assertEqual(P["Daily_Intimacy_Pass2Open"]["next"],
                         ["Daily_Intimacy_Pass2Reset"])
        changed = {k for k in BASE.keys() & P.keys() if BASE[k] != P[k]}
        self.assertEqual(changed, {
            "Sub_Intimacy_Pass2", "Daily_Intimacy_Pass2Gate",
            "Daily_Intimacy_Up_Any",
        })
        self.assertEqual(set(P) - set(BASE), {"Daily_Intimacy_Pass2Open"})
        self.assertEqual(set(BASE) - set(P), set())

    def test_counter_code_supports_max_zero_and_negative(self):
        code = (D2 / "agent/recognition"
                / "counter.py").read_text()
        self.assertIn('max_val = params.get("max", 1)', code)
        self.assertIn("if current_val < max_val:", code)
        self.assertIn("new_val = old_val + value", code)


if __name__ == "__main__":
    unittest.main(verbosity=2)
