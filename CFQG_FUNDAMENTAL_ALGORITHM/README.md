# CFQG 基础搜索实验

三套独立可运行版本：RANDOM、BFS、DFS。语义 Prompt、ATOMIC Registry、核心源码和脚本保持一致；配置中的搜索策略不同。当前契约为 `frame_guided_v4_search_trace_v1`。

| 策略 | 节点选择 | 同节点关系选择 |
|---|---|---|
| Random | 全部合法 `(node, relation)` 动作 | 整个动作池均匀抽样 |
| BFS | 节点 FIFO 队列，完成队首的剩余动作 | 均匀随机打破平局 |
| DFS | 节点 LIFO 栈，新子节点优先，保留父节点剩余动作并回退 | 均匀随机打破平局 |

随机种子仍由 `digest([random_seed, claim_id])` 派生。相同 seed 和相同模型响应可重放动作选择；真实模型响应本身不保证可复现。

## 配置与预算

- `config.example.json`：完整生成模式，默认 12 次 Expansion、ATOMIC 深度 2、16 次 Decomposition，Generation 开启。
- `config.search.example.json`：搜索实验候选配置，默认 30 次 Expansion、ATOMIC 深度 3、31 次 Decomposition，完成 Feasibility 和 Family 后停止；Feasibility cache 关闭。30/3/31 是待 pilot 验证的候选，不是已验证最优预算。
- 每个已发送的 Expansion 请求都计一次尝试，包括 NONE、被拒绝、格式错误和 API 失败。无合法动作时提前结束；请求前被安全上限阻止不产生虚假动作。
- `limits.max_logical_calls_per_claim` 为可选的全流程逻辑调用安全上限，null 表示不开启，可在成本 pilot 前按需设为 150 等值。它不是金额限额，也不是科学 Expansion 预算。
- 仅搜索模式要求分解预算至少为 B+1，完整日志开关全部开启，checkpoints 升序、无重复且不超过 B。更改预算时同步修改检查点。
- BFS 不额外获得预算；预算可能全部用于根和初始实体。`atomic_depth` 只在 ATOMIC 边增加；`graph_depth` 包含实体引用边。深度上限 3 允许生成深度 3 的节点，但不能从其继续扩展。

## 离线验证与共享起点示例

以下从 `CFQG_FUNDAMENTAL_ALGORITHM` 根目录执行，均为 Mock；示例输入是合成软件测试素材，不是真实四源实验：

```powershell
python BFS/scripts/run_tests.py
python BFS/scripts/run_search_revision_tests.py

python BFS/scripts/prepare_initial_states.py --config BFS/config.search.example.json --input BFS/examples/claims.jsonl --output experiments/mock/shared --mock
python RANDOM/scripts/run_claims.py --config RANDOM/config.search.example.json --input BFS/examples/claims.jsonl --all --shared-init-dir experiments/mock/shared --output experiments/mock/random --mock
python BFS/scripts/run_claims.py --config BFS/config.search.example.json --input BFS/examples/claims.jsonl --all --shared-init-dir experiments/mock/shared --output experiments/mock/bfs --mock
python DFS/scripts/run_claims.py --config DFS/config.search.example.json --input BFS/examples/claims.jsonl --all --shared-init-dir experiments/mock/shared --output experiments/mock/dfs --mock
python BFS/scripts/analyze_search.py --run experiments/mock/random experiments/mock/bfs experiments/mock/dfs --shared-init-dir experiments/mock/shared --output experiments/mock/analysis
```

准备步骤必须完成后再启动三个策略。共享初始化对每条 Claim 只实际调用 Initialization 和根 Decomposition 各一次；保存状态、Objective、原始 calls/events、公共契约及哈希。三策略各自复制图，验证 Claim、状态哈希、语义参数、有效 endpoint、Prompt/Registry 和源码指纹。缺失或不匹配时运行前报错，不回退到独立初始化。相同准备命令可复用已验证的逐 Claim 状态；失败尝试保留在 history 和 attempt 目录中。公共状态为 `claims/<safe_id_hash>/initial_state.json`，原始调用记录通过其 `source_run` 指向对应 attempt。

每个策略的 `graph_initial.json` 中图哈希及 Objective 必须一致。Shared 根分解的 call_id 属于共享 run；当前 calls/ 只存本次新调用。

## 真实运行：先做四源各两条的成本 pilot

真实运行由用户手动发起，本次代码修改没有启动真实模型实验、Claim Construction 或 120/880 搜索。分别复制各算法的 `config.search.example.json` 为 `config.search.json`，设置相同 API、模型、采样参数、可选安全上限。

以下是已实现命令；用实际带引号路径替换占位文件，并先准备固定的四源各 2 条 `claims_8.jsonl`：

```powershell
python BFS/scripts/run_claims.py --config BFS/config.search.json --input experiments/claims_8.jsonl --all --check-config
python BFS/scripts/prepare_initial_states.py --config BFS/config.search.json --input experiments/claims_8.jsonl --output experiments/shared_initial_8
python RANDOM/scripts/run_claims.py --config RANDOM/config.search.json --input experiments/claims_8.jsonl --all --shared-init-dir experiments/shared_initial_8 --output experiments/random_8
python BFS/scripts/run_claims.py --config BFS/config.search.json --input experiments/claims_8.jsonl --all --shared-init-dir experiments/shared_initial_8 --output experiments/bfs_8
python DFS/scripts/run_claims.py --config DFS/config.search.json --input experiments/claims_8.jsonl --all --shared-init-dir experiments/shared_initial_8 --output experiments/dfs_8
python BFS/scripts/analyze_search.py --run experiments/random_8 experiments/bfs_8 experiments/dfs_8 --shared-init-dir experiments/shared_initial_8 --output experiments/analysis_8
```

