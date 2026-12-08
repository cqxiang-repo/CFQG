# CFQG C-design v0.3 实施报告

## 实际变更

- `src/cfqg/co_explore_v03` 提供 `run(claim, config)`、单条及批量 CLI、统一比较入口。Claim Analysis 使用严格 JSON 契约，分配 Run 内 ID 并校验 commitment 原文片段。ATOMIC 候选以 hypothetical 写入语义图，节点与多重边保留去重来源，FGD 槽位独立于递归节点。
- Reasoning Step 以一次逻辑模型调用处理当前交付和新发现。程序核对当前请求版本与实际交付引用，再按决策原子更新路径。条件自动继承，独立修订保留原路径审计信息与同一重定向额度。引导与开放动作由种子和 epsilon 调度，相同 SpecKey 请求合并，同一 BaseKey 的 scope 变体共用尝试预算。缓存区分精确交付、兼容候选子集和新执行。
- 所有方法共享预算账本、输出协议和最终批量生成器。程序记录实际模型请求、超限、格式与传输重试、FGD fallback、截断与废弃交付。快照用临时文件原子替换，JSONL 顺序记录完整状态提交，可离线恢复语义图、路径和结果池。
- 复用了 `src/cfqg/registry.py`、原 23 关系 Registry、`src/cfqg/llm_client.py` 和其配置读取接口。将历史 V2 的本地 FST/FrameNet 推理原语抽至 `CFQG_FUNDAMENTAL_ALGORITHM/frame_backend.py`，旧 FGD 仍从原入口调用原解析和主 Frame 策略。新适配器保留多个有可用槽位的 Frame。发布基线为 `cfqg-v2-pilot` 的 `d7c2e35f`，历史结果及比较脚本仍在分支上。
- 同预算比较提供单批 Direct、迭代推理增强 Direct、共享算子的随机语义搜索及带记忆、图观察、工具选择和缓存的 Strong Search Agent。新运行只使用 Claim、内部模型知识、原关系和可选本地语义资源。附带示例配置和可复现测试。

## 软件验收

| 验证 | 命令或运行方法 | 结果 |
| --- | --- | --- |
| 根目录 V1 与 v0.3 软件测试 | `python scripts/run_tests.py` | 64 项通过，其中 21 项是 v0.3 新增 |
| V2 历史回归 | `python -m unittest CFQG_FUNDAMENTAL_ALGORITHM.learned_search.tests.test_semantics CFQG_FUNDAMENTAL_ALGORITHM.learned_search.tests.test_projection CFQG_FUNDAMENTAL_ALGORITHM.learned_search.tests.test_learning -v` | 在现有 `cfqg-v2` Python 3.11 环境中 32 项通过 |
| 安装及命令查验 | `python -m pip install -e '.[co-explore]'`、`co_explore_v03 --help` | 通过 |
| 五方法确定性集成 | `python -m cfqg.co_explore_v03 --claim "我是你的小学同学。" --mock --compare --output-dir runs/v03-smoke` | 5 个入口完成，生成完整本地比较汇总 |
| 本地 FST / FrameNet 集成 | 使用原 FST 权重和 FrameNet 1.7，在禁止网络请求的测试进程中跑完整 v0.3 Mock 流程 | 识别 2 个 Frame，提交 16 个本地槽位，4 次脚本化模型调用，最终交付得到处理 |
| 轨迹回放与预算 | 根目录测试含绑定、共享请求、缓存重放、失败重试、最后一轮交付、无网络执行、最终语义图与推理状态回放 | 与快照一致 |

## 两条历史 Claim 的真实模型工程试跑

模型为仓库已有 DHU 端点上的 `Qwen3.8-27B-1`。从 `claims_28.jsonl` 取前两条，种子 42，所有方法共用每条 65,000 token、9 次模型请求、至多 1 次语义操作、2 次推理及 5 条 Challenge 的上限。试跑使用 API FGD fallback 模式，在实现迭代中完成。下面是实际输出条数和服务端报告的总 token。原始结果、失败和汇总留在本地 `runs/v03-real-pilot`。

| 方法 | MSC 样本输出 / token | ROCStories 样本输出 / token |
| --- | ---: | ---: |
| Co-Explore v0.3 | 2 / 13,897 | 0 / 4,527 |
| Direct LLM | 3 / 4,708 | 0 / 6,101 |
| Reasoning-enhanced Direct | 0 / 11,549 | 0 / 2,125 |
| Semantic Search | 0 / 3,194 | 3 / 8,342 |
| Strong Search Agent | 0 / 3,733 | 0 / 6,071 |

