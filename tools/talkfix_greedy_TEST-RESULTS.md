# 谈心贪心扫描修复离线测试结果（fix/daily-intimacy-greedy-20261103）

- 分支：fix/daily-intimacy-greedy-20261103（自 fix/daily-intimacy-failclosed-20261031 @ ac80f385 拉出）
- 基线对照：ac80f385 版 Daily.json（md5 bb3eac3528d9806e4c63ad51fe9fa628）
- 测试脚本：tools/talkfix_greedy_test.py（结构 S + 逻辑模拟 C，纯离线，不碰游戏）
- 运行命令：python3 tools/talkfix_greedy_test.py assets/resource/base/pipeline/Daily.json /tmp/daily_failclosed.json
- 结论：ALL GREEN（结构 35 项 + 逻辑 8 项 = 43 项全过）

## 覆盖清单

- S1-S2：节点总数 = 基线 +7；7 个新节点在位；除 3 个改动节点外其余节点与基线逐项一致。
- S3：目录 next 顺序 Exhausted < Up < Scroll_Ck < Switch_Turn < AllCapped_CkSet。
- S4-S7：Switch_Turn 改走翻页计数；翻页闸 Scroll 步数达 6（inverse）；滑屏参数与原 Swip 逐项一致；滑屏出口 = 复位节点 + fail-closed；复位只复位 Set 与 Scroll 步数、不复位 Turn。
- S8-S11：Up_MSG 正常 next 未动 + 超时 15000 + 快速谈兜底；快速谈心钮 ROI [1047,631,119,36]；快速确认窗与 Up_MSG 同 ROI/文案 + 超时 + 死钮前进；快速结算等待目录头复现后经翻页计数前进、超时亦前进。
- S12：7 个新节点与 Unfinished 出口均无 MarkComplete；正常出口 End 仍打标；Exhausted/End/Up/Sub_Number/Sub_LV 未动。
- C1：可谈对象在第二页时，旧逻辑 100 转触顶未完成、新逻辑翻页后谈成 2 次正常完成。
- C2：全员耗尽 + 剩余>0 → fail-closed 未完成、无打标、有界终止。
- C3：剩余=0 入场 → 立即正常完成、零 Turn。
- C4：普通死钮 + 快速可用（11-02 尤里/马莫尼勒型）→ 经快速谈完成。
- C5：双钮皆死（11-03 白雷尤里型）→ 跳过不挂死、最终 fail-closed。
- C6：Lv.20 Max 对象 Up 不命中、零谈成。
- C7：87 人名册全覆盖，可谈对象在第 80/86 位时 Turn <100 谈成。

## 模型修正记录（测试过程中的真实发现）

- 首版逻辑模拟在 C1/C2/C5/C7 全部 HANG：原因是模型把“锚点越过当页末行后选区仍停在末位死钮对象”写死了，导致 Up 恒命中、Turn 永不触顶。
- 修正：锚点越页后选区失效（sel=None）。佐证：11-02/11-03 夜 AllCapped 确实触发——若选区恒在死钮对象上，Up 将恒命中、AllCapped 永无触发机会。
- 该修正同时是实战待验点：若实机上越页后选区仍停在末位对象且 Up 恒命中，则 Turn 触顶时 AllCapped 可能被 Up 抢占而出现超时空转，须在实战首验中观察 Turn=100 附近的行为。

## 未验证项（离线无法证实，须实战首验）

1. MAA on_error 触发语义：本修复假定识别失败/超时也走 on_error（Up_MSG 超时→FastTalk、FastTalk_Ck 超时→前进、Swip_Page 滑不动→Unfinished）；若 MAA 仅在动作失败时触发 on_error，快速兜底分支永不触发（正常路径不受影响）。
2. 快速钮 ROI [1047,631,119,36] 与确认窗框由 11-01 设备框 /1.5 换算，未经逐帧重算。
3. 每页 6 行、滑距沿用原 Swip（约 5 行）为推断；若实机行距/滑距不同，覆盖仍有界（Turn 100 + 到底 fail-closed），但可能多空点或多翻页。
4. 约 20 秒/转的周期耗时来源未定案（默认 20 秒等待或双 OCR 耗时二选一），本次未优化。
5. 实战首验必须覆盖：有剩余次数的日常段；首屏下可谈者翻页命中；普通死钮 + 快速可用兜底；到底 fail-closed；正常完成路径不受影响。未过实战验不算修好（验收两段制）。

## 原始输出

