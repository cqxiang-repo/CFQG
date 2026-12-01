# CFQG V2.0 工程 Pilot 结果

2026-12-01。使用三条历史 BFS 轨迹验证 Replay、数据构建、AFIT 训练和留出集评价。用同一训练 checkpoint 在合成 Claim 上完成搜索和挑战生成的 Mock 验证。 [机器可读汇总](pilot_summary.json)

## 历史 Replay 与数据集

| Claim 来源 | 完整前缀投影后的候选动作 | 本次有效样本 | 技术未知 | 结果 |
|---|---:|---:|---:|---|
| ROCStories | 16 | 5 | 1 | 部分完成 |
| TeleAntiFraud | 17 | 12 | 1 | 部分完成 |
| MSC | 18 | 0 | 1 | 在第一个保留动作停止 |
| 合计 | 51 | 17 | 3 | 写入 20 条记录 |

三个中断点均出现 IFM 将候选判为有效却返回空字段的情况。构建数据时复用这批的 17 条有效样本，以及同一语义环境下 MSC 单步试跑的 1 条有效样本。按 Claim 分组后得到训练 5 条、验证 1 条、留出 12 条，每组各包含一个不同的 Claim。18 条样本中有 11 条 Novel Discovery 正例，已有 Family 的重复发现任务有 18 个正例对。

## AFIT 训练和留出集评价

训练读取冻结的 18 条 IFM v2 样本，使用本地 E5 编码与现有 AFIT 双头模型。在验证损失连续 5 轮未改善后提前停止，共训练 6 轮，最佳验证损失为 1.3829。`best.pt` 的 SHA-256 与评价及端到端验证记录一致，数据集清单和分区文件也通过了哈希校验。

| 任务 | 留出集观测单位 | AUROC | AUPRC | F1 |
|---|---:|---:|---:|---:|
| Novel Discovery | 12 个动作 | 0.7143 | 0.8385 | 0.7368 |
| Family Overlap | 142 个动作与已有 Family 配对 | 0.6160 | 0.1108 | 0.0000 |

留出集来自同一个 Claim。上述指标仅用于工程检查，无法据此估计泛化表现。

## checkpoint 端到端验证

将实际训练的 `best.pt` 接到搜索控制器上，以合成 Claim 和 Mock 语义服务完成 5 步搜索、69 个候选动作评分，生成 2 个模拟挑战（请求上限为 3）。本次 Mock 验证的真实 API 请求数为 0。历史 Replay 与此处的 Mock 端到端验证是分别记录的运行。

## 三次 IFM 中断

对照了本地 `calls/*.json` 的完整系统和用户请求、API 原始响应及解析事件，并核对了失败动作的 Family 快照。三个请求均正常返回，可解析出完整 JSON。供应商均标记 `finish_reason=stop`。下表的空值均为显式 `null`，没有省略字段。 [三次脱敏请求、回复和异常日志](evidence/ifm_failures.json)

| 轨迹 | 历史步 / 投影步、调用 | 候选及三项 Gate | 空字段与异常 | 请求时的 Family |
|---|---|---|---|---|
| ROCStories | 6 / 6，L00012 | C24–C26 是 Giving 的 Giver、Theme、Recipient，匹配 F1/F3/F2。C27 检验给予事件是否发生。四条均为 yes/yes/yes。 | C27 的 `match`、`subject`、`attribute`、`condition` 均为 null，校验器首先报 `Invalid IFM field subject`。 | 已有 14 个。C27 可选 F5、F7、F13，分别仍须核对是否为相同事件检验。 |
| TeleAntiFraud | 13 / 13，L00026 | C54–C61 是 Discussing 的 Speaker(s)、Hearer(s)、Topic、Manner、Time、Place、Medium 及事件是否发生。八条均为 yes/yes/yes。 | 八条均只有 `match` 为 null，异常为 `Invalid IFM field match`。 | 已有 18 个。属性方向各有 13 个可选，事件存在方向有 F6、F9、F12、F16、F17。 |
| MSC | 1 / 1，L00004 | C6–C9 是 Emotion 的 Experiencer、Stimulus、State 及事件是否发生。四条均为 yes/yes/yes。 | 四条均只有 `match` 为 null，异常为 `Invalid IFM field match`。 | 已有 F1–F3，供属性方向判断。C9 的候选 Family 列表为空。 |

