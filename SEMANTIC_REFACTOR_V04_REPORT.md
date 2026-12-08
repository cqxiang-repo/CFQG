# CFQG v0.4 第一阶段语义层重构报告

基线为 `co_explore_v03` 的 `26cf9e9420626b622f2e02e38725ca4962e2df20`。实施前从 GitHub 核对远端 HEAD，与本地完全一致。诊断用语义代码为 `359cfcf9`。v0.3 源码、Registry、Baseline、既有实验及历史实施报告均保留。

## 修改清单和复用边界

| 文件 | 职责 |
| --- | --- |
| `src/cfqg/co_explore_v04/schema.py` | 独立的最小草稿、配置和预算，分开验证 Expansion 外层与候选。 |
| `analysis.py`、`prompts.py` | 两个短 Prompt、A/B 身份、根声明和同一角色语义下的可选视图。 |
| `semantic.py` | 字典图、父边索引、按当前节点的合法关系和候选接纳。 |
| `fgd.py` | 调用本地 FST 和 FrameNet，收集触发词、FE、时间、错误及版本，去重与缓存。 |
| `model.py`、`runner.py` | 模型原始记录、独立预算、初始化/动作、语义增量及快照。 |
| `mock.py`、`cli.py`、`__init__.py`、`__main__.py` | 离线 Mock、旧根适配回放、新命令与 Python 入口。 |
| `config.co_explore_v04.example.json`、`experiments/v04_phase1/` | 示例配置、两条 Claim、显式动作、命令、分开保存的诊断。 |
| `tests/test_co_explore_v04_phase1.py` | 根、视图、Registry、多跳、局部上下文、角色、预算、格式重试、中断、CLI、假 FGD 回归。 |

旧入口在 `Engine.initialize()` 后将语义结果交给 `process_reasoning()`。新入口直接执行语义动作。Registry 的 `eligible()`、`target_kinds()`、既有工程接口 `Trace`、`claims_from`、`Call`、`ProviderTransport` 与 token 估算仍复用；Phase 1 单独解析输出和记账。FGD 复用 `configured_fgd()` 的本地资产装载，并直接调用其 `parser`、`lookup`，以保存原有 Frame 和触发信息。

```mermaid
flowchart TD
    CLI["CLI / Python API"] --> Run["SemanticRun"]
    Run --> Analysis["Claim Analysis"]
    Analysis --> Graph["N0 / optional view"]
    Run --> Registry["Legal ATOMIC relations"]
    Registry --> Expand["Optional Expansion"]
    Expand --> Graph
    Graph --> Detect["FST detect_frames"]
    Detect --> Lookup["FrameNet FE lookup"]
    Lookup --> Graph
    Run --> Records["Snapshot, trace and usage"]
```

## 数据字段和消费者

| 字段 | 用途 |
| --- | --- |
| 草稿 `text/kind/x/others` | 模型生成文本与角色视角，Registry 消费当前节点的类型和角色，候选校验其角色出现在文本。 |
| `situation_view` | 只作可选的同声明解释，对根 state 的共享经历表述做严格规范化，非法视图单独丢弃。 |
| 程序节点 `id/depth/origin/epistemic_status/step` | 行动、逐节点深度约束、区别声明/视图/假设、查询语义增量。 |
| 程序边 `id/head/tail/relation/subject/step` | 追踪实际用到的 ATOMIC 方向和受关系约束的主体，构建最多两层父边上下文。 |
| 程序槽 `id/node_id/frame/fe/fe_type/definition/source/model_version/step` | 保留 FE 定义、来源、去重及增量。触发词和偏移、缓存命中和用时在节点 FGD 事件中。 |
| 请求、动作元数据 | 核对重试、预算约束、实际选择、候选被拒原因及模型原文。 |

Expansion 输入只包含原 Claim、当前节点、最近两层父链、当前关系的定义与方向、相关主体和候选上限。输出只有候选数组和每项四个草稿字段。边号、节点号、时间和成本均由程序记录。

## 状态视图和接纳验证

- 学校样本的根为 state，直接执行 `HasSubEvent` 被 Registry 拒绝。程序从图中定位解释视图，其 ATOMIC 深度仍为 0。视图可执行 `HasSubEvent`，得到的 event 按自己的类型筛选下一跳。
- 一般负例单独验证了拥有车不等于买车、认识某人不等于共同就学、帮助修改不等于独立完成。还验证了同一回应中视图非法时保留根、传闻保留在 Claim 语义中、显式角色对调被拒绝。
- Registry 保留 23 种关系，`isFilledBy` 保持填槽用途，实体专用关系仍受 kind 限制。一个关系只有原节点和当前 Registry 合法时才能进入模型调用。对空串、词面复制、重复、角色冲突、新数值锚点及显式逆向标记分别记录拒绝，同批其他有效项保留。

## 测试

