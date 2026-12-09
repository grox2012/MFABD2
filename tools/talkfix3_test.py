#!/usr/bin/env python3
# talkfix3 tests (2026-12-08). Run on gmkwan against the STAGED Daily.json.
# Part 1: recognition fixtures from tonight's log frames
#   (maafw.bak.2026.12.08-18.31.21.363.log): LV reads LV.11/13/15/18/19,
#   Number reads '1/1', global count reads '今日剩余谈心次数3' x28, never != 3.
# Part 2: walk simulator over the staged graph (parameters read from the
#   staged file itself) proving the exit logic in 4 constructed scenarios.
import json, re, sys, glob

STAGED = sys.argv[1] if len(sys.argv) > 1 else '/tmp/Daily.json.talkfix3-staged'
d = json.load(open(STAGED))
fails = []

def check(name, cond, extra=''):
    print(('PASS' if cond else 'FAIL'), name, extra)
    if not cond:
        fails.append(name)

# ---------- Part 1: recognition fixtures ----------
# runtime LV pattern = interface option case "Lv<10" pipeline_override
lv_runtime = None
for p in glob.glob('/mnt/c/Users/wanya/Apps/MFABD2-v4.4.4/**/interface.json', recursive=True):
    ij = json.load(open(p))
    s = json.dumps(ij, ensure_ascii=False)
    if '亲密度谈心等级筛选' in s:
        def find(o):
            global lv_runtime
            if isinstance(o, dict):
                if o.get('name') == 'Lv<10' and 'Sub_Intimacy_LV' in o.get('pipeline_override', {}):
                    lv_runtime = o['pipeline_override']['Sub_Intimacy_LV']['expected'][0]
                for v in o.values():
                    find(v)
            elif isinstance(o, list):
                for v in o:
                    find(v)
        find(ij)
    if lv_runtime:
        break
if not lv_runtime:
    lv_runtime = '^[1-9]$'  # fallback: value proven from tonight's runtime log lines
print('LV runtime pattern (Lv<10 case override):', lv_runtime)

def first_pat(v):
    return v[0] if isinstance(v, list) else v

lv_base = first_pat(d['Sub_Intimacy_LV']['expected'])
num_pat = first_pat(d['Sub_Intimacy_Number']['expected'])
exh_pat = first_pat(d['Daily_Intimacy_Exhausted']['expected'])

tonight_lvs = ['11', '13', '15', '18', '19']  # LV.x reads in tonight's segment
check('fixture: LV fence (Lv<10) rejects every person seen tonight (reproduces Up 28/28 Failed)',
      all(not re.search(lv_runtime, v) for v in tonight_lvs))
check('fixture: base LV pattern (Lv<20档) would have passed them (fence is the override, not OCR)',
      all(re.search(lv_base, v) for v in tonight_lvs))
check("fixture: Number pattern passes tonight's '1/1' reads",
      re.search(num_pat, '1/1') is not None)
check("fixture: Number pattern rejects '0/1' (person out of talks)",
      re.search(num_pat, '0/1') is None)
check("fixture: Exhausted pattern rejects tonight's constant read '今日剩余谈心次数3'",
      re.search(exh_pat, '今日剩余谈心次数3') is None)
check("fixture: Exhausted pattern hits '今日剩余谈心次数0'",
      re.search(exh_pat, '今日剩余谈心次数0') is not None)

def up_old(person):
    return re.search(num_pat, person['num']) and re.search(lv_runtime, person['lv'])
def up_any(person, pass2):
    return re.search(num_pat, person['num']) and pass2

sample = [{'num': '1/1', 'lv': v} for v in tonight_lvs]
check('fixture: old Up hits 0 of tonight\'s talkable persons', not any(up_old(p) for p in sample))
check('fixture: new Up_Any hits all of them once Pass2 is set', all(up_any(p, True) for p in sample))
check('fixture: Up_Any stays closed in pass 1 (Pass2 unset)', not any(up_any(p, False) for p in sample))

# ---------- Part 2: walk simulator over the staged graph ----------
cc_next = [x.replace('[JumpBack]', '') for x in d['Daily_Intimacy_CatalogCard']['next']]
check('graph: CatalogCard candidate order (Up before Up_Any before Scroll_Ck)',
      cc_next == ['Daily_Intimacy_Switch_Set', 'Daily_Intimacy_Exhausted', 'Daily_Intimacy_Up',
                  'Daily_Intimacy_Up_Any', 'Daily_Intimacy_Scroll_Ck', 'Daily_Intimacy_Switch_Turn',
                  'Daily_Intimacy_AllCapped_CkSet', 'Daily_Intimacy_Swip'], str(cc_next))
TURN_MAX = d['Daily_Intimacy_Switch_Turn']['custom_recognition_param']['max']
PAGE_MAXHIT = d['Daily_Intimacy_Swip_Page']['max_hit']
check('graph: budgets cannot pre-empt zeroing (Turn max 1000, Swip_Page max_hit 30)',
      TURN_MAX == 1000 and PAGE_MAXHIT == 30)

