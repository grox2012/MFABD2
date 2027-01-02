"""活动底检左列到底判据修订的离线回放测试（2026-12-31 / 2027-01-01 真实帧）。

背景：01-01 实跑左列第 5 档已到底（记录链 mad_left 0.39-0.82），旧判据因
页签名 OCR 单字翻转（骰子<->般子、任务<->仕务）same 连续判 False，滑满旧
上限 10 档 fail-closed 停下、left_bottom_verified 未置位。12-31 成功轮同样
第 5 档到底（mad 0.2/0.4），只是那天名字没翻转才连中两档。

修订：left_tabs_same 三证合一（mad_left<2.0 + 页签数/日期/y<=6px + 名字单字
容忍），MAX_LEFT_SWIPES 10->16 只作余量。移动中 mad 实测 >=21.9，两侧余量足。

配对口径（与 do_all 代码一致）：第 s 档的比较对 = 位置 s-1 探完最后一个
页签后的回左列帧 left-{s-1}-r{末}.jpg（prev） vs 滑动后帧 left-{s}.jpg。
不能用 left-N 相邻文件互比：探页签会改变左列选中态，相邻 left-N 的 mad
被选中高亮污染（实测可达 27.9），不是代码的真实比较对。

断言：
 A. 01-01：复算 old 判据须与 state.json 记录的 same_tabs 逐档一致（回放保真）；
    new 判据移动档（1-4）False、到底档（5-10）全 True（当日即可连中置位）。
 B. 12-31：old 复算与记录一致（F,F,F,F,T,T）；new 与 old 同结果，不回归。
 C. 01-01 记录链三证复核（mad/页签数/y/名字单字容忍）。
 D. 负例：mad=25 强行移动 -> False；名字多字不同 -> False；页签数不等 -> False；
    y 偏移 40px -> False。
 E. MAX_LEFT_SWIPES == 16。
用 ocrvenv python 运行（analyze 需 RapidOCR）。
"""
import copy
import importlib.util
import json
import pathlib
import sys

MOD = pathlib.Path.home() / "workspace/mfabd2-install/night-20261217-offline3/activity/activity_bottom_check.py"
D01 = pathlib.Path.home() / "workspace/mfabd2-install/desk-20270101-carryover/activity-bottom"
D31 = pathlib.Path.home() / ("workspace/goals/mfabd2-installation-on-gmkwan-windows/"
                             "hidden_files/daily-reports/2026-12-31/activity-bottom")

spec = importlib.util.spec_from_file_location("abc", MOD)
abc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(abc)

fails = []
def chk(name, cond, detail=""):
    print(("PASS " if cond else "FAIL ") + name, detail)
    if not cond: fails.append(name)

def old_same(pa, an2):
    ka = [(t["d"], tuple(t["names"]), t["bbox"][1]) for t in pa["tabs"]]
    kb = [(t["d"], tuple(t["names"]), t["bbox"][1]) for t in an2["tabs"]]
    return len(ka) == len(kb) and all(x[:2] == y[:2] and abs(x[2] - y[2]) <= 6 for x, y in zip(ka, kb))

def last_r(d, pos):
    fs = sorted(d.glob(f"left-{pos}-r*.jpg"))
    assert fs, f"no -r frames for pos {pos} in {d}"
    return fs[-1]

def swipe_pair(d, s):
    """第 s 档的真实比较对：prev=位置 s-1 末个 -r 帧，post=left-{s}.jpg。"""
    fp, fq = last_r(d, s - 1), d / f"left-{s}.jpg"
    pa, pb = abc.analyze(fp), abc.analyze(fq)
    ml = abc.mad(abc.load(fp), abc.load(fq), 0, 450)
    return abc.left_tabs_same(pa, pb, ml), old_same(pa, pb), round(ml, 2)

def recorded(d):
    st = json.loads((d / "state.json").read_text(encoding="utf-8"))
    return {e["swipe"]: e["same_tabs"] for e in st["left_chain"]}

# A. 01-01
rec01 = recorded(D01)
for s in range(1, 11):
    new, old, ml = swipe_pair(D01, s)
    chk(f"A 01-01 swipe{s} old 复算==记录({rec01[s]})", old == rec01[s], f"mad={ml} old={old}")
    chk(f"A 01-01 swipe{s} new={'False(移动)' if s <= 4 else 'True(到底)'}",
        new == (s >= 5), f"mad={ml} new={new}")

# B. 12-31
rec31 = recorded(D31)
for s in range(1, 7):
    new, old, ml = swipe_pair(D31, s)
    chk(f"B 12-31 swipe{s} old 复算==记录({rec31[s]})", old == rec31[s], f"mad={ml} old={old}")
    chk(f"B 12-31 swipe{s} new==old 不回归", new == old, f"mad={ml} new={new}")

# C. 01-01 记录链三证复核
st = json.loads((D01 / "state.json").read_text(encoding="utf-8"))
chain = {e["swipe"]: e for e in st["left_chain"]}
ok = True
for s in range(5, 11):
    e = chain[s]
    if not (e["mad_left"] < abc.MAD_LEFT_SAME and len(e["tabs"]) == 6): ok = False
for s in range(6, 11):
    a, b = chain[s - 1]["tabs"], chain[s]["tabs"]
    if len(a) != len(b): ok = False; break
    for x, y in zip(a, b):
        if x["d"] != y["d"] or abs(x["bbox"][1] - y["bbox"][1]) > 6: ok = False
        if not all(abc._name_close(p, q) for p, q in zip(x["names"], y["names"])): ok = False
chk("C 01-01 记录链 swipe5..10 新判据三证全合", ok,
    {s: round(chain[s]["mad_left"], 2) for s in range(5, 11)})

# D. 负例（用 01-01 swipe10 的真实比较对做基线）
fp, fq = last_r(D01, 9), D01 / "left-10.jpg"
pa, pb = abc.analyze(fp), abc.analyze(fq)
ml = abc.mad(abc.load(fp), abc.load(fq), 0, 450)
chk("D 基线对 new=True", abc.left_tabs_same(pa, pb, ml), f"mad={ml:.2f}")
chk("D mad=25 强行移动 -> False", not abc.left_tabs_same(pa, pb, 25.0))
pb2 = copy.deepcopy(pb); pb2["tabs"][0]["names"][0] = "完全不一样的名字"
chk("D 名字多字不同 -> False", not abc.left_tabs_same(pa, pb2, ml))
pb3 = copy.deepcopy(pb); pb3["tabs"] = pb3["tabs"][:-1]
chk("D 页签数不等 -> False", not abc.left_tabs_same(pa, pb3, ml))
pb4 = copy.deepcopy(pb); pb4["tabs"][0]["bbox"][1] += 40
chk("D y 偏移 40px -> False", not abc.left_tabs_same(pa, pb4, ml))

# E. 上限
chk("E MAX_LEFT_SWIPES == 16", abc.MAX_LEFT_SWIPES == 16, abc.MAX_LEFT_SWIPES)

print("RESULT:", "ALL PASS" if not fails else f"{len(fails)} FAIL: {fails}")
sys.exit(1 if fails else 0)
