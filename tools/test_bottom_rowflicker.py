"""活动底检 page05/06/07 单行闪烁修复的离线回放测试（2026-12-31 真实帧证）。

根因：Rust 助力任务行「使用Rust&Resonance活动兑换道具0/10000」被 OCR 间歇
读成「0/1o000」（0->o），PROGRESS 正则不匹配 -> 该行被行组装漏掉 -> 重复档
判重行数差 1、same_state=False，三页未核销（两帧 MAD 仅 0.11-0.47，视觉同态）。

修复：(1) _digit_norm 数字上下文 o->0，analyze 组装与 row_key 同步；
(2) compare_states 对 rows 页加单行闪烁容忍：MAD<4 且去掉一行后行序/行界
全对齐才判同状态。真滑动（MAD 约 28）与 MAD>=4 的单行差不得被容忍。
"""
import importlib.util
import json
import pathlib
import sys

HERE = pathlib.Path(__file__).parent
MOD = pathlib.Path.home() / "workspace/mfabd2-install/night-20261217-offline3/activity/activity_bottom_check.py"
STATE = pathlib.Path.home() / ("workspace/goals/mfabd2-installation-on-gmkwan-windows/"
                               "hidden_files/daily-reports/2026-12-31/activity-bottom/state.json")

spec = importlib.util.spec_from_file_location("abc", MOD)
abc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(abc)

st = json.loads(STATE.read_text(encoding="utf-8"))
fails = []


def chain(page_idx):
    return st["pages"][page_idx]["passes"][0]["chain"]


def an_of(step):
    return step["analysis"]


# 正例1: page06 top vs repeat（旧判 False）-> 新判 same_state 且走行容忍
c6 = chain(5)
top6, rep6 = an_of(c6[0]), an_of(c6[-1])
r = abc.compare_states(top6, rep6, top6["frame"], rep6["frame"])
print("page06 top/repeat:", r["same_state"], r.get("row_ocr_tolerated"), r.get("row_flicker"), "mad=", r.get("mad_rightlist"))
if not (r["same_state"] and r.get("row_ocr_tolerated")):
    fails.append("page06 top/repeat 应经行容忍判同状态")

# 正例2: page05 swipe3 vs repeat（旧判 False, new 多一行）-> 同状态
c5 = chain(4)
s3, rep5 = an_of(c5[3]), an_of(c5[4])
r = abc.compare_states(s3, rep5, s3["frame"], rep5["frame"])
print("page05 swipe3/repeat:", r["same_state"], r.get("row_ocr_tolerated"), r.get("row_flicker"), "mad=", r.get("mad_rightlist"))
if not (r["same_state"] and r.get("row_ocr_tolerated")):
    fails.append("page05 swipe3/repeat 应经行容忍判同状态")

# 正例3: 重新 analyze page06 repeat 帧 -> 0/10000 行应被组装回来
an = abc.analyze(rep6["frame"])
titles = [abc.row_key(x) for x in an["rows"]]
print("page06 repeat re-analyze rows:", titles)
if "使用Rust&Resonance活动兑换道具0/10000" not in titles:
    fails.append("re-analyze 后 0/10000 行仍缺失")

# 负例1: page05 top vs swipe1 是真滑动（MAD 约 28）-> 必须仍 False
s1 = an_of(c5[1])
r = abc.compare_states(an_of(c5[0]), s1, an_of(c5[0])["frame"], s1["frame"])
print("page05 top/swipe1 (real scroll):", r["same_state"], "mad=", r.get("mad_rightlist"))
if r["same_state"]:
    fails.append("真滑动被误判同状态")

# 负例2: 单行差但帧面 MAD>=4 -> 不得容忍（借 page05 top/swipe1 两帧, 人为删一行）
import copy
b = copy.deepcopy(s1)
b["rows"] = b["rows"][:-1]
ka = abc.state_key(an_of(c5[0])); kb = abc.state_key(b)
print("neg2 lens:", len(ka["texts"]), len(kb["texts"]))
r = abc.compare_states(an_of(c5[0]), b, an_of(c5[0])["frame"], s1["frame"])
print("neg2 (1-row diff, mad>=4):", r["same_state"], r.get("row_ocr_tolerated"), "mad=", r.get("mad_rightlist"))
if r["same_state"] and r.get("row_ocr_tolerated"):
    fails.append("MAD>=4 的单行差被行容忍误放")

# 负例3: 两行差（MAD 小）-> 不得容忍
b2 = copy.deepcopy(rep6)
b2["rows"] = b2["rows"][:-2]
r = abc.compare_states(top6, b2, top6["frame"], rep6["frame"])
print("neg3 (2-row diff):", r["same_state"], r.get("row_ocr_tolerated"))
if r["same_state"] and r.get("row_ocr_tolerated"):
    fails.append("两行差被行容忍误放")

if fails:
    print("FAIL")
    for f in fails:
        print(" -", f)
    sys.exit(1)
print("PASS: bottom row-flicker fix (3 pos / 3 neg)")
