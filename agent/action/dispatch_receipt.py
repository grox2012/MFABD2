"""Read-only pet-dispatch receipt (base/final currencies, per-patrol bubble).

The dispatch chain can finish with no application-log record of the
three-currency values, the bubble template score per scene, or a frame:
OCR/template nodes only carry focus text, and a bubble candidate that
does not hit is silent.  This action screenshots once per phase, saves
that frame, re-runs only the existing read/check recognitions on it
(``Context.run_recognition`` executes no action and no next, verified
in the installed maafw 5.12.2), and logs ``[DispatchReceipt]``.  It
never clicks, never inputs, and never authorizes any collection.

Fail-open is total, following tower_key_receipt / equip_daily_receipt:
screencap, frame save, each recognition, parsing and logging are each
inside a try, every failure is recorded as ``unconfirmed`` with its
reason in the receipt line (never silently swallowed), and ``run``
always returns True, so a failed receipt cannot block, reroute or
relax the existing guards.  The pipeline receipt nodes are plain
series nodes (the TowerKeyReceipt shape, not JumpBack): each keeps the
full original next table of the node it follows, with that node's
timeout and on_error, so the chain keeps every exit it had.
"""

import json
import pathlib
import re
import time

from maa.agent.agent_server import AgentServer
from maa.context import Context
from maa.custom_action import CustomAction

from utils import mfaalog

__all__ = ["DispatchReceipt"]

_CURRENCIES = (("diamond", "Diamond"), ("gold", "Gold"), ("elixir", "Elixir"))
# The only template nodes a bubble receipt may re-run: the five live
# scenes in each of the two patrol rounds (Training is retired).
_BUBBLE_NODES = frozenset(
    f"Dispatch_{kind}_{scene}"
    for kind in ("CheckBubble", "RecheckCheck")
    for scene in ("Territory", "Bar", "Restaurant", "Plaza", "House"))
_AMOUNT = re.compile(r"\d{1,3}(?:,\d{3})+|\d+")
_STATE = {}


def parse_amount(tokens):
    """One strict amount from OCR tokens; anything else is unconfirmed."""
    raw = [str(t.get("text", "")) for t in tokens or []]
    vals = [int(s.strip().replace(",", "")) for s in raw
            if _AMOUNT.fullmatch(s.strip())]
    if len(vals) == 1:
        return {"status": "confirmed", "value": vals[0], "raw": raw}
    return {"status": "unconfirmed", "value": None, "raw": raw,
            "reason": "no_amount" if not vals else "multiple_amounts"}


def bubble_summary(hit, scores, threshold):
    """Template outcome: hit is the framework verdict, best is evidence."""
    scores = [float(s) for s in scores or []]
    return {"status": "confirmed", "present": bool(hit),
            "best": max(scores) if scores else None,
            "threshold": threshold, "results": len(scores)}


def currency_delta(base, final):
    out = {}
    for key in final:
        b = (base.get(key) or {}).get("value")
        f = (final.get(key) or {}).get("value")
        out[key] = f - b if isinstance(b, int) and isinstance(f, int) else None
    return out


def _param(argv):
    try:
        raw = getattr(argv, "custom_action_param", None)
        parsed = raw if isinstance(raw, dict) else json.loads(str(raw or "{}"))
        return parsed if isinstance(parsed, dict) else {}
    except Exception:
        return {}


def _tokens(reco):
    # filtered_results already passed the node expected regex; fall back
    # to all_results so a miss still logs what OCR actually saw.
    items = (getattr(reco, "filtered_results", None)
             or getattr(reco, "all_results", None) or [])
    return [{"text": getattr(x, "text", "") or "",
             "score": getattr(x, "score", 0) or 0} for x in items]


