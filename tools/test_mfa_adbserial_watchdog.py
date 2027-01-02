"""Tests for tools/mfa_adbserial_watchdog.py (issue #105).

Log fixtures are shaped from the real 2027-01-01 MFA log (instance id
and paths sanitized), which contained the abort signature at 09:36,
09:40, 17:48 and 19:33.
"""

import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from mfa_adbserial_watchdog import detect, repair_config, serial_from_log  # noqa: E402

START = (
    "[2027-01-01 19:31:15.324][INF] [cfg=Default][inst=日常-尽快完成/INSTANCE]"
    "[src=UI][op=StartTask] 用户操作：启动任务 | controller=Adb, resource=ADB, "
    "device=Android Device-1-MuMuPlayer v5+（127.0.0.1:16416), selectedTasks=3 [...]"
)
IOERR = (
    "System.IO.IOException: The process cannot access the file "
    "'C:\\Apps\\MFABD2\\config\\instances\\INSTANCE.json' because it is "
    "being used by another process."
)
ABORT = (
    "[2027-01-01 19:33:05.000][ERR] [cfg=Default][inst=日常-尽快完成/INSTANCE]"
    "[src=Worker][op=ExecuteTaskQueue] 初始化控制器失败：message=连接模拟器时发生错误！, "
    "reason=The value cannot be an empty string.（Parameter 'info.AdbSerial')"
)
NORMAL = (
    "[2027-01-01 19:48:06.602][INF] [cfg=Default][inst=日常-尽快完成/INSTANCE]"
    "[src=Monitor][op=MonitorLog] 任务已全部完成！"
)


def _write_cfg(dirpath, serial):
    cfg = {"InstanceName": "日常-尽快完成", "AdbDevice": {"AdbSerial": serial, "Name": "dev"}}
    p = os.path.join(str(dirpath), "instance.json")
    with open(p, "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False)
    return p


def test_detect_finds_abort():
    assert detect([START, IOERR, ABORT, NORMAL]) == 2


def test_detect_clean_log():
    assert detect([START, NORMAL]) is None


def test_serial_from_log():
    assert serial_from_log([START, NORMAL]) == "127.0.0.1:16416"


def test_repair_dry_run_writes_nothing():
    with tempfile.TemporaryDirectory() as td:
        p = _write_cfg(td, "")
        r = repair_config(p, "127.0.0.1:16416", apply=False)
        assert r["status"] == "planned" and r["changed"] is False
        with open(p, encoding="utf-8") as f:
            assert json.load(f)["AdbDevice"]["AdbSerial"] == ""


def test_repair_apply_writes_and_backs_up():
    with tempfile.TemporaryDirectory() as td:
        p = _write_cfg(td, "")
        r = repair_config(p, "127.0.0.1:16416", apply=True)
        assert r["status"] == "repaired" and r["changed"] is True
        with open(p, encoding="utf-8") as f:
            assert json.load(f)["AdbDevice"]["AdbSerial"] == "127.0.0.1:16416"
        assert os.path.exists(p + ".bak-watchdog")


def test_repair_idempotent_when_serial_set():
    with tempfile.TemporaryDirectory() as td:
        p = _write_cfg(td, "127.0.0.1:16416")
        r = repair_config(p, "127.0.0.1:16416", apply=True)
        assert r["status"] == "ok" and r["changed"] is False


def test_repair_without_known_serial():
    with tempfile.TemporaryDirectory() as td:
        p = _write_cfg(td, "")
        r = repair_config(p, None, apply=True)
        assert r["status"] == "no_serial_known" and r["changed"] is False
