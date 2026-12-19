"""Read-only equipment-daily receipt (enhance segment / refine accounting).

The equipment chain can finish with no application-log record of how
many items the one-key enhance segment net-removed or whether the
refine click actually spent powder: node names and clicks are not
counts.  This action screenshots once per phase, OCRs only the narrow
receipt ROIs, and logs ``[EquipDailyReceipt]``.  It never clicks,
never toggles the enhance slider, never authorizes any consumption,
and never confirms a dismantle count (the segment net is recorded as
``segment_removed`` only).

Fail-open is total: screencap, OCR, parsing, summary and logging are
each inside a try, any failure is recorded or swallowed, and ``run``
always returns True, so a failed receipt cannot block, reroute or
relax the existing guards -- it only leaves the accounting
``unconfirmed``.  The pipeline receipt nodes likewise keep the full
original next table (original node first, fallbacks in original
order), so the chain keeps every exit it had without the hook.
"""

import json

from maa.agent.agent_server import AgentServer
from maa.context import Context
from maa.custom_action import CustomAction

from utils import mfaalog
from utils.equip_receipt import (enhance_segment_summary,
                                 parse_enhance_result, parse_equip_count,
                                 parse_material, parse_powder,
                                 parse_refine_button, refine_summary)

__all__ = ["EquipDailyReceipt"]

_NODES = {
    "count": ("Equip_Receipt_Count_Ocr", parse_equip_count),
    "result": ("Equip_Receipt_Result_Ocr", parse_enhance_result),
    "powder": ("Equip_Receipt_Powder_Ocr", parse_powder),
    "material": ("Equip_Receipt_Material_Ocr", parse_material),
    "button": ("Equip_Receipt_Button_Ocr", parse_refine_button),
}
_PHASES = {
    "count_pre": ("count",),
    "enhance_result": ("result",),
    "count_post": ("count",),
    "refine_pre": ("powder", "material", "button"),
    "refine_post": ("powder", "button"),
}
_STATE = {}


def _phase(argv):
    try:
        raw = getattr(argv, "custom_action_param", None)
        parsed = raw if isinstance(raw, dict) else json.loads(str(raw or "{}"))
        phase = parsed.get("phase") if isinstance(parsed, dict) else None
    except Exception:
        phase = None
    return phase if phase in _PHASES else "unknown"


def _tokens(reco):
    tokens = []
    for item in getattr(reco, "all_results", None) or []:
        box = getattr(item, "box", None)
        if box is not None and not isinstance(box, (list, tuple)):
            box = [getattr(box, "x", 0), getattr(box, "y", 0),
                   getattr(box, "w", 0), getattr(box, "h", 0)]
        tokens.append({"text": getattr(item, "text", "") or "",
                       "score": getattr(item, "score", 1.0),
                       "box": list(box) if box else []})
    return tokens


def _summary(phase, reads):
    try:
        if phase == "count_post":
            return enhance_segment_summary(
                (_STATE.get("count_pre") or {}).get("count"),
                (_STATE.get("enhance_result") or {}).get("result"),
                reads.get("count"))
        if phase == "refine_post":
            return refine_summary(_STATE.get("refine_pre"), reads)
    except Exception as exc:  # accounting only; never block the chain
        return {"status": "unconfirmed", "reason": type(exc).__name__}
    return None


@AgentServer.custom_action("EquipDailyReceipt")
class EquipDailyReceipt(CustomAction):
    def run(self, context: Context, argv: CustomAction.RunArg) -> bool:
        try:
            phase = _phase(argv)
            reads = {}
            try:
                image = context.tasker.controller.post_screencap().wait().get()
                if image is None:
                    raise RuntimeError("screencap_failed")
                for key in _PHASES.get(phase, ()):
                    node, parser = _NODES[key]
                    reco = context.run_recognition(node, image)
                    if key == "material" and reco:
                        # Digits come from the narrow ROI right of the
                        # powder icon; the wide ROI merged the icon into
                        # the digit box on 2026-12-17 ("30" read "430").
                        num = context.run_recognition(
                            "Equip_Receipt_Material_Num_Ocr", image)
                        reads[key] = parser(_tokens(reco),
                                            _tokens(num) if num else None)
                        continue
                    reads[key] = parser(_tokens(reco)) if reco else {
                        "status": "unconfirmed", "reason": "ocr_node_failed",
                        "raw": []}
            except Exception as exc:  # evidence only; never block the chain
                reads = {key: {"status": "unconfirmed",
                               "reason": type(exc).__name__, "raw": []}
                         for key in _PHASES.get(phase, ())}
            if phase in _PHASES:
                _STATE[phase] = reads
            summary = _summary(phase, reads)
            if phase == "refine_post":
                _STATE.clear()
            try:
                mfaalog.info(
                    f"[EquipDailyReceipt] phase={phase} "
                    f"reads={json.dumps(reads, ensure_ascii=False)} "
                    f"summary={json.dumps(summary, ensure_ascii=False)} "
                    f"source=screen_ocr accounting_only=true")
            except Exception:
                pass  # a logging failure must not fail the action
        except Exception:
            pass  # last resort: the receipt never blocks the chain
        return True
