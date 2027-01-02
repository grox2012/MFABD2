#!/usr/bin/env python3
"""BD2 活动页右列表底检（2026-12-17 运行单第31步口径，离线写、明晚首验）。

协议（不发明新判据）：左列滑到底清点当晚全部页签；每页右列表独立下滑至底
+ 同量级重复一档，滑后与重复之间不点按钮；判据 = 两次 ledger 真实滑动
（当帧量测、begin!=end、上滑 >=180 设备 px）且行数/行文/行界不变，MAD 只
记账，出新行继续下滑，灰区记不确定，缺重复帧 = 未核销。页内先底检再领取，
领取后排序变化回顶重做该页。免费可领才领；付费/钻/现金/券/兑换/购买等级不点。

通道复用：night_emu.py 双落盘（intent ledger + before/after 帧 + 字节校验，
含 instance1 租约检查）；OCR 复用 night-20261210/ocrvenv 的 RapidOCR。
坐标纪律：一切点击/滑动坐标由当帧 OCR 框或像素量测算出并写进 ledger 的
coordinate_source，历史坐标不跨帧沿用（区域先验只用来圈定搜索范围，
落点必须当帧量到，量不到就 fail-closed 停下留帧点名）。

模式：
  analyze <frame>            离线判读一帧（页签/右列表行/全部领取态/滑动落点）
  compare <a> <b>            离线判重两帧（行文集/行界/MAD）
  page  --out DIR --name N   当前已打开页：右列表滑到底+重复一档（可选领取后回顶重做）
  all   --out DIR            左列逐档下滑，逐个未见页签点开做 page，直到左列重复
                             两档判到底；状态落 state.json，中断可 --resume
领取默认关：--claim-free 才领，且只点当帧量到的亮态「全部领取」；
页面出现付费词、格子页可领态判不清、领取后弹窗认不出，一律停下等控制者。
退出码：0 完成且核销 / 3 fail-closed 停下（report 点名）/ 2 用法或通道错。
"""
import argparse, hashlib, json, os, pathlib, re, subprocess, sys, time

WS = pathlib.Path.home() / "workspace/mfabd2-install"
FRAME_W, FRAME_H = 1920, 1080
MIN_SWIPE_PX = 180          # 协议：上滑 >=180 设备 px
SWIPE_PX = 200              # 一档滑动量（同量级重复用同一量）
SWIPE_MS = 600
MAX_RIGHT_SWIPES = 24
MAX_LEFT_SWIPES = 16        # 2027-01-01 复核：页签总数在涨（12-31 22 页→01-01 23 页），
                            # 每档约推进 1 行页签，10 档余量不足以覆盖页签再翻倍的赛季；
                            # 16 档仍是有界 fail-closed（到底判据见 left_tabs_same）。
OCR_MIN = 0.85              # 低于此的 token 只记账、不进判据
MAD_SAME = 1.5              # MAD 只记账；此值只用于灰区提示，不作到底判据
MAD_LEFT_SAME = 2.0         # 左列到底判据的像素门：实测移动中 mad_left>=21.9、
                            # 到底后 <=0.82（12-31/01-01 两日 left_chain），2.0 两侧均有数倍余量
PAID_WORDS = ["购买", "钻石", "现金", "兑换券", "付费", "等级购买", "充值", "￥", "$"]
# 搜索先验（只圈范围，不作落点）：右列表 x>=900，页脚按钮 y>=760，左列 x<500
RIGHT_X0, FOOTER_Y, LEFT_X1 = 900, 760, 500

_ocr = None
def ocr_engine():
    global _ocr
    if _ocr is None:
        from rapidocr_onnxruntime import RapidOCR
        _ocr = RapidOCR()
    return _ocr

def load(frame):
    from PIL import Image
    import numpy as np
    img = Image.open(frame).convert("RGB")
    if img.size != (FRAME_W, FRAME_H):
        raise ValueError(f"frame size {img.size} != {(FRAME_W, FRAME_H)}: {frame}")
    return np.asarray(img).astype(int)

def ocr_tokens(frame):
    r, _ = ocr_engine()(str(frame))
    out = []
    for box, txt, s in r or []:
        xs = [q[0] for q in box]; ys = [q[1] for q in box]
        out.append({"text": txt.strip(), "score": round(float(s), 3),
                    "bbox": [round(min(xs)), round(min(ys)), round(max(xs)), round(max(ys))]})
    return sorted(out, key=lambda t: (t["bbox"][1], t["bbox"][0]))

def cx(t): return (t["bbox"][0] + t["bbox"][2]) // 2
def cy(t): return (t["bbox"][1] + t["bbox"][3]) // 2

