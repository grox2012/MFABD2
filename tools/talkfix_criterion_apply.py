# -*- coding: utf-8 -*-
"""谈心完成判据落字（2026-12-07，督导工单：12-06 轮换池误判完成根因）。

对 greedy 分支的 Daily.json 做两处手术式文本编辑：
  E1: Daily_Intimacy_Exhausted 增 desc——明示唯一完成闸＝亲密度页顶栏
      剩余次数 OCR 实读为 0；池/页/Set 耗尽仅中间信号。
  E2: Daily_Intimacy_AllCapped_CkTurn 的 focus 旧文案「走补丁出口打标完成」
      订正为「走补丁出口、未打标完成（fail-closed）」（其 next 实为
      AllCapped_Unfinished，旧文案与行为相反、易误读为已完成）。
断言：锚点各恰一次；改后 JSON 可解析；除该 2 节点外其余节点与输入一致。
用法：python3 talkfix_criterion_apply.py <Daily.json 路径>
"""
import json
import sys


def replace_once(txt, old, new, label):
    n = txt.count(old)
    assert n == 1, f"{label}: anchor count = {n}, expected 1"
    return txt.replace(old, new)


def main(path):
    txt = open(path, encoding="utf-8").read()
    before = json.loads(txt)

    desc = ("[完成判据·本地补丁] 谈心段唯一完成闸：亲密度页顶栏剩余次数 OCR "
            "实读为 0（roi [1029,30,24,28]、expected ^0）才走 Daily_Intimacy_End "
            "打标完成。轮换池（Switch_Turn）/翻页（Scroll）/Set 耗尽一律只是"
            "中间信号——转翻页发现池外成员或走 fail-closed 未完成出口，绝不"
            "单独构成完成。见 patches/manifest.json"
            "#daily-intimacy-completion-criterion-20261207")
    txt = replace_once(
        txt,
        '    "Daily_Intimacy_Exhausted": {\n'
        '        "recognition": "OCR",',
        '    "Daily_Intimacy_Exhausted": {\n'
        f'        "desc": "{desc}",\n'
        '        "recognition": "OCR",',
        "E1 Exhausted desc",
    )

    txt = replace_once(
        txt,
        "走补丁出口打标完成 ",
        "走补丁出口、未打标完成（fail-closed）",
        "E2 CkTurn focus",
    )

    after = json.loads(txt)
    assert set(after) == set(before), "node set changed"
    diff = [k for k in before if after[k] != before[k]]
    assert diff == ["Daily_Intimacy_AllCapped_CkTurn", "Daily_Intimacy_Exhausted"] \
        or set(diff) == {"Daily_Intimacy_AllCapped_CkTurn", "Daily_Intimacy_Exhausted"}, \
        f"unexpected diff nodes: {diff}"
    ex = after["Daily_Intimacy_Exhausted"]
    assert "完成判据" in ex["desc"] and ex["next"] == ["Daily_Intimacy_End"]
    assert ex["roi"] == before["Daily_Intimacy_Exhausted"]["roi"]
    assert ex["expected"] == before["Daily_Intimacy_Exhausted"]["expected"]
    ck = after["Daily_Intimacy_AllCapped_CkTurn"]
    assert "未打标完成" in ck["focus"] and "走补丁出口打标完成" not in ck["focus"]
    assert ck["next"] == before["Daily_Intimacy_AllCapped_CkTurn"]["next"]
    assert ck["custom_recognition_param"] == \
        before["Daily_Intimacy_AllCapped_CkTurn"]["custom_recognition_param"]

    open(path, "w", encoding="utf-8").write(txt)
    print("OK: criterion edits applied; changed nodes:", diff)


if __name__ == "__main__":
    main(sys.argv[1])
