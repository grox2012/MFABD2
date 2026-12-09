# -*- coding: utf-8 -*-
"""Offline tests for the Daily_Busin rework (2026-12-05 v1 + 2026-12-07 segment 2).
Structure assertions on Daily.json/Global.json + template file, plus mutation
self-checks on in-memory copies. Exit 0 iff ALL PASS.
BASE overridable via env MFB_BASE (staging tree); default = live resource.
Segment-2 additions: polling endurance + explicit re-entry path (weakness 1);
SettleDone demoted to first read, completion only via the
RewardDismiss -> AnimGuard -> SettleConfirm chain (weakness 2)."""
import hashlib
import json
import os
import sys
from pathlib import Path

BASE = Path(os.environ.get("MFB_BASE", "/mnt/c/Users/wanya/Apps/MFABD2-v4.4.4/resource/base"))
fails = []


def check(cond, label):
    print(("PASS " if cond else "FAIL ") + label)
    if not cond:
        fails.append(label)


def run_suite(d, g, tpl_md5):
    f = []

    def c(cond, label):
        if not cond:
            f.append(label)

    c(d["Rec_<Daily_Busin_Claim>_Ocr"]["expected"] == ["每日结算"], "ocr-expected")
    c(d["Rec_<Daily_Busin_Claim>_Ocr"]["roi"] == [85, 228, 91, 29], "ocr-roi")
    c(d["Rec_<Daily_Busin_Claim>_Tpl"]["template"] == ["MainBotmBusinGE.png"], "tpl-list")
    sm = d["Daily_Busin_SubMenu"]
    c(sm["roi"] == [80, 15, 400, 60] and sm["expected"] == ["每日结算"], "submenu-anchor")
    c(sm["next"] == ["Daily_Busin_ClaimAll", "[JumpBack]Daily_Busin_RewardDismiss",
                     "Daily_Busin_SettleDone", "[JumpBack]Daily_Busin_SubMenu"], "submenu-next")
    c(sm.get("max_hit") == 30, "submenu-maxhit")
    c(sm["on_error"] == ["Daily_Busin_Hub_Post", "Global_Null_Exception"], "submenu-onerror")
    c(sm["timeout"] == 30000, "submenu-timeout")
    # weakness 1: in-loop endurance + explicit second-entry path
    # (on_error -> Hub_Post anchor -> Claim re-entry); ClaimAll is first candidate.
    c(sm["timeout"] >= 30000 and sm["on_error"][0] == "Daily_Busin_Hub_Post"
      and "Daily_Busin_Claim" in d["Daily_Busin_Hub_Post"]["next"]
      and sm["next"][0] == "Daily_Busin_ClaimAll", "retry-entry-path")
    ca = d["Daily_Busin_ClaimAll"]
    c(ca["recognition"] == "And" and ca["action"] == "Click", "claimall-shape")
    c(ca["all_of"][0]["expected"] == ["一键进行"] and ca["all_of"][0]["roi"] == [873, 655, 320, 40],
      "claimall-ocr")
    c(ca["all_of"][1] == "Sub_Ocr_Enable_Clr", "claimall-enable")
    c(ca["next"] == ["[JumpBack]Daily_Busin_RewardDismiss", "Daily_Busin_SubMenu"], "claimall-next")
    rd = d["Daily_Busin_RewardDismiss"]
    c(rd["any_of"] == ["Rec_Reward_Ocr"] and rd["target"] == [200, 633], "dismiss")
    sd = d["Daily_Busin_SettleDone"]
    c(sd["recognition"] == "ColorMatch" and sd["method"] == 40 and sd["count"] == 4000
      and sd["lower"] == [0, 0, 60] and sd["upper"] == [180, 80, 150]
      and sd["roi"] == [873, 655, 320, 40], "settledone-params")
    # weakness 2: SettleDone is a first read only; End is NOT directly reachable.
    c(sd["next"] == ["[JumpBack]Daily_Busin_RewardDismiss", "Daily_Busin_AnimGuard",
                     "Daily_Busin_SettleConfirm"], "settledone-next")
    c(sd.get("post_delay") == 1000, "settledone-postdelay")
    c("Daily_Busin_End" not in sd["next"], "settledone-no-direct-end")
    c(sd["next"][0] == "[JumpBack]Daily_Busin_RewardDismiss", "end-via-dismiss")
    ag = d.get("Daily_Busin_AnimGuard", {})
    legs = ag.get("any_of", [])
    c(ag.get("recognition") == "Or" and len(legs) == 2
      and legs[0].get("recognition") == "OCR" and legs[0].get("expected") == ["停止"]
      and legs[0].get("roi") == [873, 655, 320, 40]
      and legs[1].get("recognition") == "ColorMatch" and legs[1].get("count") == 1000
      and legs[1].get("lower") == [0, 0, 215] and legs[1].get("upper") == [180, 40, 255]
      and legs[1].get("roi") == [873, 655, 320, 40]
      and ag.get("next") == ["Daily_Busin_SubMenu"], "animguard-shape")
    sc = d.get("Daily_Busin_SettleConfirm", {})
    c(sc.get("recognition") == "ColorMatch" and sc.get("method") == 40
      and sc.get("count") == 4000 and sc.get("lower") == [0, 0, 60]
      and sc.get("upper") == [180, 80, 150] and sc.get("roi") == [873, 655, 320, 40]
      and sc.get("next") == ["Daily_Busin_End"], "confirm-combined")
    c(d["Daily_Busin_End"]["next"] == ["Global_BackToQC1"], "end-next")
    c(d["Daily_Busin_End"]["custom_action"] == "MarkComplete", "end-markcomplete")
    reach = ["Daily_Busin_SubMenu", "Daily_Busin_ClaimAll",
             "Daily_Busin_RewardDismiss", "Daily_Busin_SettleDone",
             "Daily_Busin_AnimGuard", "Daily_Busin_SettleConfirm"]
    retired = ["Daily_Busin_Enter", "Daily_Busin_Entered", "Daily_GetBusin_SubMenu_Claim"]
    for rn in reach:
        nxt = json.dumps(d.get(rn, {}).get("next", []))
        for t in retired:
            c(t not in nxt, f"retired-unreachable-{rn}-{t}")
    c("Sub_Ocr_Enable_Clr" in g and "Rec_Reward_Ocr" in g, "global-helpers")
    c(tpl_md5 == "84ab249e8254c66007b84fcf66399dc3", "template-md5")
    c(len(d) == 96, "node-count-96")
    return f