这次运行测得 39 次模型请求及 64,247 token。有些生成响应在格式重试后仍未通过校验，个别推理交付超过输入上限。实跑后压缩了发给模型的 schema 和外围语境，并将 A/B 注册为程序管理的协议身份，以覆盖模型省略听者或发话者实体的情况。输出条数用于接口和成本检查。领域前提真假、私域模板实际可用性和应答区分度尚待独立评价。

对 ROCStories 的单方法复查先复现了模型仅返回对象实体而遗漏 A/B 的情况。注册协议身份后，同预算复跑完成初始化和两次推理，末轮语义交付进入模型，4 次调用均通过 JSON 校验，服务端计费 6,232 token，最终状态为 `no_targets`。该复查的原始日志位于本地 `runs/v03-real-compact-check`。

## 实施选择与后续验证

- 新语义空间使用节点、边和槽位字典与方向索引实现多重有向图。初始化后创建稳定 ID，节点深度由最短已发现路径维护。原图以创建森林为前提，改用新存储可避免影响既有算法，且无需增加图依赖。实体专用关系和 `isFilledBy` 保留在 Registry，默认递归空间不启用。
- API 返回 usage 时使用服务端数值。初始化和未来交付预留，以及 usage 缺失时的记账，使用明确标记的 UTF-8 token 估算。估算与供应商 tokenizer 存在偏差，服务端回报超预算时终止后续请求并记录越界。逻辑提交以完整小状态快照记入 trace，用于离线重建，崩溃续跑待实现。
- 新比较中的 Semantic Search 复用语义操作和共同生成协议，以随机开放探索和同一 Target 契约作可比变体。历史 Feasibility、Family 和术语不同的原报告通过原入口运行。旧工作区的未发布 Direct 提交仍保存在原位置，本分支的 Direct 使用共同的 v0.3 协议。
- 结构验证可以检查来源引用、字段、预算与状态一致性。关系语义、模型提出的适用条件、修订依据独立性、模型假定的错误前提和最终话术质量仍需人工验证。完整 28 条的正式比较和下游应答实验待开展。

安装、批量输入和正式比较命令见 `README.md` 的 CFQG C-design v0.3 小节。

## v0.3.2 代码审查修复

审查基准为 `co_explore_v03` 的 `7ca8156deb856943081e1a17e856a9e204bdbd2a`。先加入确定性回归并在原实现运行。随后在该提交的独立临时副本中，用原 schema 复查开放角色推断、语义内容截断、引用归因、缓存消费碰撞和 `no_match` 索引错误。历史真实试跑表适用于上一版 Prompt 和旧比较组。

