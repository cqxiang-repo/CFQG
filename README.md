# CFQG：条件化反事实检验问题生成

输入 Experiential Claim 与显式 `verification_objective`，经过语义初始化、Core FE 分解、Random 图搜索、批量条件可行性评价、Family 聚类和问题生成。Python 3.10+，仅使用标准库，无需安装依赖。

当前 `objective_v2` 支持 `identity`（身份/共同经历核验）和 `veracity`（经历内容真假核验）。B 可以不出现在 Claim 中；系统不掌握私人真实事实，ATOMIC 后代始终是假设。`potentially_checkable`/`conditionally_valid` 仅表示满足条件时潜在可核实；`valid` 是前者的兼容别名。`potentially_discriminative` 和 `empirically_discriminative` 在当前推理流程中保持 null（未评价），不能由同一个 LLM 的自评认定。

## 运行

第一次使用，将 `config.example.json` 复制成 `config.json`，填写 API 地址、密钥和六阶段模型 ID。旧的 config.json 先显式迁移，原文件会备份到被 Git 忽略的 `config.pre_repair.local.json`；迁移保留 API、模型、采样、预算等既有配置：

```powershell
python scripts/migrate_config.py --config config.json --protocol objective_v2
python scripts/run_claims.py --check-config
python scripts/run_claims.py --sample-size 3
```

API 密钥也可通过 `CFQG_API_KEY` 环境变量提供。配置内路径相对配置文件解析；命令行路径相对当前目录解析。推理只接收 Claim、显式 objective 和派生图/Target 信息，不接收隐藏故事。正式运行会产生服务商费用。

不产生 API 费用的软件检查：

```powershell
python scripts/run_tests.py
python scripts/run_claims.py --config config.example.json --mock --sample-size 2
python scripts/run_claims.py --config config.example.json --mock --input examples/claims_dual_objective.jsonl --all
```

Mock 是合成协议 fixture，仅验证软件闭环，不能评价模型语义质量。

输入 JSON/JSONL 推荐每条明确标注：

```json
{"claim_id":"CAMP_01","claim":"I went camping last Wednesday.","verification_objective":"veracity"}
```

`dataset.default_verification_objective` 是显式兼容默认值，不能从是否提到 B 推断目标。原 48 条已明确标注 identity；新增 veracity 输入必须自行标注。TXT 或无标签旧数据可用 `--objective veracity` 指定回退值；记录自身标签优先，CLI 参数不会覆盖已有标签。每次运行记录 objective 来源。

## 版本和实验设置

`config.example.json` 使用 `protocol_version=objective_v2`、新 Prompt/Registry。`config.legacy_v1.json` 使用保存的原 Prompt/Registry、identity 和原候选策略，供 V1 回归；真实运行需自行填 API/模型配置。也可显式迁移已有配置到 legacy_v1。旧配置缺少协议字段时会要求迁移，避免默默混用新资产。旧配置/旧 hash 的未完成批次应使用原提交恢复；不要直接跨协议 `--resume`。

默认仍为 Random、12 次 Expansion、深度 2、每次一个 Tail、每个 `(node,relation)` 尝试一次。Random 对排序后的合法动作均匀 `rng.choice`；没有训练、在线动作价值 Judge 或额外知识图关系。全 Registry 保留 23 条关系，22 条可搜索，isFilledBy 只用于 filler。

`objective_v2` 可以显式设置更高预算/深度、`search.max_attempts_per_action>1` 和更高分解上限。一次动作始终只发一个 Expansion 请求；NONE、失败、拒绝、重复均消耗该预算。分解调用单独记录。重复采样的 attempt_index 不改变合法动作的均匀权重。未来 BFS/DFS/Round-Robin 只接入 `SearchPolicy.select_action(graph, legal_actions, history, rng)`；本次没有实现这些策略。

`generation.allocation_mode=fill_k` 保留 K=3 产品输出；`distinct_families` 只覆盖不同 Family，允许不足 K。`discovered_family_count` 统计发现的条件可核实 Family；`selected_family_count` 统计格式成功的最终输出实际覆盖的 Family，失败输出不计入。`unique_family_count` 改为后者的兼容别名；`selected_candidate_count`、`selected_target_count` 和生成条数分开记录。Family 是模型给出的分组，覆盖数不等于人工认可的独立有效方向。

当前方法是 Verification Target Discovery，不再称为纯 Slot Selection。`candidate_kind` 保留 node/slot 等兼容容器标签，`source_type` 明确区分 `unresolved_slot`、`partial_slot`、`contrastable_anchor`、`hypothetical_node`、`direct_claim_anchor`，并单列 `entity_reference`（和未链接的 `asserted_node`）。每项保留 `source_origin` 与 `test_mechanism`，Node 不会被强行解释为 Slot。Filled FE 的 `value_status` 根据原始声明来源标记 `claim_asserted_value`，ATOMIC 来源只能为 `hypothetical_value`；来源不明为 `unverified_value`。Claim 声称的值也不表示真实，必须保留愿望/转述等作用域。图节点不做语义合并；精确重复候选可在评价池去重，同时保留所有来源路径。近重复仅报告。初始化和 Expansion 在已有调用内输出实体跨度/子类型、角色、节点自身的 `local_modality`；父节点的模态只保存在 `inherited_scope` 中，记录原文/关系/来源与 uncertain 延续，绝不与子节点模态取并集。旧 `modality` 字段仅是 local_modality 的兼容别名。没有额外逐节点分类调用。