# ---------- 像素量测 ----------
def card_runs(a):
    """右列表浅色行卡的 y 段（低饱和亮区在行文区占宽 >75%）。格子页常为空，属正常。"""
    lum = a.mean(axis=2); sat = a.max(axis=2) - a.min(axis=2)
    card = (lum > 110) & (sat < 45)
    prof = card[:, 1150:1550].mean(axis=1)
    runs, s = [], None
    for y in range(FRAME_H):
        v = prof[y] > 0.75
        if v and s is None: s = y
        if not v and s is not None:
            if y - s > 60: runs.append([s, y - 1])
            s = None
    return [r for r in runs if r[1] < FOOTER_Y + 40]

def mean_rgb(a, x0, x1, y0, y1):
    sub = a[max(0, y0):y1, max(0, x0):x1].reshape(-1, 3)
    return [round(float(v), 1) for v in sub.mean(axis=0)] if len(sub) else None

def crop_hash(a, x0, y0, x1, y1, n=16):
    """页签卡身份：内缩后降采样灰度哈希（选中金边在边缘，内缩避开）。"""
    import numpy as np
    c = a[y0 + 10:y1 - 10, x0 + 10:x1 - 10].mean(axis=2)
    if c.size == 0: return None
    ys = np.linspace(0, c.shape[0] - 1, n).astype(int)
    xs = np.linspace(0, c.shape[1] - 1, n).astype(int)
    small = c[np.ix_(ys, xs)]
    bits = (small > small.mean()).flatten()
    return "".join("1" if b else "0" for b in bits)

def hash_dist(h1, h2):
    return sum(1 for x, y in zip(h1 or "", h2 or "") if x != y) if h1 and h2 else 999

def mad(a, b, x0, x1, y0=0, y1=FRAME_H):
    import numpy as np
    return round(float(np.abs(a[y0:y1, x0:x1] - b[y0:y1, x0:x1]).mean()), 3)

# ---------- 帧判读 ----------
PROGRESS = re.compile(r"(\d[\d,]*)\s*[/\uFF0F]\s*(\d[\d,]*)\s*$")  # OCR偶出全角／(2026-12-23 page12 2／2,5／5被漏行致零重叠假停)
TAB_D = re.compile(r"^D-?\d+")

