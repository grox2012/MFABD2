"""Offline sell-list cooking-receipt replay with a synthetic OCR fixture.

Geometry mirrors an observed 1280px-wide sell-list frame (category titles,
four recipe cards, one premium label OCR-glued to a stray CJK glyph), but
every quantity below is invented for this test. Maa/logging/i18n are stubbed;
the item-name and recognition logic under test are the real modules.
"""
import json
import os
import pathlib
import sys
import types


def _agent_dir():
    override = os.environ.get("MFABD2_AGENT_DIR")
    if override:
        return pathlib.Path(override)
    here = pathlib.Path(__file__).resolve()
    for parent in here.parents:
        for candidate in (parent / "agent", parent / "assets" / "agent", parent):
            if (candidate / "utils" / "ocr_item_name.py").is_file():
                return candidate
    raise RuntimeError("agent directory not found; set MFABD2_AGENT_DIR")


sys.path.insert(0, str(_agent_dir()))

maa = types.ModuleType("maa"); maa.__path__ = []
agent = types.ModuleType("maa.agent"); agent.__path__ = []
server = types.ModuleType("maa.agent.agent_server")


class AgentServer:
    @staticmethod
    def custom_recognition(name):
        return lambda cls: cls


server.AgentServer = AgentServer
cr = types.ModuleType("maa.custom_recognition")


class CustomRecognition:
    class AnalyzeResult:
        def __init__(self, box=None, detail=None):
            self.box, self.detail = box, detail


cr.CustomRecognition = CustomRecognition
sys.modules.update({"maa": maa, "maa.agent": agent,
                    "maa.agent.agent_server": server, "maa.custom_recognition": cr})

# Skip eager plugin registration; import the real submodules below.
for package in ("utils", "recognition"):
    module = types.ModuleType(package)
    module.__path__ = [str(_agent_dir() / package)]
    sys.modules[package] = module
utils = sys.modules["utils"]
mfaalog = types.SimpleNamespace(info=lambda *a: None, warning=lambda *a: None,
                                error=lambda *a: None, debug=lambda *a: None)
utils.mfaalog = mfaalog
sys.modules["utils.mfaalog"] = mfaalog
name_i18n = types.ModuleType("utils.name_i18n"); name_i18n.canon = lambda s: s
sys.modules["utils.name_i18n"] = name_i18n

from recognition.ocr_score import OCRItemName  # noqa: E402
from utils.ocr_item_name import (has_unconfirmed_item_name, is_badge_glyph,
                               is_category_label, is_premium_label,
                               reread_missing_quantities)  # noqa: E402


class Result:
    def __init__(self, items):
        self.filtered_results = items; self.reco_id = 424242; self.hit = True


class Ctx:
    def __init__(self, items):
        self.items = items
        self.tasker = types.SimpleNamespace(stopping=False)

    def get_node_data(self, node):
        return {"recognition": "OCR"}

    def run_recognition(self, node, image, override=None):
        # Local rereads (only_rec) return nothing: no invented recovery.
        if override and any(v.get("only_rec") for v in override.values()
                            if isinstance(v, dict)):
            return types.SimpleNamespace(filtered_results=[])
        return Result(self.items)


class Img:
    shape = (720, 1280, 3)


def run(items, target="鸡肉卷"):
    argv = types.SimpleNamespace(
        custom_recognition_param={"node": "Agt_<Sell_Item>_Ocr", "item_name": target},
        image=Img())
    return OCRItemName().analyze(Ctx(items), argv)


def token(box, text, score=0.999):
    return {"box": box, "score": score, "text": text}


# Synthetic frame: food category holds exactly four recipe cards and no
# 鸡肉卷; the only noise is the sushi card premium label read as "83%套".
# 烤蜂蜜苹果 quantity token sits 26px left of the name (dropped-digit
# geometry) and must stay unconfirmed; the other quantities are invented
# values inside the calibrated band.
ITEMS = [
    token([392, 107, 50, 22], "食物"),
    token([392, 134, 57, 18], "+115%", 0.953),
    token([476, 136, 84, 18], "烤蜂蜜苹果"),
    token([425, 189, 25, 15], "123"),
    token([655, 133, 44, 19], "94%"),
    token([742, 134, 53, 22], "蘑菇汤"),
    token([715, 188, 13, 18], "7"),
    token([922, 135, 44, 15], "↓83%", 0.877),
    token([1007, 135, 101, 20], "炸三文鱼便当"),
    token([959, 188, 33, 19], "321"),
    token([392, 222, 71, 17], "83%套", 0.765),
    token([477, 223, 116, 20], "三文鱼芥末寿司", 0.998),
    token([425, 273, 38, 23], "456"),
    token([392, 324, 81, 21], "料理食材"),
]