PAGE = 6  # walk steps per page, per Scroll_Ck threshold in the staged graph
STEP_MAX = d['Daily_Intimacy_Scroll_Ck']['custom_recognition_param']['max']
assert STEP_MAX == PAGE

class Sim:
    def __init__(self, persons, remaining):
        self.persons = persons          # list of dicts {lv:int, talks:0/1}
        self.remaining = remaining
        self.idx = 0
        self.flips = 0
        self.pages = (len(persons) + PAGE - 1) // PAGE
        self.tag = {'set': 0, 'turn': 0, 'step': 0, 'pass2': 0}
        self.trace = []
        self.terminal = None
        self.talked = []

    def up(self, p):
        return p['talks'] == 1 and p['lv'] <= 9          # Lv<10 fence (tonight's runtime config)
    def up_any(self, p):
        return p['talks'] == 1 and self.tag['pass2'] >= 1

    def roster_end(self):
        if self.tag['pass2'] == 0:
            self.tag['pass2'] = 1
            self.tag.update({'set': 0, 'turn': 0, 'step': 0})
            self.flips = 0                                # Pass2_Top scrolls back to top
            self.trace.append('PASS2_ENTER')
        else:
            self.terminal = 'UNFINISHED'
            self.trace.append('UNFINISHED')

    def cycle(self):
        t = self.tag
        if t['set'] == 0:                                  # Switch_Set -> Set_FirstPerson
            t['set'] = 1
            self.idx = self.flips * PAGE
        if self.remaining == 0:                            # Exhausted -> End (MarkComplete)
            self.terminal = 'END'
            return
        p = self.persons[self.idx]
        if self.up(p) or self.up_any(p):                   # talk (subtree abstracted: completes, back to catalog)
            p['talks'] = 0
            self.remaining -= 1
            self.talked.append(self.idx)
            self.trace.append('TALK@%d' % self.idx)
            return
        if t['step'] >= PAGE:                              # Scroll_Ck -> Swip_Page
            if self.flips < self.pages - 1:
                self.flips += 1
                t['set'] = 0                               # Scroll_Reset
                t['step'] = 0
                self.trace.append('FLIP->%d' % self.flips)
            else:
                self.roster_end()                          # swipe cannot move -> Pass2Gate / Unfinished
            return
        # Switch_Turn -> Scroll_Inc -> Turn_NextPerson
        t['turn'] += 1
        t['step'] += 1
        assert t['turn'] < TURN_MAX, 'switch budget pre-empted zeroing'
        if self.idx < len(self.persons) - 1:
            self.idx += 1
        else:
            self.roster_end()                              # no next person -> pass2 gate / fail

    def run(self, cap=10000):
        n = 0
        while self.terminal is None and n < cap:
            self.cycle()
            n += 1
        assert self.terminal is not None, 'simulation did not terminate'
        return self

def roster(n, lvs, talk_idx):
    return [{'lv': lvs[i % len(lvs)], 'talks': 1 if i in talk_idx else 0} for i in range(n)]

# A: tonight's shape - 24 persons, all LV>=10, 3 talkable, remaining 3
s = Sim(roster(24, [11, 13, 15, 18, 19], {3, 10, 21}), 3).run()
check('sim A (all LV>=10, 3 talkable): ends at Exhausted/End', s.terminal == 'END', s.terminal)
check('sim A: all 3 talks done, incl. page-0 person #3 via pass-2 top return', sorted(s.talked) == [3, 10, 21], str(s.talked))
check('sim A: pass 2 entered exactly once, no Unfinished', s.trace.count('PASS2_ENTER') == 1 and 'UNFINISHED' not in s.trace)

# B: remaining already 0 at entry
s = Sim(roster(24, [11, 13], set()), 0).run()
check('sim B (remaining=0): immediate Exhausted exit, zero talks', s.terminal == 'END' and s.talked == [])

# C: remaining > 0 but nobody talkable anywhere
s = Sim(roster(24, [11, 13], set()), 2).run()
check('sim C (nobody talkable): explicit fail-closed Unfinished, never End', s.terminal == 'UNFINISHED')
check('sim C: exactly two roster passes before failing', s.trace.count('PASS2_ENTER') == 1)

# D: mixed roster - one LV5 talkable (pass 1), two LV>=10 talkable (pass 2)
persons = roster(24, [12, 14, 16], {2, 10, 21})
persons[2]['lv'] = 5
s = Sim(persons, 3).run()
check('sim D (mixed): completes at End with all 3 talks', s.terminal == 'END' and sorted(s.talked) == [2, 10, 21], str(s.talked))
first_pass_talks = []
for ev in s.trace:
    if ev == 'PASS2_ENTER':
        break
    if ev.startswith('TALK@'):
        first_pass_talks.append(int(ev[5:]))
check('sim D: pass 1 talks ONLY the under-fence person #2 (preference preserved)', first_pass_talks == [2], str(first_pass_talks))

print()
print('RESULT:', 'ALL PASS' if not fails else 'FAILURES: %s' % fails)
sys.exit(1 if fails else 0)
