import json, pathlib, sys
ROOT=pathlib.Path(__file__).resolve().parents[1]
def pipe(n): return json.loads((ROOT/"assets/resource/base/pipeline"/n).read_text(encoding="utf-8"))
def check(name,cond):
    print(("PASS " if cond else "FAIL ")+name)
    if not cond: check.fails+=1
check.fails=0

import importlib.util
e=pipe("Equip.json")
phases={"Equip_Receipt_CountPre":"count_pre","Equip_Receipt_EnhanceResult":"enhance_result","Equip_Receipt_CountPost":"count_post","Equip_Receipt_RefinePre":"refine_pre","Equip_Receipt_RefinePost":"refine_post"}
for k,p in phases.items():
    check(k+" phase",e[k]["custom_action_param"]=={"phase":p})
    check(k+" keeps exits",len(e[k].get("next",[]))>=2)
check("narrow roi",e["Equip_Receipt_Material_Num_Ocr"]["roi"]==[962,558,90,48])
check("registered","equip_daily_receipt" in (ROOT/"agent/action/__init__.py").read_text())
spec=importlib.util.spec_from_file_location("er",ROOT/"agent/utils/equip_receipt.py")
m=importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
check("count clean",m.parse_equip_count([{"text":"123/300","score":0.99}])["status"]=="confirmed")
check("count ambiguous",m.parse_equip_count([{"text":"1/3 2/3","score":0.99}])["status"]=="unconfirmed")
label=[{"text":"所需材料","score":0.99,"box":[864,566,60,28]}]
clean=m.parse_material(label,[{"text":"30","score":0.99,"box":[975,566,26,28]}])
check("material clean "+str(clean),clean["status"]=="confirmed")
merged=m.parse_material(label,[{"text":"430","score":0.85,"box":[916,566,82,28]}])
check("icon merged blocked "+str(merged),merged["status"]=="unconfirmed")

print("ALL PASS" if not check.fails else f"{check.fails} FAIL")
sys.exit(1 if check.fails else 0)
