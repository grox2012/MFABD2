#!/usr/bin/env python3
"""Story_19 三证核查（案头，只读日志）。

三证口径（12-14 report / handoff-1701 原文）：runnable + 单独标记 +
审计 unmarked 不含 19。unmarked 定义沿用既有 audit_map_markers.py
(night-20261212-failfix/desk-closeout-2237)：片段内 Story runnable 集
减「标记更新」集。

防假绿（12-13 desk RESULT §终态复核查法 + 12-15 实证）：
- 必须先切地图[完整]单轮时间窗；整日多轮不指定 --run 即 ambiguous。
- 19 从未 runnable 时 unmarked 天然不含 19，不计第三证。
- Pack_Story_SimpleDone 聚合标记、Collect_Pack_Story_19 列表/解析
  提及、done 跳过，一律不作逐卡证据。
- 单独标记须在同轮 19 runnable 之后。

无阵区口径（督导 2026-12-17 22:56 PT 已裁 field-swept-only，23:18 PT
又批了暗夜世界入口升实地扫过档；脚本默认仍保守，运行单/run_checks
显式传参，漏传只会多红不会假绿）：
慰灵之所和暗夜世界入口大概率根本没设魔法阵，但侦察没证明无阵，两区
证据强度也不一样。慰灵之所全区扫完（field_sweep_full）：西侧小凸出部
实证站了进去、北墙两缺口是柱间空档。暗夜世界入口是主干加三边
（field_sweep_main）：主干到东北顶边、西/东南/西南三边贴到，东北宽部
中央偏东一小片只在视线内扫过、没逐格踩，028 区外紫金符文台上不去、
无交互无图标。管线每区
都打一张具名收据（NO_ARRAY_ZONE / ARRAY_PRESENT / MISSING_ZONE /
UNRESOLVED_ZONE），检查器先对账：两区各恰好一张、白名单外或置信度对
不上或冲突重复，两种口径都不绿。没有对账门，静默跳过和采齐在日志里
长得一模一样，宽松口径会绿得毫无意义，保守口径也会被沉默骗绿。
- conservative（默认）：19 已清 = 两区都见阵走采集腿。任何 NO_ARRAY
  都不绿，报 marked_with_no_array_zone。
- whitelist-cleared：19 已清 = 可采区采了 + 白名单无阵区按收据跳过，
  报 whitelist_cleared，不冒充 three_proofs_complete。
- field-swept-only：现行档，置信度是 field_sweep_* 的区对上账就算清，
  两区现在都是，所以两张 NO_ARRAY 能绿。绿认的是侦察加对账，不是证明
  无阵，状态名仍是 whitelist_cleared，不冒充 three_proofs_complete。
MISSING / UNRESOLVED / 对账不齐（无收据、冲突、重复、白名单外、置信度
对不上），三档全挡，对账门没因为升档松一分。升档前的旧收据（暗夜
map_only、慰灵 field_sweep_main）在新白名单下 mismatch 照红。现行两区
下 field-swept-only 和 whitelist-cleared 的结果重合，区别在语义：以后
若再加只看地图的区，前者挡、后者放，所以两档都留着，别为凑绿换档，
输出里会把口径写出来。部署前的旧日志没有收据，新版判对账不齐是预期，
不是回归。

用法: check_story19_three_proofs.py <应用日志> [--run N]
      [--no-array-policy conservative|field-swept-only|whitelist-cleared]
退出: 0 当前口径下已清 / 1 未清（逐件点名）/ 2 无地图段或多轮未指定。
"""
import argparse, json, pathlib, re, sys

MAP_START = "开始任务：[执行]地图采集[完整]"
ANY_START = re.compile(r"开始任务：")
# patrol1218: runnable/done is the last field of the real line (12-16
# measured: 23 done + 1 runnable, all ending ｜done or ｜runnable); a done
# line mentioning a runnable list later completed the three proofs
RUNNABLE = re.compile(r"周期检查\] (Story_\d+_[^@\s]+)@g_weekly(?:｜[^｜]*)*｜runnable\s*$")
DONE = re.compile(r"周期检查\] (Story_\d+_[^@\s]+)@g_weekly(?:｜[^｜]*)*｜done\s*$")
# patrol1225: a real mark ends at @g_weekly; "标记更新：... 失败，已回滚"
# completed the three proofs
MARKED = re.compile(r"标记更新：(Story_\d+_[^@\s]+)@g_weekly\s*$")
CARD19 = re.compile(r"^Story_19_")
# story19-no-array (2026-12-17 night recon): the pipeline marks Story_19
# even when a zone is skipped, and the mark line is indistinguishable
# from a full clear, so every whitelisted zone prints exactly one named
# receipt and this checker accounts for both zones before it will go
# green under any policy. Silence used to pass: a run with no receipts
# at all (both zones skipped quietly, which is exactly what the old
# endpoint OCR did to the seventh page) completed the three proofs.
# The receipts are anchored to the real focus shape -- the MonitorLog
# header immediately followed by [Record] -- so a note quoting a whole
# receipt, [Record] included, mid-message is not one. The offline3
# MISSING_ZONE pattern only searched for [Record], which left that hole.
# audit 2026-12-17: searching for "[op=MonitorLog] [Record]" anywhere
# still left it open -- a note quoting last night's whole line, op
# header included, matched mid-message and greened the run. The header
# has to be the line's own, at the start, in the real cfg/inst/src/op
# shape (same rule as _OP_HEADER below, which is defined too late to
# reuse here).
def _receipt(label, token, extra=""):
    return re.compile(
        r"^\[[^\]]+\]\[[^\]]+\](?:\s*\[(?:cfg|inst|src)=[^\]]+\])*"
        r"\[op=MonitorLog\] \[Record\] CM\.N\." + label + r" " + token
        + r" card=Story_19 zone=(\S+) reason=(\S+?)" + extra + r"｜")
