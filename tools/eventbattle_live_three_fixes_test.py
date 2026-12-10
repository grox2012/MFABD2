#!/usr/bin/env python3
# EventBattle three live-verified season fixes (2026-12-05 fourth round,
# registered 2026-12-10, issue #44). Graph assertions + mutation self-checks
# over EventBattle.json, plus the AutoBattle settlement/re-entry chain in the
# same pipeline directory. Read-only: parses two JSON files, no game/ADB input.
# The frame-level tools/settlement_fix_test.py needs an ADB controller and is
# intentionally not run by this desk test; here we assert its fixed node
# parameters and graph wiring instead.
import copy, json, sys
from pathlib import Path

EB = Path(sys.argv[1] if len(sys.argv) > 1 else
          Path(__file__).resolve().parent.parent / "assets/resource/base/pipeline/EventBattle.json")
AB = EB.parent / "AutoBattle.json"
d0 = json.loads(EB.read_text(encoding="utf-8"))
ab = json.loads(AB.read_text(encoding="utf-8"))

def referrers(d, target):
    out = set()
    for k, v in d.items():
        for field in ("next", "on_error"):
            for x in v.get(field) or []:
                if str(x).removeprefix("[JumpBack]") == target:
                    out.add(k)
    return out

def assertions(d):
    a = {}
    anchor = d["SeasonEvent_Battle_Int_Anchor"]
    a["anchor-normal"] = anchor.get("anchor") == {"Auto_Battle": "SeasonEvent_EnterlBattle_Normal"} and anchor.get("max_hit") == 1
    a["auto-entry-uses-anchor"] = d["Event_EnterBattle_Auto"]["next"] == ["[JumpBack]SeasonEvent_Battle_Int_Anchor", "[Anchor]Auto_Battle"]
    a["isover-reentry-first"] = d["Event_NormalBattleIsOver"]["next"] == [
        "SeasonEvent_Battle_Start", "SeasonEvent_Main_Return", "[JumpBack]Global_BackPageHub_Once"]
    a["norml-no-bounce"] = d["SeasonEvent_NormlBattle"]["next"] == [
        "SeasonEvent_NormlBattle_Enable", "SeasonEvent_NormlBattle_Unable"]
    a["tabto-leaves-retained"] = ("SeasonEvent_TabTo_Nomarl" in d and "SeasonEvent_TabTo_Challenge" in d and
        d["Event_Battle_TabAutoBattle_Challenge"]["all_of"] == ["SeasonEvent_TabTo_Nomarl"] and
        d["Event_Battle_TabAutoBattle_General"]["all_of"] == ["SeasonEvent_TabTo_Challenge"])
    a["battle-start-branches"] = d["SeasonEvent_Battle_Start"]["next"] == [
        "Event_EnterBattle_Auto", "SeasonEvent_EnterlBattle_Normal", "SeasonEvent_EnterlBattle_Challenge"]
    confirm = d["SeasonEvent_EnterlBattle_Confirm"]["next"]
    a["ticket-gate-after-reentry"] = (confirm[:2] == ["ChallengeTicket_Positive", "ChallengeTicket_Empty"] and
        d["ChallengeTicket_Positive"]["next"] == ["Event_Battle_IsMenu"] and
        d["ChallengeTicket_Empty"]["next"][0] == "SeasonEvent_Main_Return")
    a["norml-enable-fights-in-place"] = d["SeasonEvent_NormlBattle_Enable"]["next"] == ["Event_Battle_TabAutoBattle"]
    a["max-single-chain"] = (referrers(d, "SeasonEvent_FastBattle_SubMenu") == {"Event_Battle_BattleStatus_Enable"} and
        referrers(d, "Event_NormalBattleMAX") == {"SeasonEvent_FreeAP_Verdict_Ispass", "Event_NormalBattleMAX"} and
        d["Event_Battle_BattleStatus_Enable"]["all_of"] == [
            "Anc_Ocr_Enable_Clr", "Sub_Event_QB_NormalConfirmed", "Sub_Event_QB_ChallengeConfirmed"])
    a["frontier-v2-present"] = ("Sub_Event_QB_NotChecked" not in d and
        d["Event_FastNormalBattle"]["next"][:2] == ["Event_QB_Confirm_OnNormal", "Event_QB_Confirm_OnChallenge"])
    a["node-count-137"] = len(d) == 137
    return a

fails = []
def check(name, cond):
    print(("PASS" if cond else "FAIL"), name)
    if not cond: fails.append(name)

base = assertions(d0)
for k, v in base.items(): check(k, v)

v = ab["AutoBattle_Settlement_Victory"]
check("settlement-victory-fixed-params", v["roi"] == [820, 16, 205, 77] and v["expected"] == ["VICTORY", "VICTOR"] and v.get("only_rec") is True)
check("settlement-egress-next-first", v["next"][0] == "AutoBattle_Egress_Next")
check("egress-next-loop", "AutoBattle_Entry" in ab["AutoBattle_Egress_Next"]["next"] and
      ab["AutoBattle_Egress_Next_NoAP"]["next"] == ["AutoBattle_Egress_Next_NoAP_Cancel"])

def mutation(name, fn, expect):
    d = copy.deepcopy(d0); fn(d)
    got = [k for k, ok in assertions(d).items() if not ok]
    check("mutation-" + name, set(expect) <= set(got))
    print("     caught by:", ",".join(got))

mutation("anchor-back-to-challenge",
         lambda d: d["SeasonEvent_Battle_Int_Anchor"]["anchor"].update(Auto_Battle="SeasonEvent_EnterlBattle_Challenge"),
         ["anchor-normal"])
mutation("isover-reentry-removed",
         lambda d: d["Event_NormalBattleIsOver"].update(next=d["Event_NormalBattleIsOver"]["next"][1:]),
         ["isover-reentry-first"])
mutation("isover-reentry-not-first",
         lambda d: d["Event_NormalBattleIsOver"].update(next=list(reversed(d["Event_NormalBattleIsOver"]["next"]))),
         ["isover-reentry-first"])
mutation("tabto-nomarl-reinserted",
         lambda d: d["SeasonEvent_NormlBattle"].update(next=["SeasonEvent_TabTo_Nomarl"] + d["SeasonEvent_NormlBattle"]["next"]),
         ["norml-no-bounce"])
def rewire_max(d): d["SeasonEvent_NormlBattle_Enable"]["next"] = ["SeasonEvent_FastBattle_SubMenu"]
mutation("max-chain-rewired", rewire_max, ["max-single-chain", "norml-enable-fights-in-place"])

print()
print("RESULT:", "ALL PASS" if not fails else f"FAILURES: {fails}")
sys.exit(1 if fails else 0)