def main():
    r = run(ITEMS)
    assert r.box is None and r.detail["candidate_count"] == 0, "target must not be invented"
    assert r.detail["unconfirmed_names"] == [], r.detail["unconfirmed_names"]
    assert not has_unconfirmed_item_name({"detail": [r.detail]})
    rec = r.detail["sell_receipt"]
    assert rec["source_reco_id"] == 424242
    got = {x["name"]: x["quantity"] for x in rec["recipes"]}
    assert got == {"烤蜂蜜苹果": "unconfirmed", "蘑菇汤": 7,
                   "炸三文鱼便当": 321, "三文鱼芥末寿司": 456}, got
    assert [x["raw"] for x in rec["ignored_premium_labels"]] == ["83%套"]

    # Guard 1: premium noise with no confirmed card name stays unconfirmed.
    r2 = run([token([392, 222, 71, 17], "83%套", 0.765),
              token([742, 350, 37, 22], "兽肉")])
    assert r2.detail["unconfirmed_names"] and has_unconfirmed_item_name(r2.detail)

    # Guard 2: two-plus CJK, a catalog single name, or overlap is never a label.
    confirmed = [{"confirmed": True, "name": "三文鱼芥末寿司", "box": [477, 223, 116, 20]}]
    assert not is_premium_label({"text": "83%鸡肉卷", "box": [392, 222, 71, 17]}, confirmed)
    assert not is_premium_label({"text": "83%米", "box": [392, 222, 71, 17]}, confirmed)
    assert not is_premium_label({"text": "83%套", "box": [392, 222, 120, 17]}, confirmed)

    # Guard 3: a real target card is still found, missing quantity unconfirmed.
    r3 = run([token([392, 134, 57, 18], "+120%", 0.95),
              token([476, 136, 54, 20], "鸡肉卷")])
    assert r3.box == [476, 136, 54, 20] and r3.detail["candidate_count"] == 1
    assert r3.detail["sell_receipt"]["recipes"][0]["quantity"] == "unconfirmed"

    # Guard 4: an unknown item-like name still blocks the absent judgement.
    r4 = run(ITEMS + [token([742, 223, 80, 20], "未知料理甲", 0.99)])
    assert r4.detail["unconfirmed_names"] and has_unconfirmed_item_name(r4.detail)

    # Category labels: exact set only, main bullets and live geometric
    # prefixes both accepted; a decorated item name is not a heading.
    assert is_category_label("◆食物") and is_category_label("•食物")
    assert is_category_label("★料理食材") and not is_category_label("◆鸡肉卷")
    assert not is_category_label("茶")

    # Badge glyph: every geometric/score/catalog guard has to hold.
    card=[{"confirmed":True,"name":"烤蜂蜜苹果","box":[477,223,84,20]}]
    pct=[token([392,222,42,17],"◆87%",0.9)]
    badge={"raw":"关","box":[448,224,14,12],"score":0.382,"confirmed":False}
    assert is_badge_glyph(badge,card,pct,aliases={"米":"米"})
    assert not is_badge_glyph({**badge,"score":0.9},card,pct,aliases={})
    assert not is_badge_glyph({**badge,"raw":"米"},card,pct,aliases={"米":"米"})
    assert not is_badge_glyph(badge,card,[],aliases={})
    assert not is_badge_glyph(badge,[],pct,aliases={})

    # Quantity reread: a crop token inside the original band recovers the
    # receipt; a stray token outside it does not. Neither authorizes sale.
    entry={"confirmed":True,"name":"鸡肉卷","box":[476,136,54,20],"score":0.99}
    row={"name":"鸡肉卷","quantity":"unconfirmed","box":[476,136,54,20],"score":0.99}
    class CropCtx:
        tasker=types.SimpleNamespace(stopping=False)
        def __init__(self,items): self.items=items
        def run_recognition(self,node,image,override=None):
            return types.SimpleNamespace(filtered_results=self.items)
    got2=reread_missing_quantities(CropCtx([token([430,188,32,18],"42")]),"n",Img(),[entry],[row],[],recipes={"鸡肉卷"})
    assert got2[0]["quantity"]==42 and got2[0]["quantity_source"]=="crop_reread",got2
    got3=reread_missing_quantities(CropCtx([token([476,188,32,18],"42")]),"n",Img(),[entry],[row],[],recipes={"鸡肉卷"})
    assert got3[0]["quantity"]=="unconfirmed",got3

    print("PASS", json.dumps({"recipes": got,
                              "ignored": rec["ignored_premium_labels"]},
                             ensure_ascii=False))


if __name__ == "__main__":
    main()