PASS S1 节点总数 = 基线 + 7
PASS S1 新节点在位 Daily_Intimacy_Scroll_Inc
PASS S1 新节点在位 Daily_Intimacy_Scroll_Ck
PASS S1 新节点在位 Daily_Intimacy_Swip_Page
PASS S1 新节点在位 Daily_Intimacy_Scroll_Reset
PASS S1 新节点在位 Daily_Intimacy_FastTalk
PASS S1 新节点在位 Daily_Intimacy_FastTalk_Ck
PASS S1 新节点在位 Daily_Intimacy_FastTalk_Done
PASS S2 除 3 个改动节点外其余节点与基线逐项一致
PASS S3 目录 next 顺序：Up < 翻页闸 < Switch_Turn < AllCapped
PASS S3 Exhausted 排在 Up 之前
PASS S4 Switch_Turn.next 改走翻页计数
PASS S4 翻页计数节点：Scroll 步数 +1 后走下一位
PASS S5 翻页闸：Scroll 步数达 6（inverse）才触发
PASS S6 翻页滑屏参数与原 Swip 逐项一致
PASS S6 翻页滑屏出口：复位节点 + fail-closed（非回主界面空转）
PASS S7 翻页复位：只复位 Set 与 Scroll 步数，不复位 Turn
PASS S8 Up_MSG：正常 next 未动 + 超时 15000 + 快速谈兜底
PASS S9 快速谈心钮：ROI 落在快速钮（720p 由 11-01 实测设备框 /1.5 换算）
PASS S10 快速确认窗：与 Up_MSG 同 ROI/文案 + 超时 + 死钮前进
PASS S11 快速结算等待：目录头复现后经翻页计数前进，超时亦前进
PASS S12 新节点无 MarkComplete：Daily_Intimacy_Scroll_Inc
PASS S12 新节点无 MarkComplete：Daily_Intimacy_Scroll_Ck
PASS S12 新节点无 MarkComplete：Daily_Intimacy_Swip_Page
PASS S12 新节点无 MarkComplete：Daily_Intimacy_Scroll_Reset
PASS S12 新节点无 MarkComplete：Daily_Intimacy_FastTalk
PASS S12 新节点无 MarkComplete：Daily_Intimacy_FastTalk_Ck
PASS S12 新节点无 MarkComplete：Daily_Intimacy_FastTalk_Done
PASS S12 Unfinished 出口无 MarkComplete
PASS S12 正常出口 End 仍打标
PASS S12 未动节点：Daily_Intimacy_Exhausted
PASS S12 未动节点：Daily_Intimacy_End
PASS S12 未动节点：Daily_Intimacy_Up
PASS S12 未动节点：Sub_Intimacy_Number
PASS S12 未动节点：Sub_Intimacy_LV
PASS C1 旧逻辑：首屏外可谈对象不可达，100 转触顶未完成
PASS C1 新逻辑：翻页后谈成 2 次、正常完成、Turn 未满
PASS C2 全员耗尽：fail-closed 未完成、无打标、有界终止
PASS C3 剩余 0：立即正常完成、零 Turn
PASS C4 普通死钮快速可用：经快速谈完成、至少 1 次快速谈
PASS C5 双钮皆死：跳过该对象、不挂死、最终 fail-closed
PASS C6 Max 对象：Up 不命中、零谈成
PASS C7 87 人全覆盖：第 80/86 位可谈对象在 Turn 100 内谈成

ALL GREEN

## 2026-12-07 扩展（督导工单：12-06 轮换池误判完成根因，离线段）

