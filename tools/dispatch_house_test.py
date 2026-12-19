import json, pathlib, sys
ROOT=pathlib.Path(__file__).resolve().parents[1]
def pipe(n): return json.loads((ROOT/"assets/resource/base/pipeline"/n).read_text(encoding="utf-8"))
def check(name,cond):
    print(("PASS " if cond else "FAIL ")+name)
    if not cond: check.fails+=1
check.fails=0

d=pipe("Dispatch.json")
check("entry", "Dispatch_Start" in d)
rec=[k for k in d if "Receipt" in k or "receipt" in k]
print("receipt-ish nodes",rec)
tpl=[k for k in d if k.endswith("_Tpl")]
rcv=[k for k in d if "Recover" in k]
check("template legs split out",len(tpl)>=2)
check("friend-list recovery",len(rcv)>=2)
check("recovery once per round",all(d[k].get("max_hit")==1 for k in rcv))
src=(ROOT/"agent/action/dispatch_receipt.py").read_text()
check("phase scalar tail",'"phase"' in src or "'phase'" in src or "phase=" in src)
check("registered","dispatch_receipt" in (ROOT/"agent/action/__init__.py").read_text())
iface=json.loads((ROOT/"assets/interface.json").read_text(encoding="utf-8"))
check("task registered",any(t.get("entry")=="Dispatch_Start" for t in iface["task"]))
# every next/on_error reference that looks local exists or is global/anchor
import re
refs=set()
for k,v in d.items():
    if isinstance(v,dict):
        for f in ("next","on_error"):
            for x in v.get(f,[]) or []:
                refs.add(re.sub(r"^\[[^\]]+\]","",x))
missing=sorted(x for x in refs if x.startswith("Dispatch_") and x not in d)
check("no dangling Dispatch refs "+str(missing),not missing)

print("ALL PASS" if not check.fails else f"{check.fails} FAIL")
sys.exit(1 if check.fails else 0)