先核对实际产出、失败、初始动作数、深度覆盖、Family 边际收益及各阶段调用/Token/耗时，再冻结正式配置。相同 Expansion 预算不等于相同 Token 或金额。未报告 usage 或价格未配置时完整 Token/费用为 unknown，同时保留已报告部分；reasoning tokens 不重复计入 completion。

## 冻结 120 与剩余 880 清单

`freeze_claim_splits.py` 只整理已经构建好的 Claim，不修改构建规则或调用模型。准备 `experiments/sources.json`，路径相对此文件；`construction_contract` 必须填写实际核验过的生成协议：

```json
{
  "construction_contract": "claim_construction_v3_1",
  "sources": {
    "rocstories": "sources/rocstories.claims.jsonl",
    "share": "sources/share.claims.jsonl",
    "msc": "sources/msc.claims.jsonl",
    "teleantifraud": "sources/teleantifraud.claims.jsonl"
  }
}
```

```powershell
# 每源至少 30 条时冻结第一批；剩余尚未够 250 时只标记等待
python BFS/scripts/freeze_claim_splits.py --sources experiments/sources.json --output experiments/claims
# 原协议续补后：核验原 120 文本不变，再按 ID 差集冻结每源剩余 220
python BFS/scripts/freeze_claim_splits.py --sources experiments/sources.json --output experiments/claims --resume
```

输出 `claims_120.jsonl`、就绪后才写出的 `claims_880.jsonl` 及 `claims_split_manifest.json`，检查四源各 30/220、ID 无交集、合并各 250、冻结文件 SHA 和文本/来源不变。两个清单不追加、不覆盖。分别为 120/880 准备共享状态，并按上面的三策略命令使用独立 batch；分析可一次传入六个 batch，配合 `--source-manifest experiments/claims/claims_split_manifest.json` 按来源汇总。不能混合预算、模型、资产或契约不同的轨迹。前 120 用于探索/调参，后续数据按 Claim/近重复组划分，不能把同 Claim 的多策略轨迹分散到不同 split。

## 输出、归因和成本

每条 attempt 除原日志外还生成：`action_outcomes.jsonl`、`search_curve.jsonl`、`family_first_discovery.json`、`action_outcomes_summary.json`。Step0 单列根分解目标，随后每个真正执行完成的 Action 各一行。原日志保留合法池、平局池、Frontier、源路径、原始解析/Admission、节点/边/Slot delta、调用 ID、随机状态、策略快照和两种深度。快照中新子节点到下一次选择才注册入 Frontier。

事后 Family 增益按最终分区回溯首次发现时间；同一步同 Family 只计一次，跨步重复单列。Family ID 是 run-local，不能跨策略直接当同一标签。这不是实时奖励，也不等同对每个 prefix 独立重新评价。未评价、未完成聚合、技术故障和分解被截断时完整 reward 为 null，保留 observed 产出和缺失 ID；未选 Action 没有标签，不作为负例。分支祖先贡献重叠，不可相加；未来分支收益始终受预算/深度截断而未知。

`totals`/`cumulative_totals` 是当前 run 新发生的实际调用；`logical_totals`/`logical_cumulative_totals` 包含共享初始化和恢复时复用的搜索成本。比较轨迹用 logical，核对实际支出用 actual；分析器将共享初始化实际成本按状态哈希只计一次，并保留失败准备及历史 attempt 的成本。调用相关耗时合计与 wall-clock 分开记录。后处理费用不任意摊给某一个 Action。

仅搜索成功状态为 `search_complete`；无候选/无合格 Family 是有效结果。Generation 标记 not_run，未测质量指标为 null。`budget_exhausted` 是运行安全限制，非成功，CLI 非零退出；普通 Expansion 预算自然结束后可正常完成后处理。

分析器只读原运行目录，输出到新目录：逐动作/曲线汇总、Claim/Relation/Depth CSV、summary 和 analysis_errors。报告全部输入、失败、缺失轨迹、配对覆盖率和历史成本；只有共享起点一致、同 seed/实验指纹且完整的三策略轨迹进入配对统计。Relation/Depth 同时记录合法池暴露与实际选择，不能把采样不均直接解释为效果。原输入只有 Claim/ID；数据源来自明确清单，不从文本猜测。

## 兼容与恢复边界

旧完整生成模式保留。新配置默认补齐 generation.enabled=true 和 limits；旧契约不会自动迁移为新运行，新 revision 拒绝旧 run 的 resume/recovery。若手动迁移旧配置，请使用新的示例字段和契约标识，并启动新目录；本机原 API 设置已保留。历史 Prompt、Registry、运行结果和旧示例保留只读。

`--resume` 是 Claim 级，`--resume --retry-failed` 为失败/部分/安全耗尽 Claim 新建 attempt；已完成的 search_complete 跳过。必须保持输入文件 hash、有效配置、公共状态清单、源码和资产指纹一致。保留 prefix 离线还原及后处理恢复；prefix 的历史搜索成本只取所选 prefix，原 run 全部实际费用另存 lineage，不能重复相加。中断轨迹仍可离线导出最后完整步骤的前缀，并显式标记缺失终态及未完成选择；不补造未完成动作的收益。尚未实现搜索中途同轨迹联网续跑。

跨策略统一 Family 评价、FGSE、Predictor、Beam/MCTS 以及 step-level resume 均不在本次实现范围。
