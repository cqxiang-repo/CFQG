# 修复验证报告 — 2026-11-23

当前软件版本 1.2.0，protocol_version=objective_v2，contract_revision=scoped_targets_v3。原 Random 基线提交 bbd5214e4994eef254b96a31e796830564dd200b；本轮六项修订基于 e21202be94f832dd8bc296c1ba64773c365fb647。

## 已完成的软件验证

`python scripts/run_tests.py`：97 项离线测试通过（上一修订 76 项，加本轮 21 项）。保留原始 43 项测试、旧 V1 固定动作序列、HTTP/解析失败预算、缓存隔离与后处理恢复测试。

| 本轮问题 | 回归证据 |
|---|---|
| Filled FE 假设被当事实 | 原 Claim 值为 claim_asserted_value，ATOMIC Filled 值为 hypothetical_value，未链接来源为 unverified_value；Target/Feasibility/Family/Generation 接收相同标记；非 Claim 来源不得提升为 asserted_in_claim |
| 跨节点模态并集 | 否定父节点与愿望子节点的 local_modality 分离；多跳来源链与 entity_reference 保留 uncertain 作用域；旧合并模态不被解释为新的局部语义 |
| 发现与最终覆盖 Family 混算 | 发现 10、仅一个成功输出时分别为 10/1；3 个成功输出都属同一 Family 时仍为 10/1；全部生成失败时 selected=0；JSON/Markdown 报告同步验证 |
| 同 Family 不同 Candidate 重复 | variant_index=1 仍收到同 Family 历史前提和问题；相同前提或问题检测重复；语义近似待人工评价；不同 Family 不共享历史 |
| 可核实性冒充区分力 | potentially_checkable 与 conditionally_valid 独立命名；valid 仅兼容别名；交通事故可核实例子不获得区分力标签；模型额外输出与缓存伪造 discriminability 被拒绝 |
| Candidate 来源不清 | 区分两种 Slot、Filled Anchor、Hypothetical Node、Direct Claim Anchor 与实体引用；保留创建/分解来源与机制；逐来源计数、条件可核实率、重叠 Family 与共享/直接成本；Slot-only 消融不改变 Random 搜索/分解动作与预算 |

原始代码 seed=42 借车样例的 12 步动作 golden fixture 仍与新 legacy_v1 运行逐步相同。相同合法动作池下，RandomPolicy 与原 rng.choice 的 RNG 转移一致。新的 Prompt/语义契约会改变真实模型 Tail 和后续动作池，不能声称新版真实语义输出与旧版本相同。

## 已完成的 Mock 验证

8 条显式双目标示例（identity/veracity 各 4 条）通过批量 CLI：8/8 软件状态 success；CSV、JSONL、Markdown 与分目标 summary 成功导出。自动检查 Target 的 hypothetical_value 与 hypothetical 状态一致，selected_family_count 不超过格式成功数，potentially_discriminative 和 empirically_discriminative 仍为 null，semantic_verified=0。

Mock 只提供合成协议响应，不是自然语言质量实验，也不是已认可的 Benchmark。新修订有独立缓存命名空间与 manifest revision；旧修订后处理恢复明确要求使用原提交，避免静默混合标签。

## 未建立的科研结论

本轮没有执行新的付费真实 API 质量实验，没有人工 Pilot 或知情者/冒充者对照实验。没有建立 ATOMIC 语义精度/召回、挑战实际有效率、实证区分力、不同来源的因果收益、评价者一致性或策略优越性结论。格式成功、条件可核实、Family 覆盖与实证有效性必须分别报告。

局部模态和自然语言关系仍需要语义审核；inherited_scope 的 uncertain 不等于已经正确判断作用域延续。相同 Family 内缺乏精确重复也不等于已证明多样性。当前理论区分力/实证区分力字段为空，独立证据必须在单独评价中收集。

复核协议与空模板见 evaluation/；本轮接口见 docs/scoped_contract_revision.md。旧真实 API 报告保存在 docs/verification_report_legacy_v1.md，不能与新修订结果混算。