def analyze(frame, tokens=None):
    a = load(frame)
    toks = tokens if tokens is not None else ocr_tokens(frame)
    good = [t for t in toks if t["score"] >= OCR_MIN]
    res = {"frame": str(frame),
           "sha256": hashlib.sha256(pathlib.Path(frame).read_bytes()).hexdigest(),
           "tokens_low_score": [t for t in toks if t["score"] < OCR_MIN],
           "problems": []}
    # 活动页锚：左上「活动」（OCR 偶读成「紫活动」，故认子串+位置）
    res["activity_anchor"] = [t for t in toks if "活动" in t["text"]
                              and t["bbox"][0] < 500 and t["bbox"][1] < 130]
    if not res["activity_anchor"]:
        res["problems"].append("no_activity_anchor: 不是活动页或有弹窗，停下留帧")
    # 左列页签（2026-12-17 夜首验订正）：认名称 token 本身，不认 D-xx、不量非暗区。
    # 首验实证两坑：①非选中卡被压暗，横幅成第一个亮段，落点 x~589 点在横幅上、
    # 页面不切换却被判绿（page03-07 全是 page01 底态）；②登录加成/活动兑换所无
    # D token，D 锚定直接漏页。名称 token x0 恒 195-202、OCR 0.98+，点名称中心
    # 必在卡内；D token 只作标签。页签身份不再认卡面哈希（同卡选中/压暗距离
    # 25-66 > 阈值24，首验 page01/02、09/10、11/12 重复），改认打开后内容。
    tabs = []
    dtoks = [t for t in good if t["bbox"][0] < 260 and TAB_D.match(t["text"]) and t["bbox"][1] > 130]
    for t in good:
        if not (180 <= t["bbox"][0] <= 230 and t["bbox"][1] > 150 and len(t["text"]) >= 3
                and not TAB_D.match(t["text"])):
            continue
        y1 = t["bbox"][3] + 8; y0 = y1 - 130
        x0 = t["bbox"][0] - 8; x1 = x0 + 252
        d = [u["text"] for u in dtoks if y0 - 10 <= cy(u) <= t["bbox"][1]]
        tabs.append({"d": d[-1] if d else "", "names": [t["text"]],
                     "bbox": [x0, y0, x1, y1], "click": [cx(t), cy(t)],
                     "name_bbox": t["bbox"], "name_score": t["score"],
                     "hash": crop_hash(a, x0, max(y0,0), x1, y1),
                     "fully_visible": y1 < FRAME_H - 10})
    tabs.sort(key=lambda t: t["bbox"][1])
    # 同一卡可能出两个名称形 token（重叠 y）：留分数高者
    dedup = []
    for t in tabs:
        if dedup and abs(t["bbox"][1] - dedup[-1]["bbox"][1]) < 50:
            if t["name_score"] > dedup[-1]["name_score"]: dedup[-1] = t
        else: dedup.append(t)
    res["tabs"] = dedup
    # 右列表：页脚以上的右区 token
    right = [t for t in good if cx(t) >= RIGHT_X0 and cy(t) < FOOTER_Y and cy(t) > 130]
    res["right_tokens"] = right
    res["content_id"] = sorted({re.sub(r"\s+","",t["text"]) for t in good if cx(t) >= 460 and cy(t) > 130 and t["text"] != "全部领取"})
    res["card_runs"] = card_runs(a)
    rows = []
    for t in right:
        m = PROGRESS.search(_digit_norm(t["text"]))
        if not m: continue
        cur, tot = (int(m.group(i).replace(",", "")) for i in (1, 2))
        # 行卡底色：标题行右侧空卡面。12-17 实测已领灰≈131、白卡>200
        rgb = mean_rgb(a, 1320, 1500, cy(t) - 8, cy(t) + 8)
        lum = sum(rgb) / 3 if rgb else None
        desc = [u["text"] for u in right if u is not t and 10 < cy(u) - cy(t) < 70
                and abs(u["bbox"][0] - t["bbox"][0]) < 60]
        if lum is None: status = "unconfirmed"
        elif lum < 165: status = "已领"
        elif lum > 185: status = "可领" if cur >= tot else "未完成"
        else: status = "unconfirmed"   # 灰区记不确定
        rows.append({"title": t["text"], "desc": desc[:1], "cur": cur, "tot": tot,
                     "status": status, "card_rgb": rgb, "bbox": t["bbox"]})
    res["rows"] = rows
    # 格子/登录页逐项：签到成功=已签；第N天光靠 OCR 分不清可领/未到，记 unconfirmed 不猜
    grid = []
    for t in right:
        if t["text"] == "签到成功": grid.append({"item": t["text"], "status": "已签", "bbox": t["bbox"]})
        elif re.fullmatch(r"第\d+天", t["text"]):
            grid.append({"item": t["text"], "status": "unconfirmed_可领或未到", "bbox": t["bbox"]})
    res["grid_items"] = grid
    res["paid_words"] = sorted({w for w in PAID_WORDS for t in good if w in t["text"] and cx(t) >= 460})
    # 全部领取：OCR 框定位，蓝像素扩出按钮框，均值判亮/禁用（12-17：禁用≈(73,89,138)，亮≈(125,151,231)）
    btn = None
    for t in good:
        if t["text"] == "全部领取" and cx(t) >= RIGHT_X0:
            import numpy as np
            y0, y1 = max(0, cy(t) - 60), min(FRAME_H, cy(t) + 60)
            x0, x1 = max(0, cx(t) - 220), min(FRAME_W, cx(t) + 220)
            sub = a[y0:y1, x0:x1]
            blue = (sub[:, :, 2] > 100) & (sub[:, :, 2] - sub[:, :, 0] > 40)
            ys, xs = np.where(blue)
            if len(ys) > 500:
                bx0, bx1 = x0 + int(xs.min()), x0 + int(xs.max())
                by0, by1 = y0 + int(ys.min()), y0 + int(ys.max())
                rgb = mean_rgb(a, bx0, bx1, by0, by1)
                state = "亮_可领" if rgb[2] >= 185 else ("禁用" if rgb[2] <= 160 else "unconfirmed")
                btn = {"bbox": [bx0, by0, bx1, by1], "click": [(bx0 + bx1) // 2, (by0 + by1) // 2],
                       "mean_rgb": rgb, "state": state, "ocr": t}
            else:
                res["problems"].append("claim_all_ocr_but_no_blue_button")
    res["claim_all"] = btn
    # 右列表量测范围与滑动落点（当帧算）：token 包围盒 ∪ 行卡段；x 取行文区中部、避开行内领取钮
    if right:
        x0 = min(t["bbox"][0] for t in right); x1 = max(t["bbox"][2] for t in right)
        y0 = min([t["bbox"][1] for t in right] + [r[0] for r in res["card_runs"]])
        y1 = max([t["bbox"][3] for t in right] + [r[1] for r in res["card_runs"]])
        res["list_bbox"] = [x0, y0, x1, y1]
        sx = int(min(max(x0 + 180, 1050), 1420))
        begin_y = int(min(y1 - 30, FOOTER_Y - 20))
        end_y = begin_y - SWIPE_PX
        if end_y < 150 or begin_y - end_y < MIN_SWIPE_PX:
            res["problems"].append(f"list_too_short_for_swipe bbox={res['list_bbox']}")
            res["swipe_up"] = None
        else:
            res["swipe_up"] = {"begin": [sx, begin_y], "end": [sx, end_y], "ms": SWIPE_MS,
                "source": f"当帧量测 list_bbox={res['list_bbox']} card_runs={res['card_runs']} "
                          f"x=行文区中部(避行内钮) begin_y=列表底-30 上滑{SWIPE_PX}px"}
            res["swipe_down"] = {"begin": [sx, end_y + 60], "end": [sx, end_y + 60 + SWIPE_PX],
                                 "ms": SWIPE_MS, "source": "同帧量测反向（回顶）"}
    else:
        res["list_bbox"] = None; res["swipe_up"] = None
        res["problems"].append("no_right_tokens: 右列表无可读行文，停下留帧")
    # 左列滑动落点：页签卡包围盒当帧算
    if tabs:
        x0 = min(t["bbox"][0] for t in tabs); x1 = max(t["bbox"][2] for t in tabs)
        y0 = min(t["bbox"][1] for t in tabs); y1 = max(t["bbox"][3] for t in tabs)
        sx = (x0 + x1) // 2; by = min(y1 - 40, 900)
        res["left_swipe_up"] = {"begin": [sx, by], "end": [sx, by - 260], "ms": SWIPE_MS,
            "source": f"当帧页签卡包围盒 x{x0}-{x1} y{y0}-{y1}，x=卡中线，上滑260px（首验订正：420 跳卡风险）"}
    return res

def _digit_norm(t):
    # 数字上下文形近误读: 10000 的 0 被 OCR 读成 o (2026-12-31 page05/06/07
    # Rust 助力任务行 0/1o000 -> 行组装漏行/判重闪烁); 只认数字夹住的 o/O
    return re.sub(r"(?<=\d)[oO](?=\d)", "0", t)
def row_key(r): return _rk_norm(_digit_norm(re.sub(r"\s+", "", r["title"]).replace("\uFF0F", "/")))
def _rk_norm(t): return re.sub(r"[\[\]「」『』【】]", "", t)
def _tok_norm(t):
    t=_rk_norm(_digit_norm(re.sub(r"\s+","",t).replace("\uFF0F","/")))
    return re.sub(r"^S(?=CLEAR)","5",t)  # 拼图 OCR S/5 混读 (2026-12-23 page13 SCLEAR/5CLEAR)
def state_key(an):
    """判重身份：行文集（任务行优先，格子页用全部右区 token 文本+相对序）+ 行界。"""
    if an["rows"]:
        return {"kind": "rows", "texts": [row_key(r) for r in an["rows"]],
                "bounds": [r["bbox"][1] for r in an["rows"]], "cards": an["card_runs"]}
    toks=[t for t in an["right_tokens"] if _tok_norm(t["text"]) not in ("?","？")]
    return {"kind": "tokens", "texts": [_tok_norm(t["text"]) for t in toks],
            "bounds": [t["bbox"][1] for t in toks], "cards": an["card_runs"]}

def compare_states(an_a, an_b, frame_a=None, frame_b=None):
    ka, kb = state_key(an_a), state_key(an_b)
    new = [t for t in kb["texts"] if t not in ka["texts"]]
    gone = [t for t in ka["texts"] if t not in kb["texts"]]
    bounds_same = (len(ka["bounds"]) == len(kb["bounds"])
                   and all(abs(x - y) <= 6 for x, y in zip(ka["bounds"], kb["bounds"])))
    out = {"texts_a": ka["texts"], "texts_b": kb["texts"], "new": new, "gone": gone,
           "count_same": len(ka["texts"]) == len(kb["texts"]), "bounds_same": bounds_same,
           "cards_a": ka["cards"], "cards_b": kb["cards"]}
    if frame_a and frame_b:
        a, b = load(frame_a), load(frame_b)
        out["mad_rightlist"] = mad(a, b, 950, 1750, 80, 950)
        out["mad_left"] = mad(a, b, 0, 450)
        out["mad_panel"] = mad(a, b, 450, 1920)
    # 协议判据：行数/行文/行界不变 = 同状态；MAD 只记账。行文同而 MAD 大 = 灰区
    out["same_state"] = bool(out["count_same"] and not new and not gone and bounds_same)
    _gridlike = ka["kind"]=="tokens" or all(re.fullmatch(r"(剩余数量：)?[\d,]+/[\d,]+",t) for t in ka["texts"]+kb["texts"] if t)
    if _gridlike and not out["same_state"]:
        # 格子/拼图页 OCR 重复行漏读一枚/多一枚 (12-23 page5 0/1,page7 重复4/5):
        # 集合相同, 或集合差<=1 且右区 MAD<4 (真滑动一档 MAD 远大于此), 判同状态
        sd=set(ka["texts"]) ^ set(kb["texts"])
        out["token_symdiff"]=sorted(sd)
        if not sd or (len(sd)<=1 and out.get("mad_rightlist",99)<4):
            out["same_state"]=True; out["token_ocr_tolerated"]=True
    if ka["kind"]=="rows" and kb["kind"]=="rows" and not out["same_state"] \
            and out.get("mad_rightlist",99)<4 and abs(len(ka["texts"])-len(kb["texts"]))==1:
        # 行页单行 OCR 闪烁 (2026-12-31 page05/06/07: 同一行在近同帧间被漏组装,
        # MAD 0.11-0.47): 去掉多出的一行后其余行序与行界全对齐才判同状态;
        # 真滑动 MAD 约 28 且全体行界移位, 不受此容忍影响
        if len(ka["texts"])>len(kb["texts"]):
            long_t, long_b, short_t, short_b = ka["texts"], ka["bounds"], kb["texts"], kb["bounds"]
        else:
            long_t, long_b, short_t, short_b = kb["texts"], kb["bounds"], ka["texts"], ka["bounds"]
        for i in range(len(long_t)):
            rest_t = long_t[:i]+long_t[i+1:]; rest_b = long_b[:i]+long_b[i+1:]
            if rest_t==short_t and all(abs(x-y)<=6 for x,y in zip(rest_b,short_b)):
                out["same_state"]=True; out["row_ocr_tolerated"]=True
                out["row_flicker"]=long_t[i]
                break
    out["grey"] = bool(out["same_state"] and out.get("mad_rightlist", 0) > 5)
    return out

def check_ledger(path):
    """核 ledger 真滑动：complete、exit 0、begin!=end、|dy|>=180。"""
    p = pathlib.Path(path)
    if not p.is_file(): return {"ok": False, "why": "ledger missing"}
    L = json.loads(p.read_text(encoding="utf-8"))
    b, e = L.get("begin"), L.get("end")
    dy = (b[1] - e[1]) if b and e else None
    ok = bool(L.get("evidence_status") == "complete" and L.get("exit_code") == 0
              and b and e and b != e and dy is not None and abs(dy) >= MIN_SWIPE_PX)
    return {"ok": ok, "begin": b, "end": e, "dy": dy, "exit_code": L.get("exit_code"),
            "evidence_status": L.get("evidence_status"),
            "coordinate_source": L.get("coordinate_source")}

# ---------- 真机通道（night_emu 双落盘） ----------
class Stop(Exception):
    def __init__(self, why, frame=None): super().__init__(why); self.why, self.frame = why, frame

def emu(out, actions, source="", ledger=True):
    out = pathlib.Path(out); out.parent.mkdir(parents=True, exist_ok=True)
    cmd = [sys.executable if False else "python3", str(WS / "night_emu.py"),
           "--out", str(out), "--actions", json.dumps(actions)]
    led = out.with_suffix(".ledger.json")
    if ledger and actions:
        cmd += ["--ledger", str(led), "--coordinate-source", source]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=360,
                       env={**os.environ})
    if r.returncode != 0 or not out.is_file():
        raise Stop(f"night_emu rc={r.returncode}: {(r.stdout + r.stderr)[-600:]}", str(out))
    return out, (led if ledger and actions else None)

