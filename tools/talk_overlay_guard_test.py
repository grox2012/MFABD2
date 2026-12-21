#!/usr/bin/env python3
# talk overlay guard tests (2026-12-09). Run on gmkwan against the fork Daily.json.
# Part 1: recognition fixtures + pixel-derivation constants from tonight's
#   evidence frame (stuck-2026-12-09/talk-lines-overlay-1820.png, 1920x1080):
#   title glyph bbox x159-359/y44-124, X glyph bbox x1731-1762/y46-78,
#   measured by bright-pixel thresholding; log maafw.bak.2026.12.09-18.23.12.26
#   shows TalkBox OCR reading the overlay's dialogue bubbles at score 0.999+.
# Part 2: graph wiring assertions (parameters read from the file itself).
# Part 3: walk simulator of the Talk_Enter sub-loop (one child action per
#   Talk_Enter run, matching tonight's log: one TalkBox action per node_id)
#   in 4 constructed scenarios.
import json, re, sys, os

DAILY = sys.argv[1] if len(sys.argv) > 1 else 'assets/resource/base/pipeline/Daily.json'
FRAME = sys.argv[2] if len(sys.argv) > 2 else '/tmp/talk-lines-overlay-1820.png'
d = json.load(open(DAILY))
fails = []

def check(name, cond, extra=''):
    print(('PASS' if cond else 'FAIL'), name, extra)
    if not cond:
        fails.append(name)

guard = d['Daily_Intimacy_LinesOverlay']
g_pat = guard['expected'][0]

# ---------- Part 1: recognition fixtures ----------
check("fixture: guard pattern hits overlay title read '查看台词'",
      re.search(g_pat, '查看台词') is not None)
normal_texts = ['贝那卡', '每当局势不利，就有人往场上扔东西，或者', '提前离场。',
                '亲密度增益', '确认', '快速谈心', '谈心 折桂之姿来访11',
                '我能理解自己支持的球队落后时会不好受']
check('fixture: guard pattern misses every normal-talk text sample',
      all(re.search(g_pat, t) is None for t in normal_texts))

# pixel-derivation constants (1920x1080 frame -> 1280x720 pipeline space, x2/3)
TITLE_1280 = (106, 29, 133, 34)   # main title glyphs x,y,w,h
X_1280 = (1154, 31, 21, 21)       # X glyphs x,y,w,h, centre (1164,41)
roi = guard['roi']; tgt = guard['target']
check('pixel: guard roi covers title glyph bbox',
      roi[0] <= TITLE_1280[0] and roi[1] <= TITLE_1280[1]
      and roi[0] + roi[2] >= TITLE_1280[0] + TITLE_1280[2]
      and roi[1] + roi[3] >= TITLE_1280[1] + TITLE_1280[3],
      f'roi={roi} title={TITLE_1280}')
check('pixel: guard target covers X glyph bbox',
      tgt[0] <= X_1280[0] and tgt[1] <= X_1280[1]
      and tgt[0] + tgt[2] >= X_1280[0] + X_1280[2]
      and tgt[1] + tgt[3] >= X_1280[1] + X_1280[3],
      f'target={tgt} x={X_1280}')
check('pixel: guard target centre == X glyph centre (within 1px)',
      abs((tgt[0] + tgt[2] / 2) - (X_1280[0] + X_1280[2] / 2)) <= 1
      and abs((tgt[1] + tgt[3] / 2) - (X_1280[1] + X_1280[3] / 2)) <= 1)

if os.path.exists(FRAME):
    try:
        from PIL import Image
        import numpy as np
        a = np.asarray(Image.open(FRAME).convert('L'))
        ys, xs = np.where(a[20:170, 1650:1850] > 180)
        bbox = (1650 + xs.min(), 20 + ys.min(), 1650 + xs.max(), 20 + ys.max())
        check('pixel: live frame re-measure X bbox matches constants',
              abs(bbox[0] - 1731) <= 2 and abs(bbox[1] - 46) <= 2
              and abs(bbox[2] - 1762) <= 2 and abs(bbox[3] - 78) <= 2, str(bbox))
    except ImportError:
        print('SKIP live frame re-measure (PIL/numpy unavailable)')
else:
    print('SKIP live frame re-measure (frame not present)')

# ---------- Part 2: graph wiring ----------
te_next = d['Daily_Intimacy_Talk_Enter']['next']
check('graph: Talk_Enter candidate order (guard second, rest unchanged)',
      te_next == ['[JumpBack]PVP_PVPMes2', '[JumpBack]Daily_Intimacy_LinesOverlay',
                  'Daily_Intimacy_Talk_Out', '[JumpBack]Daily_Intimacy_TalkSkip',
                  '[JumpBack]Daily_Intimacy_TalkSkip_Ck', '[JumpBack]Daily_Intimacy_TalkBox'],
      str(te_next))
check('graph: guard is OCR + Click on fixed target, post_delay 1000',
      guard['recognition'] == 'OCR' and guard['action'] == 'Click'
      and guard['post_delay'] == 1000)
