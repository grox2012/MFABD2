#!/usr/bin/env python3
"""Structure test for the MenuReset timeout stock sync (issue #93).

One field, deployed since at least 2026-12-02, original incident record not
found. This pins the timeout and the rest of the node shape; it claims no
live verification of the timeout path itself.
"""
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GLOBAL = json.loads((ROOT / "assets/resource/base/pipeline/Global.json").read_text(encoding="utf-8"))
MANIFEST = json.loads((ROOT / "patches/manifest.json").read_text(encoding="utf-8"))


class MenuResetTimeoutTests(unittest.TestCase):
    def test_timeout_present_and_node_otherwise_unchanged(self):
        node = dict(GLOBAL["Global_QuickCart_MenuReset"])
        self.assertEqual(node.pop("timeout"), 120000)
        node.pop("desc", None)
        self.assertEqual(node, {
            "recognition": "TemplateMatch",
            "template": ["QuickCartGeadai.png", "UI_QuickPack_GE.png"],
            "green_mask": True,
            "order_by": "Score",
            "action": "Click",
            "post_delay": 1000,
            "next": ["Global_QuickCart_MenuReset_Ocr", "Global_QuickCart_MenuReset"],
            "focus": "GO.调出快速卡带",
        })

    def test_manifest_registered(self):
        self.assertIn("global-quickcart-menureset-timeout",
                      {p["id"] for p in MANIFEST["patches"]})


if __name__ == "__main__":
    unittest.main(verbosity=2)