def shot(out): return emu(out, [])[0]

def swipe(frame_an, key, out):
    s = frame_an.get(key)
    if not s: raise Stop(f"当帧量不到 {key} 落点: {frame_an['problems']}", frame_an["frame"])
    f, led = emu(out, [["swipe", *s["begin"], *s["end"], s["ms"]], ["sleep", 1.2]], s["source"])
    chk = check_ledger(led)
    if not chk["ok"]: raise Stop(f"ledger 不是真滑动: {chk}", str(f))
    return f, led, chk

def bottom_check(outdir, prefix, first_frame):
    """一页右列表：顶态 -> 逐档上滑至无新行 -> 同量级重复一档。三帧链+ledger 全留账。"""
    outdir = pathlib.Path(outdir)
    chain = []
    frame = pathlib.Path(first_frame)
    an = analyze(frame)
    if an["problems"]: raise Stop(f"{prefix} 顶态判不清: {an['problems']}", str(frame))
    chain.append({"step": "top", "frame": str(frame), "analysis": slim(an)})
    seen_texts = list(state_key(an)["texts"])
    prev_f, prev_an, last_swipe = frame, an, None
    bottom = None
    for i in range(1, MAX_RIGHT_SWIPES + 1):
        f, led, chk = swipe(prev_an, "swipe_up", outdir / f"{prefix}-s{i}.jpg")
        an = analyze(f)
        if an["problems"]:
            raise Stop(f"{prefix} 第{i}档后判不清（弹窗？先处理再 --resume）: {an['problems']}", str(f))
        cmp = compare_states(prev_an, an, prev_f, f)
        chain.append({"step": f"swipe{i}", "frame": str(f), "ledger": str(led),
                      "ledger_check": chk, "compare_prev": cmp, "analysis": slim(an)})
        for t in cmp["texts_b"]:
            if t not in seen_texts: seen_texts.append(t)
        last_swipe = (f, an, chk)
        if cmp["same_state"] and not cmp["grey"]:
            bottom = i; break
        if not cmp["same_state"] and not (set(cmp["texts_a"]) & set(cmp["texts_b"])):
            raise Stop(f"{prefix} 第{i}档与上一档零重叠行，惯性可能跳行，停下（调小 SWIPE_PX 后重做该页）", str(f))
        if cmp["grey"]:
            raise Stop(f"{prefix} 第{i}档灰区：行文不变但 MAD={cmp.get('mad_rightlist')}，记不确定停下", str(f))
        prev_f, prev_an = f, an
    if bottom is None:
        raise Stop(f"{prefix} 滑了 {MAX_RIGHT_SWIPES} 档还有新行/未稳，停下点名", chain[-1]["frame"])
    # 同量级重复一档：中间不点任何按钮（本函数结构保证）
    f, led, chk = swipe(last_swipe[1], "swipe_up", outdir / f"{prefix}-repeat.jpg")
    an = analyze(f)
    if an["problems"]: raise Stop(f"{prefix} 重复档判不清: {an['problems']}", str(f))
    cmp = compare_states(last_swipe[1], an, last_swipe[0], f)
    chain.append({"step": "repeat", "frame": str(f), "ledger": str(led),
                  "ledger_check": chk, "compare_prev": cmp, "analysis": slim(an)})
    verified = bool(cmp["same_state"] and not cmp["grey"]
                    and last_swipe[2]["ok"] and chk["ok"])
    return {"verified_bottom": verified, "bottom_swipe": bottom,
            "all_texts_seen": seen_texts, "chain": chain, "final": slim(an),
            "note": None if verified else "重复档与底态不一致，未核销"}