MISSING_ZONE = _receipt(r"\[WRN\]缺区跳过收据", "MISSING_ZONE")
NO_ARRAY_ZONE = _receipt(r"\[WRN\]无阵区跳过收据", "NO_ARRAY_ZONE",
                         r" confidence=(\S+?)")
UNRESOLVED_ZONE = _receipt(r"\[WRN\]未定区跳过收据", "UNRESOLVED_ZONE")
ARRAY_PRESENT = _receipt(r"见阵收据", "ARRAY_PRESENT")
# Recon confidence per zone; a receipt claiming another tier is not the
# receipt this whitelist was built on, so it blocks instead of counting.
# 2026-12-17 23:18 upgrade: recon2 finished both zones on foot, but not
# to the same strength -- Weiling is a full sweep (west bulge stood in,
# north-wall gaps are column spaces), DarkEntrance is main path plus
# three edges with one patch of the northeast lobe only seen, not
# stepped on, so the tier names keep that difference visible. Receipts
# from before the upgrade (map_only / the old Weiling main) mismatch
# on purpose.
NO_ARRAY_WHITELIST = {"慰灵之所": "field_sweep_full",
                      "暗夜世界入口": "field_sweep_main"}
NO_ARRAY_POLICIES = {
    "conservative": frozenset(),
    # Derived from the tier, not a hand-kept zone list: both zones
    # qualify now, and a future map_only zone stays blocked here even
    # though whitelist-cleared would let it through.
    "field-swept-only": frozenset(
        z for z, c in NO_ARRAY_WHITELIST.items() if c.startswith("field_sweep_")),
    "whitelist-cleared": frozenset(NO_ARRAY_WHITELIST),
}


_TS = re.compile(r"\[(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}(?:\.\d+)?)\]")

_SEQ_CACHE = {}
def _seq(lines):
    """(index, datetime, timestamp) for every validly timestamped line."""
    import datetime as _dt
    c = _SEQ_CACHE.get(id(lines))
    if c is not None and c[0] is lines:
        return c[1]
    out = []
    for j, l in enumerate(lines):
        m = _TS.match(l)
        if not m: continue
        try: out.append((j, _dt.datetime.fromisoformat(m.group(1)), m.group(1)))
        except ValueError: pass  # patrol1150: 25:40 is no timestamp at all
    _SEQ_CACHE.clear(); _SEQ_CACHE[id(lines)] = (lines, out)
    return out