- 背景：2026-12-06 夜现行 live（Daily.json md5 c6d0d5ff）谈心段 Switch_Turn 12 人轮换池全满即经 AllCapped 退出、段被日报当作完成，池外未满成员漏谈、剩余 3 次靠门 C 人工补谈（贝妮卡/布莱德/尤里）才归零。本节为旧分支对账＋判据落字＋根因断言扩展；未部署、未 push，实机段另行排期。
- 旧分支对账结论：
  - (a) 池外未满成员纳入发现——**覆盖（图结构＋模拟）**。live 的 CatalogCard.next 次序为 Switch_Set→Exhausted→Up→Switch_Turn(max 12)→AllCapped_CkSet→Swip：Switch_Turn 在 Turn<12 时恒命中、Swip 被全程遮蔽；Turn 达 12 后 AllCapped_CkSet/CkTurn（max 12、inverse）又抢在 Swip 之前触发 Unfinished 退出——名册永不翻页，发现范围只有首屏约 12 个 person-step。本分支把 Scroll_Ck 插在 Up 与 Switch_Turn 之间：每 6 步下一位触发 Swip_Page 翻页，Scroll_Reset 只复位 Set+Scroll、Turn 预算（100）跨页保留，滑到底走 fail-closed；C1/C7 已模拟第二页与第 80/86 位可达，新增 C9 模拟「首屏 12 人全满＋第二页 3 人可谈、剩余 3」翻页后谈完归零。
  - (b) 完成判据改实读——**覆盖（图级审计）**。live 与本分支同源：MarkComplete 全图恰一处（Daily_Intimacy_End），End 唯一入边为 Exhausted（亲密度页顶栏剩余次数 OCR，roi [1029,30,24,28]、expected ^0）；AllCapped（池/闸耗尽）在两边都走 Unfinished、不打标。即判据本身已是「实读为 0」，12-06 的实际缺口是发现路径（池外不可达）使段在剩余 3 时以 fail-closed 退出、被流程当作完成。本次把判据落字并加机器证明（S12b/S12c/S13）。
- 本次改动（commit 见分支 tip）：
  - Daily.json 两节点（tools/talkfix_criterion_apply.py 手术式编辑）：Exhausted 增 desc 明示唯一完成闸与「池耗尽仅中间信号」；AllCapped_CkTurn 的 focus 旧文案「走补丁出口打标完成」（与行为相反）订正为「走补丁出口、未打标完成（fail-closed）」。两节点的 roi/判据/闸值/出口经 S12b/S12c 断言与基线一致、未动。
  - patches/manifest.json：新增条目 daily-intimacy-completion-criterion-20261207（含 deploy_notes：现行 live 双闸 max 为 12、部署时按 12 改 100；Rec_Intimacy_Tpl 的 threshold 0.8 + order_by Score 不在 edits 范围、部署保留；live 部署一律节点级 edits 不整文件覆盖）；greedy 条目 verify 计数订正为 S1-S13 + C1-C10。
  - tools/talkfix_greedy_test.py：TOUCHED 增 Exhausted/AllCapped_CkTurn（共 5 节点）；simulate 支持 turn_cap 参数与首次翻页时剩余记录。
- 新增断言（8 项）：
  - S12b：Exhausted 完成判据落字且 roi/expected/next 与基线一致。
  - S12c：CkTurn focus 已订正且闸值/出口与基线一致。
  - S13 ×3：全图 MarkComplete(Daily_Intimacy) 恰一处＝End；End 唯一入边＝Exhausted；Switch_Turn.max == CkTurn.max（双闸同值防脱节）。
  - C8：live 型（Turn 上限 12、无翻页）根因复现——池满退出、池外可谈不可达、0 谈成、未打标、Turn 恰 12。
  - C9：池全满＋池外未满（新逻辑）——首次翻页时剩余仍为 3（池耗尽未标完成）、翻页后续发现、谈成 3 次、归零才打标。
  - C10：多页全死＋剩余 3——翻到底 fail-closed、无打标、有界终止（剩余实读非 0 不得标完成）。
- 结果：结构 39 项 + 逻辑 11 项 = **50 项 ALL GREEN**（原 43 项全数保持绿）。原始输出存 tools/talkfix_greedy_test_output_20261207.txt。
- 待实机定版点位（实机段清单）：
  1. 每页行数（模型按 6 行/页）与 Swip_Page 滑距（沿用原 Swip begin [129,615]→end [129,188]）：滑后首行须恰为下一页首人、不重不漏，须逐帧定版。
  2. 快速谈心钮 ROI [1047,631,119,36] 与 FastTalk_Ck 框 [662,405,118,118]：由 11-01 设备框 /1.5 换算，未逐帧重算。
  3. Exhausted 剩余次数 OCR roi [1029,30,24,28] 在现行 UI 的读数稳定性：须以实机帧证该 roi 读数与亲密度页顶栏剩余次数一致（12-06 门 C 人工实读剩余 3 的同位读数未在脚本侧验证）。
  4. MAA on_error 触发语义（识别失败/超时是否走 on_error）：Up_MSG 超时→FastTalk、Swip_Page 滑不动→Unfinished 两处依赖。
  5. 锚点越页后选区失效（sel=None）假设：若实机选区停在末位对象且 Up 恒命中，Turn=100 附近可能超时空转，首验须观察。
  6. 部署锚点：现行 live 双闸 max=12（条目原文 6），部署脚本须按现行值改 100 并在部署后直读回读两处 max。