def slim(an):
    return {k: an.get(k) for k in ("frame", "sha256", "rows", "grid_items", "card_runs",
            "list_bbox", "claim_all", "paid_words", "problems", "right_tokens",
            "tokens_low_score", "swipe_up")}

def return_top(outdir, prefix, frame):
    """回顶：逐档下滑到同状态重复为止（最多 MAX_RIGHT_SWIPES）。"""
    prev_f, prev_an = pathlib.Path(frame), analyze(frame)
    for i in range(1, MAX_RIGHT_SWIPES + 1):
        f, led, chk = swipe(prev_an, "swipe_down", pathlib.Path(outdir) / f"{prefix}-top{i}.jpg")
        an = analyze(f)
        if an["problems"]: raise Stop(f"回顶第{i}档判不清: {an['problems']}", str(f))
        if compare_states(prev_an, an, prev_f, f)["same_state"]: return f
        prev_f, prev_an = f, an
    raise Stop("回顶未稳，停下", str(prev_f))

def do_page(outdir, name, first_frame, claim_free):
    outdir = pathlib.Path(outdir)
    rep = {"page": name, "passes": []}
    r = bottom_check(outdir, f"{name}-p1", first_frame)
    rep["passes"].append(r)
    fin = r["final"]
    # 审计订正（2026-12-17）：可领行跨档去重（同一行多档可见会虚增对账数）；
    # 付费词查全链每一帧，不是只查底态帧——滑出画面外的付费行同样不许自动领
    claimable, _seen = [], set()
    for c in r["chain"]:
        for x in c["analysis"]["rows"]:
            if x["status"] == "可领" and row_key(x) not in _seen:
                _seen.add(row_key(x)); claimable.append(x)
    paid_all = sorted({w for c in r["chain"] for w in c["analysis"]["paid_words"]})
    btn = fin.get("claim_all")
    rep["claimable_rows"] = claimable
    rep["button_vs_bottom"] = {"button": btn["state"] if btn else "无全部领取",
        "bottom_claimable": len(claimable)}   # verify RESULT 第4条：按钮旁证与底检对账
    if not claim_free or not claimable:
        rep["claimed"] = False; return rep
    if paid_all:
        raise Stop(f"{name} 有可领行但本页全链含付费词 {paid_all}，不自动领，等控制者", fin["frame"])
    if not btn or btn["state"] != "亮_可领":
        raise Stop(f"{name} 底检见可领行但全部领取态={btn and btn['state']}，对账矛盾停下", fin["frame"])
    if any(x["status"].startswith("unconfirmed") for x in fin["grid_items"]):
        raise Stop(f"{name} 格子页状态判不清，不自动领", fin["frame"])
    f, led = emu(outdir / f"{name}-claim.jpg",
                 [["tap", *btn["click"]], ["sleep", 1.5]],
                 f"当帧 OCR 全部领取框 {btn['ocr']['bbox']} + 蓝像素按钮框 {btn['bbox']} 中心；亮态 {btn['mean_rgb']}")
    rep["claimed"] = True; rep["claim_frame"] = str(f); rep["claim_ledger"] = str(led)
    an = analyze(f)
    if an["problems"]:
        raise Stop(f"{name} 已点全部领取，领取后画面认不出（奖励弹窗？控制者处理弹窗后用 page 模式回顶重做该页）: {an['problems']}", str(f))
    top = return_top(outdir, f"{name}-p2", f)
    r2 = bottom_check(outdir, f"{name}-p2", top)
    rep["passes"].append(r2)
    return rep

