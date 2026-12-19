# -*- coding: utf-8 -*-
"""SmartAction —— 代理执行任意动作 + 帧差分决定去向。"""

import json
import threading
import time

import numpy as np
from maa.agent.agent_server import AgentServer
from maa.custom_action import CustomAction
from maa.custom_recognition import CustomRecognition
from maa.context import Context

import utils

__version__ = "1.2.0"

# ==============================================================================
# SmartAction  v1.2.0   （SmartSwipe 的泛化，设计契约见 priv/doc/agent/SmartAction/）
# ==============================================================================
# [它是什么]
# 代理执行一个 Pipeline 节点（动作随便），前后各截一帧比对 detect_roi，
# 按「画面变没变」决定这个 custom 节点返回成功还是失败、或者在 py 内再来一轮。
#
# [为什么需要它]
# 「画面变没变」是 Pipeline 唯一表达不了的判断 —— 框架有 post_wait_freezes 能"等"
# 画面静止，但没有跨动作前后帧比对的识别器，无法"据此分支"。**py 侧只做这一比特，
# 别的判据（等某物出现/消失之类）一概走 Pipeline，不要加进来。**
#
# [三层结构]
#   宿主节点(action: Custom) → 本 py → proxy_node（原生节点，由框架执行）
# 代理执行而非直接调 controller，是为了继承框架的拟人化曲线、end_hold 惯性保持，
# 也让动作参数留在 Pipeline 里可被 interface / pipeline_manager 覆盖。
#
# ------------------------------------------------------------------------------
# 决策表：态当 key，行为当 value
# ------------------------------------------------------------------------------
# 帧差分只产出一比特（变 / 没变），但要驱动三个语义：继续循环 / 正常完成 / 真的出错。
# bool 返回值只有 next / on_error 两个通道，装不下三个 —— 所以让 py **消化掉"循环"
# 这一态**，剩下两态正好对两个通道，且映射可显式配置。
#
#   on_changed    画面变了怎么办    loop | next | error
#   on_unchanged  画面没变怎么办    loop | next | error
#
#   loop  = 不返回，py 内继续下一轮
#   next  = return True   → 走宿主节点的 next
#   error = return False  → 走宿主节点的 on_error
#
# 没有第四种"退栈"：退栈由宿主节点上 next / on_error **写不写**决定，不归 py 选。
#
# ------------------------------------------------------------------------------
# unchanged_streak：为什么复检只挂在"没变"这一侧
# ------------------------------------------------------------------------------
# 阴性结论与阳性证据不对称 ——
#   "没变" 是**没观察到**变化，一次采样不足以下结论，必须连续多次才可信（验尸）；
#   "变了" 是**观察到了**证据，一次即确凿，再试反而多做了几次动作，有害。
# 所以复检恒定只对"没变"计数，与哪个态在 loop 无关。
#
#   unchanged_streak = **总次数**（不是"额外次数"）。1 = 一次没变就下结论 = 不复检。
#   ⚠️ 旧 SmartSwipe 的 retry_times 是额外次数（总数 = 1 + retry_times），迁移要 +1。
#
# 复检时**会重复执行 proxy**（与旧版一致）—— 反复尝试才叫验尸。
#
# 于是两个场景的计数逻辑是同一个，区别只在数满之后走哪个通道：
#   滑到底：数"连续几次没滑动"，满了 → 到底了
#   点到生效：数"连续几次点了没反应"，满了 → 点不动，放弃
#
# ⚠️ 但复检只对**结论**有意义。loop 不是结论 —— 它是"不下结论，再试一次"。
#    在它前面挂复检，等于"多看几眼，然后决定不下结论"，下一轮还问同样的问题。
# ⇒ on_unchanged 配成 loop 时 unchanged_streak **不生效**（写了会 warning），
#    重试次数改由 loop_limit 管。两个参数各管一维，互不重叠：
#
#      unchanged_streak             下结论前的复检门槛
#                                   → 仅 on_unchanged 是结论(next/error)时生效
#      loop_limit / loop_exhausted  loop 的配套安全阀
#                                   → 哪一侧配了 loop 就管哪一侧
#
#    所以 loop 在两侧语义完全对称：都计 loops、都受 loop_limit 约束、都从
#    loop_exhausted 出。决策表六个格子全合法，没有例外要记。
#
#    ⚠️ 唯一的禁配是**两侧同时 loop** —— 那就成了纯靠 loop_limit 兜的死循环，
#    日志里看不出是配错了，所以在 _parse 里直接拒绝。
#
# ------------------------------------------------------------------------------
# JSON 参数
# ------------------------------------------------------------------------------
# "action": "Custom",
# "custom_action": "SmartAction",
# "custom_action_param": {
#     // ── 做什么（py 不解释内容，整包透传给 run_task）
#     "proxy_node": "Agt_Proxy_Blank",   // [必填] 代理节点名
#     "proxy_override": {                // [选填] 不写 = 用 proxy 节点自带的参数(预设模式)
#         "action": "Swipe",             //        写了 = 字段级覆盖(内联/混合模式)
#         "begin": [285, 660],
#         "end": [285, 135],
#         "duration": 600,
#         "end_hold": 1000,
#         "post_delay": 1000
#     },
#
#     // ── 怎么看
#     "detect_roi": [195, 104, 52, 120], // [必填] 比对区域 [x,y,w,h]，w/h 是宽高不是右下角
#     "threshold": 3.0,                  // [选填] 平均绝对差(MAD) 0~255，越小越严格
#     "settle_delay": 500,               // [选填] 动作后再截图前的等待 ms（UI 回弹）
#
#     // ── 决策表
#     "on_changed": "next",              // [选填] 默认 next
#     "on_unchanged": "error",           // [选填] 默认 error
#     "unchanged_streak": 3,             // [选填] 默认 1；on_unchanged:loop 时不生效
#     "loop_limit": 20,                  // [选填] 默认 20；哪一侧配了 loop 就管哪一侧
#     "loop_exhausted": "error"          // [选填] 默认 error；只接受 next/error
# }
#
# threshold 方向与 TemplateMatch(0~1) **相反**：这里越小越相似。
#   0.0      两帧二进制一致
#   1.0~3.0  视觉静止（容渲染噪点、光影微变）—— 推荐默认 3.0
#   > 5.0    画面确实位移了
#
# ------------------------------------------------------------------------------
# 复现旧 SmartSwipe（零行为变更迁移）
# ------------------------------------------------------------------------------
#   "on_changed": "next"                  变了立刻返回成功，循环留在 Pipeline 层自环
#   "on_unchanged": "error"               到底了返回失败 → on_error → 退栈
#   "unchanged_streak": 1 + retry_times
#   proxy_override 里补 "post_delay": 1000
#       ↑ 旧 Custom_Proxy_Swipe 节点自带 post_delay:1000 且旧 override 没覆盖它，
#         所以那 1000ms 一直是生效的。换成真空 proxy 节点后会掉到协议默认 200ms，
#         **不补上就不是零行为变更**。
#
# ------------------------------------------------------------------------------
# 第三通道（v1.2.0）：结局账 + SmartActionOutcome 识别器
# ------------------------------------------------------------------------------
# 上面决策表只解决了"帧差分那一比特怎么进两个通道"，没解决技术失败往哪放 ——
# 截图失败 / 代理没启动 / 比对不了 / 配置错 / 异常，一律 return False，到了
# Pipeline 层和"画面没变"长得一模一样。文件头说"不得降级成画面没变"，py 内确实
# 没降级，可 bool 出口把区别又抹掉了。实害在问答小游戏：代理节点持续启动不了、
# 截图和 OCR 却正常时，两次滑动测试都以 False 收场，打标门（标题在、开始答题不在）
# 照样成立，于是没滑过一次也打了完成标记。
#
# 返回值这条路是死的，别再试（2026-12-17 读 maa 5.12.2 绑定层实证）：
#   · _c_run_agent 只认 RunResult(success) / bool / None，C 回调返回 MaaBool
#     (c_uint8)，没有 out 参数，detail 无处可放；
#   · None 被绑定层映射成 True，比 False 更糟；
#   · 异常逃出 run() 时 ctypes 回调的返回值是未定义的（实测 128/0/112 都出现过），
#     非零即被框架当成功 —— 所以 run() 的 try/except 是承重的，不许拆。
# override_pipeline / set_anchor 也能传话，但它们改的是共享的管线定义、随任务
# 结束失效且要还原，为一比特诊断动它们不划算。现成的进程内状态先例是
# recognition/counter.py 的 TAG_STORE 和 pipeline_manager 的 _LEDGERS，本模块照此办。
#
# 做法：每次运行都往 _OUTCOMES 里记一笔结局，键是 (task_id, 节点名)；新识别器
# SmartActionOutcome 只读这本账。**bool 返回值逐路不变** —— 没挂门的调用方
# 行为零变化，挂不挂门是 Pipeline 的选择。
#
#   outcome          含义
#   changed          画面变了，下了结论（act 为 next/error）
#   unchanged        连续未变数满 unchanged_streak，且本轮运行代理每次都正常结束
#   loop_exhausted   loop 达上限（detail.last 说明最后那侧是变还是没变）
#   technical        没能得出可信结论，detail.reason 点名：
#                    config / screencap_before / screencap_after / roi_invalid /
#                    proxy_not_started / proxy_abnormal / diff_failed / exception
#
# proxy_abnormal 单独说一句：代理启动了但非正常结束时本模块历来继续让帧差分说话
# （链可能部分生效），bool 口径不变。但**阴性结论扛不住这个污染** —— 动作可能压根
# 没发生，"没变"就不是证据。所以未变结论（含未变侧 loop 耗尽）只要本轮有过一次
# 代理异常，结局就记 technical；变了就是变了，画面真动过，不受影响。
#
# 账的规矩：
#   · 运行一开始先记 technical/running 占位，跑完再覆盖。哪怕中途出了没料到的
#     事，账上也不会留着同任务上一轮的 unchanged 冒充这一轮。
#   · 按 task_id 分桶，理由同 pipeline_manager._LEDGERS：task_id 单调递增，
#     context.run_task() 每次开新任务号，所以门只能读到自己任务里跑出的结局；
#     跨任务/跨天的旧账读不到，没跑过就是不通过（fail-closed）。
#   · 识别器出错、参数错、账上没这笔，一律不通过并在 detail 里带 reason，
#     故障不折成"没变"。
#
# Pipeline 侧用法（问答打标门就是这么挂的，And 里当普通子项，同 CheckTag 先例）：
#
#   {"recognition": "Custom", "custom_recognition": "SmartActionOutcome",
#    "custom_recognition_param": {"node": "X_VerifySwipe", "outcome": "unchanged"}}
#
# outcome 也接受数组（任一命中即通过）。命中框是 (0,0,0,0)，只表示逻辑成立，
# 后续动作要坐标得靠 And 的 box_index 指到别的子项（同 NotRecognition 约定）。
# ⚠️ 部署顺序：Pipeline 引用了 SmartActionOutcome 之后，agent 必须先重载到本版
#    再跑任务 —— 旧 agent 不认识这个识别器，问答那道门会怎么收场没实证过。
# ==============================================================================

