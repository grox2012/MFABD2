#!/usr/bin/env python3
"""collect-shelf-paging-20261211 离线测试（#48）。

几何物证（零消耗货架帧，1280x720，TM_CCOEFF_NORMED+绿罩模板匹配）：
卡框 114x78@y561、卡距 144；中段帧卡框 x=106,250,394,538,682,826,970,1114，
旧 Loc roi 下 8 卡全落盲区（整框不含于任何 roi）。真移动 detect_roi MAD
73-97、到头 0.0、阈值 3.0，2px 合成位移 MAD 15.2。本测试守分区/步长/
恢复链/页数/禁用节点语义，不冒充实机全清。
"""
import json, pathlib, unittest

R = pathlib.Path(__file__).resolve().parent.parent
D = json.loads((R / "assets/resource/base/pipeline/Collect_Launcher.json").read_text(encoding="utf-8-sig"))
ROIS = [D[f"Collect_LocatePackFrame_Loc{i}"]["roi"] for i in range(1, 10)]

class T(unittest.TestCase):
    def test_partition_covers_every_visible_frame(self):
        for x in range(0, 1280 - 114 + 1):
            self.assertTrue(any(rx <= x and x + 114 <= rx + w for rx, _, w, _ in ROIS), x)
        for x in (106, 250, 394, 538, 682, 826, 970, 1114, 63, 0, 143, 1151):
            self.assertTrue(any(rx <= x and x + 114 <= rx + w for rx, _, w, _ in ROIS), x)
    def test_slot_order_and_error_chain(self):
        for i in range(1, 9):
            v = D[f"Collect_LocatePackFrame_Loc{i}"]
            self.assertEqual(v["order_by"], "Horizontal")
            self.assertEqual(v["on_error"][0], f"Collect_LocatePackFrame_Loc{i+1}")
        self.assertEqual(D["Collect_LocatePackFrame_Loc9"]["on_error"], ["Collect_Loc_OutToSwip_Hub_Ingress"])
    def test_small_step_and_recovery(self):
        s = D["Collect_LocatePackFrame_Smart_Swip"]; p = s["custom_action_param"]
        self.assertEqual(p["begin"][0] - p["end"][0], 576)  # 4 卡距
        self.assertEqual(s["on_error"], ["Collect_LocatePackFrame_Smart_Swip_Recovery"])
        r = D["Collect_LocatePackFrame_Smart_Swip_Recovery"]; q = r["custom_action_param"]
        self.assertNotEqual(q["begin"], p["begin"]); self.assertNotEqual(q["duration"], p["duration"])
        self.assertEqual(r["next"], ["Collect_LocatePackFrame_Smart_Swip_UpdateTag"])
        self.assertEqual(r["on_error"], ["Collect_StaticScan_Gate", "[Anchor]SmartSwipOut", "Global_Null"])
        for a in (p, q):
            self.assertEqual(a["detect_roi"], [1064, 601, 213, 52]); self.assertEqual(a["threshold"], 3.0)
    def test_pages_to_8(self):
        for n in range(1, 9):
            v = D[f"Collect_Loc_Swip_{n}Page"]
            self.assertEqual(v["custom_action_param"]["patch"]["custom_recognition_param"]["max"], n)
            if n < 8: self.assertEqual(v["anchor"]["LocSmartSwip_Limit Ctr"], f"Collect_Loc_Swip_{n+1}Page")
    def test_candidate_packs_disabled(self):
        hub = D["Collect_PackLocation_PassFieldsAndHub"]["next"]
        for n in range(9, 20):
            k = f"Collect_Pack_Character_{n}"; v = D[k]
            self.assertFalse(v["enabled"], k); self.assertIn(k, hub)
            self.assertEqual(v["all_of"][0]["threshold"], 0.85)
            tpl = v["all_of"][0]["template"][0]
            self.assertTrue((R / "assets/resource/base/image" / tpl).exists(), tpl)
            self.assertIn("CheckCoolDown", json.dumps(v))
        self.assertFalse(D["Collect_Pack_Story_20"]["enabled"])
        self.assertFalse(D["Collect_Pack_Character_8"]["enabled"])
        self.assertFalse(D["Collect_FeatureSwitch_EvenPack"]["enabled"])

if __name__ == "__main__":
    unittest.main(verbosity=2)