## 输出与验证边界

每条 attempt 保存 `run_manifest.json`（协议、objective、策略、预算、Prompt/Registry hash、模型/采样/reasoning 设置、动作种子和可选 Tail 种子）、`calls/`、`events.jsonl`、图快照/检查点、候选、`verification_targets.jsonl`、Feasibility、Family、分配与挑战。

`search_metrics.json` 按关系/深度区分 attempted、accepted、no_tail、rejected、failed，记录分解失败、精确/潜在重复、候选和累计成本；`metrics.json` 分别增加条件可核实 Target、发现 Family 与成功输出覆盖 Family 数；`candidate_source_metrics.json` 分来源记录数量、条件可核实率、Family 贡献与 Generation 成本。批量 Feasibility 调用和上游搜索/分解成本按共享来源记录，不能跨来源重复相加，也不能声称是某类来源的因果收益。搜索前缀里的 Target/Family 指标在尚未评价时为 null。批次导出 JSONL、CSV、Markdown 和按 objective 分组的 summary。

关系类型/角色/模态的确定性规则能拒绝一部分明显错误；其余 accepted Tail 明确标记 semantic_uncertain/unverified。这是入图许可，不是自然语言蕴含证明。`format_success` 与 `target_alignment_pass`、`single_false_premise_pass`、`premise_in_question_pass`、`verified_false_in_scenario` 分离；null 表示未核实，绝不当作通过。没有独立标注时 semantic_quality_status 不会变成 verified。

同一 Family 已生成的 False Premises 和 Questions 会传给后续 Candidate，即使 variant_index=1。相同前提/问题的规则重复会标记 exact_duplicate；其余跨 Candidate 的语义重复保持 pending_human_review，不会自动认定不同。不同 Family 的生成历史独立维护。

条件随目标、Family 和生成输入传递。欲望不蕴含交流或达成目标；交通事故等只能作为与选定路线/日期绑定、需要 B 核实为假的单一假设前提。天气、交通、物品常识不能被当作真实经历事实。故事中没有提到某细节不代表该细节是假的。

来源消融可显式设置 `candidates.include_source_types`；默认 null 保留全部来源，例如 `["unresolved_slot", "partial_slot"]` 只让 Slot 进入后处理。该开关不改变 Random 的搜索/分解轨迹与预算；真正的来源收益仍需独立消融实验验证，本次只做软件契约检查。

当前接口修订为 `contract_revision=scoped_targets_v3`（软件版本 1.2.0，核验协议仍为 objective_v2）。旧修订的缓存与后处理恢复不能混用；旧图只读检查会将无法拆解的旧合并模态标为 uncertain，完整复现旧运行应使用原提交。

## 检查点与失败恢复

真实轨迹前缀重建（不调用模型）：

```powershell
python scripts/replay_prefix.py --run runs/某次批次 --config config.json --steps 3 6 9 12
```

加 `--postprocess` 会对前缀运行新的后处理，可能产生费用；Mock 来源需加 `--mock`。前缀是同一次搜索的配对预算切片，不能当独立重复实验。

Feasibility 或 Family 格式错误后的专用恢复：

```powershell
python scripts/recover_postprocess.py --run runs/某个失败attempt --config config.json --output runs/新的恢复目录
```

Mock 来源加 `--mock`。恢复要求相同有效配置、Prompt、Registry 与模式，复用保存的搜索图/RNG/已验证评价，只重做缺失后处理。原日志和失败 manifest 保留；新 manifest 的 totals 只统计恢复新增请求，historical_attempt_totals 保存原 attempt 全部成本；historical_search_totals 是其中的搜索前缀，不能再重复相加。失败恢复可再次恢复；恢复输出记录来源链；cumulative_lineage_totals 汇总原始 attempt 与全部恢复请求，避免多次恢复漏算费用。

普通批次 `--resume` 跳过已完成项；`--resume --retry-failed` 是显式重跑整条 Claim，区别于上述 postprocess-only 恢复。

实施与验收见 [修复设计](docs/random_repair_design.md)、[逐项落实记录](docs/random_repair_status.md)、[验证报告](docs/verification_report.md)。人工 Pilot 尚未执行，见 [复核协议和空模板](evaluation/README.md)。历史 V1 用法见 [原 README](docs/legacy_v1_readme.md)。

本轮六项语义与统计修复见 [接口说明](docs/scoped_contract_revision.md)。