_ACTS = ("loop", "next", "error")
_OUTCOMES = ("changed", "unchanged", "loop_exhausted", "technical")

# 结局账。键 (task_id, 节点名) —— 同一任务里一个节点跑多次只留最后一次，
# 这正是门要问的（"刚才那次滑动到底是什么结局"）。锁只保护 dict 本身：
# 同一 task 内回调串行，但子任务和父任务可能在不同线程上碰这本账。
_OUTCOME_STORE: "dict[tuple, dict]" = {}
_OUTCOME_LOCK = threading.Lock()
_OUTCOME_CAP = 512     # 只是防无界增长；一笔几百字节，正常运行远到不了
_OUTCOME_SEQ = 0       # 进程内单调序号:py 调用方靠它认「刚才那次」,不猜 task_id(见 mark 函数)


def _record_outcome(task_id, node, outcome, reason="", **detail):
    entry = {"outcome": outcome, "reason": reason, "node": node, "task_id": task_id}
    entry.update(detail)
    with _OUTCOME_LOCK:
        global _OUTCOME_SEQ
        _OUTCOME_SEQ += 1
        entry["seq"] = _OUTCOME_SEQ
        _OUTCOME_STORE.pop((task_id, node), None)   # 更新过的笔移到队尾,别被子任务挤掉
        _OUTCOME_STORE[(task_id, node)] = entry
        while len(_OUTCOME_STORE) > _OUTCOME_CAP:
            _OUTCOME_STORE.pop(next(iter(_OUTCOME_STORE)))   # 丢最旧的插入
    return entry


