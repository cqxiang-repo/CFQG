# scoped_targets_v3：六项语义与统计修复

本轮保持 Initialization → Decomposition → Random ATOMIC Search → Feasibility → Family → Generation 流程。不增加模型调用、训练、价值评估器或知识图关系。软件版本 1.2.0；核验协议 objective_v2 内新增独立 contract_revision，隔离旧缓存与恢复。

## 1. Filled 值与事实来源

Candidate/Target/Challenge 传递 value_status。仅来自原始 Initial Claim 创建路径、epistemic_status=asserted 且没有 ATOMIC 边的值可标记 claim_asserted_value（只是 Claim 声称，未核实，并受原句模态/转述作用域限制）。ATOMIC 节点及其引用实体保持 hypothetical，其 Filled FE 是 hypothetical_value；没有原声明来源证据的值为 unverified_value。

保留 Filled Anchor，不将它变成 unknown Slot。Feasibility 的鲜响应、缓存和恢复结果都不能把非 Claim 来源提升为 asserted_in_claim。来源与条件同时进入缓存键和后续 Prompt。

## 2. 局部模态与来源作用域

Node.local_modality 只描述当前节点文本。旧 modality 是 local_modality 的兼容别名。父节点模态不再与子节点做集合并集。inherited_scope 每条记录 source_node_id/source_text/source_local_modality、父子 relation、target_node_id/target_text、source_proposition_only、continuation_to_target=uncertain、changes_target_local_semantics=false。来源链完整保留，但不自动改变子句。

例：A did not attend camping →xWant→ A wanted to attend camping。子节点仅有 want；negated 留在父节点作用域记录，不能读成“不想”。实体引用同样只继承作用域来源，不继承局部 negation/want。自然语言模态标注自身仍可能错误，未声称程序已解决全部作用域解析。

旧图只读导入时，无法拆解的 combined modality 保存在 legacy_combined_scope_unknown 中；不能把旧并集当新局部模态。旧修订的后处理/恢复被明确拒绝，须用原提交复现。

## 3. 发现量与输出覆盖量

| 字段 | 口径 |
|---|---|
| discovered_family_count | 后处理发现的条件可核实 Family 数 |
| selected_family_count | 格式成功的实际最终输出覆盖的不同 Family 数，失败项不计入 |
| selected_candidate_count / selected_target_count | 格式成功输出覆盖的不同 Candidate/Target 数 |
| planned_candidate_count | 分配计划中的不同 Candidate 数，包含后来失败的任务 |
| successful_challenges | 格式成功数量，不是有效独立方向数量 |
| unique_family_count | selected_family_count 的兼容别名，旧版本原含义已废止 |
| family_count | discovered_family_count 的兼容别名 |
| unique_target_count | selected_target_count 的兼容别名 |

即使发现 10 个 Family，3 个成功问题都来自一个 Family，selected_family_count 仍为 1。相似或重复问题不被计作独立有效方向；Family 聚类本身仍需要独立人工审查。旧报表导入时从实际成功输出重算覆盖，不能沿用旧 unique_family_count。

## 4. 同 Family 跨 Candidate 重复

历史按 Family ID 保存 Candidate ID、False Premise、Question 和 call_id。生成后续问题时无论 variant_index 是否为 1 都提供同 Family 历史。不同 Family 不互传历史。

规则匹配到同一前提或问题，标记 family_duplicate_status=exact_duplicate，记录 duplicate_of_call_ids，semantic_quality_status=failed，但 format_success 仍可为 true。没有精确重复但已有同 Family 输出时，一律保留 pending_human_review，不把换词、换对象或不同 Candidate 自动当新方向。词面近似仅提示，不能证明语义重复或多样性。本轮不加入 Judge 或重试。

## 5. 三层评价

potentially_checkable：满足具体条件时可能核实。conditionally_valid：潜在可核实且保留非空条件。旧 valid 仅是 potentially_checkable 兼容别名，不是“挑战有效”。potentially_discriminative：理论上可能区分真实/虚假 Claim；empirically_discriminative：独立对照实验/评价确认区分能力。后两者当前均为 null，表示未评价。

同一个推理 LLM 不能输出区分力标签，也不能通过缓存伪造已验证区分力。道路事故可核实且可构造假前提，仍不证明知情者和冒充者有不同回应。需要后续知情者/冒充者的对照实验、独立标注和证据。

## 6. Candidate 来源与消融接口

source_type 显式区分 unresolved_slot、partial_slot、contrastable_anchor、hypothetical_node、direct_claim_anchor；另外保留 entity_reference 与 unlinked asserted_node，避免假冒 Slot 或原 Claim 来源。source_origin 保留节点创建边、关系、父节点、Claim 根、分解调用/FE role/slot_id；test_mechanism 区分 Slot 值对照、已填值对照、Node Target 抽取、实体方面抽取和 Claim 方面抽取。

candidate_source_metrics.json 分来源导出原始/精确去重数量、潜在可核实数量及比率、发现 Family 贡献、成功输出覆盖 Family/Candidate/Target、Generation 调用及 token/估算费用。不同来源可能贡献同一个 Family，贡献数不可直接相加。混合来源的 Feasibility 批次显示参与来源和共享成本引用；上游搜索/分解整体共享，不伪造逐来源因果费用。缺失 usage 或定价时费用为 null。

candidates.include_source_types=null 默认保留全部；["unresolved_slot","partial_slot"] 是显式 Slot-only 后处理消融。它不改变默认 Random 动作序列或 Expansion/Decomposition 预算。来源收益的科学结论需要另做真实模型多种子实验，本次 Mock 只能确认软件契约。

## 验证边界

新增 test_scoped_semantics_metrics.py 覆盖上述六项，以及原始 Random 固定动作序列与故障恢复回归。未执行新的付费真实 API 实验或人工区分力实验；没有语义正确率、有效挑战比例或区分能力提升的实证结论。
