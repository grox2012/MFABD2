import json, pathlib, sys
ROOT=pathlib.Path(__file__).resolve().parents[1]
def pipe(n): return json.loads((ROOT/"assets/resource/base/pipeline"/n).read_text(encoding="utf-8"))
def check(name,cond):
    print(("PASS " if cond else "FAIL ")+name)
    if not cond: check.fails+=1
check.fails=0

import importlib.util,re
n=pipe("Collect_Navigation.json")
zones=["Weiling","DarkEntrance"]
for z in zones:
    p="Collect_Story19_"+z
    check(z+" dispatch",n[p]["next"]==[p+"_Icon",p+"_NoArray",p+"_Unresolved"])
    check(z+" icon beats text",n[p+"_Icon"]["next"]==[p+"_Missing_NotYet",p+"_Missing_NoActive",p+"_ArrayPresent"])
    for suf,tok in [("Missing_NotYet","MISSING_ZONE"),("Missing_NoActive","MISSING_ZONE"),("ArrayPresent","ARRAY_PRESENT"),("NoArray","NO_ARRAY_ZONE"),("Unresolved","UNRESOLVED_ZONE")]:
        check(z+" "+suf+" receipt",tok in n[p+"_"+suf].get("focus",""))
check("weiling confidence","confidence=field_sweep_full" in n["Collect_Story19_Weiling_NoArray"]["focus"])
check("dark confidence","confidence=field_sweep_main" in n["Collect_Story19_DarkEntrance_NoArray"]["focus"])
exp=n["Cpt_Collect_TargetMapEnd_Ocr"].get("expected")
check("endpoint excludes route words","通往" in str(exp) and "之路" in str(exp))
spec=importlib.util.spec_from_file_location("checker",ROOT/"tools/check_story19_three_proofs.py")
m=importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
check("checker whitelist tiers",m.NO_ARRAY_WHITELIST=={"慰灵之所":"field_sweep_full","暗夜世界入口":"field_sweep_main"})
check("field swept policy zones",m.NO_ARRAY_POLICIES["field-swept-only"]==frozenset(m.NO_ARRAY_WHITELIST))
# pipeline focus receipts must match checker receipt grammar after real log header
head="[2026-12-18 21:00:00][INFO][op=MonitorLog] [Record] "
for z in zones:
    f=n["Collect_Story19_"+z+"_NoArray"]["focus"]
    check(z+" focus matches checker",bool(m.NO_ARRAY_ZONE.match(head+f)))
    f=n["Collect_Story19_"+z+"_Unresolved"]["focus"]
    check(z+" unresolved matches checker",bool(m.UNRESOLVED_ZONE.match(head+f)))

print("ALL PASS" if not check.fails else f"{check.fails} FAIL")
sys.exit(1 if check.fails else 0)