def _credible(lines, i, grace_h=2):
    """patrol1135: a single spliced line dated a day off still counted as a
    boundary. patrol1150: judging it against its two nearest neighbours was
    not enough, because a boundary spliced together with one of its own
    housekeeping lines endorses itself -- the neighbour interval then spans
    a whole day, and a tomorrow stop plus its filler made tomorrow's
    victories tonight's whole-gate PASS. The log edge was weaker still: it
    fitted the line to the whole log's span, which is 23 hours in the real
    close log, so a 23:00 stop on top of a midnight log rejected tonight's
    queue and yesterday's selectedTasks pulled the maafw window back a day.

    Time in a real log moves forward and stays there (12-16: no negative
    gap at all, two blocks of 119 and 3349 lines, every boundary under two
    minutes from its neighbours), so split the log into contiguous blocks
    and keep the heaviest subsequence whose times only move forward. A
    genuine long idle gap jumps forward and the log never comes back,
    while a spliced block has tonight on at least one side of it and
    cannot join the main timeline without throwing tonight away. Small
    fragments can still sit in order at an edge, so those are trimmed when
    they sit far from the rest, which keeps a sleep-resumed tail and drops
    yesterday's queue on top of a midnight log. A local spike check covers
    the same-evening case the blocks cannot see, where one line sits an
    hour and a half from both neighbours at once.
    Same rule as maafw_events.credible_ts, as a bool. 0-based i."""
    seq = _seq(lines)
    pos = {j: k for k, (j, _t, _s) in enumerate(seq)}
    if i not in pos:
        return False  # untimestamped, or an invalid clock value (25:40)
    k = pos[i]; t = seq[k][1]
    import datetime as _dt
    g = _dt.timedelta(hours=grace_h)
    if 0 < k < len(seq) - 1:
        # local spike: far from both sides at once, looking past any lines
        # that share its own time -- a stop spliced with its filler an hour
        # and a half later the same evening is still a spike against the
        # tonight on either side of the pair. Only a few lines are
        # skipped, or the check would look past a short genuine queue
        # and judge it against the fragments around it
        s = _dt.timedelta(minutes=45)
        a = next((seq[j][1] for j in range(k - 1, max(-1, k - 4), -1)
                  if abs(seq[j][1] - t) > s), seq[k - 1][1])
        b = next((seq[j][1] for j in range(k + 1, min(len(seq), k + 4))
                  if abs(seq[j][1] - t) > s), seq[k + 1][1])
        if not (min(a, b) - s <= t <= max(a, b) + s):
            return False
    # patrol1205: the lookpast above stops after three lines, so a
    # same-evening fragment of four or more lines (a 23:00 stop with its
    # housekeeping, duplicated into the 21:10 map run) endorsed itself and
    # truncated the segment. Judge whole 45-minute blocks instead: a block
    # that sits entirely past both neighbours, while those neighbours line
    # up with each other, is the splice, however many lines it brought.
    # Size still matters the other way -- tonight's real queue between two
    # small fragments outweighs its sides and is not a spike.
    _s45 = _dt.timedelta(minutes=45)
    _bl = [[0, 0]]
    for j in range(1, len(seq)):
        if abs(seq[j][1] - seq[j - 1][1]) <= _s45: _bl[-1][1] = j
        else: _bl.append([j, j])
    _B = [(a, b, min(x[1] for x in seq[a:b + 1]), max(x[1] for x in seq[a:b + 1]))
          for a, b in _bl]
    # patrol1218: judging one block against its immediate neighbours let
    # two adjacent fragments shield each other (a 23:00 stop block plus an
    # 18:00 housekeeping block inside the 21:10 map run; neither pair of
    # neighbours lines up, so neither was a spike, and the stop truncated
    # the segment). Judge intervals: every block between two blocks that
    # line up with each other, if each interior block sits entirely past
    # both ends and the interior does not outweigh them, is the splice.
    _spike = set()
    for _pi in range(len(_B)):
        for _ni in range(_pi + 2, len(_B)):
            _p, _n = _B[_pi], _B[_ni]
            if not (-_s45 <= _n[2] - _p[3] <= _dt.timedelta(hours=2)):
                continue
            _in = _B[_pi + 1:_ni]
            if (sum(_f[1] - _f[0] + 1 for _f in _in) - 1
                    <= (_p[1] - _p[0]) + (_n[1] - _n[0]) + 1
                    and all(_f[2] > max(_p[3], _n[3]) + _s45
                            or _f[3] < min(_p[2], _n[2]) - _s45 for _f in _in)):
                for _f in _in: _spike.update(range(_f[0], _f[1] + 1))
    if k in _spike: return False
    if _spike:  # and out of the timeline below, or it still outvotes a
        _keep_i = [j for j in range(len(seq)) if j not in _spike]  # short head
        k = _keep_i.index(k); seq = [seq[j] for j in _keep_i]
    blocks = [[0, 0]]
    for j in range(1, len(seq)):
        if abs(seq[j][1] - seq[j - 1][1]) <= g: blocks[-1][1] = j
        else: blocks.append([j, j])
    B = [(a, b, min(x[1] for x in seq[a:b + 1]), max(x[1] for x in seq[a:b + 1]))
         for a, b in blocks]
    # best subsequence of blocks whose times only move forward, scoring
    # lines against unexplained time jumps, with the cost rising as the
    # square of the jump (the real log's largest gap is 157 minutes of
    # idle housekeeping, so a sleep tail a few hours on is cheap, while a
    # day-long jump cannot pay for itself even with a whole queue in it)
    best = []
    for j in range(len(B)):
        cand = (float(B[j][1] - B[j][0] + 1), 0.0, [j])
        for m in range(j):
            if B[j][2] >= B[m][3] - g:
                _gap = max(0.0, (B[j][2] - B[m][3]).total_seconds())
                c = (best[m][0] + B[j][1] - B[j][0] + 1 - (_gap / 14400.0) ** 2,
                     best[m][1] - _gap,
                     best[m][2] + [j])
                if c[:2] > cand[:2]: cand = c
        best.append(cand)
    keep = max(best, key=lambda c: c[:2])[2] if best else []
    # an in-order fragment can still sit at an edge (yesterday's queue on
    # top of a midnight log, tomorrow's map start at the end). A queue is
    # at least selectedTasks/start/completion/stop, and a genuine crash or
    # sleep tail resumes within hours, so trim small edge blocks that sit
    # far from the rest; a fragment nearer than that is not decidable here.
    while len(keep) > 1 and B[keep[0]][1] - B[keep[0]][0] < 3 \
            and B[keep[1]][2] - B[keep[0]][3] > _dt.timedelta(hours=4):
        keep = keep[1:]
    while len(keep) > 1 and B[keep[-1]][1] - B[keep[-1]][0] < 3 \
            and B[keep[-1]][2] - B[keep[-2]][3] > _dt.timedelta(hours=4):
        keep = keep[:-1]
    return True if any(B[j][0] <= k <= B[j][1] for j in keep) else False