| 项目 | 基准复现 | 实际修复与回归 |
| --- | --- | --- |
| P0 ATOMIC 角色 | 复现。开放标签 `agent` 被用来推断 X，其他参与者被直接视为 Other。旧检查把关系指向对象与 Tail 的焦点角色混用。 | Claim Analysis 与 Expansion 在原响应中同时提供 `participants` 和 `atomic_roles`。校验 X/Other 均为当前节点明确参与者且互斥。Expansion 的 `relation_subjects` 单独验证 Head X 或 Head Other。覆盖外部主体促成 `xNeed`、`xEffect` 的受影响者与 Tail X 不同、`oEffect` 指向错误角色等用例。 |
| P0 推理输入 | 复现。旧实现将已交付 Slot 的语义截短，极端情况下替换为空字符串。 | 先省略外围摘要及历史上下文，随后拆分路径批次或节点、边和槽位交付。保留实际交付的完整 text/meaning、原 missing、expected_result 和 Conditions。半批收到的负面决策延期，额外交付使用统一的推理、重放、调用和 token 额度。测试逐字检查交付正文，并拒绝引用图中存在但模型实际未收到的结构。 |
| P0 搜索归因 | 复现。单纯引用当前新节点就得到 `new_discovery` 标签。 | 在原 Target 输出契约加入可选 `search_support`。程序核对本轮真实交付引用，单独记录模型报告的具体支持；引用本身只记录语义上下文或路径绑定。离线证据引用可以验证，真实算法贡献仍需受控比较。 |
| P0 公平比较 | 复现。历史 `semantic_search` 在搜索前没有 Target 发现机会，`epsilon=1` 仍可在开放池为空时退回 Guided。 | 保留历史入口。公平默认组改用 `open_semantic_search`，先运行同一个初始 Reasoning Step，再做开放搜索。严格消融在枚举阶段禁用 Guided，缓存反馈用独立开关。测试覆盖初始发现、开放池候选与禁缓存时仍可交付同一新执行的分批结果。 |
| P1 关系定义 | 复现。旧推理包只有合法关系名称。 | Reasoning Step 与 Strong Search Agent 均从原 Registry 打包合法关系的简义及 Head/Tail 方向。测试检查当前实发的 `isAfter` 表示 Tail 更早。 |
| P1 缓存消费 | 复现。同 lineage 和 missing 的不同 expected_result 或 Conditions 发生消费标识碰撞，队列只检查请求是否仍活跃。 | `problem_signature` 使用规范化 missing、expected_result 及完整条件键，组合 lineage 与结果 ID 记账。出队重查当前版本与消费状态，保留 `exact` 和 `compatible_subset`，并标记同次执行的待交付批次。测试覆盖签名碰撞、过期版本、重复消费和缓存开关。 |
| P1 FGD 与预算 | 复现。旧实现按 Frame 依次取槽，前一 Frame 可挤占上限；即使本地可用也先要求预留 fallback 调用。 | 在 Core 优先级内稳定跨 Frame 轮转，然后处理外围 FE。只在本地无结果时独立核算 fallback 预算。显式开关和实际本地启用状态写入 manifest。示例配置默认本地路径为空，fallback 启用。离线集成用原本地 FST 与 FrameNet 1.7、关闭 fallback，3 个 Frame 的 16 个槽位全部保留完整语义并交付，模型 fallback 调用为 0。 |
| P2 路径状态索引 | 复现。更换 Action 后请求版本前进，新节点缺少对应路径的索引。 | 按语义引用与当前 Action 锚点同步更新索引，终止时清理只由待执行 Action 引入的索引。测试核对 `node_to_paths`、活跃请求和导出版本。 |
| 失败诊断 | 复现。旧结果将部分格式失败或输入预算问题折叠为空输出或较宽泛的搜索停止原因。 | 保留已有 `status` 与 `stop_reason`，新增 `failure_reason`、推理失败计数和独立生成状态。回归区分 `no_targets`、`reasoning_invalid`、`generation_invalid`、`input_budget`、`budget_exhausted`，生成合法但空的结果也有独立状态。 |

### 验证与剩余风险

- `python scripts/run_tests.py` 通过 82 项，其中本次新增 18 项确定性审查回归。相同的 V2 命令通过 32 项历史回归。另在禁用网络请求的进程中，使用实际 FST/FrameNet 资产和脚本化模型完成端到端软件验收。
- 本次验收使用确定性回归、离线集成与本地资产检查。新 Prompt 下真实服务端的字段符合率、分包频率和成本分布待正式试跑校验。若单个语义单元连同完整 Conditions 超过输入上限，或额外交付耗尽预算，运行记录对应失败和未交付引用。调用记录仍以服务端 usage 为首选，分包使用本地输入估算。
- 结构检查确认角色引用和包内证据一致。模型对开放角色的抽取、谁实际受影响的语义判断，以及模型报告的 Target 形成依据，仍需离线评审。

## v0.3.2 第二轮代码审查

审查基准为 `a24e1f0f4aa529865134a7b41197c92f9c071563`。先运行新增的 7 项确定性复现用例，记录 5 项断言失败、1 项因缺少交付进度字段报错，以及提前完成用例通过。修复后共有 10 项本轮回归。