def _save_frame(image, phase, scene):
    """PIL is the installed imaging library (no cv2 in the agent env);
    screencap arrays are BGR, as in recognition/binarymatch.py."""
    try:
        from PIL import Image
        out = (pathlib.Path(__file__).resolve().parents[2]
               / "debug" / "dispatch-receipts")
        out.mkdir(parents=True, exist_ok=True)
        name = f"{int(time.time() * 1000)}-{phase}-{scene or 'main'}.jpg"
        path = out / name
        Image.fromarray(image[..., ::-1]).save(path, quality=90)
        return str(path), None
    except Exception as exc:
        return None, type(exc).__name__


def _read_currencies(context, image, phase):
    prefix = "Dispatch_ReadBase_" if phase == "base" else "Dispatch_ReadFinal_"
    reads = {}
    for key, node in _CURRENCIES:
        try:
            reco = context.run_recognition(prefix + node, image)
            reads[key] = (parse_amount(_tokens(reco)) if reco is not None
                          else {"status": "unconfirmed", "value": None,
                                "raw": [], "reason": "reco_node_failed"})
        except Exception as exc:
            reads[key] = {"status": "unconfirmed", "value": None, "raw": [],
                          "reason": type(exc).__name__}
    return reads


def _read_bubble(context, image, param):
    node = param.get("reco_node")
    if node not in _BUBBLE_NODES:
        return {"status": "unconfirmed", "reason": "reco_node_not_allowed",
                "reco_node": node}
    try:
        threshold = float(param.get("threshold", 0.85))
    except (TypeError, ValueError):
        threshold = 0.85
    try:
        reco = context.run_recognition(node, image)
        if reco is None:
            return {"status": "unconfirmed", "reason": "reco_node_failed",
                    "reco_node": node, "threshold": threshold}
        scores = [getattr(x, "score", 0) or 0
                  for x in getattr(reco, "all_results", None) or []]
        summary = bubble_summary(getattr(reco, "hit", False), scores, threshold)
        summary["reco_node"] = node
        return summary
    except Exception as exc:
        return {"status": "unconfirmed", "reason": type(exc).__name__,
                "reco_node": node, "threshold": threshold}


@AgentServer.custom_action("DispatchReceipt")
class DispatchReceipt(CustomAction):
    def run(self, context: Context, argv: CustomAction.RunArg) -> bool:
        phase = scene = None
        data = {"status": "unconfirmed", "reason": "not_run"}
        frame = frame_reason = None
        try:
            param = _param(argv)
            phase = param.get("phase")
            scene = param.get("scene")
            if phase not in ("base", "final", "bubble"):
                data = {"status": "unconfirmed", "reason": "unknown_phase"}
            else:
                image = context.tasker.controller.post_screencap().wait().get()
                if image is None:
                    raise RuntimeError("screencap_failed")
                frame, frame_reason = _save_frame(image, phase, scene)
                if phase == "bubble":
                    data = {"bubble": _read_bubble(context, image, param)}
                else:
                    reads = _read_currencies(context, image, phase)
                    data = {"reads": reads}
                    if phase == "base":
                        _STATE["base"] = reads
                    else:
                        data["delta"] = currency_delta(_STATE.get("base", {}),
                                                       reads)
                        if "base" not in _STATE:
                            data["delta_reason"] = "no_base_in_this_agent_run"
                        _STATE.clear()
        except Exception as exc:  # evidence only; never block the chain
            data = {"status": "unconfirmed", "reason": type(exc).__name__}
        # 2026-12-17: the base line reached the app log missing one
        # closing brace; it is the only receipt whose JSON ends in
        # "}}}", and the Record log layer collapses that. A trailing
        # scalar keeps every receipt parseable without moving any key.
        if isinstance(data, dict):
            data["phase"] = phase
        try:
            mfaalog.info(
                f"[DispatchReceipt] phase={phase} scene={scene} "
                f"frame={frame} frame_reason={frame_reason} "
                f"data={json.dumps(data, ensure_ascii=False)} "
                f"source=screen_recognition accounting_only=true")
        except Exception:
            pass  # a logging failure must not fail the action
        return True