def _vts(l):
    # patrol1205: credible rejected 25:40, but evidence lines only matched
    # the regex -- a 21:19:99 mark sorted inside the segment and completed
    # the three proofs. An invalid clock is no timestamp anywhere.
    m = _TS.match(l)
    if not m: return None
    import datetime as _dt
    try: _dt.datetime.fromisoformat(m.group(1))
    except ValueError: return None
    return m.group(1)

# patrol1225: B line taught coverage to read op= in patrol1218; C never
# looked at it, so a stamped MonitorLog note quoting last night's natural
# queue turned a solo pray natural, and a Stdout replay of a map/season
# start supplied a task that never ran. Real 12-16 ops are one-to-one
# (selectedTasks=StartTask, 开始任务/focus=MonitorLog, 周期检查证据行=Stdout
# -- MonitorLog also prints a 周期检查 summary, never an @g_ row,
# 队列任务完成=ExecuteTaskQueue, 停止前状态=StopTask); a line carrying
# no op= keeps the old judging, so synthetic fixtures are not hurt.
_OP_LITERALS = (("selectedTasks=", "StartTask"), ("开始任务：", "MonitorLog"),
                ("队列任务完成", "ExecuteTaskQueue"), ("停止前状态：", "StopTask"),
                ("周期检查", "Stdout"), ("标记更新：", "Stdout"),
                ("战斗结果-", "MonitorLog"), ("Setup.[ERR]", "MonitorLog"),
                ("ROM.梦幻广场", "MonitorLog"), ("广场每日祈求完成", "MonitorLog"),
                ("GO.复位到箱庭", "MonitorLog"), ("Setup.装备分解子菜单", "MonitorLog"))

# patrol1237: 1225 read the emitter but not the header or the message
# position, and left no-op lines at the old judging even in a real log.
# Measured on 12-16: every op line is [ts][INF] [cfg=..][inst=..][src=..]
# [op=..] (2897/2897), the 571 no-op lines are housekeeping and never
# carry an evidence literal, and each literal sits at one message
# position. So a housekeeping line quoting selectedTasks, a note quoting
# [op=StartTask] mid-message, a MonitorLog note quoting last night's map
# or season start, and a StopTask note quoting an earlier SUCCEEDED all
# counted as the thing itself.
# patrol1247: any brackets before [op=] counted as a header, so a
# bracketed note ([笔记回放][op=StartTask]) was one; real headers are
# cfg/inst/src/op 2897/2897 (fixtures keep src/op)
_OP_HEADER = re.compile(r"^\[[^\]]+\]\[[^\]]+\](?:\s*\[(?:cfg|inst|src)=[^\]]+\])*\[op=([^\]]+)\] ?")
_OP_POSITION = {
    # patrol1247: any text after the pipe passed; a real line lists
    # controller=..., resource=..., device=... before selectedTasks
    "selectedTasks=": r"^(?:用户操作：启动任务 \| controller=[^,]+(?:, [A-Za-z]+=[^,]*)*, )?selectedTasks=\d+ \[",
    "开始任务：": r"^开始任务：",
    "队列任务完成": r"^>>> 任务 队列任务完成",
    "停止前状态：": r"^停止前状态：",
    "周期检查": r"^\[DEBUG\] \[周期检查\]",
    "标记更新：": r"^\[DEBUG\] \[周期检查\] 标记更新：",
}

