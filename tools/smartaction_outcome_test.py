import json, pathlib, sys
ROOT=pathlib.Path(__file__).resolve().parents[1]
def pipe(n): return json.loads((ROOT/"assets/resource/base/pipeline"/n).read_text(encoding="utf-8"))
def check(name,cond):
    print(("PASS " if cond else "FAIL ")+name)
    if not cond: check.fails+=1
check.fails=0

sa=(ROOT/"agent/action/smart_action.py").read_text()
check("outcome recognizer","SmartActionOutcome" in sa)
check("sequence read","read_smart_action_outcome_after" in sa and "smart_action_outcome_mark" in sa)
ar=(ROOT/"agent/action/arbitrage_result.py").read_text()
check("pricelist named exits","swipe_outcome_missing" in ar and "swipe_technical" in ar)
e=pipe("EventBattle.json")
check("quiz gate nodes",all(k in e for k in ["SeasonEvent_MiniGame_Quiz_Verify","SeasonEvent_MiniGame_Quiz_TechnicalFailure","SeasonEvent_MiniGame_Quiz_Unconfirmed"]))
check("quiz swipe no longer marks directly",e["SeasonEvent_MiniGame_Quiz_Swipe"]["on_error"]==["SeasonEvent_MiniGame_Quiz_Verify"])
check("quiz end three legs",len(e["SeasonEvent_MiniGame_Quiz_End"].get("all_of",[]))>=3)
for fn in ["Collect_Launcher.json","Daily.json","EventBattle.json","AutoBattle.json"]:
    d=pipe(fn)
    check(fn+" no SmartSwipe calls",not any(isinstance(v,dict) and v.get("custom_action")=="SmartSwipe" for v in d.values()))
a=pipe("AutoBattle.json")
check("frozen exit stops task",a["AutoBattle_Egress_Frozen"].get("action")=="StopTask")
check("frozen wired",a["AutoBattle_Egress_Next_Submenu"]["on_error"]==["AutoBattle_Egress_Frozen"])

print("ALL PASS" if not check.fails else f"{check.fails} FAIL")
sys.exit(1 if check.fails else 0)
