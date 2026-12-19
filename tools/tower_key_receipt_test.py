import json, pathlib, sys
ROOT=pathlib.Path(__file__).resolve().parents[1]
def pipe(n): return json.loads((ROOT/"assets/resource/base/pipeline"/n).read_text(encoding="utf-8"))
def check(name,cond):
    print(("PASS " if cond else "FAIL ")+name)
    if not cond: check.fails+=1
check.fails=0

r=pipe("Redemption.json")
check("hooks present",all(k in r for k in ["Redemption_TowerKey_Ocr","Redemption_TowerKey_Pre","Redemption_TowerKey_Post"]))
check("pre wiring",r["Redemption_Evil_Redemption_DetPassLv"]["next"]==["Redemption_TowerKey_Pre"] and r["Redemption_Evil_Redemption_Lv1"]["next"]==["Redemption_TowerKey_Pre"])
check("post wiring",r["Redemption_Evil_Redemption_Result"]["next"]==["Redemption_TowerKey_Post"])
check("ocr passive","action" not in r["Redemption_TowerKey_Ocr"] or r["Redemption_TowerKey_Ocr"].get("action") in (None,"DoNothing"))
check("agent files",(ROOT/"agent/utils/tower_key.py").exists() and (ROOT/"agent/action/tower_key_receipt.py").exists())
check("registered","tower_key_receipt" in (ROOT/"agent/action/__init__.py").read_text())
check("entry fix kept",r["Redemption_Evil_Move"]["duration"]==9000 and r["Redemption_Evil_Redemption_In"]["roi"]==[500,360,260,140])

print("ALL PASS" if not check.fails else f"{check.fails} FAIL")
sys.exit(1 if check.fails else 0)
