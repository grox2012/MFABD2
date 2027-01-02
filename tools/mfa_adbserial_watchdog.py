"""Detect and repair the MFA AdbSerial-empty abort (issue #105).

Observed repeatedly on 2027-01-01 (09:36, 09:40, 17:48, 19:33): the
MFA process dies mid-run; on self-restart its config save hits an
IOException because the dying process still holds the instance file,
so AdbDevice.AdbSerial is persisted as an empty string.  The next
queue start then aborts with

    初始化控制器失败 ... (Parameter 'info.AdbSerial')
    控制器初始化结果为空，已中止本次连接尝试。

and nothing recovers on its own.  The manual recovery proven live on
2027-01-01 (19:43 dispatch rerun) is: write the correct serial back
into the instance config, restart MFA, confirm the ChangeDevice log
line binds the right device, then start the queue once.

This tool automates the detect + config-repair half:

- ``detect(lines)`` scans log lines for the abort signature.
- ``serial_from_log(lines)`` recovers the last known-good serial from
  StartTask lines (``device=...（127.0.0.1:16416)``).
- ``repair_config(path, serial, apply=False)`` is a dry run by
  default: it reports the planned change and writes nothing.  With
  ``apply=True`` it writes the serial back, keeping a
  ``.bak-watchdog`` copy of the original file.  It is idempotent: a
  config whose serial is already set is reported OK and untouched.

Restarting MFA and re-checking the ChangeDevice binding stay with the
caller (driver/runbook): this tool never starts or stops processes.
Recovery is one round per abort event; if the abort signature appears
again after a repair, escalate instead of looping.
"""

from __future__ import annotations

import json
import re
import shutil

ABORT_PATTERNS = (
    "初始化控制器失败",
    "控制器初始化结果为空",
    "Parameter 'info.AdbSerial'",
    'Parameter "info.AdbSerial"',
)
SERIAL_RE = re.compile(r"device=.*?（(127\.0\.0\.1:\d+)\)")
SERIAL_ANY_RE = re.compile(r"(127\.0\.0\.1:\d+)")


def detect(lines):
    """Return the index of the first abort-signature line, or None."""
    for i, line in enumerate(lines):
        if any(p in line for p in ABORT_PATTERNS):
            return i
    return None


def serial_from_log(lines):
    """Last known-good ADB serial mentioned by StartTask lines."""
    found = None
    for line in lines:
        if "op=StartTask" in line:
            m = SERIAL_RE.search(line) or SERIAL_ANY_RE.search(line)
            if m:
                found = m.group(1)
    return found


def repair_config(config_path, serial, apply=False):
    """Plan (or apply) writing ``serial`` into AdbDevice.AdbSerial.

    Returns a dict describing the outcome; writes only when
    ``apply`` is true and the current serial is empty/missing.
    """
    with open(config_path, encoding="utf-8") as f:
        cfg = json.load(f)
    device = cfg.get("AdbDevice") or {}
    current = device.get("AdbSerial") or ""
    if current:
        return {"status": "ok", "serial": current, "changed": False}
    if not serial:
        return {"status": "no_serial_known", "serial": "", "changed": False}
    if not apply:
        return {"status": "planned", "serial": serial, "changed": False}
    backup = config_path + ".bak-watchdog"
    shutil.copyfile(config_path, backup)
    device["AdbSerial"] = serial
    cfg["AdbDevice"] = device
    with open(config_path, "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)
    return {"status": "repaired", "serial": serial, "changed": True, "backup": backup}


if __name__ == "__main__":
    import argparse

    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--log", required=True, help="MFA log file to scan")
    ap.add_argument("--config", required=True, help="instance config JSON")
    ap.add_argument("--serial", default=None, help="override serial to write")
    ap.add_argument("--apply", action="store_true", help="write the repair (default: dry run)")
    args = ap.parse_args()

    lines = open(args.log, encoding="utf-8", errors="replace").read().splitlines()
    hit = detect(lines)
    print(f"abort_signature_line={hit}")
    if hit is None:
        print("no abort signature found; nothing to do")
        raise SystemExit(0)
    serial = args.serial or serial_from_log(lines)
    print(f"repair_serial={serial}")
    result = repair_config(args.config, serial, apply=args.apply)
    print(json.dumps(result, ensure_ascii=False))
