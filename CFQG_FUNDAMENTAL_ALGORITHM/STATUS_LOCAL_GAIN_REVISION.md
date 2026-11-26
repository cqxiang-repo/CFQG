# 状态与局部观测收益修订交付报告

基线：6406ef6；本轮只修改技术完整性判定、Claim 级重试和局部观测统计。三套基础搜索行为、语义 Prompt、Registry、初始化/分解/Admission/Feasibility/Family 语义规则、30/3/31 配置和 Claim 清单保持不变。

## 实际文件与原因

以下路径在 RANDOM、BFS、DFS 中同步修改；完整逐文件路径记录于 verification.json 的 changed_files。

| 文件 | 修改与原因 |
|---|---|
| src/cfqg/metrics.py | 集中 technical_integrity、search_only_status、retryable_claim、local_observation_stats；统计 pending 分解，避免状态/重试/报告定义分叉 |
| src/cfqg/pipeline.py | 完成导出和证据核对后统一写最终状态；保留部分后处理结果，导出异常也能记录失败；终态事件、manifest、metrics 一致 |
| src/cfqg/cli.py | 按技术完整性决定 --retry-failed；即使旧状态误标 search_complete 也可补跑；原 attempt/history、seed、配置和 Shared Initialization 保留 |
| src/cfqg/report.py | 报告可重试 Claim、技术失败原因、原始首次状态、历史状态与成本；旧误标状态不被改写，历史条目的 technical_complete 揭示其不完整性 |
| src/cfqg/action_outcomes.py | 新增 local_observed_gain 和每步局部完整性校验；缺失调用/日志或 delta 不一致仅使对应局部标签未知，同时保持全局严格标签未知 |
| src/cfqg/analyze_search.py | Claim/Relation/Depth CSV 增加局部统计；step0 单列；合法但未执行动作没有收益标签；严格配对条件保留 |
| src/cfqg/analysis_compatibility.py（新增） | 仅认可已审计 6406ef6 基线的分析/状态升级；20 个搜索和语义模块哈希必须完全不变，普通配置/资产/输入检查继续生效 |
| src/cfqg/shared_initial.py | 只放行上述显式兼容的源码指纹差异；旧共享状态及其哈希/图/原始调用仍只读，语义契约比较不放松 |
| src/cfqg/recover.py | 相同受限兼容检查；修正 search-only 未测 generation_abstained=null 时的恢复判断 |
| revision_tests/status_local_checks.py（新增） | 正常/异常状态矩阵、局部标签、三类 CSV、导出异常、缺失调用、共享重试与原始 6406ef6 升级检查 |
| revision_tests/search_revision_checks.py | 将新检查作为现有 T04/T13/T18 的子检查接入，保留原 20 个 Revision Test 上限 |
| README、docs/schema.json、docs/status_local_gain.md、verification.json、delivery_manifest.json | 与实际状态、字段、兼容规则、实测结果和运行命令同步 |

## 状态与重试逻辑

技术完整要求：Expansion 没有 API/解析失败，必要分解完成且无 failed/pending/skipped_budget，Feasibility 完整，Family 分配完整，Action Outcome 成功导出且轨迹一致。Token usage 未报告只意味着费用未知，不作为技术失败。

- 完整且存在 Family：search_complete。
- 完整且没有候选：no_candidate_slots。
- 完整但没有有效 Family：no_feasible_family。
- 技术不完整但已有有效评价或 Family 等可用结果：partial；没有可用后处理结果：failed。已评估为不合格的候选仍是可用观测，不等于没运行。
- budget_exhausted、interrupted、initialization_error 等保留其特殊含义。正常耗尽 Expansion 预算、空合法池、NONE、Admission Rejected 和零收益均不构成技术失败。

默认 --resume 仍保留所有既有 attempt，不自行重跑。显式 --resume --retry-failed 才为技术性不完整的 Claim 创建新 attempt；正常无候选/无 Family 也不会因为产出少而重试。旧 attempt、原始状态、日志、成本和共享初始化不被覆盖，首次/历史/current 视图在报告中分开。原始首次状态（包括 6406ef6 误标）如实保留；请同时看历史条目的 technical_complete 与失败原因，不能只按旧字符串统计。单次搜索内没有追加失败补偿调用或 Action 级联网续跑。

## 新字段与计算

每步：

```python
local_observed_gain = marginal_family_gain_observed if local_output_complete else None
```

local_output_complete 同时要求当前动作正常完成、必要的分解完成、当前候选完成评价、有效候选已有观测 Family 分配，且调用文件、调用阶段、结束状态、记录字段、节点/Slot/候选增量等局部证据一致。正常 NONE/拒绝可以为完整零收益；API/解析错误、未评价、未分配或局部日志缺失为未知收益。

原 reward_complete、marginal_family_gain 的严格标准不降低。存在其他步骤技术失败时，当前完整 Action 仍可有 local_observed_gain；它依赖当前已观察的最终 Family 分区，不是真实缺失数据收益，也不是 Ground Truth。

| 指标 | 分母与空样本规则 |
|---|---|
| local_complete_steps | 局部完整 Expansion Action 的数量 |
| local_complete_rate | 局部完整数 / 实际执行 Action 数；没有执行 Action 为 null |
| mean_local_observed_gain | 局部完整 Action 的 gain 均值；没有局部完整样本为 null |
| local_zero_gain_rate | 局部完整 Action 中 gain=0 的比例；没有局部完整样本为 null |
| technical_failure_count | 实际执行但局部结果技术性不完整/未知的 Action 数，含已请求但未提交完整步骤的动作 |
| technical_failure_rate | 上述技术不完整数 / 实际执行 Action 数；没有执行 Action 为 null |

