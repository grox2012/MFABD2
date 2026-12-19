#!/usr/bin/env python3
"""地图采集货架遍历诊断：从 maafw 日志还原槽位/翻页时间线与逐卡最高模板分。

用法：python3 tools/collect_shelf_log_diag.py <maafw.log> [HH:MM:SS HH:MM:SS]
只读解析，不碰模拟器。判读口径：每个 Loc 槽位首个命中且逐卡冷却可执行的
模板即该槽采集卡；漏卡最高分远低于阈值 = 未以可识别形态出现在已访槽位，
先查翻页 SmartSwipe 是否 Failed 提前收束，再谈模板。
"""
import json, re, sys

path = sys.argv[1]
lo, hi = (sys.argv[2], sys.argv[3]) if len(sys.argv) > 3 else ("00:00:00", "23:59:59")
best, seen = {}, set()
for line in open(path, encoding="utf-8", errors="ignore"):
    if "EventDispatcher" not in line:
        continue
    m = re.search(r"\[msg=(Node\.\w+\.\w+)\] \[details=(\{.*\})\]\s*$", line.strip())
    if not m:
        continue
    t = line[12:20]
    if not (lo <= t <= hi):
        continue
    try:
        d = json.loads(m.group(2))
    except Exception:
        continue
    msg, name = m.group(1), d.get("name", "")
    key = (line[1:20], name, msg)
    if key in seen:
        continue
    seen.add(key)
    if msg == "Node.Recognition.Succeeded" and (
        re.match(r"Collect_LocatePackFrame_Loc\d+$", name)
        or re.match(r"Collect_Pack_(Story|Character)_\d+$", name)
        or "SetSimpleSkip" in name):
        print(t, name, d.get("reco_details", {}).get("box"))
    if msg in ("Node.Action.Succeeded", "Node.Action.Failed") and (
        ("Smart_Swip" in name and "UpdateTag" not in name)
        or re.match(r"Collect_Loc_Swip_\dPage$", name)):
        print(t, name, msg)
    if msg.startswith("Node.Recognition.") and re.match(r"Collect_Pack_(Story|Character)_\d+$", name):
        rd = d.get("reco_details", {})
        for sub in rd.get("detail", []) if isinstance(rd.get("detail"), list) else []:
            if sub.get("algorithm") == "TemplateMatch":
                for a in sub.get("detail", {}).get("all", []):
                    if a.get("score", 0) > best.get(name, (0,))[0]:
                        best[name] = (a["score"], t, a.get("box"))
print("--- per-pack max template score")
for k in sorted(best):
    print(k, "%.4f" % best[k][0], best[k][1], best[k][2])