| 命令 | 通过 | 失败 | 跳过 |
| --- | ---: | ---: | ---: |
| `python -m unittest discover -s tests -p test_co_explore_v04_phase1.py -v` | 23 | 0 | 0 |
| `python scripts/run_tests.py` | 124（含原 101 项） | 0 | 0 |
| `python -m unittest CFQG_FUNDAMENTAL_ALGORITHM.learned_search.tests.test_semantics CFQG_FUNDAMENTAL_ALGORITHM.learned_search.tests.test_projection CFQG_FUNDAMENTAL_ALGORITHM.learned_search.tests.test_learning -q` | 32 | 0 | 0 |

## 两条 Claim 的语义诊断

诊断仅使用两条指定开发样本。Claim Analysis 为历史根快照经通用转换的 Mock 回放，Expansion 为同一通用 Mock。真实 LLM 请求为 **0**。另用同样的模拟模型流跑真实本地 FST/FrameNet，连接层禁止网络访问；这项测试检查本地语义槽集成。

| 模式 | Claim | 调用 / 失败 / 重试 | 模拟输入 / 输出 / 总 Token | 图节点 / 边 | 本地 FE | 本地解析秒 |
| --- | --- | --- | --- | --- | ---: | ---: |
| mock | CFQG_PILOT_001 | 2 / 0 / 0 | 1026 / 200 / 1226 | 4 / 3 | 0 | 0.000 |
| mock | CFQG_PILOT_002 | 2 / 0 / 0 | 990 / 177 / 1167 | 3 / 2 | 0 | 0.000 |
| real_local_fgd | CFQG_PILOT_001 | 2 / 0 / 0 | 1026 / 200 / 1226 | 4 / 3 | 48 | 37.741 |
| real_local_fgd | CFQG_PILOT_002 | 2 / 0 / 0 | 990 / 177 / 1167 | 3 / 2 | 36 | 3.321 |

本地烟测使用 CPU、已有 FST 权重及 FrameNet 1.7，初始化资源耗时 48.410 秒，由两条 Claim 共享。FST/FrameNet 版本标识为 `4375b9238aee5e78fd6083c73d91c90fe97d52050ba5aa0534c6c4bdc4aaf0d6`。默认示例因未填写资产路径，逐节点返回 `fgd_unavailable`，继续执行 Expansion。两种运行的远程 fallback 均为 false。 本地测试在包含 Pydantic 2 和 FST 的 Python 3.11 环境完成。学校图解析了 4 个不同的节点文本。购车根执行实际解析，另外 2 个通用 Mock 节点从共享缓存恢复，仍按节点分别挂接 FE。各节点 12 个槽位是配置上限。

### CFQG_PILOT_001

> 我是你的小学同学。

视图处理 · `shared_role_preserved`。

- **N0** · state · X=A, Other=['B'] · 深度 0 · claim_asserted · A and B were elementary school classmates.
- **N1** · situation · X=A, Other=['B'] · 深度 0 · interpretation · A and B spent time as elementary school classmates.
- **N2** · situation · X=A, Other=[] · 深度 1 · hypothetical · A paid attention to an unexpected practical detail during the activity.
- **N3** · situation · X=A, Other=[] · 深度 1 · hypothetical · A took a moment to understand how the activity was organized.
- **E1** · N0 → contextual_view → N1
- **E2** · N1 → HasSubEvent → N2
- **E3** · N1 → HasSubEvent → N3

- N0 初始化合法关系 · Causes。完整 kind、角色、深度及 filler 排除原因见快照。
- N1 初始化合法关系 · Causes, HasSubEvent, HinderedBy, isAfter, isBefore, oEffect, oReact, oWant, xAttr, xEffect, xIntent, xNeed, xReact, xReason, xWant。完整 kind、角色、深度及 filler 排除原因见快照。
- `N0 HasSubEvent` · `head_kind` · 无新增节点。
- `N1 HasSubEvent` · `ok` · N2, N3。

| 节点 | 本地 FGD 状态 | Frame → FE | 秒 |
| --- | --- | --- | ---: |
| N0 | fgd_ok | Aggregate → Aggregate, Individuals<br>Education_teaching → Course, Fact, Institution, Material, Precept, Qualification, Role, Skill, Student, Subject | 25.287 |
| N1 | fgd_ok | Timespan → Duration, State<br>Aggregate → Aggregate, Individuals<br>Education_teaching → Course, Fact, Institution, Material, Precept, Qualification, Role, Skill | 3.521 |
| N2 | fgd_ok | Attention → Expressor, Figure, Perceiver, Degree, Ground, Manner<br>Intentionally_act → Agent, Manner, Means, Place, Purpose, Time | 3.548 |
| N3 | fgd_ok | Grasp → Cognizer, Faculty, Phenomenon, Category, Completeness<br>Intentionally_act → Agent, Manner, Means<br>Organization → Members, Organization, Place, Purpose | 5.384 |

