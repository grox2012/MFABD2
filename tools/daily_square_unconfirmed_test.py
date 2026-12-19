import json, pathlib, sys
ROOT=pathlib.Path(__file__).resolve().parents[1]
def pipe(n): return json.loads((ROOT/"assets/resource/base/pipeline"/n).read_text(encoding="utf-8"))
def check(name,cond):
    print(("PASS " if cond else "FAIL ")+name)
    if not cond: check.fails+=1
check.fails=0

d=pipe("Daily.json")
check("unconfirmed node","Daily_Square_Unconfirmed" in d)
check("timeout goes unconfirmed",d["Daily_FantasiaSquare"]["on_error"]==["Daily_Square_Unconfirmed"])
u={k:v for k,v in d["Daily_Square_Unconfirmed"].items() if k!="desc"}; check("no mark on unconfirmed","MarkComplete" not in str(u))
inbound=[k for k,v in d.items() if isinstance(v,dict) and any("Daily_Square_End" in x for x in (v.get("next",[]) or [])+(v.get("on_error",[]) or []))]
print("End inbound",inbound)
check("end not reachable from timeout","Daily_FantasiaSquare" not in inbound)

print("ALL PASS" if not check.fails else f"{check.fails} FAIL")
sys.exit(1 if check.fails else 0)
