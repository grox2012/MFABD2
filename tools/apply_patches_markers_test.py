#!/usr/bin/env python3
# apply_patches 自由文本 marker/edit 容错回归（issue：全 manifest --check 在
# daily-intimacy-greedy-20261103 上 TypeError 崩溃）。
#
# 根因：该条目（2026-11-03 既存，origin/main 原有）的 applied_markers 与 edits
# 是自由文本字符串列表，不是 {file, contains[, node]} / {anchor, replacement,
# count, ...} 结构；markers_ok 直接取 m["file"]，对 str 报
# TypeError: string indices must be integers, not 'str'，--check 未跑完即崩溃。
#
# 修复（两处，见 patches/apply_patches.py 与 patches/manifest.json）：
#   1. manifest：该条目三条 marker 归一化为标准 dict 形式——每条的 file/node/
#      contains 均可从原中文描述 + 仓内 Daily.json 实测逐字导出（见
#      marker-normalized-* 断言与 tools/talkfix_greedy_test.py S1/S5 语义）；
#      edits 仍为自由文本（无 anchor/replacement/count 可推导，不编造）。
#   2. applier：markers_ok 遇非 dict / 缺 file/contains 的 marker 视为未命中；
#      edit_state 遇非 dict edit 判 conflict（fail-closed）。此后任何同类
#      自由文本条目只会报 CONFLICT，不再崩溃整轮 --check。
#
# 用法（只读，不写文件、不连 ADB/模拟器）：
#   python3 tools/apply_patches_markers_test.py [pipeline 目录]
# 默认 pipeline 目录为仓内 assets/resource/base/pipeline。
import copy, json, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "patches"))
import apply_patches as ap

PIPE = Path(sys.argv[1] if len(sys.argv) > 1 else
            HERE.parent / "assets/resource/base/pipeline")
DAILY = PIPE / "Daily.json"
daily_text = DAILY.read_text(encoding="utf-8")

fails = []
def check(name, cond):
    print(("PASS" if cond else "FAIL"), name)
    if not cond: fails.append(name)

# 修复前原样条目（逐字取自 origin/main 4caa4c90 之前 manifest 的该条目）。
LEGACY_MARKERS = [
    "Daily_Intimacy_CatalogCard.next \u542b Daily_Intimacy_Scroll_Ck",
    "Daily_Intimacy_Up_MSG.on_error \u542b Daily_Intimacy_FastTalk",
    "Daily_Intimacy_Swip_Page \u5728\u4f4d",
]
LEGACY_EDITS = [
    "CatalogCard.next\uff1aUp \u4e4b\u540e\u3001Switch_Turn \u4e4b\u524d\u63d2\u5165 Scroll_Ck",
    "Switch_Turn.next\uff1aTurn_NextPerson \u2192 Scroll_Inc",
    "Up_MSG\uff1a\u65b0\u589e timeout 15000 \u4e0e on_error FastTalk",
    "\u65b0\u589e 7 \u8282\u70b9\uff1aScroll_Inc\u3001Scroll_Ck\u3001Swip_Page\u3001Scroll_Reset\u3001FastTalk\u3001FastTalk_Ck\u3001FastTalk_Done",
]
LEGACY_PATCH = {"id": "daily-intimacy-greedy-20261103", "files": ["Daily.json"],
                "applied_markers": LEGACY_MARKERS, "edits": LEGACY_EDITS}
FILES = {"Daily.json": (daily_text, "\n")}

# --- 1. 容错：自由文本条目不再抛 TypeError，判 fail-closed conflict ---
try:
    ok = ap.markers_ok(LEGACY_PATCH, FILES)
    check("legacy-str-markers-no-crash", ok is False)
except Exception as ex:
    check("legacy-str-markers-no-crash", False)
    print("     raised:", type(ex).__name__, ex)
try:
    st, reason = ap.edit_state(LEGACY_EDITS[0], FILES)
    check("legacy-str-edit-conflict", st == "conflict" and "\u81ea\u7531\u6587\u672c" in reason)
except Exception as ex:
    check("legacy-str-edit-conflict", False)
    print("     raised:", type(ex).__name__, ex)
try:
    st, _ = ap.patch_state(LEGACY_PATCH, FILES)
    check("legacy-patch-state-conflict-no-crash", st == "conflict")
except Exception as ex:
    check("legacy-patch-state-conflict-no-crash", False)
    print("     raised:", type(ex).__name__, ex)