def _read_outcome(task_id, node):
    with _OUTCOME_LOCK:
        entry = _OUTCOME_STORE.get((task_id, node))
        return dict(entry) if entry else None


def read_smart_action_outcome(task_id, node):
    """结局账的公开读口,给 py 调用方用。

    管线调用方挂 SmartActionOutcome 识别器就行。py 调用方别用本函数配
    run_task 子任务:2026-12-18 真机证伪了「detail.task_id 就是账键」——子任务
    PipelineTask task_id_=200000095,而 CustomAction 的 context.task_id() 是父任务
    200000080,账按 080 记、按 095 读,恒 None(maafw 22182/22232 行)。py 调用方
    用 smart_action_outcome_mark()+read_smart_action_outcome_after()。
    """
    return _read_outcome(task_id, node)


def smart_action_outcome_mark():
    """run_task 前打点;之后只认序号比它新的账,旧账冒充不了这一轮。"""
    with _OUTCOME_LOCK:
        return _OUTCOME_SEQ


def read_smart_action_outcome_after(node, mark):
    """读 mark 之后该节点最新一笔(不看 task_id:子任务与父任务号不同,见上)。
    没新账回 None,调用方 fail-closed;占位 technical/running 也带新序号,
    中途异常时读到的是 technical 而不是上一轮结论。"""
    with _OUTCOME_LOCK:
        rows=[e for e in _OUTCOME_STORE.values() if e["node"]==node and e.get("seq",0)>mark]
    return dict(max(rows,key=lambda e:e["seq"])) if rows else None


