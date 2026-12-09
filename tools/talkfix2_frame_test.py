# -*- coding: utf-8 -*-
"""谈心完成闸帧级测试（2026-12-08）：用管线自有 OCR 引擎对生产帧求值
Daily_Intimacy_Exhausted 节点本体（Or 包裹的 verbatim 求值），断言矩阵：

  talk2-detail-dec7.png  角色详情页、剩余 0（2026-12-07 18:03 生产帧）-> HIT
  talk2-detail-nov30.png 角色详情页、剩余 3（2026-11-30 18:00 生产帧）-> no-hit
  talk-page-1280.png     目录列表页、剩余 0（2026-12-07 诊断帧）      -> HIT

用法（须用 MFABD2 自带 python 并设 MAAFW_BINARY_PATH，参照 accum-diag 的
run_talk_diag.ps1 配方）：
  python talkfix2_frame_test.py --bundle <resource/base 目录> \
      --frames <帧目录> [--logdir <日志目录>]

不向游戏发送任何输入；AdbController 仅作 Tasker 初始化绑定。
退出码 0 = 全断言通过。
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image

ADB_PATH = r"C:\Program Files\Netease\MuMuPlayer\nx_main\adb.exe"
ADB_ADDR = "127.0.0.1:16416"

CASES = [
    ("talk2-detail-dec7.png", True),
    ("talk2-detail-nov30.png", False),
    ("talk-page-1280.png", True),
]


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


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--bundle", required=True)
    ap.add_argument("--frames", required=True)
    ap.add_argument("--logdir", default=None)
    args = ap.parse_args()

    from maa.resource import Resource
    from maa.tasker import Tasker
    from maa.pipeline import JOr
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

    failures = []
    for fname, want_hit in CASES:
        im = Image.open(Path(args.frames) / fname).convert("RGB")
        arr = np.asarray(im)[:, :, ::-1].copy()
        job = tasker.post_recognition(
            "Or", JOr(any_of=["Daily_Intimacy_Exhausted"]), arr)
        job.wait()
        detail = job.get()
        got_hit, evidence = None, None
        for nd in detail.nodes:
            r = nd.recognition
            if r is not None:
                got_hit = bool(r.hit)
                evidence = {
                    "box": list(r.box) if r.box is not None else None,
                    "all": [rr(x) for x in (r.all_results or [])],
                    "best": rr(r.best_result),
                }
        ok = got_hit is want_hit
        print(("PASS " if ok else "FAIL ")
              + f"frame {fname}: hit={got_hit} expected={want_hit} :: "
              + json.dumps(evidence, ensure_ascii=False))
        if not ok:
            failures.append(fname)

    if failures:
        print("FRAME TEST FAILED:", failures)
        sys.exit(1)
    print("FRAME TEST ALL GREEN")


if __name__ == "__main__":
    main()
