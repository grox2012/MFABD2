"""Tests for tools/queue_verdict.py (issue #104).

Fixtures are shaped from the real 2027-01-01 MFA log (instance id and
paths sanitized).  That day contained three abort->completion pairs
(09:36, 09:40, 17:48) that the old rfind criterion would have called
SEGMENT_DONE, one mid-run process death (19:32), and genuine
completions to contrast (18:32 queue, 19:43 dispatch rerun).
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from queue_verdict import classify  # noqa: E402

START3 = (
    "[2027-01-01 19:43:19.330][INF] [cfg=Default][inst=日常-尽快完成/INSTANCE]"
    "[src=UI][op=StartTask] 用户操作：启动任务 | controller=Adb, resource=ADB, "
    "device=Android Device-1-MuMuPlayer v5+（127.0.0.1:16416), "
    "selectedTasks=3 [[全局]启动脚本(置顶), 多存档, [执行]宠物派遣回收]"
)
START8 = START3.replace("selectedTasks=3", "selectedTasks=8").replace(
    "19:43:19.330", "18:32:15.203"
)
START0 = START3.replace("selectedTasks=3", "selectedTasks=0")
RECORD = (
    "[2027-01-01 19:44:00.000][INF] [cfg=Default][inst=日常-尽快完成/INSTANCE]"
    "[src=Monitor][op=MonitorLog] [Record] Dispatch.打开珍藏集货架"
)
DONE = (
    "[2027-01-01 19:48:06.602][INF] [cfg=Default][inst=日常-尽快完成/INSTANCE]"
    "[src=Monitor][op=MonitorLog] 任务已全部完成！"
)
ABORT1 = (
    "[2027-01-01 09:36:09.115][ERR] [cfg=Default][inst=日常-尽快完成/INSTANCE]"
    "[src=Worker][op=ExecuteTaskQueue] 初始化控制器失败：message=连接模拟器时发生错误！, "
    "reason=The value cannot be an empty string.（Parameter 'info.AdbSerial')"
)
ABORT2 = (
    "[2027-01-01 09:36:09.118][WRN] [cfg=Default][inst=日常-尽快完成/INSTANCE]"
    "[src=Worker][op=ExecuteTaskQueue] 控制器初始化结果为空，已中止本次连接尝试。"
)
BOOT1 = "[2027-01-01 19:32:58.556][INF] 正在加载配置列表..."
BOOT2 = "[2027-01-01 19:32:58.590][INF] 应用安装目录：C:\\Apps\\MFABD2"


def test_real_completion_is_done():
    v = classify([START3, RECORD, RECORD, DONE])
    assert v.verdict == "SEGMENT_DONE", v


def test_abort_then_completion_is_aborted_not_done():
    # Live pattern 2027-01-01 09:36: abort, then a completion line
    # 0.35s later.  The old rfind rule called this SEGMENT_DONE.
    v = classify([START3, ABORT1, ABORT2, DONE])
    assert v.verdict == "SEGMENT_ABORTED", v


def test_midrun_process_boot_is_aborted():
    # Live pattern 2027-01-01 19:31-19:33: dispatch run in progress,
    # MFA process died and rebooted mid-run.
    v = classify([START3, RECORD, BOOT1, BOOT2])
    assert v.verdict == "SEGMENT_ABORTED", v


def test_stale_completion_without_start():
    v = classify([RECORD, DONE])
    assert v.verdict == "STALE", v


def test_empty_queue_is_not_done():
    v = classify([START0, DONE])
    assert v.verdict == "EMPTY_QUEUE", v


def test_multi_task_completion_without_activity_is_incomplete():
    v = classify([START8, DONE])
    assert v.verdict == "INCOMPLETE", v


def test_running_run_is_incomplete():
    v = classify([START3, RECORD])
    assert v.verdict == "INCOMPLETE", v


def test_verdict_binds_to_last_run():
    # Run A aborted and emitted its trivial completion; run B then ran
    # to a genuine completion.  The verdict must describe run B.
    v = classify([START3, ABORT1, DONE, START3, RECORD, DONE])
    assert v.verdict == "SEGMENT_DONE", v


def test_previous_completion_does_not_close_current_run():
    v = classify([START3, RECORD, DONE, START8, RECORD])
    assert v.verdict == "INCOMPLETE", v


def test_no_run():
    v = classify([RECORD, RECORD])
    assert v.verdict == "NO_RUN", v