@AgentServer.custom_action("SmartAction")
class SmartAction(CustomAction):
    def run(self, context: Context, argv: CustomAction.RunArg) -> bool:
        node = getattr(argv, "node_name", "?")
        tag = f"[SmartAction:{node}]"
        task_id = getattr(getattr(argv, "task_detail", None), "task_id", 0)
        # 先占位再干活：这一轮无论怎么收场，账上都不会留着同任务上一轮的结论。
        _record_outcome(task_id, node, "technical", "running")
        try:
            cfg = self._parse(argv, tag)
            if cfg is None:
                result, outcome = False, {"outcome": "technical", "reason": "config"}
            else:
                result, outcome = self._loop(context, cfg, tag)
        except Exception as e:
            # 这个 except 是承重的：异常逃进 ctypes 回调时返回值未定义，
            # 非零会被框架当成功（见文件头第三通道一节）。不许拆，不许 re-raise。
            utils.mfaalog.error(f"{tag} 动作检查执行失败")
            import traceback
            utils.mfaalog.debug(f"{tag} 异常: {e}\n{traceback.format_exc()}")
            result, outcome = False, {"outcome": "technical", "reason": "exception",
                                      "error": str(e)}
        entry = _record_outcome(task_id, node, outcome.pop("outcome"),
                                outcome.pop("reason", ""), **outcome)
        if entry["outcome"] == "technical":
            # 具名一行，格式固定可 grep。上面各分支已经报过各自的错，这一行说的是
            # 通道语义：这次 False 不是"画面没变"，挂了门的调用方不会拿它打标。
            utils.mfaalog.error(
                f"{tag} 技术失败 outcome=technical reason={entry['reason']}"
                f"（不是画面没变，SmartActionOutcome 门不会通过）"
            )
        else:
            utils.mfaalog.debug(f"{tag} outcome={entry['outcome']} {entry}")
        return result

    # ------------------------------------------------------------------
    # 参数解析与校验：一律明确报错，不静默降级
    # ------------------------------------------------------------------
    # CustomAction 没有 detail 通道（RunResult 只有 success 一个字段，C 回调也没有
    # out 参数），失败原因进不了框架的节点详情 —— 所以这里的日志是唯一的诊断入口，
    # 格式必须固定、可 grep。
    def _parse(self, argv: CustomAction.RunArg, tag: str):
        raw = argv.custom_action_param
        if not raw:
            utils.mfaalog.error(f"{tag} ❌ 缺少 custom_action_param")
            return None
        if isinstance(raw, dict):
            params = raw
        else:
            try:
                params = json.loads(str(raw).strip())
            except ValueError as e:
                utils.mfaalog.error(f"{tag} 动作未执行：参数格式错误")
                utils.mfaalog.debug(f"{tag} 参数 JSON 解析失败: {e}")
                return None
        # json.loads 成功不代表拿到了 object —— 参数写成 "abc" / [1,2] 时下面的 .get
        # 会抛 AttributeError，落进 run 的笼统异常分支，配置错误就查不出是哪一条。
        if not isinstance(params, dict):
            utils.mfaalog.error(f"{tag} ❌ custom_action_param 必须是 object，实际: {type(params).__name__}")
            return None

        proxy_node = params.get("proxy_node")
        if not proxy_node:
            utils.mfaalog.error(f"{tag} ❌ 缺少 proxy_node")
            return None

        detect_roi = params.get("detect_roi")
        if not isinstance(detect_roi, (list, tuple)) or len(detect_roi) != 4:
            utils.mfaalog.error(f"{tag} 动作未执行：检测区域配置无效")
            utils.mfaalog.debug(f"{tag} detect_roi 必须是 [x,y,w,h]，实际: {detect_roi!r}")
            return None

        on_changed = str(params.get("on_changed", "next")).strip().lower()
        on_unchanged = str(params.get("on_unchanged", "error")).strip().lower()
        loop_exhausted = str(params.get("loop_exhausted", "error")).strip().lower()

        for key, val in (("on_changed", on_changed), ("on_unchanged", on_unchanged)):
            if val not in _ACTS:
                utils.mfaalog.error(f"{tag} 动作未执行：{key} 分支配置无效")
                utils.mfaalog.debug(f"{tag} {key} 只接受 loop/next/error，实际: {val!r}")
                return None
        if on_changed == "loop" and on_unchanged == "loop":
            utils.mfaalog.error(f"{tag} ❌ on_changed 与 on_unchanged 不能同时为 loop（这是死循环）")
            return None
        # loop_exhausted 是 loop 的出口，再填 loop 就没有出口了。想无限转请调大 loop_limit。
        if loop_exhausted not in ("next", "error"):
            utils.mfaalog.error(f"{tag} 动作未执行：循环结束分支配置无效")
            utils.mfaalog.debug(f"{tag} loop_exhausted 只接受 next/error，实际: {loop_exhausted!r}")
            return None

        try:
            threshold = float(params.get("threshold", 3.0))
            settle_delay = int(params.get("settle_delay", 500))
            unchanged_streak = int(params.get("unchanged_streak", 1))
            # 默认 20 而不是更大的数：它同时也是 on_unchanged:"loop" 的重试上限，而那一侧
            # 每一轮都是原地重试（不像 on_changed:"loop" 每轮都在推进），转太久纯属白等。
            # 定位与 timeout 一样 —— 有个够用的默认值，要精确控制就自己写。
            loop_limit = int(params.get("loop_limit", 20))
        except (TypeError, ValueError) as e:
            utils.mfaalog.error(f"{tag} 动作未执行：数值参数无法解析")
            utils.mfaalog.debug(f"{tag} 数值参数解析失败: {e}")
            return None

        if threshold <= 0 or settle_delay < 0 or unchanged_streak < 1 or loop_limit < 1:
            utils.mfaalog.error(f"{tag} 动作未执行：数值参数超出有效范围")
            utils.mfaalog.debug(
                f"{tag} ❌ 数值越界: threshold={threshold} settle_delay={settle_delay} "
                f"unchanged_streak={unchanged_streak} loop_limit={loop_limit}"
            )
            return None

        # loop 不是结论，复检在它前面是空转 —— 这一侧的次数归 loop_limit 管。不拒绝配置，
        # 但必须说出来：静默吃掉一个写了的参数，等于让人对着日志猜为什么跑了 N 轮。
        if on_unchanged == "loop" and "unchanged_streak" in params:
            utils.mfaalog.warning(f"{tag} 循环模式忽略连续复检设置，改用循环次数上限")
            utils.mfaalog.debug(
                f"{tag} ⚠️ on_unchanged 为 loop 时 unchanged_streak={unchanged_streak} 不生效，"
                f"重试次数由 loop_limit={loop_limit} 决定"
            )

        override = params.get("proxy_override")
        if override is not None and not isinstance(override, dict):
            utils.mfaalog.error(f"{tag} ❌ proxy_override 必须是 object，实际: {type(override).__name__}")
            return None

        return {
            "proxy_node": proxy_node,
            "proxy_override": {proxy_node: override} if override else None,
            "detect_roi": list(detect_roi),
            "threshold": threshold,
            "settle_delay": settle_delay / 1000.0,
            "on_changed": on_changed,
            "on_unchanged": on_unchanged,
            "unchanged_streak": unchanged_streak,
            "loop_limit": loop_limit,
            "loop_exhausted": loop_exhausted,
        }

    # ------------------------------------------------------------------
    # 主循环
    # ------------------------------------------------------------------
    def _loop(self, context: Context, cfg: dict, tag: str):
        """返回 (bool 通道的结果, 结局 dict)。bool 的每一路都和 v1.1.0 相同，
        结局只是旁边多记一笔，不参与决定 bool。"""
        streak = 0     # 连续"没变"的次数
        loops = 0      # 显式 loop 的次数（隐式的复检轮不计入，它自带 streak 上界）
        rounds = 0
        proxy_failures = 0   # 代理启动了但非正常结束的次数；污染阴性结论，见文件头

        def tech(reason, **kw):
            return False, {"outcome": "technical", "reason": reason, "rounds": rounds,
                           "proxy_failures": proxy_failures, **kw}

        while True:
            rounds += 1
            before, why = self._grab(context, cfg["detect_roi"], tag)
            if before is None:
                return tech("screencap_before" if why == "screencap" else "roi_invalid")

            started, abnormal = self._fire(context, cfg, tag, rounds)
            if not started:
                return tech("proxy_not_started", proxy_node=cfg["proxy_node"])
            proxy_failures += abnormal

            if cfg["settle_delay"] > 0:
                time.sleep(cfg["settle_delay"])

            after, why = self._grab(context, cfg["detect_roi"], tag)
            if after is None:
                return tech("screencap_after" if why == "screencap" else "roi_invalid")

            diff = self._diff(before, after, tag)
            if diff is None:
                return tech("diff_failed")

            if diff >= cfg["threshold"]:
                streak = 0
                act = cfg["on_changed"]
                utils.mfaalog.debug(f"{tag} ✅ 第{rounds}轮 画面已改变 (diff={diff:.2f} ≥ {cfg['threshold']}) → {act}")
            elif cfg["on_unchanged"] == "loop":
                # 这一侧不数 streak：loop 不是结论，复检挂在它前面是空转（见文件头）。
                # 次数归 loop_limit 管，与 on_changed:"loop" 完全对称。
                act = "loop"
                utils.mfaalog.debug(
                    f"{tag} ⚠️ 第{rounds}轮 画面未改变 (diff={diff:.2f}) "
                    f"— 重试 {loops + 1}/{cfg['loop_limit']}"
                )
            else:
                streak += 1
                if streak < cfg["unchanged_streak"]:
                    utils.mfaalog.debug(
                        f"{tag} ⚠️ 第{rounds}轮 画面未改变 (diff={diff:.2f}) "
                        f"— 复检中 {streak}/{cfg['unchanged_streak']}"
                    )
                    continue
                act = cfg["on_unchanged"]
                utils.mfaalog.debug(
                    f"{tag} 🛑 第{rounds}轮 画面未改变 (diff={diff:.2f}) "
                    f"— 已连续 {streak} 次确认 → {act}"
                )

            if act != "loop":
                if diff >= cfg["threshold"]:
                    result = "画面已变化，继续执行" if act == "next" else "画面已变化，结束本次尝试"
                else:
                    result = "画面未变化，结束本次尝试"
                utils.mfaalog.info(f"{tag} {result}")
                changed = diff >= cfg["threshold"]
                if not changed and proxy_failures:
                    # bool 照旧（调用方的 on_unchanged 怎么配就怎么走），但账上不认
                    # 这是"没变"：代理有过异常结束，动作可能没发生过。
                    return act == "next", {"outcome": "technical",
                                           "reason": "proxy_abnormal", "rounds": rounds,
                                           "diff": diff, "proxy_failures": proxy_failures}
                return act == "next", {"outcome": "changed" if changed else "unchanged",
                                       "rounds": rounds, "diff": diff,
                                       "proxy_failures": proxy_failures}

            loops += 1
            if loops >= cfg["loop_limit"]:
                utils.mfaalog.warning(f"{tag} 已达到尝试次数上限，结束本次操作")
                utils.mfaalog.debug(
                    f"{tag} 🛑 loop 已达上限 {cfg['loop_limit']} → {cfg['loop_exhausted']}"
                )
                last = "changed" if diff >= cfg["threshold"] else "unchanged"
                if last == "unchanged" and proxy_failures:
                    return cfg["loop_exhausted"] == "next", {
                        "outcome": "technical", "reason": "proxy_abnormal",
                        "rounds": rounds, "loops": loops, "last": last,
                        "proxy_failures": proxy_failures}
                return cfg["loop_exhausted"] == "next", {
                    "outcome": "loop_exhausted", "rounds": rounds, "loops": loops,
                    "last": last, "proxy_failures": proxy_failures}

    # ------------------------------------------------------------------
    # 代理执行
    # ------------------------------------------------------------------
    def _fire(self, context: Context, cfg: dict, tag: str, rounds: int):
        """执行 proxy。返回 (跑起来没有, 非正常结束没有)。

        没跑起来应立即中止；非正常结束照旧让帧差分说话，只是把这次污染报回去，
        由 _loop 决定阴性结论还算不算数（bool 不受影响）。

        proxy 可以是一条节点链（override 里的 next / on_error 不剥），整体当一个 try 块看待：
        链内部怎么失败的不做区分，因为动作可能已部分生效，让帧差分说话。
        """
        node = cfg["proxy_node"]
        detail = context.run_task(node, cfg["proxy_override"])
        # 旧版把返回值整个丢弃 → 代理节点写错/被禁用时动作压根没发生，而前后两帧必然
        # 一致 → diff=0 → 被判成"画面没变" → 配置错误就这样被静默翻译成了业务结论。
        if detail is None:
            utils.mfaalog.error(f"{tag} 动作未执行：代理节点 {node} 未能启动")
            utils.mfaalog.debug(
                f"{tag} ❌ 第{rounds}轮 代理节点 [{node}] 未能启动"
                f"（节点不存在/被禁用/正在停止），动作未执行"
            )
            return False, 0
        if not detail.status.succeeded:
            utils.mfaalog.warning(f"{tag} 代理节点 {node} 非正常结束，动作可能未生效")
            utils.mfaalog.debug(f"{tag} 第{rounds}轮 代理节点 [{node}] 非正常结束")
            return True, 1
        return True, 0

    # ------------------------------------------------------------------
    # 帧差分
    # ------------------------------------------------------------------
    def _grab(self, context: Context, roi, tag: str):
        """截图并裁剪 detect_roi。失败返回 (None, 原因) —— 不得降级成"画面没变"。"""
        img = context.tasker.controller.post_screencap().wait().get()
        if img is None or img.size == 0:
            utils.mfaalog.error(f"{tag} ❌ 截图获取失败")
            return None, "screencap"
        area = self._parse_area(roi, img.shape)
        if area is None:
            utils.mfaalog.error(f"{tag} 画面检查失败：检测区域无效")
            utils.mfaalog.debug(f"{tag} detect_roi {roi} 在 {img.shape[1]}x{img.shape[0]} 画面上取不到有效区域")
            return None, "roi"
        x, y, w, h = area
        return img[y : y + h, x : x + w], ""

    def _diff(self, img1, img2, tag: str):
        """平均绝对差(MAD)。无法比对时返回 None —— 旧版这里返回 0.0("数学上撒谎，
        业务上安全")，那个"安全"只在"没变 = 提前跳出"时成立；本类的 on_unchanged
        可以配成 next，同一个谎就变成"假装成功"了，所以必须让它可区分地失败。"""
        if img1 is None or img2 is None:
            utils.mfaalog.error(f"{tag} ❌ 比对失败：有一帧为空")
            return None
        if img1.shape != img2.shape:
            utils.mfaalog.error(f"{tag} 比对失败：两帧尺寸不一致")
            utils.mfaalog.debug(f"{tag} 两帧尺寸: {img1.shape} vs {img2.shape}")
            return None
        # 空切片过得了上面的尺寸检查（两帧同为 (h,0,3)），而 np.mean 对空数组返回 nan，
        # nan >= threshold 恒为 False —— 又变回"静默判成画面没变"。_parse_area 已从源头
        # 堵死，这里是最后一道，不靠上游正确性。
        if img1.size == 0:
            utils.mfaalog.error(f"{tag} 比对失败：检测区域为空")
            utils.mfaalog.debug(f"{tag} ROI 尺寸: {img1.shape}")
            return None
        # 转 float 防 uint8 减法溢出（2 - 5 会变成 253）。不转灰度，直接对 BGR 三通道
        # 求均值 —— 效果与加权灰度一致，甚至更灵敏。
        return float(np.mean(np.abs(img1.astype(float) - img2.astype(float))))

    def _parse_area(self, area, img_shape):
        """按框架 ROI 规则把 [x,y,w,h] 转成 numpy 可用的绝对坐标。画面退化时返回 None。

        ⚠️ x/y 的上界是 **边长-1** 而不是边长：钳到边长本身时 w/h 的 max(1,...) 仍会切出
        空数组（img[y:y+1, w_img:w_img+1]），而空数组一路畅通到 _diff 变成 nan，最终被
        判成"画面没变"。上界收一格，切片必含至少一个像素。
        """
        x, y, w, h = area
        h_img, w_img = img_shape[:2]
        if w_img < 1 or h_img < 1:
            return None

        # 负 x/y：从右/下边缘起算
        if x < 0:
            x += w_img
        if y < 0:
            y += h_img
        # 负 w/h：取绝对值，(x,y) 视为右下角
        if w < 0:
            w, x = abs(w), x - abs(w)
        if h < 0:
            h, y = abs(h), y - abs(h)
        # 0 w/h：延伸到边缘
        if w == 0:
            w = w_img - x
        if h == 0:
            h = h_img - y

        x = max(0, min(int(x), w_img - 1))
        y = max(0, min(int(y), h_img - 1))
        w = max(1, min(int(w), w_img - x))
        h = max(1, min(int(h), h_img - y))
        return x, y, w, h