[Mock 图与资格检查](experiments/v04_phase1/evidence/mock/CFQG_PILOT_001.json) · [Mock 原始调用](experiments/v04_phase1/evidence/mock/CFQG_PILOT_001.calls.jsonl) · [真实本地 FGD 快照](experiments/v04_phase1/evidence/real_local_fgd/CFQG_PILOT_001.json) · [真实本地 FGD 事件](experiments/v04_phase1/evidence/real_local_fgd/CFQG_PILOT_001.trace.jsonl)

### CFQG_PILOT_002

> 我之前买过一辆二手车。

视图处理 · `not_proposed`。

- **N0** · situation · X=A, Other=[] · 深度 0 · claim_asserted · A previously purchased a used car.
- **N1** · situation · X=A, Other=[] · 深度 1 · hypothetical · A paid attention to an unexpected practical detail during the activity.
- **N2** · situation · X=A, Other=[] · 深度 1 · hypothetical · A took a moment to understand how the activity was organized.
- **E1** · N0 → HasSubEvent → N1
- **E2** · N0 → HasSubEvent → N2

- N0 初始化合法关系 · Causes, HasSubEvent, HinderedBy, isAfter, isBefore, xAttr, xEffect, xIntent, xNeed, xReact, xReason, xWant。完整 kind、角色、深度及 filler 排除原因见快照。
- `N0 HasSubEvent` · `ok` · N1, N2。
- `N0 HasSubEvent` · `already_attempted` · 无新增节点。

| 节点 | 本地 FGD 状态 | Frame → FE | 秒 |
| --- | --- | --- | ---: |
| N0 | fgd_ok | Commerce_buy → Buyer, Goods, Manner, Means, Money, Place, Purpose<br>Vehicle → Vehicle, Descriptor, Itinerary, Possessor, Use | 3.321 |
| N1 | fgd_ok | Attention → Expressor, Figure, Perceiver, Degree, Ground, Manner<br>Intentionally_act → Agent, Manner, Means, Place, Purpose, Time | 0.000 |
| N2 | fgd_ok | Grasp → Cognizer, Faculty, Phenomenon, Category, Completeness<br>Intentionally_act → Agent, Manner, Means<br>Organization → Members, Organization, Place, Purpose | 0.000 |

[Mock 图与资格检查](experiments/v04_phase1/evidence/mock/CFQG_PILOT_002.json) · [Mock 原始调用](experiments/v04_phase1/evidence/mock/CFQG_PILOT_002.calls.jsonl) · [真实本地 FGD 快照](experiments/v04_phase1/evidence/real_local_fgd/CFQG_PILOT_002.json) · [真实本地 FGD 事件](experiments/v04_phase1/evidence/real_local_fgd/CFQG_PILOT_002.trace.jsonl)

### 实际记录的模型 I/O 形状

以下是学校样本在 Mock 日志中记录的输入与原始输出。完整 system Prompt 及另外一条 Claim 的实际 I/O 见原始调用。

**analysis 输入**

~~~text
我是你的小学同学。
~~~

**模型 Mock 输出**

~~~json
{"text": "A and B were elementary school classmates.", "kind": "state", "x": "A", "others": ["B"], "situation_view": "A and B spent time as elementary school classmates."}
~~~

**expansion 输入**

~~~text
Original claim: 我是你的小学同学。
Current node N1 (situation): A and B spent time as elementary school classmates.
Recent path:
N0: A and B were elementary school classmates. → contextual_view → N1
Relation: HasSubEvent (Head → Tail)
Definition: 尾项描述头事件的可能组成活动
Guard: 要构成当前活动/持续性经历的可能内部活动，而非纯一般常识或值的细化；纯静态关系可能没有合格结果。
Generate up to 3 candidates with Tail kind: situation, state.
~~~

**模型 Mock 输出**

~~~json
{"candidates": [{"text": "A paid attention to an unexpected practical detail during the activity.", "kind": "situation", "x": "A", "others": []}, {"text": "A took a moment to understand how the activity was organized.", "kind": "situation", "x": "A", "others": []}]}
~~~

[配置与复跑命令](experiments/v04_phase1/README.md)

## 局限与下一阶段接口

视图目前采用有限的英文共同角色句型，并保持时态。这是保守的准入规则。其他可能成立的状态活动化表达会留为无视图。没有通用语义蕴含或同义判定。Expansion 对显式反向、复制和数字的检查是保守启发式，仍需审读未命名人物的角色、私人事实暗示和关系内容。第三方概念留在文本，没有全局实体消歧。FrameNet 偏英文，FE 是词汇语义资源，不提供知识区分价值。格式错误最多尝试一次带错误反馈的重试。传输失败、超预算或中断以实际事件落盘。Mock 只验证软件路径，真实模型的语义忠实度和格式率仍未测量。

下一阶段可以创建 `SemanticRun`、调用 `initialize()`，读取 `get_root_and_claim()`、`get_new_semantic_items(since_step)`、`get_legal_relations(node_id)` 和 `get_local_context(node_id)`，通过 `expand(node_id, relation)` 请求一次动作，最后调用 `finish()`。初始化记录的 step 是 0。第一个增量可从 -1 查询。