## 原始输出（2026-12-07 扩展后全量）

PASS S1 节点总数 = 基线 + 7
PASS S1 新节点在位 Daily_Intimacy_Scroll_Inc
PASS S1 新节点在位 Daily_Intimacy_Scroll_Ck
PASS S1 新节点在位 Daily_Intimacy_Swip_Page
PASS S1 新节点在位 Daily_Intimacy_Scroll_Reset
PASS S1 新节点在位 Daily_Intimacy_FastTalk
PASS S1 新节点在位 Daily_Intimacy_FastTalk_Ck
PASS S1 新节点在位 Daily_Intimacy_FastTalk_Done
PASS S2 除 5 个改动节点外其余节点与基线逐项一致
PASS S3 目录 next 顺序：Up < 翻页闸 < Switch_Turn < AllCapped
PASS S3 Exhausted 排在 Up 之前
PASS S4 Switch_Turn.next 改走翻页计数
PASS S4 翻页计数节点：Scroll 步数 +1 后走下一位
PASS S5 翻页闸：Scroll 步数达 6（inverse）才触发
PASS S6 翻页滑屏参数与原 Swip 逐项一致
PASS S6 翻页滑屏出口：复位节点 + fail-closed（非回主界面空转）
PASS S7 翻页复位：只复位 Set 与 Scroll 步数，不复位 Turn
PASS S8 Up_MSG：正常 next 未动 + 超时 15000 + 快速谈兜底
PASS S9 快速谈心钮：ROI 落在快速钮（720p 由 11-01 实测设备框 /1.5 换算）
PASS S10 快速确认窗：与 Up_MSG 同 ROI/文案 + 超时 + 死钮前进
PASS S11 快速结算等待：目录头复现后经翻页计数前进，超时亦前进
PASS S12 新节点无 MarkComplete：Daily_Intimacy_Scroll_Inc
PASS S12 新节点无 MarkComplete：Daily_Intimacy_Scroll_Ck
PASS S12 新节点无 MarkComplete：Daily_Intimacy_Swip_Page
PASS S12 新节点无 MarkComplete：Daily_Intimacy_Scroll_Reset
PASS S12 新节点无 MarkComplete：Daily_Intimacy_FastTalk
PASS S12 新节点无 MarkComplete：Daily_Intimacy_FastTalk_Ck
PASS S12 新节点无 MarkComplete：Daily_Intimacy_FastTalk_Done
PASS S12 Unfinished 出口无 MarkComplete
PASS S12 正常出口 End 仍打标
PASS S12 未动节点：Daily_Intimacy_End
PASS S12 未动节点：Daily_Intimacy_Up
PASS S12 未动节点：Sub_Intimacy_Number
PASS S12 未动节点：Sub_Intimacy_LV
PASS S12b Exhausted 完成判据落字：唯一完成闸=剩余次数实读 0，roi/判据/出口未动
PASS S12c CkTurn focus 已订正：未打标完成（fail-closed），闸值/出口未动
PASS S13 全图 MarkComplete(Daily_Intimacy) 恰一处：Daily_Intimacy_End
PASS S13 End 唯一入边 = Exhausted（剩余实读 0）
PASS S13 双闸同值：Switch_Turn.max == CkTurn.max（防脱节）
PASS C1 旧逻辑：首屏外可谈对象不可达，100 转触顶未完成
PASS C1 新逻辑：翻页后谈成 2 次、正常完成、Turn 未满
PASS C2 全员耗尽：fail-closed 未完成、无打标、有界终止
PASS C3 剩余 0：立即正常完成、零 Turn
PASS C4 普通死钮快速可用：经快速谈完成、至少 1 次快速谈
PASS C5 双钮皆死：跳过该对象、不挂死、最终 fail-closed
PASS C6 Max 对象：Up 不命中、零谈成
PASS C7 87 人全覆盖：第 80/86 位可谈对象在 Turn 100 内谈成
PASS C8 根因复现（live 型 12 池无翻页）：池满退出、池外可谈不可达、未打标
PASS C9 池全满+池外未满：翻页发现后续、谈成 3 次、归零才打标
PASS C10 剩余实读非 0：多页翻到底仍未完成、无打标、有界终止

ALL GREEN

## 2026-12-08 续修（完成闸生产不可读：整行判据 + only_rec 关闭）

