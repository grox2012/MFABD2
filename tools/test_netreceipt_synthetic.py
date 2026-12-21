"""Offline tests: purchase gold receipt + cooking craft receipt (log only).

All gold balances and quantities are synthetic fixture values invented for
this test; they are not account, inventory, or observed run data.
"""
import importlib.util, pathlib, sys, types
from unittest.mock import patch

_HERE = pathlib.Path(__file__).resolve().parent
BASE = next(p for p in (_HERE, _HERE.parent, _HERE / "candidate")
            if (p / "agent/action/gold_verify.py").exists())
LOGS = []

# --- stubs: Maa framework + utils only; candidate logic is real ---
maa = types.ModuleType("maa"); maa.__path__ = []
agent = types.ModuleType("maa.agent"); agent.__path__ = []
server = types.ModuleType("maa.agent.agent_server")
class AgentServer:
    @staticmethod
    def custom_recognition(name): return lambda cls: cls
    @staticmethod
    def custom_action(name): return lambda cls: cls
server.AgentServer = AgentServer
cr = types.ModuleType("maa.custom_recognition")
class CustomRecognition:
    class AnalyzeResult:
        def __init__(self, box=None, detail=None): self.box, self.detail = box, detail
    AnalyzeArg = object
cr.CustomRecognition = CustomRecognition
ca = types.ModuleType("maa.custom_action")
class CustomAction:
    RunArg = object
ca.CustomAction = CustomAction
ctxmod = types.ModuleType("maa.context"); ctxmod.Context = object
sys.modules.update({"maa": maa, "maa.agent": agent, "maa.agent.agent_server": server,
                    "maa.custom_recognition": cr, "maa.custom_action": ca, "maa.context": ctxmod})

utils = types.ModuleType("utils"); utils.__path__ = []
mfaalog = types.SimpleNamespace(
    info=lambda m: LOGS.append(("info", str(m))),
    warning=lambda m: LOGS.append(("warning", str(m))),
    error=lambda m: LOGS.append(("error", str(m))),
    debug=lambda m: LOGS.append(("debug", str(m))))
utils.mfaalog = mfaalog
store = types.ModuleType("utils.arbitrage_store")
store.market_day = lambda: "2000-01-01"
store.get_purchase_alignments = lambda: {}
store.invalidate_purchase_alignments = lambda t: True
store.save_cooking_stock_observation = lambda r: True
store.get_inventory_items = lambda: {}
store.invalidate_inventory_quantities = lambda names, why: True
store.utc_now = lambda: "2000-01-01T00:00:00Z"
utils.arbitrage_store = store
sync = types.ModuleType("utils.account_sync"); sync.sync_from_context = lambda c, where=None: True
lists = types.ModuleType("utils.arbitrage_purchase_lists")
lists.DATA_NODE = "data"; lists.PREPARE_NODE = "prep"
lists.load_purchase_catalog = lambda: {}
lists.resolve_purchase_table = lambda *a: ({}, {})
lists.changed_cartridges = lambda *a: set()
lists.put_purchase_run = lambda *a: None
lists.get_purchase_run = lambda tid: {}
lists.clear_purchase_run = lambda tid: None
lists.node_enabled = lambda c, n: True
i18n = types.ModuleType("utils.name_i18n"); i18n.canon = lambda s: s
sys.modules.update({"utils": utils, "utils.mfaalog": mfaalog, "utils.arbitrage_store": store,
                    "utils.account_sync": sync, "utils.arbitrage_purchase_lists": lists,
                    "utils.name_i18n": i18n})
pkg = types.ModuleType("action"); pkg.__path__ = []; sys.modules["action"] = pkg

def load(name):
    spec = importlib.util.spec_from_file_location(f"action.{name}", BASE / "agent/action" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec); sys.modules[f"action.{name}"] = mod
    spec.loader.exec_module(mod); return mod

gv = load("gold_verify"); bl = load("arbitrage_buy_list"); ck = load("cooking_stock")

class Img:
    size = 100
    shape = (720, 1280, 3)

def reco(texts, hit=True):
    items = [types.SimpleNamespace(text=t, box=[0, 0, 10 + len(t) * 8, 20]) for t in texts]
    return types.SimpleNamespace(hit=hit, reco_id=1, all_results=items, filtered_results=items)

