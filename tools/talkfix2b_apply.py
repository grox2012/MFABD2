# -*- coding: utf-8 -*-
"""谈心完成闸整行判据续修 v2（2026-12-08）：在 talkfix2_apply 基础上补
only_rec 关闭。幂等：可对旧紧框版（roi 1029/1135、expected "^0"、
only_rec true）或整行判据中间版（roi/expected 已改、only_rec 仍 true）
运行，终态一致。

终态（仅 Daily_Intimacy_Exhausted 四字段）：
  desc     : 整行判据口径（含 only_rec 必须关的注记）；
  roi      : [855, 15, 405, 65]；
  expected : ["谈心次数\\s*\\|?\\s*0$"]；
  only_rec : false（关键：only_rec=true 时 OCR 整框单行直读、不做检测，
             会把顶栏分隔符「|」与数字 0 并读成「10」，整行判据永不命中；
             2026-12-08 部署中间版帧测试实证）。
recognition/next/focus 不动；其余节点逐字节不动；换行风格原样保留。

断言：节点 span 唯一；各锚点恰一次；改后 JSON 可解析；节点集合不变；
深比较仅 Daily_Intimacy_Exhausted 变化，且其内变化字段 ⊆
{desc, roi, expected, only_rec}。

用法：python3 talkfix2b_apply.py <Daily.json 路径>
"""
import json
import re
import sys

NODE = "Daily_Intimacy_Exhausted"
NEW_ROI = [855, 15, 405, 65]
NEW_REGEX = "谈心次数\\s*\\|?\\s*0$"
NEW_DESC = (
    "[完成判据·本地补丁] 谈心段唯一完成闸：顶栏「今日剩余谈心次数」整行 "
    "OCR 实读为 0（roi [855,15,405,65]、expected 谈心次数\\s*\\|?\\s*0$、"
    "only_rec 关闭，目录页与详情页同判据）才走 Daily_Intimacy_End 打标完成。"
    "2026-12-08 续修：生产求值实际落在角色详情页，旧紧框 roi 在详情页上"
    "是头像缩略图区域、只读出纹理乱码（2026-12-07 生产 31/31），完成闸"
    "永不命中；紧框读数字与裸 ^0$ 亦已实证不可靠（角标 0 可误命中），禁用；"
    "only_rec 整框直读会把分隔符「|」与 0 并读成「10」，整行判据必须走"
    "检测+识别。轮换池（Switch_Turn）/翻页（Scroll）/Set 耗尽一律只是"
    "中间信号。见 patches/manifest.json"
    "#daily-intimacy-exhausted-line-ocr-20261208"
)


def main(path):
    raw = open(path, "rb").read()
    txt = raw.decode("utf-8")
    nl = "\r\n" if "\r\n" in txt else "\n"
    before = json.loads(txt)

    start_anchor = f'    "{NODE}": {{'
    assert txt.count(start_anchor) == 1, "node start anchor not unique"
    start = txt.index(start_anchor)
    end_marker = nl + "    }"
    end = txt.index(end_marker, start) + len(end_marker)
    span = txt[start:end]

    # desc
    m = re.search(r'"desc": "(?:[^"\\]|\\.)*"', span)
    assert m, "desc field not found in span"
    span = span[: m.start()] + '"desc": ' + json.dumps(NEW_DESC, ensure_ascii=False) + span[m.end():]

    # roi
    m = re.search(r'"roi": \[\s*\d+\s*,\s*\d+\s*,\s*\d+\s*,\s*\d+\s*\]', span)
    assert m, "roi array not found in span"
    roi_txt = (
        '"roi": [' + nl
        + ("," + nl).join("            " + str(v) for v in NEW_ROI)
        + nl + "        ]"
    )
    span = span[: m.start()] + roi_txt + span[m.end():]

    # expected (string form or list form)
    m = re.search(r'"expected": (?:"(?:[^"\\]|\\.)*"|\[[^\]]*\])', span)
    assert m, "expected field not found in span"
    exp_txt = '"expected": [' + json.dumps(NEW_REGEX, ensure_ascii=False) + "]"
    span = span[: m.start()] + exp_txt + span[m.end():]

    # only_rec true -> false
    m = re.search(r'"only_rec": true', span)
    assert m, "only_rec: true not found in span"
    span = span[: m.start()] + '"only_rec": false' + span[m.end():]

    txt2 = txt[:start] + span + txt[end:]

    after = json.loads(txt2)
    assert set(after) == set(before), "node set changed"
    diff = [k for k in before if after[k] != before[k]]
    assert diff == [NODE], f"unexpected diff nodes: {diff}"
    ex_b, ex_a = before[NODE], after[NODE]
    changed_fields = [k for k in set(ex_b) | set(ex_a) if ex_b.get(k) != ex_a.get(k)]
    assert set(changed_fields) <= {"desc", "roi", "expected", "only_rec"}, \
        f"unexpected changed fields: {changed_fields}"
    assert ex_a["roi"] == NEW_ROI
    assert ex_a["expected"] == [NEW_REGEX]
    assert ex_a["only_rec"] is False
    assert "完成判据" in ex_a["desc"]
    assert ex_a["next"] == ["Daily_Intimacy_End"]
    assert ex_a["recognition"] == "OCR"
    assert ex_a["focus"] == ex_b["focus"]

    open(path, "wb").write(txt2.encode("utf-8"))
    print(f"APPLIED {path}: fields changed {sorted(changed_fields)}; "
          f"roi={NEW_ROI}, expected={[NEW_REGEX]!r}, only_rec=False")


if __name__ == "__main__":
    main(sys.argv[1])