GUARD_CAP = guard['max_hit']
TALKBOX_CAP = d['Daily_Intimacy_TalkBox']['max_hit']
check('graph: guard max_hit == 5 (bounded, production fix took 1 click)', GUARD_CAP == 5)
check('graph: TalkBox max_hit == 300 (~10x tonight legit full-segment ~25-30)',
      TALKBOX_CAP == 300)
# Pass2 adds a signal action outside this unchanged overlay subgraph.
expected_nodes = 110 if 'Daily_Intimacy_Pass2Open' in d else 109
check('graph: node count includes optional Pass2 signal',
      len(d) == expected_nodes, str(len(d)))

# ---------- Part 3: walk simulator ----------
class TalkSim:
    """One Talk_Enter run per cycle; children evaluated in graph order;
    the first hitting child performs its action and the run ends
    (JumpBack returns control to the outer CatalogCard cycle)."""
    def __init__(self, overlay, lines, frozen=False, stubborn=False):
        self.overlay = overlay
        self.lines = lines
        self.frozen = frozen        # text present but clicks never advance
        self.stubborn = stubborn    # overlay survives X clicks
        self.catalog = False
        self.guard_hits = 0
        self.talkbox_hits = 0
        self.cycles = 0
        self.terminal = None

    def cycle(self):
        self.cycles += 1
        # [JumpBack]Daily_Intimacy_LinesOverlay
        if self.overlay and self.guard_hits < GUARD_CAP:
            self.guard_hits += 1
            if not self.stubborn:
                self.overlay = False
            return 'GUARD'
        # Daily_Intimacy_Talk_Out
        if self.catalog:
            self.terminal = 'TALK_DONE'
            return 'OUT'
        # TalkSkip / TalkSkip_Ck: no matching control in these scenarios
        # [JumpBack]Daily_Intimacy_TalkBox
        if self.talkbox_hits >= TALKBOX_CAP:
            self.terminal = 'FAIL_CLOSED'   # next exhausted -> Talk_Enter fails -> outer chain closes
            return 'EXHAUSTED'
        if self.overlay or self.frozen or self.lines > 0:
            self.talkbox_hits += 1
            if not self.overlay and not self.frozen and self.lines > 0:
                self.lines -= 1
                if self.lines == 0:
                    self.catalog = True
            return 'TALKBOX'
        self.terminal = 'FAIL_CLOSED'
        return 'NOTEXT'

    def run(self, limit=100000):
        while self.terminal is None and self.cycles < limit:
            self.cycle()
        return self

# Scenario A: overlay open mid-talk -> guard closes it in 1 hit, talk resumes
s = TalkSim(overlay=True, lines=3).run()
check('sim A: overlay present -> TALK_DONE', s.terminal == 'TALK_DONE', s.terminal)
check('sim A: guard fired exactly once', s.guard_hits == 1, str(s.guard_hits))
check('sim A: talk completed its lines via TalkBox', s.talkbox_hits == 3, str(s.talkbox_hits))
check('sim A: bounded cycles', s.cycles <= 6, str(s.cycles))

# Scenario B: normal talk, no overlay -> guard never fires
s = TalkSim(overlay=False, lines=5).run()
check('sim B: normal talk -> TALK_DONE', s.terminal == 'TALK_DONE', s.terminal)
check('sim B: guard never fired', s.guard_hits == 0, str(s.guard_hits))
check('sim B: all lines via TalkBox', s.talkbox_hits == 5, str(s.talkbox_hits))

# Scenario C: high-frequency alternation, NO overlay, text frozen -> bounded exit
s = TalkSim(overlay=False, lines=0, frozen=True).run()
check('sim C: frozen text, no overlay -> FAIL_CLOSED (no live-lock)',
      s.terminal == 'FAIL_CLOSED', s.terminal)
check('sim C: TalkBox stopped exactly at budget', s.talkbox_hits == TALKBOX_CAP,
      str(s.talkbox_hits))
check('sim C: cycles bounded << tonight incident (~4000 spins)',
      s.cycles <= TALKBOX_CAP + 1, str(s.cycles))
check('sim C: guard never fired without overlay', s.guard_hits == 0, str(s.guard_hits))

# Scenario D: overlay present but X clicks never close it -> guard caps, budget backstops
s = TalkSim(overlay=True, lines=3, stubborn=True).run()
check('sim D: stubborn overlay -> FAIL_CLOSED', s.terminal == 'FAIL_CLOSED', s.terminal)
check('sim D: guard stopped exactly at its cap', s.guard_hits == GUARD_CAP, str(s.guard_hits))
check('sim D: TalkBox budget backstopped the exit', s.talkbox_hits == TALKBOX_CAP,
      str(s.talkbox_hits))

print()
print('RESULT:', 'ALL PASS' if not fails else f'{len(fails)} FAIL: {fails}')
sys.exit(1 if fails else 0)
