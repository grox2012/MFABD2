#!/usr/bin/env python3
# eventbattle-frontier-gate tests (v2, 2026-12-09). Decision-level simulator
# over the staged EventBattle.json: models the stage-page decision cycle
# (IsMenu -> FastNormalBattle -> [Confirm own page | Gate divert | guarded
# Enable(burn MAX) | Unable(fight frontier)] -> re-entry with ticket
# re-check), with gate parameters read from the staged file.
#
# v1 (2026-12-08) failed in production on 2026-12-09: the one-shot latch
# (CheckTag Event_QB_Checked max=1) fired once at 17:46:20, was capped at
# 17:46:33, and at 17:46:36 MAX still burned all tickets on cleared stages
# while challenge 13 stood. Root cause: after the latch capped, the gates
# could never fire again, the divert's re-judgment landing was not
# guaranteed (TabTo max_hit=1 + Battle_Start branch order), and Enable
# required only the current page's quick-battle availability.
#
# v2 model: per-difficulty confirmation tags (a page's confirmation is set
# when its quick-battle-enabled state is observed), repeatable gate
# redirects bounded by a divert budget, and Enable guarded by BOTH
# confirmations. The sim adds a landing_fail flag modelling the 12-09
# hazard (the divert's re-judgment lands back on the origin page): even
# then MAX must stay unreachable while any frontier stands.
# Page default-selection model (from 2026-12-08 evidence): a difficulty
# page default-selects its frontier stage when one exists, so quick battle
# is ENABLED on a page iff that difficulty is fully cleared. A real
# frontier battle costs 1 ticket; a MAX burn consumes all remaining
# tickets.
import json, sys

STAGED = sys.argv[1] if len(sys.argv) > 1 else '/tmp/EventBattle.json.frontier-staged'
d = json.load(open(STAGED))
fails = []

def check(name, cond, extra=''):
    print(('PASS' if cond else 'FAIL'), name, extra)
    if not cond:
        fails.append(name)

# ---------- graph assertions ----------
if 'Event_QB_Enabled_OnNormal' in d:
    # V3 replaces the v2 inverse subconditions with ordered routers. Keep
    # the historical decision scenarios below, but assert the actual graph.
    check('graph v3: ordered confirmation, enabled routers, then Unable',
          d['Event_FastNormalBattle']['next'] == [
              'Event_QB_Confirm_OnNormal', 'Event_QB_Confirm_OnChallenge',
              'Event_QB_Enabled_OnNormal', 'Event_QB_Enabled_OnChallenge',
              'Event_Battle_BattleStatus_Unable'])
    for page, other, suffix in [('Normal', 'Challenge', 'Challenge'),
                                 ('Challenge', 'Normal', 'Nomarl')]:
        check('graph v3: pure page identity ' + page,
              d['Sub_Event_QB_On' + page]['recognition'] == 'OCR'
              and not {'anchor', 'max_hit', 'next'} & d['Sub_Event_QB_On' + page].keys())
        check('graph v3: confirm own page ' + page,
              d['Event_QB_Confirm_On' + page]['all_of'] == [
                  'Sub_Event_QB_On' + page, 'Sub_Event_QB_' + page + 'NotConfirmed',
                  'Anc_Ocr_Enable_Clr'])
        check('graph v3: divert, fail-closed, then Enable ' + page,
              d['Event_QB_Enabled_On' + page]['next'] == [
                  'Event_QB_Divert_To' + other,
                  'Event_QB_Blocked_' + other + 'Unconfirmed',
                  'Event_Battle_BattleStatus_Enable'])
        check('graph v3: switch via hub ' + page,
              d['Event_QB_TabTo_' + suffix]['next'] == [
                  'SeasonEvent_Battle_Start', '[JumpBack]Global_BackPageHub_Once'])
    check('graph v3: no inverse or obsolete gate nodes',
          not any(v.get('inverse') for v in d.values())
          and 'Event_QB_FrontierGate_OnNormal' not in d
          and 'Event_QB_FrontierGate_OnChallenge' not in d)
    check('graph v3: Enable only needs bright recognition behind router',
          d['Event_Battle_BattleStatus_Enable']['all_of'] == ['Anc_Ocr_Enable_Clr'])
    check('graph v3: divert budget unchanged',
          d['Sub_Event_QB_DivertAvailable']['custom_recognition_param'] == {
              'tag': 'Event_QB_DivertCount', 'max': 6})