def _name_close(a, b):
    # 页签名 OCR 单字容忍（2027-01-01）：等长且至多 1 字不同视为同名。
    # 实证翻转：「骰子获得任务」<->「般子获得任务」、「活动任务」<->「活动仕务」。
    return a == b or (len(a) == len(b) and sum(1 for x, y in zip(a, b) if x != y) <= 1)

def left_tabs_same(prev_an, an2, mad_left_val):
    """左列到底判据（2027-01-01 修订）：三证合一才判同位——
    (1) mad_left < MAD_LEFT_SAME（左列像素实际没动；移动中实测 >=21.9、到底 <=0.82）；
    (2) 页签数相同、日期串相同、纵坐标逐个 <=6px；
    (3) 页签名逐个 _name_close（容忍 OCR 单字翻转，不再用精确相等）。
    背景：旧判据只认 (2)(3) 的精确相等，2027-01-01 实跑中左列在第 5 档已到底
    （mad 0.39-0.82），却因页签名单字翻转 same 连续判 False，直到 10 档上限
    fail-closed 停下、left_bottom_verified 未置位（逐页结论不受影响）。
    任一证不合仍判 False，灰区照旧靠上限停下，不放宽假绿。"""
    if mad_left_val >= MAD_LEFT_SAME: return False
    ka, kb = prev_an["tabs"], an2["tabs"]
    if not ka or len(ka) != len(kb): return False
    for x, y in zip(ka, kb):
        if x["d"] != y["d"]: return False
        if abs(x["bbox"][1] - y["bbox"][1]) > 6: return False
        if len(x["names"]) != len(y["names"]): return False
        if not all(_name_close(a, b) for a, b in zip(x["names"], y["names"])): return False
    return True

