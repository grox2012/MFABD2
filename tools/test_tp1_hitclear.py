"""tp1 传送死循环修复的离线结构测试。

背景（2026-12-31 C-map 段实证）：Setup_ResetLoc_JumpBackUse 的 PatchPipeline
给 Collect_ClickTelepor_TargetClass_White 注入 override（max_hit=5），该
override 在同日 C-map 长跑中持续生效；White 在前段地图累计点击 5 次后被
禁用，学校1楼传送图上 Gold/Purple 颜色判定落空、NotYetActive OCR 为空，
唯一能点击的 White 已被 cap → tp1 链约 21 秒死循环。

修复：Collect_Navigation.json 两处真推进守卫节点
（Collect_MapRightGuard_Reset_Skill / _PackEnd）的 ClearNodeHitCount 参数
由单节点扩展为 [MapRight, White, PurpleProcess]，每次真推进（技能入场/
卡带结束）把传送点击节点的命中计数清零，使 cap 不跨地图累计。

本测试只做结构断言；实机验证以当日 C-map 段真实运行为准。
"""
import json
import sys

PATH = sys.argv[1] if len(sys.argv) > 1 else "Collect_Navigation.live.json"

d = json.load(open(PATH, encoding="utf-8"))
fails = []

EXPECT = ["Collect_MapRight",
          "Collect_ClickTelepor_TargetClass_White",
          "Collect_ClickTelepor_TargetClass_PurpleProcess"]

for guard in ("Collect_MapRightGuard_Reset_Skill",
              "Collect_MapRightGuard_Reset_PackEnd"):
    node = d.get(guard)
    if node is None:
        fails.append(f"{guard} missing")
        continue
    if node.get("custom_action") != "ClearNodeHitCount":
        fails.append(f"{guard} custom_action != ClearNodeHitCount")
    names = node.get("custom_action_param", {}).get("node_name")
    if names != EXPECT:
        fails.append(f"{guard} node_name = {names!r}, expect {EXPECT!r}")
    if not node.get("next"):
        fails.append(f"{guard} next empty (chain broken)")

for target in EXPECT[1:]:
    if target not in d:
        fails.append(f"target node {target} not defined in file")

# 守卫必须挂在真推进链上：Skill_Entry -> Reset_Skill，QuickCart_FastUI -> Reset_PackEnd
if d["Collect_Skill_Entry"]["next"] != ["Collect_MapRightGuard_Reset_Skill"]:
    fails.append("Collect_Skill_Entry next changed unexpectedly")
if "Collect_MapRightGuard_Reset_PackEnd" not in d["Collect_QuickCart_FastUI"]["next"]:
    fails.append("Collect_QuickCart_FastUI no longer routes via Reset_PackEnd")

if fails:
    print("FAIL")
    for f in fails:
        print(" -", f)
    sys.exit(1)
print("PASS: tp1 hit-clear guards cover White+PurpleProcess at both progress points")