LIVE_LABELS = ["ocr-expected", "tpl-list", "submenu-anchor", "submenu-next", "submenu-maxhit",
               "submenu-timeout", "retry-entry-path", "claimall-ocr", "claimall-enable",
               "dismiss", "settledone-params", "settledone-next", "settledone-postdelay",
               "settledone-no-direct-end", "end-via-dismiss", "animguard-shape",
               "confirm-combined", "end-next", "template-md5", "node-count-96",
               "global-helpers"]


def main():
    d = json.loads((BASE / "pipeline" / "Daily.json").read_text(encoding="utf-8"))
    g = json.loads((BASE / "pipeline" / "Global.json").read_text(encoding="utf-8"))
    tpl_md5 = hashlib.md5((BASE / "image" / "MainBotmBusinGE.png").read_bytes()).hexdigest()
    f = run_suite(d, g, tpl_md5)
    for label in LIVE_LABELS:
        check(label not in f, "live:" + label)
    check(not any(x.startswith("retired") for x in f), "live:retired-unreachable")

    import copy
    m1 = copy.deepcopy(d)
    m1["Rec_<Daily_Busin_Claim>_Ocr"]["expected"] = ["经营管理"]
    check("ocr-expected" in run_suite(m1, g, tpl_md5), "mutation:expected-revert-caught")
    m2 = copy.deepcopy(d)
    m2["Daily_Busin_SettleDone"]["count"] = 40
    check("settledone-params" in run_suite(m2, g, tpl_md5), "mutation:settledone-count-caught")
    m3 = copy.deepcopy(d)
    m3["Daily_Busin_End"]["next"] = ["Daily_Busin_Quick_BackPVEPage_Str", "Global_BackToPve_2#"]
    check("end-next" in run_suite(m3, g, tpl_md5), "mutation:end-next-caught")
    m4 = copy.deepcopy(d)
    m4["Daily_Busin_ClaimAll"]["next"] = ["Daily_Busin_Enter"]
    check(any(x.startswith("retired") for x in run_suite(m4, g, tpl_md5)),
          "mutation:retired-rel-caught")
    m5 = copy.deepcopy(d)
    m5["Daily_Busin_SettleDone"]["next"] = ["Daily_Busin_End"]
    f5 = run_suite(m5, g, tpl_md5)
    check("settledone-no-direct-end" in f5 and "end-via-dismiss" in f5
          and "settledone-next" in f5, "mutation:direct-end-caught")
    m6 = copy.deepcopy(d)
    m6["Daily_Busin_AnimGuard"]["any_of"] = m6["Daily_Busin_AnimGuard"]["any_of"][:1]
    check("animguard-shape" in run_suite(m6, g, tpl_md5), "mutation:guard-leg-drop-caught")
    m7 = copy.deepcopy(d)
    m7["Daily_Busin_SubMenu"]["timeout"] = 8000
    f7 = run_suite(m7, g, tpl_md5)
    check("submenu-timeout" in f7 and "retry-entry-path" in f7,
          "mutation:timeout-revert-caught")
    m8 = copy.deepcopy(d)
    del m8["Daily_Busin_SettleConfirm"]
    check("confirm-combined" in run_suite(m8, g, tpl_md5), "mutation:confirm-drop-caught")

    print("RESULT:", "ALL PASS" if not fails else f"{len(fails)} FAILURES")
    sys.exit(0 if not fails else 1)


if __name__ == "__main__":
    main()