else:
    check('graph: FastNormalBattle.next order (confirm, gates, guarded Enable, Unable)',
          d['Event_FastNormalBattle']['next'] == [
              'Event_QB_Confirm_OnNormal', 'Event_QB_Confirm_OnChallenge',
              'Event_QB_FrontierGate_OnNormal', 'Event_QB_FrontierGate_OnChallenge',
              'Event_Battle_BattleStatus_Enable', 'Event_Battle_BattleStatus_Unable'])
    check('graph: Confirm nodes set own-page tag and re-enter FastNormalBattle',
          d['Event_QB_Confirm_OnNormal']['all_of'] == ['SeasonEvent_TabTo_Challenge', 'Sub_Event_QB_NormalNotConfirmed', 'Anc_Ocr_Enable_Clr'] and
          d['Event_QB_Confirm_OnNormal']['custom_action_param'] == {'tag': 'Event_QB_NormalClear', 'value': 1} and
          d['Event_QB_Confirm_OnNormal']['next'] == ['Event_FastNormalBattle'] and
          d['Event_QB_Confirm_OnChallenge']['all_of'] == ['SeasonEvent_TabTo_Nomarl', 'Sub_Event_QB_ChallengeNotConfirmed', 'Anc_Ocr_Enable_Clr'] and
          d['Event_QB_Confirm_OnChallenge']['custom_action_param'] == {'tag': 'Event_QB_ChallengeClear', 'value': 1} and
          d['Event_QB_Confirm_OnChallenge']['next'] == ['Event_FastNormalBattle'])
    check('graph: gates require own-confirmed + other-not-confirmed + divert budget, divert via gate TabTo clones',
          d['Event_QB_FrontierGate_OnNormal']['all_of'] == ['SeasonEvent_TabTo_Challenge', 'Sub_Event_QB_NormalConfirmed', 'Sub_Event_QB_ChallengeNotConfirmed', 'Anc_Ocr_Enable_Clr', 'Sub_Event_QB_DivertAvailable'] and
          d['Event_QB_FrontierGate_OnNormal']['next'] == ['Event_QB_TabTo_Challenge'] and
          d['Event_QB_FrontierGate_OnNormal']['custom_action_param'] == {'tag': 'Event_QB_DivertCount', 'value': 1} and
          d['Event_QB_FrontierGate_OnChallenge']['all_of'] == ['SeasonEvent_TabTo_Nomarl', 'Sub_Event_QB_ChallengeConfirmed', 'Sub_Event_QB_NormalNotConfirmed', 'Anc_Ocr_Enable_Clr', 'Sub_Event_QB_DivertAvailable'] and
          d['Event_QB_FrontierGate_OnChallenge']['next'] == ['Event_QB_TabTo_Nomarl'])
    check('graph: Enable guarded by both confirmations (burn path intact behind the guard)',
          d['Event_Battle_BattleStatus_Enable']['all_of'] == ['Anc_Ocr_Enable_Clr', 'Sub_Event_QB_NormalConfirmed', 'Sub_Event_QB_ChallengeConfirmed'] and
          d['Event_Battle_BattleStatus_Enable']['next'][0] == 'SeasonEvent_FastBattle_SubMenu')
    check('graph: Unable still leads to the frontier-fight module',
          d['Event_Battle_BattleStatus_Unable']['next'] == ['Event_Battle_TabAutoBattle'])
    check('graph: Confirmed subs are inverse CheckTag on the clear tags; NotConfirmed are plain',
          all(d[s]['custom_recognition'] == 'CheckTag' and d[s]['custom_recognition_param'].get('max') == 1 and d[s].get('inverse') is True
              for s in ['Sub_Event_QB_NormalConfirmed', 'Sub_Event_QB_ChallengeConfirmed']) and
          all(d[s]['custom_recognition'] == 'CheckTag' and not d[s].get('inverse')
              for s in ['Sub_Event_QB_NormalNotConfirmed', 'Sub_Event_QB_ChallengeNotConfirmed']) and
          d['Sub_Event_QB_NormalConfirmed']['custom_recognition_param'].get('tag') == 'Event_QB_NormalClear' and
          d['Sub_Event_QB_ChallengeConfirmed']['custom_recognition_param'].get('tag') == 'Event_QB_ChallengeClear')
    check('graph: gate TabTo clones drop max_hit (repeatable redirect) and keep upstream recognition/anchor',
          all('max_hit' not in d[c] and
              d[c]['recognition'] == d[u]['recognition'] and d[c]['expected'] == d[u]['expected'] and
              d[c]['roi'] == d[u]['roi'] and d[c]['anchor'] == d[u]['anchor'] and
              d[c]['next'][0] == 'Event_Battle_IsMenu'
              for c, u in [('Event_QB_TabTo_Challenge', 'SeasonEvent_TabTo_Challenge'),
                           ('Event_QB_TabTo_Nomarl', 'SeasonEvent_TabTo_Nomarl')]))
    check('graph: v1 one-shot latch retired (no node keys a tag on Event_QB_Checked)',
          'Sub_Event_QB_NotChecked' not in d and
          all((v.get('custom_recognition_param') or {}).get('tag') != 'Event_QB_Checked' and
              (v.get('custom_action_param') or {}).get('tag') != 'Event_QB_Checked'
              for v in d.values()))
    check('graph: divert budget allows re-divert (max >= 2)',
          d['Sub_Event_QB_DivertAvailable']['custom_recognition_param'] == {'tag': 'Event_QB_DivertCount', 'max': 6})