# --- 2. 归一化 marker：与原中文描述逐条等价，且在仓内 Daily.json 上命中 ---
manifest = json.loads((HERE.parent / "patches" / "manifest.json").read_text(encoding="utf-8"))
greedy = next(p for p in manifest["patches"] if p["id"] == "daily-intimacy-greedy-20261103")
norm = greedy["applied_markers"]
check("normalized-markers-are-dicts",
      isinstance(norm, list) and len(norm) == 3 and all(isinstance(m, dict) for m in norm))
check("marker-1-catalogcard-scroll-ck",
      norm[0] == {"file": "Daily.json", "node": "Daily_Intimacy_CatalogCard",
                  "contains": "Daily_Intimacy_Scroll_Ck"})
check("marker-2-upmsg-fasttalk",
      norm[1] == {"file": "Daily.json", "node": "Daily_Intimacy_Up_MSG",
                  "contains": "Daily_Intimacy_FastTalk"})
check("marker-3-swippage-present",
      norm[2] == {"file": "Daily.json", "contains": "\"Daily_Intimacy_Swip_Page\": {"})
# 每条归一化 marker 与原中文描述的语义逐一对应（节点块内实测命中）：
check("marker-normalized-1-hits", ap.markers_ok(
    {"applied_markers": norm[:1]}, FILES) is True)
check("marker-normalized-2-hits", ap.markers_ok(
    {"applied_markers": norm[1:2]}, FILES) is True)
check("marker-normalized-3-hits", ap.markers_ok(
    {"applied_markers": norm[2:]}, FILES) is True)
check("marker-normalized-all-hit", ap.markers_ok(greedy, FILES) is True)
check("greedy-patch-state-applied", ap.patch_state(greedy, FILES)[0] == "applied")
# edits 仍为自由文本（未编造 anchor/replacement），但 markers 命中即 APPLIED，
# 不再走到 edits 判定；markers 失效时仍 fail-closed conflict（见 §1）。
check("greedy-edits-still-prose",
      all(isinstance(e, str) for e in greedy["edits"]))

# --- 3. 阴性对照：归一化 marker 具有判别力，不是恒真 ---
# 注意：token 在文件内多处出现（节点定义本身亦含其名），须只在目标节点块内
# 抹掉才构成真阴性；全文件 replace 第一处只会命中节点定义，不影响 marker。
def blank_in_node(text, node, token):
    block = ap.node_block(text, node)
    assert block is not None, node
    i = text.find(block)
    # 用不含原 token 的中性串替换，否则 substring 判定仍命中。
    return text[:i] + block.replace(token, "REMOVED_TOKEN", 1) + text[i + len(block):]

no_scroll = blank_in_node(daily_text, "Daily_Intimacy_CatalogCard", "Daily_Intimacy_Scroll_Ck")
check("marker-1-discriminates", ap.markers_ok(
    {"applied_markers": norm[:1]}, {"Daily.json": (no_scroll, "\n")}) is False)
no_fast = blank_in_node(daily_text, "Daily_Intimacy_Up_MSG", "Daily_Intimacy_FastTalk")
check("marker-2-discriminates", ap.markers_ok(
    {"applied_markers": norm[1:2]}, {"Daily.json": (no_fast, "\n")}) is False)
no_page = daily_text.replace(
    "\"Daily_Intimacy_Swip_Page\": {", "\"Daily_Intimacy_Swip_Page_REMOVED\": {", 1)
check("marker-3-discriminates", ap.markers_ok(
    {"applied_markers": norm[2:]}, {"Daily.json": (no_page, "\n")}) is False)

# --- 4. 全 manifest 回归：每条 patch_state 均不抛异常；本条 APPLIED ---
try:
    states = {}
    tree = ap.read_tree(PIPE, manifest)
    for p in manifest["patches"]:
        if p.get("status") == "retired":
            continue
        states[p["id"]] = ap.patch_state(p, tree)[0]
    check("all-patches-patch-state-no-crash", True)
    check("greedy-applied-in-full-manifest", states.get("daily-intimacy-greedy-20261103") == "applied")
    print("     states:", states)
except Exception as ex:
    check("all-patches-patch-state-no-crash", False)
    print("     raised:", type(ex).__name__, ex)

print()
print("RESULT:", "ALL PASS" if not fails else f"FAILURES: {fails}")
sys.exit(1 if fails else 0)