@AgentServer.custom_recognition("SmartActionOutcome")
class SmartActionOutcome(CustomRecognition):
    """只读结局账：本任务里某 SmartAction 节点最后一次运行是不是指定的结局。

    本文件在 action 包里却注册一个识别器，counter.py 已有同款先例（一个文件
    同时注册 CheckTag 识别和 UpdateTag 动作），main.py 导入 action 即完成注册。

    不看图、不截图、不重试。账上没这笔（没跑过 / 不是本任务跑的 / 节点名写错）
    和参数错、异常一样，一律不通过 —— 门要的是阳性证据，缺证据就是没证据。
    """

    def analyze(self, context, argv):
        here = getattr(argv, "node_name", "?")
        tag = f"[SmartActionOutcome:{here}]"

        def miss(reason, **kw):
            detail = {"result": "miss", "reason": reason}
            detail.update(kw)
            utils.mfaalog.debug(f"{tag} 不通过 {detail}")
            return CustomRecognition.AnalyzeResult(box=None, detail=detail)

        try:
            raw = getattr(argv, "custom_recognition_param", None)
            try:
                params = raw if isinstance(raw, dict) else json.loads(str(raw or "").strip() or "{}")
            except (ValueError, TypeError) as e:
                utils.mfaalog.error(f"{tag} 参数不是合法 JSON: {raw!r} ({e})")
                return miss("bad_param", param=repr(raw))
            if not isinstance(params, dict):
                return miss("bad_param", param=repr(raw))

            node = params.get("node")
            want = params.get("outcome")
            want = [want] if isinstance(want, str) else want
            if not isinstance(node, str) or not node:
                utils.mfaalog.error(f"{tag} 缺少 node 参数: {params!r}")
                return miss("bad_param", param=repr(raw))
            if (not isinstance(want, list) or not want
                    or any(w not in _OUTCOMES for w in want)):
                # 拼错结局名必须响：静默不通过的话，门永远不开还没人知道为什么。
                utils.mfaalog.error(f"{tag} outcome 只接受 {_OUTCOMES}（或其数组），实际: {want!r}")
                return miss("bad_param", param=repr(raw))

            task_id = getattr(getattr(argv, "task_detail", None), "task_id", 0)
            entry = _read_outcome(task_id, node)
            if entry is None:
                return miss("no_outcome", node=node, task_id=task_id, want=want)
            if entry["outcome"] not in want:
                return miss("outcome_mismatch", want=want, **entry)
            utils.mfaalog.debug(f"{tag} 通过 want={want} {entry}")
            return CustomRecognition.AnalyzeResult(
                box=(0, 0, 0, 0), detail={"result": "hit", "want": want, **entry})
        except Exception as e:
            utils.mfaalog.error(f"{tag} 异常: {e}")
            return miss("exception", error=str(e))


