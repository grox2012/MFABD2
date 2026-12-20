"""Offline structure checks for the #12 + #62 union.

The two branches edit the same reset table. This test pins the union
shape so a later merge cannot silently drop either side: VictoryReturn
(#12) keeps both its reference and its node body, and the drawer exit
(#62) keeps Menu immediately before Reset.
"""

import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PIPELINE = ROOT / "assets/resource/base/pipeline"

checks = 0


def check(condition, label):
    global checks
    checks += 1
    assert condition, label
    print(f"  ok {checks}: {label}")


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


nodes = {}
for path in sorted(PIPELINE.glob("*.json")):
    for name, body in load(path).items():
        if not name.startswith("$"):
            nodes[name] = body

global_nodes = load(PIPELINE / "Global.json")
menu = "[JumpBack]Global_BackToQC1_Menu"
reset = "Global_ToHomePage_Reset"
victory = "Global_ToHomePage_VictoryReturn"

# 1. The union table, exact order.
check(
    global_nodes["Global_ToHomePage"]["next"]
    == [
        "Global_ToHomePage_Enter",
        "Global_ToHomePage_HomeButton",
        victory,
        "[JumpBack]StartGame_7dAD_Check",
        menu,
        reset,
    ],
    "Global_ToHomePage.next is Enter/HomeButton/VictoryReturn/7dAD/Menu/Reset",
)

# 2. VictoryReturn is not a dangling reference: the body came with it.
check(victory in global_nodes, "VictoryReturn node body is present, not just the reference")
body = global_nodes[victory]
check(
    body["recognition"] == "OCR"
    and body["roi"] == [800, 620, 170, 65]
    and body["target"] == [880, 655]
    and body["next"] == ["Global_ToHomePage_Enter", "Global_ToHomePage"],
    "VictoryReturn body keeps the #12 recognition and exit",
)

# 3. Menu sits immediately before Reset in both tables, once each.
for name in ("Global_ToHomePage", reset):
    edges = global_nodes[name]["next"]
    check(
        edges.count(menu) == edges.count(reset) == 1
        and edges.index(menu) + 1 == edges.index(reset),
        f"{name}: Menu immediately before Reset, each once",
    )
check(
    global_nodes["Global_ToHomePage"]["next"].count(victory) == 1,
    "VictoryReturn appears once in the union table",
)

# 4. The #62 fallback node and its on_error wiring.
fallback = "Global_BackToQC_Story1_Fallback"
check(fallback in global_nodes, "Story1_Fallback node body is present")
check(
    global_nodes["Global_BackToQC_StoryCor"]["on_error"] == [fallback],
    "StoryCor on_error points at the fallback",
)

# 5. No dangling references from the touched Global nodes or the GC chain.
def references(body):
    out = []
    if isinstance(body, dict):
        for key in ("next", "on_error", "all_of", "any_of"):
            value = body.get(key)
            if isinstance(value, list):
                out += [item for item in value if isinstance(item, str)]
        if isinstance(body.get("roi"), str):
            out.append(body["roi"])
    return out


touched = [
    "Global_ToHomePage",
    reset,
    victory,
    "Global_BackToQC_StoryCor",
    fallback,
]
gc = load(PIPELINE / "GoldenColosseum.json")
gc_names = [name for name in gc if name.startswith("GC_")]
dangling = []
for name in touched + gc_names:
    for ref in references(nodes[name]):
        if "[Anchor]" in ref:
            continue
        if ref.removeprefix("[JumpBack]") not in nodes:
            dangling.append((name, ref))
check(not dangling, f"no dangling references from touched/GC nodes {dangling}")
check(len(gc) == 27 and len(gc_names) == 26, "GoldenColosseum carries its 27 keys")
check(
    "GC_Promotion_Detect" in gc and "GC_CardPath_FindGC" in gc,
    "GC promotion and card-path nodes are present",
)

# 6. Manifest is an entry union, including the #88 entry already on main.
manifest = load(ROOT / "patches/manifest.json")
ids = [patch["id"] for patch in manifest["patches"]]
check(len(ids) == len(set(ids)), "manifest ids are unique")
for wanted in (
    "global-victory-return",
    "global-qc-drawer-guard-20261212",
    "quickhunt-field-anchor-20261205",
):
    check(ids.count(wanted) == 1, f"manifest keeps {wanted} exactly once")

# 7. interface.json gained only the GC task and its two options.
interface = load(ROOT / "assets/interface.json")
tasks = [task for task in interface["task"] if task.get("name") == "[执行]黄金竞技场连战"]
check(len(tasks) == 1, "GC task registered once")
check(
    tasks[0]["entry"] == "GC_TaskStart" and tasks[0]["default_check"] is False,
    "GC task entry and default_check",
)
check(
    tasks[0]["option"] == ["黄金竞技场-连战模式", "黄金竞技场-胜率停机阈值"]
    and all(name in interface["option"] for name in tasks[0]["option"]),
    "both GC options are defined",
)

# 8. The card template is the reconciled image.
image = ROOT / "assets/resource/base/image/GC_Card_GoldenColosseum.png"
data = image.read_bytes()
check(
    len(data) == 6412 and hashlib.sha256(data).hexdigest().startswith("23b96883087041cb"),
    "GC card template matches the reconciled bytes",
)

print(f"Global #12+#62 union PASS ({checks} checks)")
