#!/usr/bin/env python3
# eventbattle-frontier-gate tests (2026-12-08). Decision-level simulator over
# the staged EventBattle.json: models the stage-page decision cycle
# (IsMenu -> FastNormalBattle -> gates -> Enable(burn MAX) / Unable(fight
# frontier) -> re-entry with ticket re-check), with gate parameters read from
# the staged file. Page default-selection model (from 2026-12-08 evidence):
# a difficulty page default-selects its frontier stage when one exists, so
# quick battle is ENABLED on a page iff that difficulty is fully cleared.
# A real frontier battle costs 1 ticket; a MAX burn consumes all remaining
# tickets (tonight's observed behavior: 3 tickets -> 0 in one MAX burn).
import json, sys

STAGED = sys.argv[1] if len(sys.argv) > 1 else '/tmp/EventBattle.json.frontier-staged'
d = json.load(open(STAGED))
fails = []

def check(name, cond, extra=''):
    print(('PASS' if cond else 'FAIL'), name, extra)
    if not cond:
        fails.append(name)

# graph assertions
check('graph: gates precede Enable/Unable in FastNormalBattle.next',
      d['Event_FastNormalBattle']['next'][:2] == ['Event_QB_FrontierGate_OnNormal', 'Event_QB_FrontierGate_OnChallenge'])
check('graph: gate requires page-id + not-checked + quick-battle-enabled',
      d['Event_QB_FrontierGate_OnNormal']['all_of'] == ['SeasonEvent_TabTo_Challenge', 'Sub_Event_QB_NotChecked', 'Anc_Ocr_Enable_Clr'] and
      d['Event_QB_FrontierGate_OnChallenge']['all_of'] == ['SeasonEvent_TabTo_Nomarl', 'Sub_Event_QB_NotChecked', 'Anc_Ocr_Enable_Clr'])
check('graph: Enable still leads to the quick-battle submenu (burn path intact for the all-clear case)',
      d['Event_Battle_BattleStatus_Enable']['next'][0] == 'SeasonEvent_FastBattle_SubMenu')
check('graph: Unable still leads to the frontier-fight module',
      d['Event_Battle_BattleStatus_Unable']['next'] == ['Event_Battle_TabAutoBattle'])

class Sim:
    def __init__(self, page, left, tickets):
        self.page = page              # 'N' or 'C'
        self.left = dict(left)        # uncleared frontier stages per difficulty
        self.tickets = tickets
        self.checked = 0
        self.trace = []
        self.terminal = None

    def qb_enabled(self, p):
        return self.left[p] == 0      # page default-selects frontier if any; enabled iff all cleared

    def cycle(self):
        if self.tickets <= 0:
            self.terminal = 'EXIT_TICKET_EMPTY'   # ChallengeTicket_Empty -> Main_Return
            return
        other = 'C' if self.page == 'N' else 'N'
        gate_ok = (not self.checked) and self.qb_enabled(self.page)
        if gate_ok:                   # FrontierGate_On<page>: mark checked, switch page, re-enter
            self.checked = 1
            self.trace.append('DIVERT_%s2%s' % (self.page, other))
            self.page = other
            return
        if self.qb_enabled(self.page):
            # invariant: a burn may only happen when BOTH frontiers are clear
            assert self.left['N'] == 0 and self.left['C'] == 0, 'BURN WITH A FRONTIER STANDING'
            self.trace.append('BURN_MAX')
            self.tickets = 0
            return
        # quick battle unable -> TabAutoBattle fights this page's frontier stage
        self.left[self.page] -= 1
        self.tickets -= 1
        self.trace.append('FIGHT_%s' % self.page)

    def run(self, cap=100):
        n = 0
        while self.terminal is None and n < cap:
            self.cycle()
            n += 1
        assert self.terminal is not None, 'did not terminate'
        return self

# A: tonight's facts - normal 15/15 cleared, challenge frontier 13/14/15 standing, 3 tickets
s = Sim('N', {'N': 0, 'C': 3}, 3).run()
check('sim A (tonight): no MAX burn at all', 'BURN_MAX' not in s.trace, str(s.trace))
check('sim A: diverted once, then all 3 tickets spent fighting challenge 13/14/15',
      s.trace == ['DIVERT_N2C', 'FIGHT_C', 'FIGHT_C', 'FIGHT_C'], str(s.trace))
check('sim A: challenge frontier fully cleared, exit on empty tickets',
      s.left['C'] == 0 and s.terminal == 'EXIT_TICKET_EMPTY')

# B: both difficulties fully cleared - farming by quick battle is allowed
s = Sim('N', {'N': 0, 'C': 0}, 3).run()
check('sim B (both clear): exactly one cross-check divert, then burn allowed',
      s.trace == ['DIVERT_N2C', 'BURN_MAX'], str(s.trace))

# C: normal frontier standing, challenge cleared
s = Sim('N', {'N': 2, 'C': 0}, 4).run()
check('sim C (normal frontier): frontier fought first (no divert while unable), burn only after both clear',
      s.trace == ['FIGHT_N', 'FIGHT_N', 'DIVERT_N2C', 'BURN_MAX'], str(s.trace))

# D: run (re-)enters on the challenge page, challenge cleared, normal frontier standing
s = Sim('C', {'N': 1, 'C': 0}, 2).run()
check('sim D (challenge entry): diverted to normal, frontier fought, then burn',
      s.trace == ['DIVERT_C2N', 'FIGHT_N', 'BURN_MAX'], str(s.trace))

# E: single ticket, challenge frontier standing - the ticket must go to the frontier
s = Sim('N', {'N': 0, 'C': 2}, 1).run()
check('sim E (1 ticket): spent on the frontier, not on a burn',
      s.trace == ['DIVERT_N2C', 'FIGHT_C'] and s.left['C'] == 1, str(s.trace))

print()
print('RESULT:', 'ALL PASS' if not fails else 'FAILURES: %s' % fails)
sys.exit(1 if fails else 0)