technical_failure_count 涵盖 Action 的后续分解、评价、分组和局部数据异常，不仅是 Expansion 网络错误。它不把正常零收益算成失败。中断未提交请求只进入失败/覆盖计数，不补造 gain 行；已完成的 Action 行保留。三类 CSV 都有上述字段，all_action_outcomes.jsonl 保留新增局部字段。根分解以 initial_local_output_complete、initial_local_observed_gain 单独报告，不进入 Expansion 分母。

## 版本兼容

语义运行契约继续为 frame_guided_v4_search_trace_v1；本轮新增 analysis_revision=technical_status_local_gain_v1，注释文件标记 outcome_schema_revision=local_observed_v1。新字段为附加分析字段；不修改旧日志或把缺失字段补成零。旧日志由离线导出器重新计算新视图。

原始 6406ef6 的源码指纹 ad35cc7bd09a63fff8d0a38a54165776c51ad18b04b146d7cf0d4efd1436eb7d 获得受限兼容：只有 20 个搜索/语义模块逐字节不变、其余 Claim/配置/模型/Prompt/Registry/共享状态检查通过时才允许旧批次新建 attempt。batch.analysis_compatibility_history 明确记录旧/新指纹；新 attempt 保存真实新指纹和 shared_initial_compatibility。原共享文件及原 state_hash 不变。

离线分析在同一受限规则下显式规范化只差上述已审计源码版本的 experiment fingerprint，保留 recorded_experiment_contract，并输出 analysis_compatible_core_upgrades。真正不同的模型、预算、语义资产或未获认可的旧版本仍拒绝混合；严格配对仍要求三策略轨迹完整。

## 测试与数据保留

RANDOM、BFS、DFS 分别运行原 20 项回归和扩充后的 20 项 Revision Tests，具体计数/耗时见 verification.json。新增子检查覆盖 12 种状态矩阵、运行终态一致、导出运行时异常、局部调用缺失、局部统计与空样本、保留旧 Attempt 的共享初始化重试、正常无 Family 跳过，以及真实原始 6406ef6 运行时误标的兼容重试。

还对既有 9 条 Mock 轨迹只读重分析：3 个 Claim 完成严格三策略配对，0 个诊断错误，9 条显式兼容记录；旧文件哈希不变。检查候选的 Node、Frame、Slot、Known Constraint、发现步骤和完整路径，以及原始/去重候选、初始/最终图、每步状态、原始响应/Admission、评价/Family、共享指纹、调用/费用/错误等记录仍在，无需重复存文件。

搜索/语义模块 20 个保持不变；1127 个受保护的配置、数据、历史结果、缓存、Prompt 和 Registry 文件哈希保持不变。没有修改其他目录中的 120 条 Claim 或继续构建 880 条。未调用真实模型 API，未启动真实 8/120 条实验。当前没有发现未解决的本轮功能问题；费用、真实模型格式稳定性和语义效果仍需真实 Pilot 验证。本轮不增加统一 Family 评价等功能。

## 后续真实 Pilot 命令（仅提供，未执行）

从算法总目录运行。先将三个 config.search.example.json 分别复制为 config.search.json 并填写相同 API/模型设置，确认 generation.enabled=false、预算 30/3/31。输入必须是预先固定的四源各两条清单，不是效果筛选样本。以下路径占位须替换：

```powershell
cd "C:\Users\chen\Desktop\第二篇-陷阱题自动生成\CFQG_FUNDAMENTAL_ALGORITHM"
$claims = "实际路径\claims_8.jsonl"
$pilot = "experiments/pilot8_status_local_v1"

python BFS/scripts/run_claims.py --config BFS/config.search.json --input $claims --all --check-config
python BFS/scripts/prepare_initial_states.py --config BFS/config.search.json --input $claims --output "$pilot/shared"
python RANDOM/scripts/run_claims.py --config RANDOM/config.search.json --input $claims --all --shared-init-dir "$pilot/shared" --output "$pilot/random"
python BFS/scripts/run_claims.py --config BFS/config.search.json --input $claims --all --shared-init-dir "$pilot/shared" --output "$pilot/bfs"
python DFS/scripts/run_claims.py --config DFS/config.search.json --input $claims --all --shared-init-dir "$pilot/shared" --output "$pilot/dfs"
python BFS/scripts/analyze_search.py --run "$pilot/random" "$pilot/bfs" "$pilot/dfs" --shared-init-dir "$pilot/shared" --output "$pilot/analysis_first"

# 有技术失败时显式新建 attempt，例如 BFS；另外两策略同理
python BFS/scripts/run_claims.py --config BFS/config.search.json --input $claims --all --shared-init-dir "$pilot/shared" --output "$pilot/bfs" --resume --retry-failed
# 重试后离线分析用新目录，保留首次分析
python BFS/scripts/analyze_search.py --run "$pilot/random" "$pilot/bfs" "$pilot/dfs" --shared-init-dir "$pilot/shared" --output "$pilot/analysis_after_retry"
```

最终验证：三版本各 20 项原回归及 20 项修订检查均通过，总计 120 项；核心公共文件 51 个字节一致。无本轮未解决功能问题，真实 API 请求为 0。
