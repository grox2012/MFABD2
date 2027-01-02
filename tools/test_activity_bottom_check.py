#!/usr/bin/env python3
"""离线测试：12-17 真实帧判读/判重/ledger/三帧链逻辑。滑动动作本身今晚验不了（待明晚首验）。"""
import json, pathlib, sys, tempfile
sys.path.insert(0, str(pathlib.Path(__file__).parent))
import activity_bottom_check as m

D = pathlib.Path.home() / "workspace/goals/mfabd2-installation-on-gmkwan-windows/hidden_files/daily-reports/2026-12-17"
def fr(n):
    f = sorted(D.glob(f"{n}-*.jpg")); f = [x for x in f if ".before" not in x.name]
    assert len(f) == 1, (n, f); return f[0]

fails = []
def chk(name, cond, detail=""):
    print(("PASS " if cond else "FAIL ") + name, detail)
    if not cond: fails.append(name)

an = {n: m.analyze(fr(n)) for n in (76, 124, 125, 128, 129, 138, 139, 140, 141)}

g = an[139]
chk("139 GOLD 4行全已领", len(g["rows"]) == 4 and all(r["status"] == "已领" for r in g["rows"]),
    [(r["title"], r["status"]) for r in g["rows"]])
chk("139 全部领取禁用", g["claim_all"] and g["claim_all"]["state"] == "禁用", g["claim_all"]["mean_rgb"])
s = g["swipe_up"]
chk("139 滑动落点当帧量测且>=180px", s and s["begin"][1] - s["end"][1] >= 180 and 1050 <= s["begin"][0] <= 1420, s)
chk("76 GOLD领取前2可领+亮按钮",
    sum(r["status"] == "可领" for r in an[76]["rows"]) == 2 and an[76]["claim_all"]["state"] == "亮_可领",
    ([(r["title"], r["status"]) for r in an[76]["rows"]], an[76]["claim_all"]["mean_rgb"]))
chk("124 4行未完成", len(an[124]["rows"]) == 4 and all(r["status"] == "未完成" for r in an[124]["rows"]),
    [r["title"] for r in an[124]["rows"]])
chk("124 页签量到>=5且落点在卡内", len(an[124]["tabs"]) >= 5 and all(
    t["bbox"][0] <= t["click"][0] <= t["bbox"][2] and t["bbox"][1] <= t["click"][1] <= t["bbox"][3]
    for t in an[124]["tabs"]), [(t["d"], t["names"][:1], t["bbox"]) for t in an[124]["tabs"]])
chk("125 格子页签到/天数逐项", sum(i["status"] == "已签" for i in an[125]["grid_items"]) >= 4
    and any(i["item"] == "第30天" for i in an[125]["grid_items"]), an[125]["grid_items"][:4])
chk("141 Google弹窗 fail-closed", bool(an[141]["problems"]), an[141]["problems"])

c = m.compare_states(an[139], an[140], fr(139), fr(140))
chk("139->140 右列表同状态(左列动了)", c["same_state"] and c["mad_rightlist"] < 0.2 and c["mad_left"] > 5,
    {k: c[k] for k in ("same_state", "mad_rightlist", "mad_left", "new")})
c = m.compare_states(an[128], an[129], fr(128), fr(129))
chk("128->129 右列表同状态", c["same_state"], {k: c[k] for k in ("same_state", "mad_rightlist", "new", "gone")})
c = m.compare_states(an[139], an[138], fr(139), fr(138))
chk("139 vs 138 异页判出新行", not c["same_state"] and bool(c["new"]), c["new"][:4])

with tempfile.TemporaryDirectory() as td:
    td = pathlib.Path(td)
    good = td / "g.ledger.json"; good.write_text(json.dumps(
        {"evidence_status": "complete", "exit_code": 0, "begin": [1300, 740], "end": [1300, 380]}))
    short = td / "s.ledger.json"; short.write_text(json.dumps(
        {"evidence_status": "complete", "exit_code": 0, "begin": [1300, 740], "end": [1300, 700]}))
    chk("ledger 真滑动过", m.check_ledger(good)["ok"])
    chk("ledger <180px 不过", not m.check_ledger(short)["ok"])
    chk("ledger 缺席不过", not m.check_ledger(td / "none.json")["ok"])
    # 三帧链逻辑（假通道、真帧）：顶139 -> 滑出124(新行) -> 124(无新行) -> 重复124
    seq = [fr(76), fr(76), fr(76)]  # 76与139重叠200k/400k行
    orig = m.swipe
    m.swipe = lambda a, k, out: (seq.pop(0), good, m.check_ledger(good))
    try:
        r = m.bottom_check(td, "sim", fr(139))
        chk("链:出新行继续+无新行+重复=核销", r["verified_bottom"] and r["bottom_swipe"] == 2
            and [c["step"] for c in r["chain"]] == ["top", "swipe1", "swipe2", "repeat"],
            (r["verified_bottom"], r["bottom_swipe"], len(r["all_texts_seen"])))
        seq = [fr(76), fr(76), fr(139)]   # 重复档变了 -> 未核销
        r = m.bottom_check(td, "sim2", fr(139))
        chk("链:重复档不一致=未核销", not r["verified_bottom"], r["note"])
    finally:
        m.swipe = orig

print("\n%d FAIL" % len(fails), fails)
raise SystemExit(1 if fails else 0)