| 项目 | 基准复现 | 实际修复与证据 |
| --- | --- | --- |
| 分包连续性 | 复现。前包部分匹配与暂缓判断会被舍弃，后包缺少联合发现所需的先前证据。旧实现允许有充分条件的路径提前完成，该用例原本通过。 | 同一逻辑 Delivery 共享经校验的观察、证据引用和按请求版本保存的暂缓决策。后包按现有输入预算发送关键上下文，最终结果区分 `delivered_refs` 与 `carried_refs`。如果后包被预算拦截，或此前有分包处理失败，记录未完成交付并保留暂缓判断，避免结论性 `no_match`。轨迹和 `actions.json.delivery_progress` 都可审计。回归覆盖联合发现、部分匹配后完成、部分预算失败、响应无效及提前完成。 |
| 缓存消费签名 | 复现。同一 lineage 的不同 actor scope、object scope、知识依据会产生相同消费对象。 | 规范化主体及对象范围、知识依据和替代知识来源，并保持已有 missing、expected_result 和条件键。新路径预估与持久化采用同一签名，重试采用新 scope，消费记录沿用本次实际处理的旧请求签名。回归覆盖消费区别、等价范围归一化、重试后可兼容复用。 |
| Action Opportunity 与 Frontier | 复现。关闭 Guided 和 Cache Feedback 后，已成功的开放操作从 Frontier 消失，但仍可通过 `action_opportunity`。 | 共用开放动作准入检查，同时核对语义上限、推理上限、实际调用预算和独立的缓存反馈资格。回归使用实际生成结果，验证成功的开放动作无法创建没有执行机会的路径。 |
| Edge 来源 | 复现。相同 head、relation、tail 的 B、C 两种指向被合为一条边，来源日志只剩 Action 与主体的并集。 | Edge Key 纳入排序后的关系主体集合。相同主体的重复执行归到同一边，不同主体保留各自的 Action 来源；跨边共享同一 Tail 节点。回归检查 B、C 和再次出现 B 三次执行的归属。 |

`python scripts/run_tests.py` 通过 92 项测试。历史 V2 的测试命令通过 32 项。观察和暂缓判断由已有推理请求返回，分包仍使用原有重放、推理、请求和 token 预算。历史方法、配置与运行档案留在原有入口。新 Prompt 的版本标记为 `c-design-v0.3.3`。

剩余风险集中在模型对局部观察的提炼质量，以及输入预算下较长交付的处理率。分包携带的模型观察仍需与可见语义证据交叉核验；程序只确认引用和状态的一致性。

整体对比首次使用前两条历史 Claim 和同一默认预算执行。真实服务端虽返回结构化 JSON，但频繁将 A/B 作为 `participants` 的键，将开放角色描述置于实体引用数组，导致 Claim Analysis 提前终止。对原 Claim Analysis 和 Expansion Prompt 补充角色名到实体 ID 的具体示例与对象引用说明，程序仍严格拒绝未声明引用。Prompt 标记为 `c-design-v0.3.4`。首次结果保存在 `runs/v03-round2-overall`。

### 首轮整体比较复跑

通过最终的 93 项根目录测试。本轮共新增 11 项确定性回归。仍使用首轮比较前两条历史 Claim、种子 42、模型 `Qwen3.8-27B-1` 和同一默认配置。
每个方法×样本组合共用 65,000 token、最多 40 次模型请求、12 次语义操作和 16 次推理的上限。复跑代码为 `bcf7af3b`，Prompt 为 `c-design-v0.3.4`，FGD 使用示例配置的模型 fallback。
首次执行的 10 个组合均因初始化校验失败停止，成本为 18 次请求和 18,981 token。下表与后续合计仅统计 Prompt 修正后的复跑。

| 方法 | MSC 状态 / 输出数 / 请求 / token | ROCStories 状态 / 输出数 / 请求 / token |
| --- | --- | --- |
| `co_explore_v03` | `generation_invalid` / 0 / 24 / 49,654 | `ok` / 2 / 29 / 48,187 |
| `direct_llm` | `generation_invalid` / 0 / 4 / 5,489 | `analysis_invalid` / 0 / 1 / 1,060 |
| `reasoning_direct` | `ok` / 5 / 10 / 23,875 | `ok` / 2 / 4 / 5,628 |
| `open_semantic_search` | `generation_invalid` / 0 / 26 / 53,760 | `generation_invalid` / 0 / 30 / 46,333 |
| `strong_search_agent` | `generation_invalid` / 0 / 7 / 10,318 | `generation_invalid` / 0 / 16 / 27,984 |

复跑 10 个组合均有最终记录。3 个组合生成通过程序校验的 Challenge，共 9 条。6 个组合在生成阶段校验失败，1 个组合初始化失败。共 151 次请求、272,288 token，估算请求数为 0，预算越界数为 0。本轮实际额外重放步骤为 0，分包连续性由确定性回归覆盖。

原始记录和合并汇总位于本地 `runs/v03-round2-overall-retry`，汇总文件为 `combined-comparison.json`。该成对小样本确认整套比较入口、开销与失败模式。正式全量实验应报告初始化和生成有效率，并独立评价生成内容和实际质量。


## v0.3.5 推理协议与第二轮整体实验

