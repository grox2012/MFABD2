import json, pathlib, sys
ROOT=pathlib.Path(__file__).resolve().parents[1]
def pipe(n): return json.loads((ROOT/"assets/resource/base/pipeline"/n).read_text(encoding="utf-8"))
def check(name,cond):
    print(("PASS " if cond else "FAIL ")+name)
    if not cond: check.fails+=1
check.fails=0

import re
a=pipe("Arbitrage.json"); n=a["Arbitrage_Sell_Item_ListReset_PostOcr"]
check("roi widened",n["roi"]==[377,100,160,43])
def hit(s): return any(re.search(p,s) for p in n["expected"])
check("full label hits",hit("料理/食材"))
check("adversarial miss",not hit("材料") and not hit("料理/材料") and not hit("料理/食材店"))
check("recovery2 present","Arbitrage_Sell_Item_ListReset_Recovery2" in a)
check("recovery2 wired",any("Recovery2" in x for x in a["Arbitrage_Sell_PackShopSwich_Wait"].get("on_error",[])))

print("ALL PASS" if not check.fails else f"{check.fails} FAIL")
sys.exit(1 if check.fails else 0)