def mask_wrong_op(lines):
    """Blank literals a line cannot be emitting, keeping the timestamp
    (the line still belongs to the timeline) and line number. A header
    op must own the literal and the literal must sit at its real message
    position; in a log that has header ops at all, a timestamped line
    without one emits no evidence (a log with none keeps the old judging,
    so synthetic fixtures are not hurt). A real StartTask line also has
    to list as many distinct tasks as it declares."""
    real = any(_OP_HEADER.match(l) for l in lines)
    out = []
    for l in lines:
        m = _OP_HEADER.match(l)
        if m:
            msg = l[m.end():]
            for lit, op in _OP_LITERALS:
                if lit not in l:
                    continue
                pat = _OP_POSITION.get(lit, r"^\[Record\] " + re.escape(lit))
                if m.group(1) != op or not re.search(pat, msg):
                    l = l.replace(lit, lit[:2] + "~")
            if m.group(1) == "StartTask" and "selectedTasks=" in l:
                s = re.search(r"selectedTasks=(\d+) \[(.*)\]\s*$", l)
                items = [x.strip() for x in s.group(2).split(", ") if x.strip()] if s else []
                if not s or len(items) != int(s.group(1)) or len(set(items)) != len(items):
                    l = l.replace("selectedTasks=", "se~")
        elif real and _TS.match(l):
            for lit, _op in _OP_LITERALS:
                if lit in l:
                    l = l.replace(lit, lit[:2] + "~")
        out.append(l)
    return out

def expect_date_error(lines, expect):
    """patrol1225: no C checker knew which night it was, so a whole
    yesterday close log passed every gate and yesterday's edge queue
    rode in on a forward-only timeline (the powder checker got this
    anchor in patrol1218). --expect-date is the first queue's date:
    every credible selectedTasks must fall that day or the next
    (cross-midnight segments), and at least one that day."""
    if not expect:
        return None
    import datetime as _dt
    try:
        d0 = _dt.date.fromisoformat(expect)
    except ValueError:
        return f"bad --expect-date: {expect!r} (want YYYY-MM-DD)"
    sels = [(_vts(lines[i]) if _credible(lines, i) else None) for i in range(len(lines))
            if re.search(r"selectedTasks=\d+", lines[i]) and (_vts(lines[i]) if _credible(lines, i) else None)]
    if not sels:
        return "expect-date: no credible selectedTasks in the app log"
    dates = {t[:10] for t in sels}
    allowed = {str(d0), str(d0 + _dt.timedelta(days=1))}
    if str(d0) not in dates or not dates <= allowed:
        return (f"expect-date {d0}: credible selectedTasks dates "
                f"{sorted(dates)} (wrong night's log, or an edge queue "
                "from another night)")
    # patrol1237: the next day was unbounded, so the whole next-day file
    # a cross-midnight splice copies brought tomorrow evening's daily in
    # as tonight's (housekeeping keeps the timeline credible all day).
    # A night ends in the morning -- 12-16 tails ran to about 05:00 --
    # so a next-day queue starting at noon or later is another night.
    late = [t for t in sels if t[:10] == str(d0 + _dt.timedelta(days=1))
            and t[11:13] >= "12"]
    if late:
        return (f"expect-date {d0}: next-day selectedTasks at {sorted(late)} "
                "(tomorrow's daily in the splice, not a cross-midnight tail)")
    # patrol1247: the noon bound only saw selectedTasks, so a splice
    # cut mid-queue (or a masked duplicate-task selectedTasks) brought
    # tomorrow evening's map/season start in with nothing to anchor,
    # and it filled the gate. Task starts take the same bound; a stop
    # or completion past noon does not (a morning tail may run past it,
    # and a queue whose tasks start past noon is sliced on its own).
    starts = [_vts(lines[i]) for i in range(len(lines))
              if "开始任务：" in lines[i] and _credible(lines, i)]
    bad = [t for t in starts if t[:10] not in allowed
           or (t[:10] == str(d0 + _dt.timedelta(days=1)) and t[11:13] >= "12")]
    if bad:
        return (f"expect-date {d0}: task starts at {sorted(bad)} "
                "(another night's task in the splice, no selectedTasks "
                "to anchor it)")
    return None

def timeline_dropped(lines, orig=None):
    """patrol1247 (D, P-line hole): the noon anchor and every judging rule
    see only credible lines, so a tail queue separated from the main night
    by a dozen hours with no housekeeping between (MFA off overnight,
    catch-up queue the next afternoon) was dropped whole as a splice
    fragment -- no exit 2, no naming, output identical to the queue never
    existing. Dropping it is still right: fragments are what credible_ts
    exists to discard, and raising exit would false-red every true night
    whose splice carries an old queue the rules correctly ignore (the
    1135-1218 regressions are full of them). What was missing is
    visibility, so every timestamped selectedTasks / task-start line
    outside the credible timeline is named here by line and instant,
    masked notes excluded (mask_wrong_op already blanked their literals),
    untimestamped quoted text excluded (1120: no boundary). Judging and
    exit do not read this; the operator does, against the per-queue list.
    orig maps 0-based indices to real file lines (Story dedup)."""
    sel, starts = [], []
    for i, l in enumerate(lines):
        m = _TS.match(l)
        if not m:
            continue
        s = re.search(r"selectedTasks=(\d+)", l)
        if not s and "开始任务：" not in l:
            continue
        if _credible(lines, i):
            continue
        ln = orig[i] if orig else i + 1
        if s:
            sel.append({"line": ln, "ts": m.group(1), "count": int(s.group(1))})
        if "开始任务：" in l:
            starts.append({"line": ln, "ts": m.group(1),
                           "task": l.split("开始任务：", 1)[1].strip()[:60]})
    return {"selected_tasks": sel, "task_starts": starts,
            "note": ("有 selectedTasks/任务开始行不在可信时间线内，已按拼接碎片丢弃、"
                "未进判读（不改 exit）；先对逐队列清单：真尾巴队列单独切片按次日跑，"
                "拼接碎片在 report 点名忽略" if (sel or starts) else None)}