class GoldCtx:
    def __init__(self, gold): self.gold = gold
    def run_recognition(self, node, image, override=None): return reco([str(self.gold)])

def verdict(node_name, before, after, direction="decrease", expected=None):
    gv._BASELINE = {"gold": before}
    p = {"node": "Agt_BuyQuantity_Gold_Ocr", "direction": direction}
    if expected is not None: p["expected_delta"] = expected
    argv = types.SimpleNamespace(custom_recognition_param=p, image=Img(), node_name=node_name)
    return gv.GoldVerdictRecognition().analyze(GoldCtx(after), argv)

def receipt_lines(tag): return [m for _, m in LOGS if tag in m]

# 1. Favorite one-click: exact gold difference, hit/detail unchanged, once only
gv.clear_purchase_receipt(); LOGS.clear()
r = verdict("Arbitrage_Favorit_Buy_GlodConfirm", 1000000, 750000)
assert r.detail == {"before": 1000000, "after": 750000, "delta": -250000, "direction": "decrease"}
r2 = verdict("Arbitrage_Favorit_Buy_GlodConfirm", 1000000, 700000)  # repeat eval, same baseline
assert r2 is not None and len(receipt_lines("[PurchaseReceipt]")) == 1
assert "spent=250000" in receipt_lines("[PurchaseReceipt]")[0]
assert gv.take_purchase_receipt()["spent"] == 250000 and gv.take_purchase_receipt() is None

# 2. Precise replenish buy (repeat-called) and sell side never mint this receipt
LOGS.clear()
assert verdict("Arbitrage_Sell_Item_Selling", 1000000, 990000, expected=-10000) is not None
assert verdict("Arbitrage_Sell_Item_AmountConfirmed", 1000000, 1100000, "increase", 100000) is not None
assert receipt_lines("[PurchaseReceipt]") == [] and gv.take_purchase_receipt() is None

# 3. No decrease -> no hit (guard unchanged), BuyComplete says unconfirmed, never 0
LOGS.clear()
assert verdict("Arbitrage_Favorit_Buy_GlodConfirm", 1000000, 1000000) is None
argv = types.SimpleNamespace(task_detail=types.SimpleNamespace(task_id=7))
assert bl.ArbitrageBuyComplete().run(types.SimpleNamespace(), argv) is True
lines = receipt_lines("[PurchaseReceipt]")
assert len(lines) == 1 and "status=unconfirmed" in lines[0] and "spent=unconfirmed" in lines[0]

# 4. Confirmed round: BuyComplete adds no second/unconfirmed line
LOGS.clear(); verdict("Arbitrage_Favorit_Buy_GlodConfirm", 500000, 400000)
assert bl.ArbitrageBuyComplete().run(types.SimpleNamespace(), argv) is True
lines = receipt_lines("[PurchaseReceipt]")
assert len(lines) == 1 and "spent=100000" in lines[0]

# An aborted purchase can skip GoldClear. Even the list-error fallback starts fresh.
with patch.object(bl, "sync_from_context", return_value=False):
    assert bl.ArbitrageBuyListPrepare().run(None, argv) is False
assert gv.get_baseline() is None
confirm = types.SimpleNamespace(node_name="Arbitrage_Favorit_Buy_GlodConfirm", image=Img(),
                                custom_recognition_param={"direction": "decrease"})
with patch.object(gv, "_read_gold", side_effect=[500, 400, 0]) as read:
    assert gv.GoldSnapshot().run(None, argv)
    assert gv.GoldVerdictRecognition().analyze(None, confirm) is not None
    assert gv.GoldSnapshot().run(None, argv)
    assert read.call_count == 2 and gv.get_baseline() == 500
    assert gv.GoldClear().run(None, argv)
    assert gv.get_baseline() is None and gv.take_purchase_receipt()["spent"] == 100
    assert gv.GoldSnapshot().run(None, argv)
    assert gv.get_baseline() == 0 and read.call_count == 3

# --- cooking ---
SCAN = {"page_node": "page", "recipe_node": "name", "quantity_node": "qty",
        "template_node": "tpl", "material_nodes": [], "presence_nodes": []}
