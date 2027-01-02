"""Run-bound queue verdict for MFABD2 driver log segments.

Fixes issue #104: the daily driver used to decide SEGMENT_DONE with
``text.rfind(done_line) > text.rfind(selectedTasks_line)`` over a whole
log tail.  That comparison is not bound to one queue run: a completion
line left over from a previous run, or the trivial completion line the
controller emits right after an init abort, both satisfy it.  On
2027-01-01 this produced three false SEGMENT_DONE verdicts in one night.

This module classifies a log segment (the lines a driver observed for
one queue invocation) with rules bound to the LAST StartTask line in
the segment:

- SEGMENT_DONE    last StartTask selected >=1 task, a completion line
                  follows it, and no abort / process-boot signature
                  intervenes.  For >=2 selected tasks at least one
                  task-activity line must appear between start and
                  completion (an instant completion with zero activity
                  is an empty run in effect, not a done run).
- EMPTY_QUEUE     last StartTask selected 0 tasks and a completion
                  line follows it (reported separately, never DONE).
- SEGMENT_ABORTED an abort signature (controller init failure, empty
                  AdbSerial) or a process boot signature appears after
                  the last StartTask.  Abort wins over a completion
                  line: on 2027-01-01 09:36 the controller aborted at
                  09:36:09.115 and a completion line still appeared at
                  09:36:09.472.
- STALE           a completion line exists but no StartTask follows
                  the segment start / the completion precedes the last
                  StartTask: it belongs to another run.
- INCOMPLETE      a run started but no completion line followed it.
- NO_RUN          no StartTask line in the segment at all.

The function is pure (text in, verdict out) so the daily driver, a
watchdog, or a test can all use it.  It never returns SEGMENT_DONE
unless every condition above holds (fail-closed).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

START_RE = re.compile(r"op=StartTask\].*?selectedTasks=(\d+)")
DONE_TEXT = "任务已全部完成"
ABORT_PATTERNS = (
    "初始化控制器失败",
    "控制器初始化结果为空",
    "Parameter 'info.AdbSerial'",
    'Parameter "info.AdbSerial"',
)
# Process boot lines are emitted without the [cfg=...] prefix when the
# MFA process (re)starts.  Inside a run window they mean the process
# died mid-run.
BOOT_PATTERNS = (
    "正在加载配置列表",
    "应用安装目录：",
)
ACTIVITY_PATTERNS = (
    "[Record]",
    "op=ExecuteTaskQueue",
)


@dataclass
class Verdict:
    verdict: str
    reason: str
    start_index: int | None = None
    selected_tasks: int | None = None
    done_index: int | None = None
    abort_index: int | None = None
    evidence: list[str] = field(default_factory=list)


def _find(lines, pred, start=0):
    for i in range(start, len(lines)):
        if pred(lines[i]):
            return i
    return None


def _is_start(line):
    return START_RE.search(line) is not None


def _is_done(line):
    return DONE_TEXT in line


def _is_abort(line):
    return any(p in line for p in ABORT_PATTERNS)


def _is_boot(line):
    return "[cfg=" not in line and any(p in line for p in BOOT_PATTERNS)


def _is_activity(line):
    return any(p in line for p in ACTIVITY_PATTERNS)


def classify(lines):
    """Classify one queue-run log segment.  See module docstring."""
    lines = list(lines)
    starts = [i for i, ln in enumerate(lines) if _is_start(ln)]
    if not starts:
        done_any = _find(lines, _is_done)
        if done_any is not None:
            return Verdict(
                "STALE",
                "completion line present but no StartTask in segment; "
                "the completion belongs to another run",
                done_index=done_any,
            )
        return Verdict("NO_RUN", "no StartTask line in segment")

    s = starts[-1]
    n = int(START_RE.search(lines[s]).group(1))
    window = range(s + 1, len(lines))

    abort_i = next((i for i in window if _is_abort(lines[i])), None)
    boot_i = next((i for i in window if _is_boot(lines[i])), None)
    done_i = next((i for i in window if _is_done(lines[i])), None)

    # Abort / process death after the run started kills the run, even
    # if a completion line was emitted afterwards (observed live:
    # abort 09:36:09.115 -> completion 09:36:09.472 on 2027-01-01).
    killers = [i for i in (abort_i, boot_i) if i is not None]
    if killers:
        k = min(killers)
        kind = "controller abort signature" if k == abort_i else "process boot signature (mid-run restart)"
        return Verdict(
            "SEGMENT_ABORTED",
            f"{kind} at segment line {k} after StartTask at line {s}",
            start_index=s,
            selected_tasks=n,
            done_index=done_i,
            abort_index=k,
        )

    if done_i is None:
        return Verdict(
            "INCOMPLETE",
            "run started but no completion line followed it in segment",
            start_index=s,
            selected_tasks=n,
        )

    if n == 0:
        return Verdict(
            "EMPTY_QUEUE",
            "StartTask selected 0 tasks; completion is an empty run, not SEGMENT_DONE",
            start_index=s,
            selected_tasks=n,
            done_index=done_i,
        )

    if n >= 2:
        activity = [i for i in range(s + 1, done_i) if _is_activity(lines[i])]
        if not activity:
            return Verdict(
                "INCOMPLETE",
                "completion line with zero task activity after a "
                f"{n}-task StartTask; treating as empty/stale, not DONE",
                start_index=s,
                selected_tasks=n,
                done_index=done_i,
            )

    return Verdict(
        "SEGMENT_DONE",
        "completion line bound to the last StartTask with no abort/boot in between",
        start_index=s,
        selected_tasks=n,
        done_index=done_i,
    )


def classify_text(text):
    return classify(text.splitlines())


if __name__ == "__main__":
    import json
    import sys

    text = open(sys.argv[1], encoding="utf-8", errors="replace").read()
    v = classify_text(text)
    print(json.dumps(v.__dict__, ensure_ascii=False))
