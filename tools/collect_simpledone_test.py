#!/usr/bin/env python3
"""collect-simpledone-aggregate-gate-20261211 离线测试。

断言：聚合 CheckCoolDown 门已移除、anchor/next 不变、逐卡冷却与模板在位、
EvenPack/AllLibGone 禁用。漏卡本体（翻页失败/禁用节点/无节点卡）不在本补丁
范围，见 issue #48；本测试只守三节点补丁语义。
"""
import json, pathlib, unittest

R = pathlib.Path(__file__).resolve().parent.parent
P = R / "assets/resource/base/pipeline/Collect_Launcher.json"
D = json.loads(P.read_text(encoding="utf-8-sig"))

class T(unittest.TestCase):
    def test_aggregate_gates_removed(self):
        for k in ("Collect_StoryPack_SetSimpleSkip", "Collect_CharacterPack_SetSimpleSkip"):
            self.assertNotIn("custom_recognition", D[k], k)
            self.assertNotIn("recognition", D[k], k)
    def test_anchors_and_next_unchanged(self):
        s = D["Collect_StoryPack_SetSimpleSkip"]
        self.assertEqual(s["anchor"]["SmartSwipOut"], "Collect_LocatePack_SimpleSkip_Story")
        self.assertEqual(s["next"], ["[JumpBack]Global_QuickCart_MenuReset", "Collect_LocatePackFrame_Loc1"])
        c = D["Collect_CharacterPack_SetSimpleSkip"]
        self.assertEqual(c["anchor"]["SmartSwipOut"], "Collect_LocatePack_SimpleSkip_Character")
        self.assertEqual(c["next"], ["Collect_QuickCart_SelectType_CharacterPack"])
    def test_all_lib_gone_disabled(self):
        self.assertFalse(D["Collect_AllLibGone"]["enabled"])
    def test_event_pack_stays_disabled(self):
        self.assertFalse(D["Collect_FeatureSwitch_EvenPack"]["enabled"])
    def test_per_pack_cooldowns_and_templates(self):
        packs = [k for k in D if k.startswith(("Collect_Pack_Story_", "Collect_Pack_Character_"))]
        self.assertEqual(len(packs), 39)
        for k in packs:
            self.assertIn("CheckCoolDown", json.dumps(D[k]), k)
            tpl = D[k]["all_of"][0]["template"][0]
            self.assertTrue((R / "assets/resource/base/image" / tpl).exists(), tpl)

if __name__ == "__main__":
    unittest.main(verbosity=2)