class CookCtx:
    def __init__(self, name=("烤蜂蜜苹果",), qty=("1,234个",), page=True, boom=False):
        self.name, self.qty, self.page, self.boom = name, qty, page, boom
        self.order = []
        cap = types.SimpleNamespace(wait=lambda: types.SimpleNamespace(get=lambda: Img()))
        self.tasker = types.SimpleNamespace(
            controller=types.SimpleNamespace(post_screencap=lambda: cap), stopping=False)
    def run_recognition(self, node, image, override=None):
        self.order.append(node)
        if self.boom: raise RuntimeError("ocr down")
        if node == "page": return reco([], hit=self.page)
        if node == "name": return reco(list(self.name))
        if node == "qty": return reco(list(self.qty))
        return reco([], hit=False)
    def get_node_object(self, node):
        if node == "snapshot":
            return types.SimpleNamespace(action=types.SimpleNamespace(
                param=types.SimpleNamespace(custom_action_param=SCAN)))
        return types.SimpleNamespace(attach={"templates": {}})
    def run_action(self, node, box=None):
        self.order.append("CLICK"); return types.SimpleNamespace(success=True)

assert ck._read_craft_receipt(CookCtx(), SCAN, Img())["quantity"] == 1234
assert ck._read_craft_receipt(CookCtx(qty=("1234个", "123个")), SCAN, Img())["quantity"] is None
assert ck._read_craft_receipt(CookCtx(qty=()), SCAN, Img())["quantity"] is None
assert ck._read_craft_receipt(CookCtx(page=False), SCAN, Img())["recipe"] is None
assert ck._read_craft_receipt(CookCtx(name=("烤蜂蜜苹果", "蘑菇汤")), SCAN, Img())["recipe"] is None
assert ck._read_craft_receipt(CookCtx(qty=("0个",)), SCAN, Img())["quantity"] is None

# 5. Pre + post: two commits sum; no pending -> silence; unreadable -> unconfirmed total
LOGS.clear(); ck._PENDING_CRAFTS.clear()
for q in (1234, 10):
    ck._log_pre_craft_receipt(7, {"recipe": "烤蜂蜜苹果", "quantity": q,
                                  "raw_quantity": [f"{q}个"], "errors": []}, True)
ck._log_post_craft_receipt(7, {"recipe": "烤蜂蜜苹果"})
assert any("phase=post_shortage" in m and "quantity=1244" in m and "commits=2" in m
           for m in receipt_lines("[CookingCraftReceipt]"))
n = len(LOGS); ck._log_post_craft_receipt(7, {"recipe": "烤蜂蜜苹果"}); assert len(LOGS) == n
ck._log_pre_craft_receipt(7, {"recipe": "三文鱼芥末寿司", "quantity": None,
                              "raw_quantity": [], "errors": ["quantity_unreadable"]}, True)
ck._log_post_craft_receipt(7, {"recipe": "三文鱼芥末寿司"})
assert any("phase=post_shortage" in m and "quantity=unconfirmed" in m
           for m in receipt_lines("[CookingCraftReceipt]"))
# failed click: explicit unconfirmed, nothing pending
ck._log_pre_craft_receipt(7, {"recipe": "蘑菇汤", "quantity": 5, "raw_quantity": ["5个"], "errors": []}, False)
assert not ck._PENDING_CRAFTS.get(7)

# 6. Boundary integration: receipt read BEFORE click; OCR failure never blocks click
def boundary(ctx):
    argv = types.SimpleNamespace(
        custom_action_param={"mode": "commit", "snapshot_node": "snapshot", "click_node": "click"},
        task_detail=types.SimpleNamespace(task_id=9), box=(0, 0, 1, 1))
    return ck.CookingInventoryBoundary().run(ctx, argv)

LOGS.clear(); ck._PENDING_CRAFTS.clear()
c = CookCtx(); assert boundary(c) is True
assert c.order.index("qty") < c.order.index("CLICK"), c.order
assert any("phase=pre_commit" in m and "quantity=1234" in m and "status=pending" in m
           for m in receipt_lines("[CookingCraftReceipt]"))
c2 = CookCtx(boom=True); assert boundary(c2) is True and "CLICK" in c2.order
assert any("status=unconfirmed" in m for m in receipt_lines("[CookingCraftReceipt]"))

print("PASS")
for lvl, m in LOGS: print(lvl, m)