# ---------- decision simulation (mirrors the v2 next order) ----------
DIVERT_MAX = d['Sub_Event_QB_DivertAvailable']['custom_recognition_param']['max']

class Sim:
    def __init__(self, page, left, tickets, landing_fail=False):
        self.page = page              # 'N' or 'C'
        self.left = dict(left)        # uncleared frontier stages per difficulty
        self.tickets = tickets
        self.conf = {'N': 0, 'C': 0}  # per-difficulty clear confirmations
        self.divert = 0
        self.landing_fail = landing_fail
        self.trace = []
        self.terminal = None

    def qb_enabled(self, p):
        return self.left[p] == 0      # page default-selects frontier if any; enabled iff all cleared

    def cycle(self):
        if self.tickets <= 0:
            self.terminal = 'EXIT_TICKET_EMPTY'   # ChallengeTicket_Empty -> Main_Return
            return
        other = 'C' if self.page == 'N' else 'N'
        if self.qb_enabled(self.page) and not self.conf[self.page]:
            # Confirm_<page>: tag this page's confirmation, re-enter and re-judge
            self.conf[self.page] = 1
            self.trace.append('CONFIRM_%s' % self.page)
            return
        if self.qb_enabled(self.page) and not self.conf[other]:
            # Gate_<page>: repeatable redirect toward the unconfirmed difficulty
            if self.divert < DIVERT_MAX:
                self.divert += 1
                self.trace.append('DIVERT_%s2%s' % (self.page, other))
                if not self.landing_fail:
                    self.page = other
                return
            # redirect budget exhausted: the quick-battle decision is no longer
            # taken on this page; the outer flow falls back (never to MAX,
            # whose guard needs both confirmations)
            self.terminal = 'EXIT_DIVERT_EXHAUSTED'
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

    def run(self, cap=200):
        n = 0
        while self.terminal is None and n < cap:
            self.cycle()
            n += 1
        assert self.terminal is not None, 'did not terminate'
        return self