v2 系统提示已要求三项全通过时提供四个非空字符串，并在无等价 Family 时使用 `NEW:<group>`。三次实际故障属于字段协议未被遵守。三个成功匹配与同批失败同时出现，以及空可选列表仍返回 null，表明现有输出易出现 Gate 与分组脱节。日志无法判定模型为何选择 null，也无法确定个别候选应该合入哪个 Family。缺失 Subject、Attribute 或匹配会使可检验对象或重叠标签不确定，保留这些约束。v3 用正向对象同时承载四个字段，明确说明候选列表为空也需判断是否应建新组，并为无需额外限制的 Condition 规定 `NONE`。 [v3 系统提示词](../../prompts/ifm.v3.system.txt)

失败批次的 Family 未更新。17 条有效记录之外，有 3 条技术未知动作及 31 个尚未重放的潜在动作。源数据中额外的 MSC 单步样本来自之前成功的独立调用，原三轨迹失败记录仍保留供审计。 [Action–Family Outcomes](evidence/action_family_outcomes.jsonl)

## 真实运行产物与开销

完整重放记录 42 次请求，含 19 次 FGD fallback 和 23 次 IFM。供应商报告输入 70,568、输出 160,685、合计 231,253 Token。已报告的 142,282 推理 Token 包含在输出量内。补入训练集的 MSC 单步另用 4 次请求、17,899 Token。既有日志没有可用价格或实际账单，金额记为未知。 [每条轨迹、阶段与 FGD 统计](evidence/usage_and_fgd.json)

完整重放执行本地 FST 21 次，得到 2 份采用 FrameNet 的分解，触发 19 次 fallback。缓存复用 2 份 fallback 结果后，最终 23 个节点采用 2 份本地分解和 21 份 fallback 分解。 [FGD、Frame、FE、Slot 与 Feasibility](evidence/fgd_candidates.jsonl)

训练和留出结果均以原文件为源，功能字段和标签逐行保留。原 Claim、节点、候选依据和模型自由文本用局部别名代替。源数据未公开，脱敏样本只用于审查。 [脱敏产物索引与校验方法](evidence/README.md)

## 源码指纹与本轮验收

Replay 和数据构建清单的源码 SHA-256 为 `ff1f4bc926dfa427cdb2d06b8786ac0adb6dafb86a68246fafc81ee2c510acfa`。Training 清单为 `02ecf3445001a61d83bc0436e6345d8d3115e793298be005a76dedaf46d70ad2`。两次都以 `d22409c` 为 Git HEAD。`code_revision()` 还对工作树里的 learned_search 顶层 Python 文件做内容哈希。重放之后、训练之前，本地加入了 IFM v3、冻结样本复核入口及运行提示，导致工作树哈希变化。历史日志保存聚合指纹，无法从清单逐文件重建两份旧快照。 [机器可读汇总](pilot_summary.json)

实际 Training 读取已冻结的 v2 数据，checkpoint 保留该数据的原语义指纹 `958338549d8f2204b043a78659962614c1e65c94f9137d463eac45cc0ce5dabc`。本轮将 v3 的实际提示词、约束和预算策略纳入新语义指纹。正常 checkpoint 加载严格匹配当前环境。旧 checkpoint 的离线复核同时校验原数据哈希、原语义指纹、E5 身份、数据契约和 checkpoint 绑定的数据清单。

本轮用原始 checkpoint、原始冻结数据和本地 E5 重跑离线 Mock，得到 5 步、69 个评分动作、2 个模拟挑战及 0 次真实请求。真实服务是否遵守 v3 协议、能取回多少有效样本、实际端到端效果和费用，均待手动验收。 [运行指南与复现命令](../../RUNBOOK.md)