背景：2026-12-07 生产首验——翻页发现成立（Switch_Turn 终值 24、池外成员被谈），但完成闸 Daily_Intimacy_Exhausted 全程 Succeeded 0 次、段 fail-closed 未打标，门 C 人工补谈约 6 次才归零（日报补记口径）。

根因（定案，非猜测）：
- maafw 轮转日志（2026-12-07 18:00:32–18:03:18）全量提取：Exhausted 共 31 次唯一求值、全 Failed，reco box 恒为 roi 本身 [1135,25,24,28]，读数 X/A/福/7/一/K/6/R/大/万/业/1/空，score 0.08–0.59。
- 生产帧（on_error 2026.12.07-18.03.39 Daily_Intimacy_Scroll_Ck，角色详情页）实证：顶栏计数行在详情页白面板头部（引擎宽框 OCR 行盒 [886,33,160,20]、「今日剩余谈心次数0」score 0.999）；而 roi [1135,25,24,28] 落在详情页右上角角色头像缩略图（发丝纹理）上——12-07 的 roi 修正只在目录列表页帧（talk-page-1280.png， digit 盒 [1140,29,13,17]）上验证，列表页 digit 位置 ≠ 详情页行位置，求值又恒在详情页发生（RedHeart 进详情页、Talk_Out 后仍在详情页），故离线绿、生产红。
- 列表页行盒 [1005,28,148,20]（「今日剩余谈心次数|0」），与详情页行盒不同位——单一紧框无法覆盖两页。

修法（tools/talkfix2b_apply.py，幂等、节点 span 内四字段手术）：
- roi → [855,15,405,65]（整行覆盖两页顶栏行）；expected → ["谈心次数\\s*\\|?\\s*0$"]（整行行尾实读 0）；only_rec → false；desc 换整行判据口径。
- 中间教训一：紧框候选 roi 在详情页上读头像纹理（引擎复算 M/Z/1 等），且窄框裁切会把「|」与 0 并读成「10」（roi [868,24,192,38] 实测读「…次数10」）——紧框路线整体否决。
- 中间教训二：首版整行部署（only_rec 仍 true）帧测试 FAIL——only_rec=true 时 OCR 整框单行直读（不做检测），同样把「|」并成「1」读出「今日剩余谈心次数10」（score 0.979，maafw 帧测试日志实证）。整行判据必须 only_rec=false 走检测+识别。
- 裸 ^0$ 否决：宽框内列表页顶栏角标「0」（[865,12,19,21]）会被单独读出并误命中（宽框求值实证），故只用整行正则、无裸数字回退。

验证：
- 结构/逻辑：talkfix_greedy_test.py 全绿 59 项（原 50 项全保绿；S12b 改整行判据新口径——roi/expected 与基线一致断言被续修有意取代，同 12-07 roi 修正处理；新增 S14 正则行为矩阵 9 项：命中 0/|0/空格|0、不命中 3/6/10/30/|30/空格3）。原始输出存 talkfix_greedy_test_output_20261208.txt。
- 帧级（tools/talkfix2_frame_test.py + fixtures/talkfix2/ 三张生产帧，对 live bundle 求值节点本体）：部署前旧节点——详情页剩余 0 帧 no-hit（节点级复现生产失败）、列表页 0 帧命中、详情页 3 帧 no-hit；部署后——三帧全 PASS（详情页 0 HIT 行盒 [862,33,185,21]、详情页 3 no-hit、列表页 0 HIT 行盒 [1002,28,151,21]）。
- 方法注记：资源树拷贝到异地目录（stage-fork-base）后 OCR 模型加载失败（OCRResMgr: det/rec 为空、ocrer_ is null），其 verbatim 帧测试 no-hit 是假象——帧测试只能对 live bundle 本体跑（与 12-07 diag 同口径）。
- 部署：live Daily.json md5 4e1327d9f6ca68c5d32377009dd90734 → 40240dd14bdc603401e6cfd710399f0a（103 节点、深比较仅 Exhausted 四字段、CRLF 1788 行不变）；备份 Daily.json.bak-20261208-talkfix2（部署前）/.bak-20261208-talkfix2-mid（中间版，勿用）。

未验证项：生产首验待 2026-12-08 晚日常批次 C 谈心段（终态按「脚本实谈数/人工补数」单列）；两位数剩余（10–30）的整行读数形态无生产帧样本，以 S14 正则矩阵 + 整行引擎读数规律（完整数字结尾）推定不误命中，生产遇两位数开局时以当晚日志复核。