def slice_runs(lines):
    _t = _vts
    # patrol1120: untimestamped lines are stack traces/quoted text (576 of
    # 4044 in the real 12-16 log); a quoted map start or stop is no boundary
    # patrol1247: a duplicate start at the same instant under a
    # different inst header survives exact-line dedup and makes one
    # run ambiguous (run 1 empty). One queue starts one map task at
    # an instant, so starts dedupe by timestamp.
    _seen_ts, starts, _dup = set(), [], set()
    for i, l in enumerate(lines):
        if MAP_START in l and _t(l) and _credible(lines, i):
            if _t(l) in _seen_ts: _dup.add(i)  # nor a boundary for its twin
            else: _seen_ts.add(_t(l)); starts.append(i)
    runs = []
    for s in starts:
        # patrol1105: an old spliced stop truncated the segment and, as the
        # boundary timestamp, discarded every real line in it
        e = next((j for j in range(s + 1, len(lines))  # patrol0920/0950: not past
                  if j not in _dup and _t(lines[j]) and _credible(lines, j) and (ANY_START.search(lines[j]) or "selectedTasks=" in lines[j]
                      or "队列任务完成" in lines[j] or "停止前状态：" in lines[j])
                  and not (_t(lines[j]) < _t(lines[s]))),
                 len(lines))  # patrol1020: aborted queue has stop, no completion
        # patrol1225: the boundary that closes the task is the earliest
        # credible one by timestamp, wherever the splice put it -- a
        # completion reordered before the map start, or evidence after
        # the physical completion, used to vanish from the segment.
        # e stays the physical boundary for the reported line range.
        _bts = min(((_t(lines[j]), j) for j in range(len(lines)) if j != s and j not in _dup
                    and _t(lines[j]) and (_t(lines[j]) > _t(lines[s])
                                          or (_t(lines[j]) == _t(lines[s]) and j > s))  # patrol1237: empty task
                    and _credible(lines, j)
                    and (ANY_START.search(lines[j]) or "selectedTasks=" in lines[j]
                         or "队列任务完成" in lines[j] or "停止前状态：" in lines[j])),
                   default=None)
        runs.append((s, e, _bts))
    # patrol1237: --run N named the physical order, so start lines swapped
    # at the splice joint made run 1 the later run
    return sorted(runs, key=lambda r: (_t(lines[r[0]]), r[0]))