基准为 3968b70bc37b6af56e6866461c883517353f69e8。首轮留档中的 MSC 地点路径将地点详情当作可由 FGD 找到的事实，其完成证据只是接待者槽。ROCStories 路径请求真实故障成因，后续候选把 B 的检验方式写成 A 的替代来源。Generation 的超长拒绝理由曾阻断整个数组。

| 修正 | 验收口径 |
| --- | --- |
| A/B 知识分离 | 路径与目标使用 claimant_access_if_true、claimant_access_without_experience 和 verifier_confirmation。路径核验依据可暂缺，目标必须提供。状态和签名记录三者。 |
| 路径准入与进展 | 拒绝标为 world_fact 或精确重复既有检验命题的路径。Bind 和 Complete 须有引用本次交付的具体 search_support，轨迹保存此前缺口、预期和实际支持。语义相关性仍需独立审读。 |
| Target 合并 | 规范化命题、情境与稳定角色/对象范围、构造模式组成精确键，每条支持保留自身的条件、引用、知识依据及来源。Generation 继承单一选定支持的条件。 |
| Generation | 外层数组与项目校验分开，程序继承 mode 和 truth_status，并分配 ID、角色和来源。私域改用统一 CF_VALUE，附带拒绝理由可截断显示并存完整原文。领域前提需要明确一般规则和范围。角色、语言和真值方向检查拦截明确错误，保留人工审读。 |
| 重试与成本 | 格式重试携带实际错误反馈，沿用原预算和次数。用量日志记录 retry_kind。统一推理使用简明字段契约、去重目标概要和相关路径。 |
| 观测 | 指标记录提议、入池、合并与拒绝数量，轨迹记录两 Frontier 的候选及可负担大小、无法引导的原因、Generation 入参和逐项处置。 |

最初冻结提交 `f231f889` 通过 100 项根目录测试。首次试跑复现了简写契约被误作 `response` 外壳的系统性解析失败，并发现无焦点的对称事件被填入无法成立的相对 Other。保留初次运行已写出的原始记录和验证失败。提交 `7e6ee0f7` 将契约改为直接声明顶层键，仅对契合预期结构的单层外壳或完整 JSON 围栏做无损规范化。当 Other 为已注册的真实参与者且事件未声明 X 时，从相对角色字段清除多余的 Other，开放参与者仍保留。此修复附有确定性回归。本轮最终通过根目录 **101 项**软件测试（含 8 项本轮新增）和 **32 项**历史 V2 回归。初次失败与唯一一次复跑的证据见 [首批原始记录](experiments/v035_second_paired/first_attempt/summary.json)。

正式复跑六组均有终态。按配置共保留 12 个独立 Target，合并 0 个精确重复，最终 Challenge 为 0。5 组进入 Generation，11 条候选通过数组解析后触发逐项语言校验，模型另主动拒绝 1 条。另一组没有入池 Target，具体失败为 `reasoning_invalid`。正式复跑共 132 次模型请求、203,721 token，均为服务端记账。未再修改实验 Prompt 或复跑。

路径类别与实际语义的吻合、A 的替代来源、检验条件及构造方式的可靠性仍需审读。本轮有语义调度而没有成功的 Bind/Complete/Revise 或附有 `search_support` 的入池 Target。去重与多支持隔离由确定性测试验证，实跑未出现可合并的精确重复。[完整结果与审读](EXPERIMENT_ANALYSIS_V035.md) · [复跑配置、请求、验证失败与搜索轨迹](experiments/v035_second_paired/README.md)

### 复现命令

在仓库根目录运行。真实模型调用使用已有 `config.json` 的模型服务配置，并在本地设置 `CFQG_API_KEY`。命令默认使用冻结文件中的模型、种子及预算，输出目录应使用一个新的本地路径。

```powershell
python scripts/run_tests.py
python -m unittest CFQG_FUNDAMENTAL_ALGORITHM.learned_search.tests.test_semantics CFQG_FUNDAMENTAL_ALGORITHM.learned_search.tests.test_projection CFQG_FUNDAMENTAL_ALGORITHM.learned_search.tests.test_learning -v
foreach ($pilotMethod in 'reasoning_direct', 'open_semantic_search', 'co_explore_v03') {
    python -m cfqg.co_explore_v03 --claims experiments/v035_second_paired/claims.jsonl --config experiments/v035_second_paired/config.json --provider-config config.json --method $pilotMethod --output-dir runs/v035-reproduction
}
```
