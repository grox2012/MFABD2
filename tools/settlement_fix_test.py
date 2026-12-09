# -*- coding: utf-8 -*-
"""终验3 ① 战后结算识别修复帧级测试（2026-12-08）。

缺陷：AutoBattle_Settlement_Victory（AutoBattle.json）roi [847,26,134,63]
裁掉 VICTORY 横幅右尾（生产实测全字框 [835,22,173,65]），only_rec 整条
识别恒读 "VICTOR" @0.9999，expected ["VICTORY"] 永不命中，战后
Egress_Next 续打链断裂（2026-12-08 两 run 确定性复现，maafw reco 明细）。

模式 params：对每帧跑 JOCR 变体矩阵（不依赖 bundle 内的节点定义）：
  detect   expected=[] roi=Defeat 大框 only_rec=False —— 量横幅框（仅正例）
  old      expected=["VICTORY"] roi=[847,26,134,63] only_rec=True（生产现状）
  roiOnly  expected=["VICTORY"] roi=NEW only_rec=True（单变量：roi）
  expOnly  expected=["VICTORY","VICTOR"] roi=旧 only_rec=True（单变量：expected）
  full     expected=["VICTORY","VICTOR"] roi=NEW only_rec=True（主案 a+b）
断言：full 在全部正例 HIT、全部负例 MISS；其余变体只记录不作断言。

模式 verbatim：JOr(any_of=["AutoBattle_Settlement_Victory"]) 对 --bundle
求值节点本体；断言 hit 与帧正负例一致（live bundle=修复前、staged=修复后）。

帧：pos_*.png=胜利结算屏（HIT 期望），neg_*.png=战斗中/挑战页/主页/败北
结算屏（MISS 期望）。帧为 1280x720。帧集来源（2026-12-08 组集）：
  pos: bb_challenge11_victory(2026-10-26)、emu_victory_settlement_2153
       (2026-10-07)、gateB_stage5_victory_0of5(2026-10-21)、
       seg0-normal10-victory(2026-11-06)
  neg: r10 战斗中 TURN1/战斗2/挑战页/主页 (2026-12-08)、
       gateB-challenge15-defeat1 (2026-11-26)、
       neg_battleend = s15-05-settlement (2026-10-16) —— 魔兽战
       BATTLE END 名次屏，与胜利结算同位横幅但文案不同，须 MISS；
       初组集时误入正例，量测后改判负例（该屏不归 AutoBattle 链管）。

不向游戏发送任何输入；AdbController 仅作 Tasker 初始化绑定。
用法（MFABD2 自带 python + MAAFW_BINARY_PATH，参照 ft_before.ps1 配方）：
  python settlement_fix_test.py --bundle <base> --frames <dir> \
      --mode params|verbatim --out <result.json>
退出码 0 = 断言全过。
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image

ADB_PATH = r"C:\Program Files\Netease\MuMuPlayer\nx_main\adb.exe"
ADB_ADDR = "127.0.0.1:16416"

NEW_ROI = [820, 16, 205, 77]
OLD_ROI = [847, 26, 134, 63]
WIDE_ROI = [559, 8, 515, 358]


def rr(x):
    if x is None:
        return None
    out = {}
    for f in ("box", "score", "text"):
        v = getattr(x, f, None)
        if f == "box" and v is not None:
            try:
                v = list(v)
            except TypeError:
                pass
        out[f] = v
    return out


def reco_evidence(detail):
    hit, ev = None, None
    for nd in detail.nodes:
        r = nd.recognition
        if r is not None:
            hit = bool(r.hit)
            ev = {
                "box": list(r.box) if r.box is not None else None,
                "all": [rr(x) for x in (r.all_results or [])],
                "filtered": [rr(x) for x in (r.filtered_results or [])],
                "best": rr(r.best_result),
            }
    return hit, ev


def run_jocr(tasker, param, arr):
    job = tasker.post_recognition("OCR", param, arr)
    job.wait()
    return reco_evidence(job.get())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--bundle", required=True)
    ap.add_argument("--frames", required=True)
    ap.add_argument("--mode", choices=["params", "verbatim"], required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--logdir", default=None)
    args = ap.parse_args()

    from maa.resource import Resource
    from maa.tasker import Tasker
    from maa.pipeline import JOCR, JOr
    from maa.controller import AdbController

    res = Resource()
    bjob = res.post_bundle(args.bundle)
    bjob.wait()
    assert getattr(bjob, "succeeded", False), "bundle load failed"

    if args.logdir:
        Tasker.set_log_dir(args.logdir)
    tasker = Tasker()
    ctrl = AdbController(ADB_PATH, ADB_ADDR)
    cjob = ctrl.post_connection()
    cjob.wait()
    assert getattr(cjob, "succeeded", False), "adb controller connect failed"
    assert tasker.bind(res, ctrl) and tasker.inited, "tasker init failed"

    frames_dir = Path(args.frames)
    names = sorted(p.name for p in frames_dir.glob("*.png"))
    result = {"mode": args.mode, "new_roi": NEW_ROI, "frames": {}}
    failures = []

    for fname in names:
        want = fname.startswith("pos_")
        im = Image.open(frames_dir / fname).convert("RGB")
        assert im.size == (1280, 720), f"{fname} size {im.size}"
        arr = np.asarray(im)[:, :, ::-1].copy()
        entry = {"want_hit": want}
        if args.mode == "params":
            variants = {}
            if want:
                variants["detect"] = JOCR(expected=[], roi=WIDE_ROI,
                                          only_rec=False)
            variants["old"] = JOCR(expected=["VICTORY"], roi=OLD_ROI,
                                   only_rec=True)
            variants["roiOnly"] = JOCR(expected=["VICTORY"], roi=NEW_ROI,
                                       only_rec=True)
            variants["expOnly"] = JOCR(expected=["VICTORY", "VICTOR"],
                                       roi=OLD_ROI, only_rec=True)
            variants["full"] = JOCR(expected=["VICTORY", "VICTOR"],
                                    roi=NEW_ROI, only_rec=True)
            for vname, param in variants.items():
                hit, ev = run_jocr(tasker, param, arr)
                variants[vname] = {"hit": hit, "evidence": ev}
            entry["variants"] = {
                k: {"hit": v["hit"], "evidence": v["evidence"]}
                for k, v in variants.items()
            }
            got = variants["full"]["hit"]
            ok = got is want
            print(("PASS " if ok else "FAIL ")
                  + f"{fname}: full.hit={got} want={want} "
                  + f"old={variants['old']['hit']} "
                  + f"roiOnly={variants['roiOnly']['hit']} "
                  + f"expOnly={variants['expOnly']['hit']}")
            if not ok:
                failures.append(fname)
        else:  # verbatim
            job = tasker.post_recognition(
                "Or", JOr(any_of=["AutoBattle_Settlement_Victory"]), arr)
            job.wait()
            hit, ev = reco_evidence(job.get())
            entry["verbatim"] = {"hit": hit, "evidence": ev}
            ok = hit is want
            print(("PASS " if ok else "FAIL ")
                  + f"{fname}: verbatim.hit={hit} want={want}")
            if not ok:
                failures.append(fname)
        result["frames"][fname] = entry

    Path(args.out).write_text(
        json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    if failures:
        print("FRAME TEST FAILED:", failures)
        sys.exit(1)
    print("FRAME TEST ALL GREEN")


if __name__ == "__main__":
    main()