def check(text, run=None, expect=None, no_array_policy="conservative"):
    # patrol0835: cross-midnight splice overlap duplicates exact timestamped
    # lines and made one run ambiguous; exact-line dedup, order kept.
    _seen, lines, orig = set(), [], []  # patrol0850: keep real file line numbers
    for _i, _l in enumerate(text.splitlines(), 1):
        if re.match(r"\[\d{4}-\d{2}-\d{2} ", _l):
            if _l.rstrip() in _seen: continue  # patrol1205: re-encoded splice
            _seen.add(_l.rstrip())  # adds trailing spaces; still one line
        lines.append(_l); orig.append(_i)
    lines = mask_wrong_op(lines)  # patrol1225
    _dropped = timeline_dropped(lines, orig)  # patrol1247-D: named, never judged
    if expect and not any(re.search(r"selectedTasks=\d+", l) for l in lines):
        # an excerpt without queues: anchor on the map starts themselves
        _de = None
        import datetime as _dt
        try: _d0 = _dt.date.fromisoformat(expect)
        except ValueError: return {"status": "ERROR", "error": f"bad --expect-date: {expect!r}"}, 2
        _st = [_vts(lines[i]) for i, l in enumerate(lines)
               if MAP_START in l and _vts(l) and _credible(lines, i)]
        # patrol1237: the excerpt branch never required the named day and
        # left the next day unbounded, so tomorrow evening's map passed
        # as tonight's and a first date filled one day early passed too.
        # Same rule as the queue anchor: that day, or next morning only.
        _ok = bool(_st) and all(
            t[:10] == str(_d0)
            or (t[:10] == str(_d0 + _dt.timedelta(days=1)) and t[11:13] < "12")
            for t in _st)
        if not _ok:
            return {"status": "ERROR", "error": f"expect-date {_d0}: map starts {_st} (want that day or next morning)", "timeline_dropped": _dropped}, 2
    else:
        _de = expect_date_error(lines, expect)
        if _de:
            return {"status": "ERROR", "error": _de, "timeline_dropped": _dropped}, 2
    runs = slice_runs(lines)
    if not runs:
        return {"status": "no_map_run", "proofs": None, "timeline_dropped": _dropped}, 2
    if len(runs) > 1 and run is None:
        return {"status": "ambiguous_multiple_map_runs",
                "runs": len(runs), "proofs": None, "timeline_dropped": _dropped}, 2
    if run is not None and run < 1:  # patrol0820: --run 0 曾绕过多轮 ambiguous 门静默取首轮
        return {"status": "run_out_of_range", "runs": len(runs), "timeline_dropped": _dropped}, 2
    idx = (run - 1) if run else 0
    if not 0 <= idx < len(runs):
        return {"status": "run_out_of_range", "runs": len(runs), "timeline_dropped": _dropped}, 2
    s, e, _bts = runs[idx]
    seg = lines[s:e]
    runnable, marked, done, ets = {}, {}, {}, {}
    if no_array_policy not in NO_ARRAY_POLICIES:
        return {"status": "ERROR",
                "error": f"bad --no-array-policy: {no_array_policy!r} "
                         f"(want {'|'.join(NO_ARRAY_POLICIES)})"}, 2
    receipts = []  # story19 zone receipts in this run window
    _ts = _vts
    # patrol1225: evidence is the segment's by its timestamp (the 1150
    # rule for bad lines, finally applied here): a mark spliced after
    # the completion, or runnable+mark before the map start, still
    # belong to the task whose window they fall in
    for n, line in enumerate(lines):
        n = n - s
        if not _ts(line):  # patrol1120: quoted runnable+mark made three proofs
            continue
        # patrol1035: a spliced line older than the map task is not its evidence
        if _ts(lines[s]) and _ts(line) < _ts(lines[s]):
            continue
        if _bts and (_ts(line), s + n) >= _bts:  # patrol1050: nor past
            continue  # its boundary; patrol1247: a mark at the next
            # task's start instant, physically after that start, is
            # the next task's (before the completion it still counts)
        ets[orig[s + n]] = _ts(line)
        for pat, acc in ((RUNNABLE, runnable), (MARKED, marked), (DONE, done)):
            m = pat.search(line)
            if m:
                acc.setdefault(m.group(1), []).append(orig[s + n])  # real 1-based line
        for kind, pat in (("missing", MISSING_ZONE), ("no_array", NO_ARRAY_ZONE),
                          ("unresolved", UNRESOLVED_ZONE),
                          ("array_present", ARRAY_PRESENT)):
            m = pat.search(line)
            if m:
                r = {"kind": kind, "zone": m.group(1), "reason": m.group(2),
                     "line": orig[s + n]}
                if kind == "no_array":
                    r["confidence"] = m.group(3)
                receipts.append(r)
                break
    unmarked = sorted(set(runnable) - set(marked))
    c19_r = [c for c in runnable if CARD19.match(c)]
    c19_m = [c for c in marked if CARD19.match(c)]
    c19_d = [c for c in done if CARD19.match(c)]
    p1 = bool(c19_r)
    # 单独标记：同卡标记行在首个 runnable 行之后
    p2 = bool(p1 and c19_m and any(  # patrol1035/1218: by timestamp first,
        # physical splice order only breaks ties (a mark reordered before
        # its runnable at the joint is still the later mark)
        (ets.get(ml) or "", ml) > (ets.get(rl) or "", rl)
        for c in c19_r if c in marked for rl in runnable[c] for ml in marked[c]))
    p3 = bool(p1 and not any(CARD19.match(c) for c in unmarked))
    proofs = {"runnable_19": p1, "separate_mark_19": p2,
              "unmarked_excludes_19": p3}
    # Zone accounting, common to every policy: both whitelisted zones
    # need exactly one disposition, and a no-array receipt has to name
    # a whitelisted zone at its recon confidence with the unproven
    # reason. Missing and unresolved block everywhere; only the policy
    # decides whether an accounted no-array skip counts as cleared.
    problems, disposition = [], {}
    for zone, conf in NO_ARRAY_WHITELIST.items():
        mine = [r for r in receipts if r["zone"] == zone]
        if not mine:
            problems.append(f"zone_unaccounted:{zone}")
        elif len(mine) > 1:
            problems.append(f"zone_receipts_conflict:{zone}:"
                            + ",".join(r["kind"] for r in mine))
        else:
            disposition[zone] = mine[0]["kind"]
            if mine[0]["kind"] == "no_array" and (
                    mine[0]["confidence"] != conf
                    or mine[0]["reason"] != "recon_no_array_unproven"):
                problems.append(f"no_array_receipt_mismatch:{zone}")
    for r in receipts:
        if r["zone"] not in NO_ARRAY_WHITELIST:
            problems.append(f"zone_not_whitelisted:{r['zone']}:{r['kind']}")
    problems = sorted(set(problems))
    by_kind = {k: [r for r in receipts if r["kind"] == k]
               for k in ("missing", "no_array", "unresolved", "array_present")}
    cleared_no_array = NO_ARRAY_POLICIES[no_array_policy]
    blocking_no_array = sorted(z for z, k in disposition.items()
                               if k == "no_array" and z not in cleared_no_array)
    accounted = not problems
    hard = sorted({r["zone"] for r in by_kind["missing"] + by_kind["unresolved"]})
    proofs_ok = all(proofs.values())
    green = proofs_ok and accounted and not hard and not blocking_no_array
    if green:
        status = ("whitelist_cleared" if by_kind["no_array"]
                  else "three_proofs_complete")
    elif by_kind["missing"] and p2:
        status = "marked_with_missing_zone"
    elif by_kind["unresolved"] and p2:
        status = "marked_with_unresolved_zone"
    elif not accounted and p2:
        status = "marked_zone_accounting_incomplete"
    elif blocking_no_array and p2:
        status = "marked_with_no_array_zone"
    else:
        status = "proofs_missing"
    out = {
        "status": status,
        "no_array_policy": no_array_policy,
        "no_array_cleared_zones": sorted(cleared_no_array),
        "run": idx + 1, "segment_lines": [orig[s], orig[e - 1]],
        "proofs": proofs,
        "zone_accounting": {
            "complete": accounted, "disposition": disposition,
            "problems": problems,
            "blocking_no_array_zones": blocking_no_array,
            "note": "两区各恰好一张具名收据才对得上账；无收据的旧日志在这里是红的，"
                    "因为静默跳过和采齐在三证里长得一模一样"},
        "missing_zones": by_kind["missing"],
        "no_array_zones": by_kind["no_array"],
        "unresolved_zones": by_kind["unresolved"],
        "array_present_zones": by_kind["array_present"],
        "missing": [k for k, v in proofs.items() if not v]
                   + problems
                   + [f"missing_zone:{z}" for z in sorted({r["zone"] for r in by_kind["missing"]})]
                   + [f"unresolved_zone:{z}" for z in sorted({r["zone"] for r in by_kind["unresolved"]})]
                   + [f"no_array_zone:{z}" for z in blocking_no_array],
        "story19": {"runnable": {c: runnable[c] for c in c19_r},
                    "marked": {c: marked[c] for c in c19_m},
                    "done_skip": {c: done[c] for c in c19_d}},
        "runnable": sorted(runnable), "marked": sorted(marked),
        "unmarked": unmarked,
        "aggregate_simpledone_ignored": any("Pack_Story_SimpleDone" in l for l in seg),
        "note": "SimpleDone/列表提及/done 不作逐卡证据；神药前后读数另由控制者直读帧对账，本脚本不判。"
                "ARRAY_PRESENT 只证明见阵走采集腿，不证明技能组跑完，首验要对技能组日志",
        "timeline_dropped": _dropped,
    }
    return out, 0 if green else 1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("log")
    ap.add_argument("--run", type=int, default=None, help="多轮地图时指定第几轮(1-based)")
    ap.add_argument("--expect-date", help="首队列日期 YYYY-MM-DD; 错夜日志/边缘旧队列 exit 2")
    ap.add_argument("--no-array-policy", default="conservative",
                    choices=sorted(NO_ARRAY_POLICIES),
                    help="无阵区口径；督导已裁 field-swept-only 且 12-17 23:18 批暗夜升实地扫过档（运行单显式传），默认 conservative 只会多红")
    a = ap.parse_args()
    try:
        _b = pathlib.Path(a.log).read_bytes()  # patrol1105: PowerShell splice UTF-16LE
        text = _b.decode("utf-16" if _b[:2] in (b"\xff\xfe", b"\xfe\xff") else "utf-8-sig", errors="replace")
        text = "\n".join(l.lstrip("\ufeff") for l in text.splitlines())  # patrol1218: splice-joint BOM
    except OSError as e:  # patrol0835: IO is 2, not proofs-missing 1/traceback
        print(json.dumps({"status": "ERROR", "error": str(e)}, ensure_ascii=False))
        return 2
    out, code = check(text, a.run, a.expect_date, a.no_array_policy)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return code


if __name__ == "__main__":
    sys.exit(main())