@AgentServer.custom_action("QuizListDiagnostic")
class QuizListDiagnostic(CustomAction):
    """问答打标/未证实出口后的列表区 OCR 留账(只记账,不进任何判据)。

    遮挡(盖列表没盖标题)和「开始答题」持续漏认,三腿门都分不开,而问答页
    从装机以来一帧都没见过(小活动不在档期,12-31 才回归),凭猜写正证据腿
    只会把真完成挡死或把遮挡放行。所以先留账:出口走完后把列表区 OCR 的
    token/框/分数原样打一行固定格式日志。遮挡那晚 token 会是空的或对不上的
    ——损失从静默变成当晚可查;12-31 真页面出现后,正证据腿拿这些 token
    当量测,不拿想象当量测。本动作永远回 True,截图/OCR/日志失败只记一行,
    不挡路、不打标、不点任何东西。
    """

    def run(self, context: Context, argv: CustomAction.RunArg) -> bool:
        try:
            import json as _json
            raw = getattr(argv, "custom_action_param", None)
            params = raw if isinstance(raw, dict) else _json.loads(str(raw or "{}"))
            phase = str(params.get("phase") or "?") if isinstance(params, dict) else "?"
        except Exception:
            phase = "?"
        tokens = []
        error = None
        try:
            image = context.tasker.controller.post_screencap().wait().get()
            if image is None:
                raise RuntimeError("screencap_failed")
            reco = context.run_recognition("SeasonEvent_MiniGame_Quiz_List_Ocr", image)
            for item in getattr(reco, "all_results", None) or []:
                box = getattr(item, "box", None)
                if box is not None and not isinstance(box, (list, tuple)):
                    box = [getattr(box, "x", 0), getattr(box, "y", 0),
                           getattr(box, "w", 0), getattr(box, "h", 0)]
                tokens.append({"text": getattr(item, "text", "") or "",
                               "score": getattr(item, "score", None),
                               "box": list(box) if box else []})
        except Exception as exc:
            error = type(exc).__name__
        try:
            import json as _json
            utils.mfaalog.info(
                f"[QuizListDiagnostic] phase={phase} error={error} "
                f"tokens={_json.dumps(tokens, ensure_ascii=False)} "
                f"accounting_only=true")
        except Exception:
            pass
        return True