# A: 12-08/12-09 facts - normal 15/15 cleared, challenge frontier 13/14/15 standing, 3 tickets
s = Sim('N', {'N': 0, 'C': 3}, 3).run()
check('sim A (tonight): no MAX burn at all', 'BURN_MAX' not in s.trace, str(s.trace))
check('sim A: confirmed, diverted once, then all 3 tickets spent fighting challenge 13/14/15',
      s.trace == ['CONFIRM_N', 'DIVERT_N2C', 'FIGHT_C', 'FIGHT_C', 'FIGHT_C'], str(s.trace))
check('sim A: challenge frontier fully cleared, exit on empty tickets',
      s.left['C'] == 0 and s.terminal == 'EXIT_TICKET_EMPTY')

# A2: 12-09 log shape - gate fires, then the re-judgment lands back on the
# origin (cleared) page every time (v1: latch capped -> MAX). v2 must keep
# MAX unreachable and burn nothing; the redirect budget is the only cap.
s = Sim('N', {'N': 0, 'C': 3}, 3, landing_fail=True).run()
check('sim A2 (12-09 log shape, landing fails): MAX never fires after gate + cap',
      'BURN_MAX' not in s.trace, str(s.trace))
check('sim A2: no ticket burned or fought away; exits on divert budget with frontier standing',
      s.tickets == 3 and s.left['C'] == 3 and s.terminal == 'EXIT_DIVERT_EXHAUSTED' and
      s.trace == ['CONFIRM_N'] + ['DIVERT_N2C'] * DIVERT_MAX, str(s.trace))

# B: both difficulties fully cleared - farming by quick battle is allowed,
# but only after BOTH pages have been observed clear (two confirmations)
s = Sim('N', {'N': 0, 'C': 0}, 3).run()
check('sim B (both clear): confirm, cross-check divert, confirm other page, then burn allowed',
      s.trace == ['CONFIRM_N', 'DIVERT_N2C', 'CONFIRM_C', 'BURN_MAX'], str(s.trace))

# B2: both clear but the cross-check landing keeps failing - still no burn,
# no ticket loss (an unconfirmed difficulty is never burned on faith)
s = Sim('N', {'N': 0, 'C': 0}, 3, landing_fail=True).run()
check('sim B2 (both clear, landing fails): no burn without both confirmations',
      'BURN_MAX' not in s.trace and s.tickets == 3 and s.terminal == 'EXIT_DIVERT_EXHAUSTED', str(s.trace))

# C: normal frontier standing, challenge cleared
s = Sim('N', {'N': 2, 'C': 0}, 4).run()
check('sim C (normal frontier): frontier fought first, burn only after both clear',
      s.trace == ['FIGHT_N', 'FIGHT_N', 'CONFIRM_N', 'DIVERT_N2C', 'CONFIRM_C', 'BURN_MAX'], str(s.trace))

# D: run (re-)enters on the challenge page, challenge cleared, normal frontier standing
s = Sim('C', {'N': 1, 'C': 0}, 2).run()
check('sim D (challenge entry): confirm, divert to normal, frontier fought, confirm, then burn',
      s.trace == ['CONFIRM_C', 'DIVERT_C2N', 'FIGHT_N', 'CONFIRM_N', 'BURN_MAX'], str(s.trace))

# E: single ticket, challenge frontier standing - the ticket must go to the frontier
s = Sim('N', {'N': 0, 'C': 2}, 1).run()
check('sim E (1 ticket): spent on the frontier, not on a burn',
      s.trace == ['CONFIRM_N', 'DIVERT_N2C', 'FIGHT_C'] and s.left['C'] == 1, str(s.trace))

# G: challenge entry with challenge frontier standing - fought in place, no divert needed
s = Sim('C', {'N': 0, 'C': 2}, 2).run()
check('sim G (challenge frontier at entry): fought in place until tickets empty',
      s.trace == ['FIGHT_C', 'FIGHT_C'] and s.left['C'] == 0 and s.terminal == 'EXIT_TICKET_EMPTY', str(s.trace))

print()
print('RESULT:', 'ALL PASS' if not fails else 'FAILURES: %s' % fails)
sys.exit(1 if fails else 0)
