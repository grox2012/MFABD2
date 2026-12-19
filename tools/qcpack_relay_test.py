import json, pathlib, sys
ROOT=pathlib.Path(__file__).resolve().parents[1]
def pipe(n): return json.loads((ROOT/"assets/resource/base/pipeline"/n).read_text(encoding="utf-8"))
def check(name,cond):
    print(("PASS " if cond else "FAIL ")+name)
    if not cond: check.fails+=1
check.fails=0

for fn,relay,entry,mh in [("PVP.json","PVP_BackToQC","PVP_TaskStart",4),("Daily.json","Daily_Square_BackToQC","Daily_Square_Hub",4),("Redemption.json","Redemption_BackToQC","Redemption_Daily_Switch",4),("Weekly.json","Weekly_LastNight_BackToQC","Weekly_LastNight_GoTo",1)]:
    d=pipe(fn)
    check(fn+" relay",relay in d)
    check(fn+" max_hit",d[relay].get("max_hit")==mh)
    check(fn+" entry references relay",any(relay in x for x in d[entry].get("next",[])))
    check(fn+" relay sets anchor",bool(d[relay].get("anchor")))
w=pipe("Weekly.json"); check("weekly pack clears anchor",w["Weekly_LastNight_Pack"].get("anchor")=={"QCPack":""})
r=pipe("Redemption.json"); check("tower hooks kept","Redemption_TowerKey_Pre" in r and r["Redemption_Evil_Redemption_Result"]["next"]==["Redemption_TowerKey_Post"])

print("ALL PASS" if not check.fails else f"{check.fails} FAIL")
sys.exit(1 if check.fails else 0)