def do_all(outdir, claim_free, resume):
    outdir = pathlib.Path(outdir); outdir.mkdir(parents=True, exist_ok=True)
    state_p = outdir / "state.json"
    state = json.loads(state_p.read_text()) if resume and state_p.is_file() else \
        {"done_hashes": [], "pages": [], "left_swipes": 0, "left_chain": []}
    def save(): state_p.write_text(json.dumps(state, ensure_ascii=False, indent=1), encoding="utf-8")
    def board_only(an):
        # 2026-12-31 订正：当前打开页为棋盘小游戏页（无右侧列表）时，
        # 全帧 analyze 恒报 list_too_short_for_swipe；页签数据仍可用，
        # 此类 problems 在左列级检查点容忍，其余 problems 照旧 fail-closed。
        return bool(an["problems"]) and all(
            p.startswith("list_too_short_for_swipe") for p in an["problems"])
    frame = shot(outdir / f"left-{state['left_swipes']}.jpg")
    same_left = 0
    while True:
        an = analyze(frame)
        if an["problems"] and not board_only(an): raise Stop(f"左列帧判不清: {an['problems']}", str(frame))
        # 逐个可见页签按序点开（首验订正：身份认打开后内容，不认卡面哈希）。
        # 每点一个都重拍重测，坐标不跨帧沿用；内容已做过的记 duplicate 跳过，
        # 这样左列滑动重叠区不会漏页、也不会重做。点击后内容与点前相同则
        # 换卡中心重试一次，仍相同记 same_after_retry 交控制者复核（多半是
        # 点了已选中卡），不静默当新页。
        n_tabs = len([t for t in an["tabs"] if t["fully_visible"]])
        for idx in range(n_tabs):
            vis = [t for t in an["tabs"] if t["fully_visible"]]
            if idx >= len(vis):
                state.setdefault("notes", []).append(f"left{state['left_swipes']} idx{idx} 页签数变少 {len(vis)}")
                break
            t = vis[idx]
            label = "/".join(x for x in [t["d"]] + t["names"][:1] if x)
            before_id = an["content_id"]
            probe = f"probe-L{state['left_swipes']}-i{idx}"
            f, led = emu(outdir / f"{probe}-open.jpg", [["tap", *t["click"]], ["sleep", 1.5]],
                         f"当帧页签名称 {label} name_bbox={t['name_bbox']} score={t['name_score']} 中心")
            pan = analyze(f)
            if pan["content_id"] == before_id:
                cc = [(t["bbox"][0]+t["bbox"][2])//2, (t["bbox"][1]+t["bbox"][3])//2]
                f, led = emu(outdir / f"{probe}-retry.jpg", [["tap", *cc], ["sleep", 1.5]],
                             f"名称点后内容未变，卡中心重试 bbox={t['bbox']}")
                pan = analyze(f)
                if pan["content_id"] == before_id:
                    state.setdefault("same_after_retry", []).append(
                        {"probe": probe, "label": label, "frame": str(f)})
            cid = pan["content_id"]
            # 2026-12-31 订正：已核销页（含控制者人工定版页，如棋盘小游戏页
            # 无右侧列表、analyze 恒报 list_too_short）先认 duplicate 跳过，
            # 不再被 problems 抢先 Stop；未核销页的 problems 仍旧 fail-closed。
            if pan["problems"] and not any(cid == c for c in state.get("done_contents", [])):
                raise Stop(f"{probe}({label}) 点开后判不清: {pan['problems']}", str(f))
            if any(cid == c for c in state.get("done_contents", [])):
                state.setdefault("duplicates", []).append({"probe": probe, "label": label, "frame": str(f)})
                save(); print(f"{probe} {label} duplicate-skip", flush=True)
            else:
                name = f"page{len(state['pages']) + 1:02d}"
                rep = do_page(outdir, name, f, claim_free)
                rep["tab"] = {k: t[k] for k in ("d", "names", "bbox", "hash", "name_bbox")}
                rep["label"] = label; rep["content_id"] = cid; rep["probe"] = probe
                state["pages"].append(rep)
                state.setdefault("done_contents", []).append(cid)
                state["done_hashes"].append(t["hash"]); save()
                print(f"{name} {label} bottom={rep['passes'][-1]['verified_bottom']} "
                      f"texts={len(rep['passes'][-1]['all_texts_seen'])} claimed={rep.get('claimed')}", flush=True)
            frame = shot(outdir / f"left-{state['left_swipes']}-r{idx}.jpg")
            an = analyze(frame)
            if an["problems"] and not board_only(an): raise Stop(f"页后回左列帧判不清: {an['problems']}", str(frame))
        if state["left_swipes"] >= MAX_LEFT_SWIPES:
            raise Stop("左列滑满上限仍未判到底", str(frame))
        prev_f, prev_an = frame, an
        state["left_swipes"] += 1
        f, led, chk = swipe(an, "left_swipe_up", outdir / f"left-{state['left_swipes']}.jpg")
        an2 = analyze(f)
        if an2["problems"] and not board_only(an2): raise Stop(f"左列滑动后判不清（弹窗？处理后 --resume）: {an2['problems']}", str(f))
        ml = mad(load(prev_f), load(f), 0, 450)
        same = left_tabs_same(prev_an, an2, ml)
        state["left_chain"].append({"swipe": state["left_swipes"], "frame": str(f),
            "ledger": str(led), "ledger_check": chk, "same_tabs": same,
            "mad_left": ml,
            "tabs": [{k: t[k] for k in ("d", "names", "bbox")} for t in an2["tabs"]]})
        save(); frame = f
        same_left = same_left + 1 if same else 0
        if same_left >= 2:   # 左列到底：两档真滑动页签集/位置不变
            break
    state["left_bottom_verified"] = True; save()
    return state

def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("analyze"); p.add_argument("frame")
    p = sub.add_parser("compare"); p.add_argument("a"); p.add_argument("b")
    for c in ("page", "all"):
        p = sub.add_parser(c); p.add_argument("--out", required=True)
        p.add_argument("--claim-free", action="store_true")
        if c == "page": p.add_argument("--name", default="page")
        else: p.add_argument("--resume", action="store_true")
    a = ap.parse_args()
    if a.cmd == "analyze":
        print(json.dumps(analyze(a.frame), ensure_ascii=False, indent=1)); return 0
    if a.cmd == "compare":
        print(json.dumps(compare_states(analyze(a.a), analyze(a.b), a.a, a.b),
                         ensure_ascii=False, indent=1)); return 0
    out = pathlib.Path(a.out).expanduser(); out.mkdir(parents=True, exist_ok=True)
    try:
        if a.cmd == "page":
            first = shot(out / f"{a.name}-open.jpg")
            rep = do_page(out, a.name, first, a.claim_free)
            (out / f"{a.name}-report.json").write_text(
                json.dumps(rep, ensure_ascii=False, indent=1), encoding="utf-8")
            ok = rep["passes"][-1]["verified_bottom"]
            print(json.dumps({"page": a.name, "verified_bottom": ok,
                "texts": rep["passes"][-1]["all_texts_seen"], "claimed": rep.get("claimed"),
                "button_vs_bottom": rep["button_vs_bottom"]}, ensure_ascii=False, indent=1))
            return 0 if ok else 3
        state = do_all(out, a.claim_free, a.resume)
        summary = {"pages": len(state["pages"]),
            "verified": sum(1 for r in state["pages"] if r["passes"][-1]["verified_bottom"]),
            "left_bottom_verified": state.get("left_bottom_verified", False),
            "labels": [r["label"] for r in state["pages"]]}
        (out / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")
        print(json.dumps(summary, ensure_ascii=False, indent=1))
        return 0 if summary["verified"] == summary["pages"] and summary["left_bottom_verified"] else 3
    except Stop as e:
        rep = {"stopped": e.why, "frame": e.frame, "at": time.strftime("%Y-%m-%dT%H:%M:%S")}
        (out / "STOP.json").write_text(json.dumps(rep, ensure_ascii=False, indent=1), encoding="utf-8")
        print("FAIL-CLOSED STOP:", json.dumps(rep, ensure_ascii=False)); return 3

if __name__ == "__main__":
    raise SystemExit(main())
