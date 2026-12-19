"""Read-only Redemption tower key receipt.

The quick-battle chain can complete without any application-log record
of how many free keys were present, so a finished chain alone cannot
prove the key count.  This action screenshots once, OCRs only the
header key counter, and logs ``[TowerKeyReceipt]``.  It never clicks,
never changes the free-AP switch, never touches the bonus counter,
and always returns True so a failed read cannot block or reroute the
existing quick-battle guards.
"""

import json

from maa.agent.agent_server import AgentServer
from maa.context import Context
from maa.custom_action import CustomAction

from utils import mfaalog
from utils.tower_key import parse_tower_keys

_OCR_NODE = "Redemption_TowerKey_Ocr"
_PRE = None


def _phase(argv):
    raw = getattr(argv, "custom_action_param", None)
    try:
        parsed = raw if isinstance(raw, dict) else json.loads(str(raw or "{}"))
        phase = parsed.get("phase") if isinstance(parsed, dict) else None
    except (ValueError, TypeError):
        phase = None
    return phase if phase in ("pre", "post") else "unknown"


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


@AgentServer.custom_action("TowerKeyReceipt")
class TowerKeyReceipt(CustomAction):
    def run(self, context: Context, argv: CustomAction.RunArg) -> bool:
        global _PRE
        phase = _phase(argv)
        try:
            image = context.tasker.controller.post_screencap().wait().get()
            if image is None:
                raise RuntimeError("screencap_failed")
            reco = context.run_recognition(_OCR_NODE, image)
            if not reco:
                raise RuntimeError("ocr_node_failed")
            receipt = parse_tower_keys(_tokens(reco))
        except Exception as exc:  # evidence only; never block the chain
            receipt = {"status": "unconfirmed", "reason": type(exc).__name__,
                       "raw": [], "free_current": None, "free_cap": None,
                       "bonus": None}
        extra = ""
        if phase == "pre":
            _PRE = receipt if receipt["status"] == "confirmed" else None
        elif phase == "post" and _PRE is not None and receipt["status"] == "confirmed":
            extra = (f" pre_free={_PRE['free_current']}/{_PRE['free_cap']}"
                     f" delta_free={receipt['free_current'] - _PRE['free_current']}")
            if _PRE["bonus"] is not None and receipt["bonus"] is not None:
                extra += (f" pre_bonus={_PRE['bonus']}"
                          f" delta_bonus={receipt['bonus'] - _PRE['bonus']}")
            _PRE = None
        mfaalog.info(
            f"[TowerKeyReceipt] phase={phase} status={receipt['status']} "
            f"free_current={receipt['free_current']} free_cap={receipt['free_cap']} "
            f"bonus={receipt['bonus']} reason={receipt['reason']}{extra} "
            f"raw={json.dumps(receipt['raw'], ensure_ascii=False)} "
            f"source=header_ocr")
        return True
