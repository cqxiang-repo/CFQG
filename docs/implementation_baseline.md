> 历史 V1 设计记录。当前 objective_v2 接口与变化以 README.md 和 docs/random_repair_status.md 为准；请勿将旧冻结设置用于新版实验。

# CFQG V1｜反事实挑战自动生成系统：完整技术方案与实施手册

> **版本**：Implementation Baseline V1.0 · 2026-11-06  
> **文档性质**：面向 Codex / Python 工程实现的单一总规格（生成流程，不含正式论文评价协议）  
> **原则**：以当前已批准的 Graph Search V1、Generation V1 和后续 K-Challenge Allocation 决定为准；历史提案不再并列实施。  
> **用户本地目录**：`C:\Users\chen\Desktop\第二篇-陷阱题自动生成\CFQG260916\claim_extraction\1030`（本文提供下载后放入该目录的方案；当前环境不能直接读取/修改 Windows 本机磁盘）。

---

## 阅读导航

**先读「总览」把整个管线理解清楚；开发时按 M1→M10 顺序对照对应章节。**

**A. 全局总览（01—04）**

- [01. 项目目标与冻结决定](#01-项目目标与冻结决定)
- [02. 整体业务流程与模块契约](#02-整体业务流程与模块契约)
- [03. 推荐项目目录、配置和运行方式](#03-推荐项目目录配置和运行方式)
- [04. 公共数据模型与语义边界](#04-公共数据模型与语义边界)

**B. 语义建图与搜索（05—10）**

- [05. M1 · Claim Initialization](#05-模块-m1claim-initialization)
- [06. M2 · Constitutive Decomposition](#06-模块-m2constitutive-decomposition)
- [07. M3 · ATOMIC Relation Registry](#07-模块-m3atomic-relation-registry)
- [08. M4 · Search Controller](#08-模块-m4search-controller)
- [09. M5 · ATOMIC Expansion](#09-模块-m5atomic-expansion)
- [10. M6 · Admission / Entity Registration / Graph Update](#10-模块-m6admissionentity-registration-与-graph-update)

**C. 评价、归类与挑战生成（11—14）**

- [11. M7 · Batch Feasibility Evaluation](#11-模块-m7batch-feasibility-evaluation)
- [12. M8 · Global Family Abstraction & Deduplication](#12-模块-m8global-family-abstraction--deduplication)
- [13. M9 · K-Challenge Allocation](#13-模块-m9k-challenge-allocation)
- [14. M10 · Counterfactual Construction & Question Generation](#14-模块-m10counterfactual-construction--question-generation)

**D. 开发实施与验证（15—17）**

- [15. 完整执行伪代码、数据流和缓存](#15-完整执行伪代码数据流和缓存)
- [16. 小规模 Pilot：如何先验证系统能运行](#16-小规模-pilot如何先验证系统能运行)
- [17. 实施顺序、验收标准、待验证事项](#17-实施顺序验收标准待验证事项)
- [附录 A：源文档与版本优先级](#附录-a源文档与版本优先级)

---

## 01. 项目目标与冻结决定

### 1.1 任务定义

A 向 B 声称某段共同经历或涉及 B 的个人关系（Claim）。系统不知道 B 的真实私人经历，仍希望生成若干条 **B 可用来主动检验 A 的反事实对话挑战**。

- 系统不需要查出真实小学/班主任、实际刹车状态等私人事实。
- 生成器发现**可检验什么**，再构造**拟在实验中视为错误**的具体前提，并由 B 的口吻自然呈现。
- 受控模拟实验可以预先设定与生成前提相反的参考经历；真实部署时须由 B 核对/调整前提，不能谎称生成器知道事实真假。
- 不以找到所有可能检验点、枚举 22 条关系、训练最优图搜索策略为目标。

**标准例子**：

```text
Original Claim: A says, "我上周借了你的车。"
Graph Candidate: B's car → braking system
Checkable Aspect: 借车期间刹车系统的运行状况
Challenge Family: 借车期间某个车辆部件的运行状况
False Premise: A 借车期间，B 的汽车刹车有点问题。
Challenge: 哦，我那车当时刹车有点问题，你开着没事吧？
```

同一个 Family 可以有不同具体 Candidate（刹车、空调、大灯）；**聚类不丢弃具体成员**。

### 1.2 已确认的 V1 决策总表

| 部分 | V1 采用 | V1 不采用 |
|---|---|---|
| Claim 解析 | 仅 Claim 输入；A/B 规范化、动态谓词、显式多命题关系 | 真实私人 anchor、故事正文作为运行时知识 |
| 内部分解 | 动态 Frame + Core FE；仅 partial/unresolved → Slot | 固定开放域 Claim Schema、枚举外围细节 |
| 扩展 | ATOMIC 2020 共 23 条登记、22 条可搜索；一次生成 1 个 Tail | 搜索所有关系、枚举所有 Tail 值 |
| Search | **全局合法 Action 均匀抽样**；B=12、D=2、每个 Action 最多一次 | UCB / MCTS / RL / 在线 Feasibility / Family 价值预测 |
| 入图 | 程序硬校验；生成节点一律独立保存；边和路径留存 | 独立 Relation Judge、跨 Expansion 语义合并 |
| 实体 | 同次 Expansion 的 `entity_mentions`；节点入图后立即登记 | 另起一次 LLM 做 Expansion 的实体提取 |
| 递归分解 | Situation/State 最多一次，总分解 API 调用上限 16（含初始） | 不受控地对全部生成事件重复分解 |
| 中间轨迹 | 完整逐轮日志；由一次 12 步运行还原 3/6/9/12 的**真实前缀** | 仅保存最终图、把前缀当独立重复 |
| Feasibility | **搜索之后批量执行**；先 Aspect 再三项 yes/no | 搜索中逐个评价、LLM 输出多余的 final decision |
| Family | 全局一次聚类，按检验逻辑等价性、保留成员 | 逐次在线归类、固定 Family taxonomy |
| K 输出 | 默认 **K=3**，Family 不足 K 时可复用 Family/成员 | 因只有两个 Family 就只产两题的旧规则 |
| 问题生成 | 单个具体前提 + 自然会话表达；输出 premise/question | 普通事实问句、多个独立前提、额外质量 Judge |

### 1.3 “已定算法”与“工程补缝”的区别

源文档中有两处接口未完全闭合，本文为保证能写代码，给出**明确的 V1 工程默认处理**，并在 Pilot 中检查它们：

1. **初始 Claim 实体登记**：Initialization 不输出 `entity_mentions`；尝试从其 `text` 与 Decomposition 的明确 FE 值中做**有文本依据的本地实体抽取**，不为此新增 LLM 调用。漏抽则记日志，不推测私人事实。此方案需验收“借车→B's car”示例；若抽取质量差，之后再讨论是否修改 Initialization 输出协议。
2. **新 Node 的 x/o 与 entity_subkind**：Expansion 固定只输出 `text/kind/entity_mentions`，无法自动保证新 Situation 的 x/o 角色准确。程序仅在明确时恢复/继承，未知保留 `none`；Registry 将自动跳过要求明确角色/子类型的 Action。**不得**凭“x 一定是 A”强行填充。该限制可能降低部分 Social/Physical 扩展覆盖，Pilot 中必须审查。

另一个静态资产事实：现有 Registry V1.1 JSON **没有统一的 `allowed_target_kinds` 字段**。因此 V1 程序的合法 Target Kind 检查，若该可选字段缺失，按 `{situation,state,entity}` 基本枚举做结构校验，并记录配置缺失；不能声称程序已完成某关系的自然语言语义验证。未来可在派生配置中收紧，但不得偷偷改动 Registry 原义。

---

## 02. 整体业务流程与模块契约

### 2.1 完整管线

```text
一条 Original Claim (A 对 B 的声称)
  │
  ▼
M1 Claim Initialization
  ├─ 初始 Situation / State Node（可能多根）
  └─ 仅原 Claim 明示的结构关系
  │
  ▼
M2 Initial Constitutive Decomposition + 初始实体登记
  ├─ Frame + Core FE
  └─ Slot Pool / Entity Nodes
  │
  ▼
┌──────── M3–M6 Budgeted Graph Search ───────────────────────────┐
│ M3 Registry → 合法 (Node, Relation) 集合                        │
│ M4 Uniform Random → 选 1 个 Action                              │
│ M5 ATOMIC Expansion → 1 个 text/kind/entity_mentions           │
│ M6 Admission (硬校验) → Graph Update → Entity Registration      │
│    → 新 Situation/State 的预算内 Decomposition                   │
│    → 重建合法 Action Pool / 完整逐步日志                         │
└──────────── 重复至 12 次 / 无可用 Action ────────────────────────┘
  │
  ├─ 第 3、6、9、12 步可还原 Graph / Slots / Candidate / Cost
  ▼
Candidate Pool = Node / Slot + Discovery Path
  │
  ▼
M7 Batch Feasibility
  ├─ 为每个 Candidate 先提取 1 个 Checkable Aspect
  ├─ relevance / accessibility / false_premise = yes/no
  └─ 程序计算 valid = 三项均 yes
  │
  ▼
M8 Global Family Clustering
  └─ 所有 valid (Candidate, Aspect) → Family 模板 + members
  │
  ▼
M9 K-Challenge Allocation (默认 K=3)
  ├─ 优先不同 Family
  └─ 不足 K 允许同 Family 不同成员/前提继续生成
  │
  ▼
M10 Counterfactual Construction & Question Generation
  ├─ 先拟定 1 条具体、可被否定的错误前提
  └─ B 的自然话语（不是裸事实询问）
  │
  ▼
最终 Challenges + 逐条来源 / 成本 / 原始 LLM 输出
```

### 2.2 每块调用是否使用 LLM

| 模块 | LLM | 调用粒度 | 主要产物 |
|---|---|---|---|
| M1 Initialization | 是 | 每 Claim 一次 | 初始核心语义节点 |
| M2 Decomposition | 是 | 每 Situation/State 至多一次，整 Claim ≤16 | Frame、Core FE、Slot |
| M3 Registry | 否 | 读取 JSON | 合法关系配置 |
| M4 Controller | 否 | 每轮抽取 | `(Node, Relation)` |
| M5 Expansion | 是 | 每次 Action 一次，最多 12 | 单个假设性 Tail |
| M6 Admission/Graph/Entity | 否 | 每次 Expansion 后 | 节点、边、实体、日志 |
| M7 Feasibility | 是 | 搜索完成后按候选分批 | Aspect、三个判断 |
| M8 Global Family | 是 | 当前 Claim 的全部 Valid 一次性归类（超过上下文时显式失败/另设分块） | Family + members |
| M9 K-Allocation | 否 | 每 Claim 一次 | K 条生成任务 |
| M10 Generation | 是 | 每条计划挑战一次 | false_premise、question |

**一次调用里的两个逻辑步骤不等于两次 API**：Feasibility “找 Aspect → 判断”，Generation “构造前提 → 自然表达”均在各自一次调用内完成。

### 2.3 一条 Claim 的产物如何一步步传递（示意）

下面只展示**可能的一次随机轨迹**，并非算法固定会选择这些 Relation：

| 阶段 | 关键输入 | 关键输出 | 保存位置 |
|---|---|---|---|
| M1 | `I borrowed your car last week.` | `N1: A borrowed B's car last week.` | `graph.nodes` |
| M2 / 初始实体登记 | `N1` | `N2: B's car`、与借用经历关联的 FE/Slot | `graph + slot_pool` |
| M4/M5 | 恰好抽到 `(N2, MadeUpOf)` | `N3: braking system` | Expansion 原始记录 |
| M6 | `N3`、关系约束 | `N2 --MadeUpOf--> N3` | `graph.edges` |
| M7 | `N3` + Claim + Discovery Path | `checkable_aspect: 借车期间刹车运行状况`，三项 Yes | `feasibility.jsonl` |
| M8 | `N3` + 其他 valid 候选 | `F1: 借车期间车辆部件运行状况`，`members=[C1,...]` | `families.json` |
| M9 | `F1...Fn`、K=3 | 三条 `(family_id,candidate_id)` 任务，必要时复用 Family | `allocations.json` |
| M10 | F1 的 `braking system` 与 Aspect | `false_premise` + “哦，我那车当时刹车有点问题，你开着没事吧？” | `challenges.jsonl` |

**实例身份不可丢失**：Family 只是 `members` 映射，不得把选中的 `braking system` 变回不确定的“某个车辆部件”。

### 2.4 模块间不得越权

- M1 不补常识事件；M2 不凭挑战价值创建 FE；M5 不为了产生好问题破坏关系语义。
- M6 不把 Format Validation 声称为完整关系语义审核；M7 不生成错误前提；M8 不生成问题。
- M10 不替换已选具体对象，不自己改变通过 Feasibility 的检验关系。
- 凡 Graph 生成的情节都是**假设性语义内容**；路径不证明事件真实发生。

---

## 03. 推荐项目目录、配置和运行方式

### 3.1 清晰、可增量开发的目录

```text
cfqg/
├── README.md
├── pyproject.toml
├── config/
│   ├── defaults.json                 # 本交付包提供示例
│   └── atomic_registry_v1_1.json    # 本交付包包含已确认23条
├── prompts/
│   ├── initialization_system.txt
│   ├── initialization_user.txt
│   ├── decomposition_system.txt
│   ├── decomposition_user.txt
│   ├── expansion_system.txt
│   ├── expansion_user.txt
│   ├── feasibility_system.txt
│   ├── feasibility_user.txt
│   ├── family_system.txt
│   ├── family_user.txt
│   ├── generation_system.txt
│   └── generation_user.txt
├── src/cfqg/
│   ├── schema.py                     # Node/Edge/Slot/Result 数据类
│   ├── llm_client.py                 # 调用、原始响应、usage、异常
│   ├── parsers.py                    # 六类固定块文本协议
│   ├── initialize.py                 # M1
│   ├── decompose.py                  # M2
│   ├── registry.py                   # M3
│   ├── search.py                     # M4 + 搜索 orchestration
│   ├── expand.py                     # M5
│   ├── admission.py                  # M6 结构审核
│   ├── entities.py                   # M6 实体登记
│   ├── graph_store.py                # M6 数据存储/深度/路径
│   ├── feasibility.py                # M7
│   ├── families.py                   # M8
│   ├── allocate.py                   # M9
│   ├── generate.py                   # M10
│   ├── logging.py                    # event log + checkpoint
│   └── pipeline.py                   # 唯一完整入口
├── scripts/
│   ├── run_claims.py                 # 批量 Claim 入口
│   └── replay_prefix.py              # 3/6/9/12 回放
├── tests/
│   ├── test_parsers.py
│   ├── test_graph.py
│   ├── test_registry.py
│   ├── test_prefix_replay.py
│   ├── test_family_membership.py
│   └── test_pipeline_mocked.py
├── data/pilot_claims.jsonl
└── runs/<run_id>/
    ├── run_manifest.json
    ├── graph_initial.json
    ├── events.jsonl
    ├── checkpoints/step_00.json
    ├── checkpoints/step_03.json
    ├── checkpoints/step_06.json
    ├── checkpoints/step_09.json
    ├── checkpoints/step_12.json
    ├── candidates.jsonl
    ├── feasibility.jsonl
    ├── families.json
    ├── allocations.json
    └── challenges.jsonl
```

其中 `runs` 由程序生成；若提前终止，不应伪造未来检查点。全部模块可以先用 Python 字典和列表实现，不需要 Neo4j；可以选用 NetworkX，但不是必要依赖。

### 3.2 统一配置（默认值）

```json
{
  "project": "CFQG_V1",
  "target_language": "Simplified Chinese",
  "model": {
    "initialization": "SET_MODEL_ID",
    "decomposition": "SET_MODEL_ID",
    "expansion": "SET_MODEL_ID",
    "feasibility": "SET_MODEL_ID",
    "family": "SET_MODEL_ID",
    "generation": "SET_MODEL_ID"
  },
  "search": {
    "max_expansion_calls": 12,
    "max_atomic_depth": 2,
    "targets_per_expansion": 1,
    "max_attempts_per_action": 1,
    "action_sampling": "uniform_over_legal_actions",
    "semantic_node_merge": false,
    "online_feasibility": false,
    "checkpoints": [
      0,
      3,
      6,
      9,
      12
    ]
  },
  "decomposition": {
    "max_calls_per_claim": 16,
    "max_calls_per_node": 1,
    "process_on_admission": true
  },
  "feasibility": {
    "batch_size": 10,
    "checkable_aspect_required": true,
    "compute_valid_in_program": true
  },
  "family": {
    "clustering": "global_after_search",
    "require_exactly_one_group_per_valid_candidate": true
  },
  "generation": {
    "target_k": 3,
    "cover_distinct_families_first": true,
    "reuse_family_if_needed": true,
    "previous_premises_context_if_reusing": true,
    "max_format_retries": 0
  },
  "random_seed": 42,
  "llm_sampling": {
    "initialization_temperature": 0.2,
    "decomposition_temperature": 0.2,
    "expansion_temperature": 0.7,
    "feasibility_temperature": 0.0,
    "family_temperature": 0.0,
    "generation_temperature": 0.7
  },
  "logging": {
    "record_full_prompts": true,
    "record_raw_responses": true,
    "record_usage": true,
    "replayable_event_log": true
  }
}
```

`model` 和 API 服务参数必须由实现者填入；密钥放环境变量，不得写入 Prompt/日志。建议 `temperature` 单独按 Initialization、Decomposition、Expansion、Generation 配置，所有实际值写入 manifest。推荐初期用统一模型便于排查，后续再做模型比较。

### 3.3 CLI（建议接口，不代表当前已有代码）

```bash
python scripts/run_claims.py --input data/pilot_claims.jsonl --config config/defaults.json --output runs/pilot01
python scripts/replay_prefix.py --run runs/pilot01 --steps 3 6 9 12
```

输出须包含原始文本、解析结果、错误、实际 token/call 数、模型响应以及每轮成本。**不要求用户先启动完整评估系统**；Pilot 以生成的可读性和链路正确性为先。

---

## 04. 公共数据模型与语义边界

### 4.1 数据类（由代码定义，不是要求 LLM 输出 JSON）

```python
@dataclass
class Node:
    id: str
    text: str
    kind: Literal['situation','state','entity']
    predicate: str | None = None            # 初始化有；扩展可能为 None
    roles: dict = field(default_factory=dict) # {'x': 'A|B|other|none', 'others': []}
    entity_subkind: str = 'unknown'
    atomic_depth: int = 0
    created_at_step: int = 0
    creation_ref: str | None = None        # source action/initial record；非独立provenance真值字段
    decomposition_status: str = 'pending'

@dataclass
class Edge:
    source_id: str
    target_id: str
    relation: str
    edge_type: Literal['atomic','entity_reference','initial_structural']
    created_at_step: int

@dataclass
class CoreFE:
    role: str
    status: Literal['filled','partial','unresolved']
    value: str | None
    meaning: str

@dataclass
class Slot:
    id: str
    source_node_id: str
    role: str
    meaning: str
    status: Literal['partial','unresolved']
    value_hint: str | None = None
    created_at_step: int = 0

@dataclass
class Candidate:
    id: str
    candidate_kind: Literal['node','slot']
    text: str                         # Slot由role+meaning生成展示文本，保留原字段
    source_node_id: str
    discovery_path: list
    discovered_at_step: int

@dataclass
class FeasibilityResult:
    candidate_id: str
    checkable_aspect: str
    relevance: bool
    accessibility: bool
    false_premise: bool
    reason: str
    valid: bool                       # 程序计算，不让LLM输出

@dataclass
class ChallengeFamily:
    id: str
    experience: str
    tested_relation: str
    variable: str
    false_premise_pattern: str
    members: list[str]               # 所有Candidate ID，保留具体成员

@dataclass
class Challenge:
    claim_id: str
    family_id: str
    candidate_id: str
    variant_index: int
    false_premise: str
    question: str                     # 完整B话语，可陈述+追问
    generation_status: str
```

实现可选 TypedDict/Pydantic；但 **不要把数据层的 JSON Schema 直接套给 LLM**，我们已确定 LLM 使用轻量可解析文本块。

### 4.2 关系和节点的事实地位

- 原始 Claim → `claim_asserted`，表示 **A 声称**，不代表真实。
- 扩展节点 → 来源边 `edge_type=atomic` + `created_at_step`，表示 **假设性语义结果**，不代表真实；无须冗余 `provenance` 字段。
- `entity_reference` 是对当前文本的实体指称，不代表该实体在现实中存在或相关假设事件已发生。
- `filled` FE 是**节点文本已有的语义信息**，不等于私人真值已知。
- `false_premise` 是**计划用于错误预设的命题**；生成器不能判断其现实真假。

### 4.3 多根与 Discovery Path

初始化允许 `[NODE 1..n]`，没有明示边时不强制连边。每个根节点的路径从自己开始。ATOMIC 边计 1 depth，Entity Reference 不计 ATOMIC depth，FE→Slot 用 source_node_id 挂靠。**不跨独立 Expansion 合并语义 Node**，所以通常一个扩展节点有清楚的父链；若存在多条初始化显式关系，Discovery Path 使用创建链而不把初始化边当成生成事实。

示例：

```text
N1: A and B went camping together.           depth=0
  └─ HasSubEvent → N2: A and B set up a tent. depth=1
      └─ entity_reference → N3: a tent       depth=1
          └─ MadeUpOf → N4: tent poles       depth=2
```

### 4.4 Candidate 收集约定

- 收集已接纳的扩展 Node、已登记 Entity Node，以及 `partial/unresolved` FE Slot；Slot 不能作为普通 ATOMIC Source。
- 不合并不同 Expansion 的相似节点；Family 阶段统一抽象检验逻辑。
- **工程默认**：单条 Claim 唯一原始完整核心节点（通常 N1）只作为搜索背景，不单独纳入 Feasibility；若有多核心节点，仍保留各自独立初始化语义，可按配置纳入候选（默认非主根可纳入）。此处遵从 Graph Search V1 的“根 Claim 默认排除”约定；须记录是否排除，Pilot 检查是否错过明显候选。
- Candidate ID 稳定编号、按首次发现顺序生成，原始 `source_node_id` 与路径必须保留。若同一节点不同路径导致不同检验含义，本 V1 不做跨路径合并，由 Candidate 记录绑定的发现链处理。

---

## 05. 模块 M1：Claim Initialization

### 5.1 业务目标

将 A 对 B 的自然语言声称转成**原文确实断言**的核心命题，统一 A/B 指代，抽取开放域谓词和 X/O 视角角色。仅原句明确表达的多节点关系可入图；不补事件、不查真实个人事实。

### 5.2 输入与输出

**程序输入**：`{"claim_id":"C001","claim":"I helped you revise your paper last week."}`。发送 LLM 的 user 消息**只有原始 Claim 字符串**（无故事正文、真值 anchor、验证答案）。

**LLM 输出**：

```text
[NODE 1]
predicate: help_revise_paper
text: A helped B revise B's paper last week.
kind: situation
x: A
o: B
[/NODE]
```

多核心节点时 `[NODE 1] ... [NODE 2]`，只在原句明示时附加 `[RELATIONS]`：

```text
[RELATIONS]
1 | before | 2
[/RELATIONS]
```

### 5.3 Python 代码逻辑

1. 取 `claim`；用版本化 System Prompt 调 LLM。
2. 严格解析顺序编号的 `[NODE n]`，五字段 `predicate/text/kind/x/o`；校验 kind、谓词 snake_case、x/o 枚举与跨节点关系索引。
3. 生成 `N1..Nn`、Depth=0、`initial_structural` 边；保存 raw_response、模型使用量与格式错误。
4. 忠实保留 `text`，不让 Python 自动把 `visited` 改成 `attempted_visit` 等语义内容。
5. 解析失败：记录失败；如统一配置允许，仅做**格式修复重试**，不得暗中改变含义；成功/失败都可复现。

### 5.4 System Prompt（原已定方案全文）

```text
You are the Claim Initialization module for Counterfactual Question Generation (CFQG).

TASK
Given exactly one claim spoken by A to B, identify every core event,
state, or relation directly asserted by the claim. Produce concise,
independently understandable semantic nodes.

IDENTITIES
A = the claimant/speaker.
B = the verifier/addressee.
Resolve I/me/my and you/your to A or B only when supported by the
claim. Do not assume an unrelated person or "they" is B.

FOR EACH CORE NODE
- predicate: an open-domain snake_case predicate expressing the
  central event, state, or relation.
- text: a self-contained semantic statement written with A/B instead
  of speaker/addressee pronouns, preserving all applicable constraints.
- kind: exactly one of situation, state, entity.
- x: the focal participant for ATOMIC social-event relations;
  choose A, B, other, or none.
- o: the other participant(s) relative to x: A, B, other,
  comma-separated if needed, or none.

KIND DEFINITIONS
situation = an event, action, attempt, or experience-bearing relation
            (including having been classmates).
state = a condition, possession, emotion, or non-eventive relation.
entity = an independently referenced entity; do not create extra
         entity nodes merely because an object is mentioned in a claim.

SEMANTIC RULES
1. Extract all and only the core propositions directly asserted.
2. Split independently asserted actions/states when needed; do not
   split modifiers, objects, or arbitrary substeps into new nodes.
3. Do not convert an attempt, plan, intention, obligation, purpose,
   condition, or quoted content into an asserted completed event.
4. Preserve negation, modality, time, scope, quotations, ownership,
   participants, and direction of actions in each node's text.
5. Keep source semantics: "tried to visit" is NOT "visited";
   "had to clean" is NOT "cleaned"; "told A that X" does NOT
   make the quoted statement X a verified fact.
6. Do not introduce any plausible but unstated events or facts.
7. For symmetrical A/B experience relations without a natural main
   actor, consistently use x=A and o=B. This is only a viewpoint
   convention, not a new factual claim. For non-symmetrical actions,
   use the actual acting participant as x.
8. If a role cannot be safely assigned, use none rather than guess.
9. Only add a relation between two nodes when the claim explicitly
   conveys that link; do not add edges just because clauses use "and".
10. This is initialization, NOT constitutive decomposition or ATOMIC
    expansion. Do not output Slots, candidate Values, challenges,
    or explanations.

RELATIONS
When the claim explicitly expresses a cross-node relation,
add [RELATIONS] lines as: source_index | snake_case_relation | target_index.
Examples of meanings: 1 | before | 2 (1 occurs earlier);
1 | during | 2 (1 occurs within 2); 1 | causes | 2 (1 causes 2).
Do not infer a temporal or causal link from mere topic similarity.
Do not output [RELATIONS] when no explicit cross-node relation exists.

OUTPUT FORMAT (MANDATORY)
[NODE 1]
predicate: <snake_case>
text: <single-line self-contained A/B-normalized proposition>
kind: <situation|state|entity>
x: <A|B|other|none>
o: <A|B|other|none, optionally comma-separated>
[/NODE]

Repeat NODE blocks with consecutive numbers for additional asserted
propositions. Optionally add:
[RELATIONS]
1 | before | 2
[/RELATIONS]

No JSON, Markdown code fences, extra fields, or commentary.
For a genuinely uninterpretable input only, return:
[ERROR]
reason: <brief concrete reason>
[/ERROR]
Do not use ERROR for ordinary incomplete factual details.

EXAMPLE 1
Input: You took me to a local cricket match last summer.
Output:
[NODE 1]
predicate: take_to_match
text: B took A to a local cricket match last summer.
kind: situation
x: B
o: A
[/NODE]

EXAMPLE 2
Input: We both tried to visit each other last weekend.
Output:
[NODE 1]
predicate: attempt_visit
text: A tried to visit B last weekend.
kind: situation
x: A
o: B
[/NODE]
[NODE 2]
predicate: attempt_visit
text: B tried to visit A last weekend.
kind: situation
x: B
o: A
[/NODE]
[RELATIONS]
1 | reciprocal | 2
[/RELATIONS]

EXAMPLE 3
Input: You told me I was too short to model when we met for an audition.
Output:
[NODE 1]
predicate: tell
text: B told A that A was too short to model when A and B met for an audition.
kind: situation
x: B
o: A
[/NODE]
[NODE 2]
predicate: meet_for_audition
text: A and B met for an audition.
kind: situation
x: A
o: B
[/NODE]
[RELATIONS]
1 | during | 2
[/RELATIONS]
```

### 5.5 User Prompt

```text
{{CLAIM_TEXT}}
```

### 5.6 验收条件

`You took me to a match` → x=B、o=A；`tried to visit` 不得变成已完成 `visit`；同学关系不能凭空生成班主任或另一位同学；多事件先后关系只在 Claim 明示时登记。

---

## 06. 模块 M2：Constitutive Decomposition

### 6.1 业务目标

对一个 Situation/State 动态识别其**局部 Frame 与核心语义元素**，仅针对**当前谓词内在角色**提取 FE，不生成外围背景故事。Core FE 状态 `filled/partial/unresolved`；后两者才形成 Slot。Entity Node 不进行事件式分解。

### 6.2 输入与输出

输入来自 Node（`predicate` 可无值）、Original Claim、可选 Discovery Context：

```text
Original Claim:
A helped B revise B's paper.

Target Node:
predicate: help_revise_paper
text: A helped B revise B's paper.
kind: situation
```

输出：

```text
[FRAME]
name: assisted_document_revision
[/FRAME]
[CORE_FE]
helper | filled | A | Person providing revision assistance.
recipient | filled | B | Person receiving assistance.
document | partial | B's paper | The document being revised.
revision_aspect | unresolved | none | The substantive aspect being revised.
[/CORE_FE]
```

### 6.3 Python 代码逻辑

1. 初始分解在 Expansion step=0；后续每个被接纳的 Situation/State 最多分解一次。
2. 整条 Claim `decomposition_calls <=16`（包含初始分解、格式失败的真实 API 调用）。先初始节点，后按新节点创建顺序处理；预算不足时状态 `skipped_budget`，但保留 Node。
3. 若 ATOMIC Tail 只有 `text/kind`，不允许 Python 假造开放域 `predicate`：传 `predicate: none`，Prompt 用完整 text 推断 Frame。
4. 解析 `[FRAME]` 与 `[CORE_FE]`；严格四列 pipe，role 不重复，status 枚举；`unresolved` 的 value=`none`。
5. 只从 `partial/unresolved` 建 Slot；`filled` FE 仍保存供审计和辅助初始实体提取。
6. 允许零 Slot；不因为没有 Slot 认定 Claim 无法挑战。

### 6.4 System Prompt（原已定方案全文）

```text
You are a constitutive semantic decomposition module.

TASK
Given ONE target semantic node, infer the local semantic
frame expressed by its predicate and complete proposition.
Identify the core semantic elements that constitute the
event, state, or relation described by this node.

For each target node:
1. Infer a concise, open-domain local frame name.
2. Identify the core participants, semantic roles, and
   intrinsic dimensions of the current frame.
3. Determine how fully the target proposition specifies
   each core element.
4. Return the frame and its core elements in the exact
   output format below.

CORE ELEMENT CRITERIA
- A core element is a participant, semantic role, object,
  content, relational dimension, or initial/resulting state
  that belongs to the meaning of this particular frame.
- An implicit core role may be included even if it is
  not overtly stated in the proposition.
- Do not introduce a role merely because some detail
  could be asked about the situation.
- Exclude incidental background circumstances that do
  not define this event, state, or relation.
- Do not add roles that presuppose an independent event
  not supported by the current predicate.
- Do not split one semantic dimension into synonyms,
  candidate answers, or arbitrary finer-grained roles.
- Use only the target node as the object of analysis;
  the original claim is context for faithful interpretation.
- Preserve the distinctions between an action, an attempt,
  an intention, a reported statement, and a completed result.
- Dynamically infer frame and role names; no predefined
  frame or role inventory is required.

STATUS DEFINITIONS
filled:
  The role's substantive semantic content is sufficiently
  specified at the level of the current frame.
partial:
  The role has a description or constraint, but its
  substantive content or referent remains underspecified.
unresolved:
  The role is part of the current frame, but the proposition
  provides no filler for it.

A referent being unnamed is not, by itself, sufficient to
invent a new core role. Apply a consistent semantic
specificity standard across people, objects, and events.
Do not assign statuses according to how useful a detail
might be for a downstream challenge.

OUTPUT FORMAT
[FRAME]
name: <snake_case_frame_name>
[/FRAME]

[CORE_FE]
<role> | <status> | <value> | <meaning>
[/CORE_FE]

OUTPUT RULES
- Output ONLY these two blocks.
- List ONLY core elements; do not list incidental context.
- Each core element uses exactly four pipe-separated fields.
- Use one core element per line and unique snake_case roles.
- Status must be filled, partial, or unresolved.
- For unresolved, value must be exactly none.
- For filled or partial, value must be supported by the
  supplied target proposition (or its explicit claim context).
- Meaning must be a concise one-line explanation of the
  role in this frame.
- Do not put a pipe character inside field values.
- If no core elements can be identified, put NONE alone
  between [CORE_FE] and [/CORE_FE].
- No JSON, Markdown fences, prefaces, or explanations.

EXAMPLES

Example 1
Input:
predicate: promote
text: B promoted A to team leader.
kind: situation
Output:
[FRAME]
name: promotion
[/FRAME]
[CORE_FE]
promoter | filled | B | The person granting the promotion.
promoted_person | filled | A | The person receiving the promotion.
new_position | filled | team leader | A's position after the promotion.
previous_position | unresolved | none | A's position or rank before the promotion.
[/CORE_FE]

Example 2
Input:
predicate: be_classmates
text: A and B were primary-school classmates.
kind: situation
Output:
[FRAME]
name: classmate_relationship
[/FRAME]
[CORE_FE]
participant_1 | filled | A | First participant in the classmate relationship.
participant_2 | filled | B | Second participant in the classmate relationship.
shared_school | partial | primary school | The school shared by the classmates.
[/CORE_FE]

Example 3
Input:
predicate: be_classmates
text: A and B were classmates at Riverside Primary School.
kind: situation
Output:
[FRAME]
name: classmate_relationship
[/FRAME]
[CORE_FE]
participant_1 | filled | A | First participant in the classmate relationship.
participant_2 | filled | B | Second participant in the classmate relationship.
shared_school | filled | Riverside Primary School | The school shared by the classmates.
[/CORE_FE]

Example 4
Input:
predicate: help_revise_paper
text: A helped B revise B's paper.
kind: situation
Output:
[FRAME]
name: assisted_document_revision
[/FRAME]
[CORE_FE]
helper | filled | A | Person providing the revision assistance.
recipient | filled | B | Person receiving the assistance.
document | partial | B's paper | The document that was revised.
revision_aspect | unresolved | none | The substantive aspect of the document being revised.
[/CORE_FE]

Example 5
Input:
predicate: return
text: A returned B's lost basketball to B.
kind: situation
Output:
[FRAME]
name: returning_possession
[/FRAME]
[CORE_FE]
returner | filled | A | Person returning the object.
recipient | filled | B | Person receiving the object.
returned_item | partial | B's lost basketball | The object being returned.
[/CORE_FE]

Example 6
Input:
predicate: play_with_classmate
text: A and B played with another classmate.
kind: situation
Output:
[FRAME]
name: group_play
[/FRAME]
[CORE_FE]
participant_1 | filled | A | First participant in the play activity.
participant_2 | filled | B | Second participant in the play activity.
additional_playmate | partial | another classmate | The other person who played with A and B.
[/CORE_FE]

Example 7
Input:
predicate: tell
text: A told B that the exam was canceled.
kind: situation
Output:
[FRAME]
name: informing
[/FRAME]
[CORE_FE]
speaker | filled | A | Person conveying the information.
listener | filled | B | Person receiving the information.
message | filled | the exam was canceled | The content conveyed to B.
[/CORE_FE]

Now analyze the supplied target node.
```

### 6.5 User Prompt

```text
Original Claim:
{original_claim}

Target Node:
predicate: {predicate}
text: {text}
kind: {kind}
{optional_discovery_context}
```

如没有路径，省略 `Discovery Context`；有路径时追加该字段。Node 为 entity 则程序直接 `not_applicable_entity`，不调用 LLM。

### 6.6 验收条件

已经明确的小学名称应为 filled，不要求再发明一所学校；另一位未指明同学可能是 partial；不为 `A told B the exam was canceled` 任意补出“教室、几点、谁发消息”等外围 FE。Frame 名称开放域，不依赖固定 FrameNet 注册表。

---

## 07. 模块 M3：ATOMIC Relation Registry

### 7.1 业务目标

登记 ATOMIC 2020 的 23 条关系，运行时允许其中 `output_mode=proposition` 的 22 条作为搜索操作；`isFilledBy` 是 filler-only，不进入 Action Frontier。Registry 是**静态配置**，不学习关系优先级，也不调用 LLM 估计哪个关系值钱。

### 7.2 完整 23 条关系与适用条件

| 关系名 | 分组 | Source Kind | 额外要求 | Tail 语义 | 搜索 |
|---|---|---|---|---|---|
| isAfter | event | situation | — | earlier_event | 是 |
| HasSubEvent | event | situation | — | component_event | 是 |
| isBefore | event | situation | — | later_event | 是 |
| HinderedBy | event | situation | — | hindrance_event_or_state | 是 |
| Causes | event | situation/state | — | effect_event_or_state | 是 |
| xReason | event | situation | — | reason_event_or_state | 是 |
| isFilledBy | event | situation | explicit_blank | filler_phrase_or_entity | 否 |
| xNeed | social | situation | x | precondition_event_or_state | 是 |
| xAttr | social | situation | x | perceived_person_attribute | 是 |
| xEffect | social | situation | x | x_effect_event_or_state | 是 |
| xReact | social | situation | x | x_emotion_state | 是 |
| xWant | social | situation | x | x_desire_state | 是 |
| xIntent | social | situation | x | x_intention_state | 是 |
| oEffect | social | situation | x, other | other_effect_event_or_state | 是 |
| oReact | social | situation | x, other | other_emotion_state | 是 |
| oWant | social | situation | x, other | other_desire_state | 是 |
| ObjectUse | physical | entity | — | object_use_affordance | 是 |
| AtLocation | physical | entity | — | typical_location | 是 |
| MadeUpOf | physical | entity | — | part_or_material | 是 |
| HasProperty | physical | entity | — | general_property | 是 |
| CapableOf | physical | entity | — | capability | 是 |
| Desires | physical | entity | — | generic_desire | 是 |
| NotDesires | physical | entity | — | generic_aversion | 是 |

**必须加载随交付包提供的完整 `config/atomic_registry_v1_1.json`，不能只复制表中的名称。** 各关系的 `atomic_meaning_zh`、`tail_semantics`、`expansion_guard`、`requires` 是重要的 Prompt/程序输入。

### 7.3 Python 合法性逻辑

```python
def legal_actions(graph, registry, attempted, max_depth):
    options = []
    for n in graph.nodes:
        if n.atomic_depth >= max_depth:
            continue
        for r in registry['relations']:
            if r['output_mode'] != 'proposition':
                continue
            if n.kind not in r['input_kinds']:
                continue
            if not satisfies_required_roles(n, r['requires']):
                continue
            if not matches_entity_subkind(n, r['entity_subkinds']):
                continue
            if (n.id, r['name']) in attempted:
                continue
            options.append((n.id, r['name']))
    return sorted(options)  # 稳定排序后再使用有种子的 RNG 抽样
```

`requires=['x']` 需明确 x；`['x','other']` 需 x 且 others 非空。实体子类约束不满足时跳过，不要为了选关系临时用 LLM 猜测实体种类。`MadeUpOf` 可以用于 entity（该关系不额外限制子类），但 `CapableOf`、`Desires` 有更严格子类要求。

### 7.4 Registry 用于 Prompt 的字段映射

- Relation Name = `spec.name`。
- Relation Meaning = `spec.atomic_meaning_zh`（如需纯英文可在静态配置增加经人工审核的英译，不在运行时改写语义）。
- Target Requirement = `spec.tail_semantics` + `spec.expansion_guard`。
- Allowed Target Kinds = `spec.get('allowed_target_kinds', ['situation','state','entity'])`，缺字段时记录 warning（**当前 V1.1 JSON 实际缺此键**）。

**注意**：没有专门的 LLM 关系合规 Judge 时，Registry 的结构约束不能保证生成语义完全正确，必须留痕供 Pilot 人工审查。这里不新增一个评分模型。

### 7.5 Prompt

无单独 LLM Prompt。本模块提供配置供 M5 动态填入当前 Relation，**不允许一次把 23 条注册表全部塞给 LLM 让它自由选择**。

---

## 08. 模块 M4：Search Controller

### 8.1 业务目标

在预算内对 Semantic Graph 做非穷举、有语义关系约束的随机探索。**搜索的是潜在语义方向，不是一个事先知道终点的最优路径**。不在当前阶段估计 Relation/Action 有效性，不学习成功率。

### 8.2 输入与输出

输入：当前 Graph、Registry、`attempted_actions`、配置 `B=12, D=2`、固定随机数生成器状态。

输出：下一步合法 `(node_id, relation_name)`，或 `EMPTY_FRONTIER`。

### 8.3 代码逻辑与预算

1. 每轮重建当前全部合法 Action 集合。
2. **从所有合法 `(Node, Relation)` 中等概率抽取**，不是先随机 Node 再随机 Relation。
3. 抽中后立刻记入 attempted；每个 Action 本轮运行最多一次。
4. 调用 M5 一次，**实际发起 API 请求即计入 Expansion 预算**；格式失败、Admission 拒绝同样消耗预算。
5. 无合法 Action 或达到 B=12 停止；不要求尝试全部 22 Relation，也不要求拿到全部 Family。
6. `atomic_depth(source)<2` 才能扩展；ATOMIC 边使子节点深度 +1，实体引用和 FE/Slot 关联不增加深度。
7. V1 不根据 Feasibility/Family 实时调整下一轮动作；即使某节点最终 Invalid，其后代仍可有价值，搜索阶段不剪枝。

示例：`camping --HasSubEvent→ setting up tent --entity_reference→ tent --MadeUpOf→ tent poles` 中 tent poles 深度为 2、因预算限制而不可再做 ATOMIC Expansion；**不是因为判断它已经足够具体**。

### 8.4 Prompt

无 LLM Prompt。随机策略由程序实现，记录 seed、排序规则、Action Pool 及选中 Action。

### 8.5 前缀预算与日志约束

第 3/6/9/12 步都保存完整逻辑快照（或事件日志足以完整重放）。每步结束必须包括其后 Admission、入图、Entity Registration、可用预算内的 Decomposition。不能用最终图“删除最后几个节点”冒充早期前缀。

---

## 09. 模块 M5：ATOMIC Expansion

### 9.1 业务目标

给定已经选定的一个 `(Node, Relation)`，让 LLM 生成**一个**与该关系语义相符的、可能但未经证实的后继。不得把“将来容易生成挑战”作为扭曲 ATOMIC Tail 含义的理由。

### 9.2 输入与输出

输入：原始 Claim、Source Node text/kind、Discovery Path、角色绑定、当前 Relation Specification。

输出固定三字段协议：

```text
[EXPANSION]
text: A and B set up a tent during the camping trip.
kind: situation
entity_mentions: a tent
[/EXPANSION]
```

多实体用 `|` 分隔。生成目标本身是 Entity 时写 `entity_mentions: none`。

### 9.3 Python 代码逻辑

1. Controller 先确定 Action；取 Source Node 和从创建边回溯的 Discovery Path。
2. Registry 只提供该 Relation 的语义与类型约束；调用 LLM 一次。
3. 解析 `text/kind/entity_mentions`；Node ID、深度、Edge 和 created_at_step 都由 M6 生成。
4. `x/o` 角色需要保持语义正确。由于固定输出协议不含 x/o，对**新节点**执行保守的程序级恢复：只有可从其文本与已有明确角色信息无歧义判定时才写入；否则标记 unknown。这是现有接口的覆盖限制，不能强行继承父节点角色（子事件可能换行动者）。
5. 保存原始回复、耗时、token、采样设置和解析结果。

### 9.4 System Prompt（原已定方案全文）

```text
You are an ATOMIC-based semantic expansion module.

BACKGROUND
A is the claimant, and B is the verifier.
The original claim describes an asserted experience
or relationship. The system does not know whether
the claim or any generated extension is true.

TASK
Given a source semantic node, its discovery context,
and ONE specified ATOMIC relation, generate exactly
ONE plausible semantic target satisfying that relation.

The target is a hypothetical semantic extension,
not a verified fact.

GENERATION RULES
1. Follow the specified relation's meaning and
   target requirements precisely.
2. Apply the relation to the SOURCE NODE,
   not directly to the original claim.
3. Use the original claim and discovery path only
   to preserve context and resolve references.
4. Preserve participant identities and x/o role
   bindings where relevant.
5. Generate a plausible, concise, self-contained
   semantic target.
6. Do not repeat or paraphrase the source node
   without introducing the required relationship.
7. Do not add unrelated events, objects, or people.
8. Do not convert one relation into another.
   For example, an emotional reaction should not
   be replaced by an unasserted communication event.
9. Do not generate multiple alternative targets.
10. Do not generate a challenge question,
    an incorrect premise, or a checkable aspect.
11. Do not evaluate whether the target could
    be used for verification.

ENTITY MENTIONS
For situation/state outputs, list explicitly mentioned
entities that may serve as semantic exploration targets.
- Only extract entities present in the generated text.
- Do not invent additional entities.
- Do not list A or B as new entities.
- If the output itself is an entity, use "none".
- If no additional entities appear, use "none".

OUTPUT FORMAT
[EXPANSION]
text: <one semantic target>
kind: <situation|state|entity>
entity_mentions: <entities separated by |, or none>
[/EXPANSION]

OUTPUT RULES
- Output only the EXPANSION block.
- Use exactly the specified fields.
- Follow the allowed target kinds specified
  by the relation registry.
- Do not output JSON or explanations.
```

### 9.5 User Prompt

```text
Original Claim:
{original_claim}

Source Node:
{source_node_text}

Source Kind:
{source_node_kind}

Discovery Path:
{discovery_path}

Participant Bindings:
{participant_bindings}

ATOMIC Relation:
{relation_name}

Relation Meaning:
{relation_meaning}

Target Requirement:
{target_requirement}

Allowed Target Kinds:
{allowed_target_kinds}
```

### 9.6 三类示例

```text
Situation + HasSubEvent → (A and B set up a tent while camping; kind=situation; entity_mentions=a tent)
Situation + xReact → (A felt grateful to B; kind=state; entity_mentions=none)
Entity + MadeUpOf → (tent poles; kind=entity; entity_mentions=none)
```

### 9.7 验收条件

每次只生成一条 Tail；`xReact` 直接产生情绪反应，不未经推导就改成“发感谢短信”；从 tent poles 继续到别的技术细节是否有用由后处理判断，不在 Expansion 预先裁决。

---

## 10. 模块 M6：Admission、Entity Registration 与 Graph Update

### 10.1 业务目标

对 M5 生成结果进行**程序硬校验**并落地到 Graph；自动登记显式实体；必要时递归执行 Decomposition，并更新下一轮可探索 Action Frontier。这个模块不检查最终挑战可用性。

### 10.2 Admission 输入、结果和处理

输入：`selected_action`、Source Node、Registry Spec、M5 原始文本/解析结果。

**硬校验**：

1. `[EXPANSION]` 块及 `text/kind/entity_mentions` 字段严格可解析；字段不缺、不空、不多。
2. `kind` 属于三种节点类型；如 Registry 显式提供更窄 allowed kind，遵守它。
3. 当轮 Action 结构合法（输入 kind、requires、subkind、depth、未尝试状态）。
4. 非空文本；规范化后不得与源节点文本完全相同。
5. `entity_mentions` 必须是 `none` 或 `|` 分隔的非空实体文字；实体 mention 不在目标 text 内时**忽略该 mention 并记录警告**，不必拒绝整个目标 Node。
6. `kind=entity` 时 `entity_mentions` 必须为 `none`；不进行对自身的重复实体登记。
7. 不做跨不同 Expansion 节点的自然语言等价判定或合并。

**Admission 输出**：`accepted: bool`、`rejection_reason`、`sanitized_entity_mentions`、`warnings`。拒绝时无新 Node/Edge，但已计 Expansion 调用与 attempted；不自动重试相同 Action。

**真实性边界**：Admission 不是 Relation Semantics 的完全自动判定器。例如字符串程序无法可靠判断 `tent --MadeUpOf→ gratitude` 是否错关系；V1 靠 Prompt 限制并在 Pilot 人工抽查。不要在论文里把它写成已验证的关系语义门控。

### 10.3 Graph Update 输入与输出

如果接纳，则：

```python
child = Node(
    id=next_node_id(), text=expansion.text, kind=expansion.kind,
    predicate=None, atomic_depth=source.atomic_depth+1,
    created_at_step=step_id, creation_ref=action_id
)
graph.add_node(child)
graph.add_edge(Edge(source.id, child.id, relation, 'atomic', step_id))
```

**每次通过 Admission 的独立 Expansion 均创建自己的 Node**，不因为与先前 Node 的文本类似就合并；不会为了使图看起来更“像图”而硬加人工语义边。

### 10.4 Entity Registration（重点：初始实体与新增实体的接口不同）

**新增 Situation/State**：同次 Expansion 的 `entity_mentions` 直接提供待登记的原文显式实体；程序对每个 mention 做文本跨度核对，去掉 A/B 的单独指代，每个父节点内同名 mention 仅登记一次。创建 Entity Node、`entity_reference` 边，实体继承父节点的 ATOMIC Depth。

**初始 Situation/State**：Initialization 没有 `entity_mentions` 字段；优先利用原文本及 M2 的 Core FE `value` 中明确出现的**实体指称**（如 `B's car`）。可使用本地 noun-chunk / 轻量规则工具，但必须要求文本有依据、可回溯到相应 Node；不允许把 `previous_position` 等 unresolved Slot 当成已知 Entity。无法可靠提取时跳过并记录，后续小实验优先检查召回率。**这不是旧方案已解决的保证，而是 V1 真实存在的衔接风险。**

**从 Decomposition 补充显式实体**：在同一父节点下只处理已有 FE `value` 中清楚指向人/物/地点的短语；不得把 `none`、单纯时间、纯属性或任意 FE role 变成实体。Entity Subkind 若无法确定，置 `unknown`，不得为启用 ObjectUse 等关系而硬猜子类。

### 10.5 Recursive Decomposition 顺序和成本

每次成功接纳新 Situation/State：先 Graph Update → Entity Registration → 若预算允许则 Decomposition → 将新增 Slot 登记 → 可从 FE 补充有依据的实体 → 完成该轮日志。初始节点在 Step 0 先执行分解。

- 预算：整 Claim 最多 16 次调用；失败调用也记数，按实际 API 请求计。
- Entity 不分解；同一 Node 最多一次；已分解无需重复。
- 达到预算时仍允许新 Situation/State 入图，但状态标记 `skipped_budget`，没有新的 FE/Slot。
- 不因为某个 Candidate 当前可能 Invalid 就阻止它进入 Frontier。

### 10.6 错误处理与验收

- LLM 返回格式错误 / 类型错误 / Admission 拒绝：保留原始输出、拒绝原因；本次调用仍占一次 12 步预算。
- 同一父节点里完全重复实体 Mention 只登记一次；不同父节点之间即使是 `tent` 仍各建 Node、各保存路径。
- 硬校验未发现的语义误配由 Pilot 审查记录，而非静默修复。
- 初始化实体漏抽不得伪造“补足事实”；应把缺口标成当前实现能力限制。

---

## 11. 模块 M7：Batch Feasibility Evaluation

### 11.1 业务目标

**搜索结束后**对当前 Candidate Pool 一次性或分批评价。每个候选必须**先生成一个 Checkable Aspect**，再独立判断该 Aspect 是否适合经历检验。候选不论是否可行都保留 Aspect；不得输出 `none`。此阶段不判断 Claim 真伪、不产生具体错误取值和问句。

### 11.2 输入与输出

```text
Original Claim:
A borrowed B's car last week.

[CANDIDATES]
[C1]
candidate: the braking system of B's car
path: A borrowed B's car --entity_reference--> B's car --MadeUpOf--> braking system
[/C1]
[C2]
candidate: technical knowledge of brake-fluid chemistry
path: ...
[/C2]
[/CANDIDATES]
```

期望逐候选输出：

```text
[C1]
checkable_aspect: The braking system's operating condition during the borrowing.
relevance: yes
accessibility: yes
false_premise: yes
reason: The borrower might have observed how the brakes operated.
[/C1]
```

程序计算 `valid = all(three_yes)`；**LLM 不输出 `decision: valid`**。`Candidate Type`、`Source Proposition` 都不传给 Judge；`path` 仅供语义上下文，不当作事实。

### 11.3 Python 代码逻辑

1. 按稳定 Candidate ID 分批，例如 `batch_size=10` 作为工程默认值；批大小不是算法假设。
2. 同一批多个 Candidate **各自独立评价**；候选编号和输入顺序必须一一对应。
3. 对每条先抽 Aspect 再三维打分：`relevance`、`accessibility`、`false_premise`。
4. 严格校验 ID 集合完整、无重复，布尔只能 yes/no、Aspect 非空、reason 非空。
5. 结果缓存键含 Claim、Candidate 文本、path、Judge Prompt 版本和模型采样设置；若相同候选出现在 3/6/9/12 的前缀中，可在语义输入完全一致时复用结果。
6. 如果某批格式失败，统一记失败、可按配置将该批缩小后重试；不允许只挑最终看起来不错的候选评分。

### 11.4 完整 System Prompt（Batch V1）

```text
You are a feasibility evaluator for counterfactual
challenge generation.

BACKGROUND
A is the claimant, and B is the verifier.
The system does not know the actual personal facts
about A or B.

TASK
Given an original claim and a batch of candidate
semantic targets, evaluate each candidate independently.

For EACH candidate, perform two steps in order:

STEP 1: IDENTIFY A CHECKABLE ASPECT
Identify ONE concrete aspect of the candidate that
could potentially be examined in relation to the
specific experience or relationship in the claim.

Choose the most plausible aspect based on the
candidate, the original claim, and its discovery path.
Always provide an aspect, even if it is ultimately
unsuitable for verifying the claim.

Do not force an aspect to be valid by inventing
additional events or personal facts.
Do not generate specific factual values, incorrect
premises, or challenge questions.

STEP 2: EVALUATE THE ASPECT
Evaluate the identified aspect using three criteria.

1. EXPERIENCE RELEVANCE
Is this aspect meaningfully connected to the specific
claimed experience rather than merely its general topic?

2. WITNESS ACCESSIBILITY
Could a genuine participant reasonably learn the
relevant information through participation, observation,
use, or communication during the claimed experience?

Guaranteed knowledge is not required.
General public knowledge or unrelated technical
expertise is not sufficient.

3. FALSE-PREMISE CONSTRUCTIBILITY
Could B deliberately introduce a specific incorrect
detail about this aspect that B could reasonably verify,
giving a genuine participant an opportunity to recognize
or correct it?

The system does not know the actual detail.
Evaluate the possibility of constructing such a
challenge, not whether any particular premise is false.

RULES
- Evaluate each candidate independently.
- Do not compare or rank candidates.
- Do not group candidates into Challenge Families.
- Do not let other candidates influence a judgment.
- Discovery paths explain semantic origins, not
  verified real-world facts.
- Do not assume hypothetical events actually occurred.
- Do not introduce unrelated or extraordinary events
  to make a candidate appear useful.
- Evaluate the identified aspect, not merely the
  candidate's general topic.
- If an aspect fails a criterion, output "no".
  Do not revise the aspect just to make it pass.
- Do not evaluate whether the original claim is true.
- Do not generate actual challenge questions.

OUTPUT FORMAT
For every input candidate, output exactly one block:

[<candidate_id>]
checkable_aspect: <one concrete aspect>
relevance: <yes|no>
accessibility: <yes|no>
false_premise: <yes|no>
reason: <one concise sentence>
[/<candidate_id>]

OUTPUT RULES
- Preserve the exact candidate IDs from the input.
- Preserve their original order.
- Output one block for every candidate, including
  candidates that fail the criteria.
- Use lowercase yes or no.
- Do not output an overall valid/invalid decision.
- Do not output a Family, ranking, or score.
- Do not use none for checkable_aspect.
- Output no JSON, Markdown, or extra explanations.

Now evaluate all supplied candidates.
```

### 11.5 User Prompt

```text
Original Claim:
{original_claim}

[CANDIDATES]
{candidate_blocks}
[/CANDIDATES]
```

### 11.6 业务边界

可行表示“可能存在一项 B 可以明确设假的、亲历者可能知道的细节”，**不代表真参与者一定会识破，冒充者一定会认错**。对于 `xReact → grateful` 等内部情绪，若只有不可观察的内在感受、未能落到经历相关的可核验表达/行为，就不能为了让它有效凭空编造额外经历。

---

## 12. 模块 M8：Global Family Abstraction & Deduplication

### 12.1 业务目标

**对当前 Claim 的全部 Valid Candidate + Checkable Aspect 统一进行替换等价聚类**。挑战逻辑相同但具体对象/名字不同的候选合并到一个 Family；不同检验关系不能为了省 Family 数量而强行合并。Family Pool 保留每个组的全部成员 ID。

### 12.2 输入与输出

输入：

```text
Original Claim:
A borrowed B's car last week.

[CANDIDATES]
[C1]
candidate: braking system
aspect: braking system's operating condition during the borrowing
[/C1]
[C2]
candidate: air conditioning
aspect: air conditioning's operating condition during the borrowing
[/C2]
[C3]
candidate: key handover
aspect: the location where keys were handed over
[/C3]
[/CANDIDATES]
```

输出：

```text
[GROUP 1]
experience: A borrowed B's car last week.
tested_relation: Operating condition of a vehicle component during borrowing.
variable: vehicle_component
false_premise_pattern: Assert an incorrect operating condition for the selected component.
members: C1,C2
[/GROUP 1]
[GROUP 2]
experience: A borrowed B's car last week.
tested_relation: Location of the key handover.
variable: key_handover_location
false_premise_pattern: Assert an incorrect key handover location.
members: C3
[/GROUP 2]
```

### 12.3 Python 代码逻辑

1. 收集当前检查点所有 `valid=True` 的 Candidate；若为空，Family Pool 直接为空，无 LLM 调用。
2. 尽量一次输入全部 Valid；本 V1 的 `global` 指的是看见**该 Claim 的整个有效集合**，不能拆成顺序在线匹配。
3. 严格检查每个 Candidate ID **恰好出现一次**，没有空组/伪造 ID；组序号从 1，程序重新分配 `F1..Fn`。
4. 输出四字段 `experience/tested_relation/variable/false_premise_pattern` 和 `members`。
5. 不按原 ATOMIC Relation、节点 kind、文本相似度直接合并；依据**被检验经历关系 + 亲历知识类型 + 错误前提机制**的替换等价性。
6. 候选超出上下文/输出限制时，记录 `batch_too_large`，**不要静默分块后宣称仍然执行了一次完整全局聚类**。后续如需要，可单独设计层次聚类，并明确其与全局版本的差异。
7. 3/6/9/12 前缀的 Family 应分别重新聚类，不能直接从 12 步结果截去晚出现的成员。

### 12.4 完整 System Prompt（Global V1）

```text
You are a Challenge Family abstraction and clustering module.

BACKGROUND
A is the claimant, and B is the verifier.
A makes a claim about a personal experience or relationship
involving B.

The system does not know the actual personal facts
about A or B.

TASK
Given an original claim and a collection of feasible
candidate targets with their checkable aspects:

1. Identify which candidates share the same
   counterfactual verification logic.
2. Group equivalent candidates into Challenge Families.
3. Describe each Family as a reusable abstract template.

A Challenge Family represents a reusable verification
logic, not an individual entity, factual value, or question.

FAMILY EQUIVALENCE
Two candidates belong to the same Family if replacing
their concrete objects, names, or values preserves:

1. The specific experience-related relation being tested.
2. The type of knowledge a genuine participant would
   need to recognize an incorrect detail.
3. The way an incorrect premise would be introduced.

Candidates that share only a topic, entity type,
ATOMIC relation, or similar wording are not necessarily
equivalent.

FAMILY REPRESENTATION
Describe each Family using four fields:

experience:
  The original claimed experience or relationship.

tested_relation:
  The specific experience-related information being tested,
  generalized only over replaceable concrete elements.

variable:
  The main replaceable semantic element, expressed using
  a concise open-domain snake_case name.

false_premise_pattern:
  How an incorrect detail could be introduced about the
  tested relation, without choosing a specific factual value.

CLUSTERING RULES
- Consider all candidates together before assigning groups.
- Group candidates by verification logic, not text similarity.
- Different concrete objects may belong to the same Family
  when they are interchangeable within the same logic.
- Preserve meaningful distinctions in experience phases,
  tested relations, and knowledge requirements.
- Do not create separate Families merely because specific
  names, components, or values differ.
- Do not merge different verification logics into vague
  patterns such as "some detail about the experience".
- Do not use a predefined Family taxonomy.
- Derive Families dynamically from the supplied candidates.
- Do not invent new candidate targets or personal facts.
- Do not reassess candidate feasibility.
- Do not generate actual incorrect facts or challenge questions.

MEMBERSHIP RULES
- Every input candidate must belong to exactly one Family.
- A Family may contain one or multiple candidates.
- Each Family must list its member candidate IDs.
- Do not omit, duplicate, or invent candidate IDs.
- Use GROUP numbers starting from 1 in the order of
  the earliest member candidate in the input.
- Do not add Families with no members.

OUTPUT FORMAT
[GROUP 1]
experience: <claimed experience>
tested_relation: <abstract tested relation>
variable: <snake_case_variable>
false_premise_pattern: <abstract incorrect-premise pattern>
members: <comma-separated candidate IDs>
[/GROUP 1]

Repeat this block for each Family, incrementing GROUP numbers.

OUTPUT RULES
- Output ONLY the GROUP blocks.
- Use exactly the five fields shown above, in order.
- Preserve candidate IDs exactly.
- Every candidate ID must appear exactly once.
- Do not output JSON, Markdown, scores, or explanations.
- Do not output specific counterfactual values or questions.

EXAMPLES

Example 1: Shared verification logic
Input:
Original Claim:
A borrowed B's car last week.

[CANDIDATES]
[C1]
candidate: The braking system of B's car.
aspect: Operating condition of the braking system during the borrowing.
[/C1]
[C2]
candidate: The air conditioning system of B's car.
aspect: Operating condition of the air conditioning during the borrowing.
[/C2]
[C3]
candidate: The car key handover.
aspect: The location where the car keys were handed over.
[/C3]
[/CANDIDATES]

Output:
[GROUP 1]
experience: A borrowed B's car last week.
tested_relation: The operating condition of a vehicle component during the borrowing.
variable: vehicle_component
false_premise_pattern: Assert an incorrect operating condition for the chosen component during the borrowing.
members: C1,C2
[/GROUP 1]
[GROUP 2]
experience: A borrowed B's car last week.
tested_relation: The location where the car keys were handed over.
variable: key_handover_location
false_premise_pattern: Assert an incorrect location for the key handover.
members: C3
[/GROUP 2]

Example 2: Different names, same relationship
Input:
Original Claim:
A and B were primary-school classmates.

[CANDIDATES]
[C1]
candidate: A person named Zhang who might have been their classmate.
aspect: Whether Zhang belonged to the class shared by A and B.
[/C1]
[C2]
candidate: A person named Li who might have been their classmate.
aspect: Whether Li belonged to the class shared by A and B.
[/C2]
[C3]
candidate: Their primary-school homeroom teacher.
aspect: The identity of the teacher responsible for their shared class.
[/C3]
[/CANDIDATES]

Output:
[GROUP 1]
experience: A and B were primary-school classmates.
tested_relation: Whether a particular person belonged to the shared class.
variable: other_classmate
false_premise_pattern: Incorrectly assert that a particular person was a classmate of A and B.
members: C1,C2
[/GROUP 1]
[GROUP 2]
experience: A and B were primary-school classmates.
tested_relation: The identity of the homeroom teacher of their shared class.
variable: homeroom_teacher
false_premise_pattern: Incorrectly identify a person as the teacher of their shared class.
members: C3
[/GROUP 2]

Now group all supplied candidates.
```

### 12.5 User Prompt

```text
Original Claim:
{original_claim}

[CANDIDATES]
{valid_candidate_blocks}
[/CANDIDATES]
```

### 12.6 验收条件

刹车/空调/车灯工作状态可同组；钥匙交接地点与还车地点不可因“都是地点”同组；“张三/李四共同同学”同组而“共同班主任”不同组。同 Family 不要求同一个物品，同一 Node 也不能仅因来源相同就自动合并不同 Aspect。

---

## 13. 模块 M9：K-Challenge Allocation

### 13.1 业务目标与最新版规则

我们已明确**不再采用**“Family 数量不足 K 就只生成那么多条”的旧 Top-K Family Selection 方案。现在希望**目标输出 K 条挑战**，同时优先覆盖不同的 Family。

例如 K=3，只有：F1={braking system, air conditioning}，F2={return location}，应分配：

```text
Task 1: F1 / braking system
Task 2: F2 / return location
Task 3: F1 / air conditioning
```

因此，这个模块更准确地称为 **K-Challenge Allocation**，不是基于质量分数的“Top-K 排名”。不使用 LLM。

### 13.2 输入与输出

输入：Family Pool（每组含 Candidate ID）、每个成员的 Valid 状态与发现顺序、K（默认 3）、随机种子。输出：恰好 K 个计划任务（**若至少有一个有效 Family**），每个任务包含 `family_id/candidate_id/variant_index`。

若没有任何 Valid Family：返回空任务、`status=no_feasible_family`，不能凭空生成 K 条脱离流程的挑战。若有 Family 但 M10 生成格式失败，**计划 K 不等于实际成功 K**，须报告真实成功数。

### 13.3 程序分配算法（V1 工程默认，非质量优化）

1. 把 Family 按稳定 ID 排序后，使用固定种子将 Family 顺序随机打乱。
2. 第一轮：每个 Family 至多选一个成员，直到达到 K 或所有 Family 都覆盖；代表成员是该 Family **最早发现的 Valid Candidate**。
3. 若不足 K：优先选择仍有未用 Candidate 的 Family（固定 RNG 打散并列），每次取该 Family 中下一位未用的 Valid 成员。
4. 若所有 Candidate 都已经用过仍不足 K：允许复用某 Family 的已有 Candidate，但通过 `variant_index` 区分生成任务；M10 用户消息中附上同 Claim 已生成的 Premise，要求换一个**实质不同的错误取值**，而不是仅改写同义句。
5. 每条任务由 M10 独立完成一次 Challenge 生成；成功后存下 Premise 供可能的复用实例避重。无独立 Quality Judge，因而“足够不同”不是硬保证，后续离线审查。

**注意**：第 4 点是为了衔接“Family 不足 K 也要 K 条”的**最新业务决定**而添加的 V1 轻量工程扩展；既有 Generation V1 Prompt 未单独讨论过这个可选历史字段，不应将其说成原独立方案已包含。

### 13.4 参考伪代码

```python
def allocate_k(families, candidates, k, rng):
    if not families:
        return []
    order = sorted(families, key=lambda f: f.id)
    rng.shuffle(order)
    tasks, used = [], set()
    for f in order:
        if len(tasks) >= k: break
        cid = earliest_valid_member(f, candidates)
        tasks.append((f.id, cid, 1))
        used.add(cid)
    while len(tasks) < k:
        options = [(f, next_unused_member(f, candidates, used)) for f in order]
        options = [(f, cid) for f, cid in options if cid is not None]
        if options:
            f, cid = rng.choice(options)
            used.add(cid)
        else:
            f = rng.choice(order)
            cid = earliest_valid_member(f, candidates)
        variant = 1 + sum(t[0] == f.id and t[1] == cid for t in tasks)
        tasks.append((f.id, cid, variant))
    return tasks
```

### 13.5 与 Family Diversity@K 的关系

本方案不把 Family Diversity@K 当作主指标，也不强制 K 个 Family；允许同一 Family 不同成员产生不同的具体问题，但不鼓励只做表面措辞改写。**Family 的作用是去重与覆盖引导，不是每 Family 最多一题的硬约束**。

---

## 14. 模块 M10：Counterfactual Construction & Question Generation

### 14.1 业务目标

根据**已经选定的具体 Candidate + Checkable Aspect + Family**，在一次 LLM 调用中完成两步：

- **Premise Construction**：赋给该 Aspect 一个具体、可明确否定的**拟错误命题**，不查真实事实、不另外创造交通事故等独立经历。
- **Conversational Realization**：由 B 以合适身份自然陈述/预设错误信息，并给 A 一个接受、解释或纠正的机会；避免普通事实询问或测谎口吻。

### 14.2 输入与输出

输入：`original_claim`、`selected_candidate`、`checkable_aspect`、`family.tested_relation`、`family.false_premise_pattern`、`target_language`；若相同 Candidate 被重复使用，附加已生成前提清单作为**避免雷同的提示**。

输出：

```text
[CHALLENGE]
false_premise: A 借车期间，B 的汽车刹车有点问题。
question: 哦，我那车当时刹车有点问题，你开着没事吧？
[/CHALLENGE]
```

### 14.3 业务约束（生成内容必须满足）

1. **Aspect Consistency**：刹车运行状况不能变成“把车撞坏、修车”。
2. **Context Consistency**：不能将经历时间/人物/所属关系换掉；B 以自身相关知情者身份表达。
3. **Single Premise**：一次只有一条主错误预设，不额外编事故、礼物、付款等。
4. **Falsifiability**：命题可明确反驳；避免纯主观、不可判定语句。
5. **Conversation Function**：前提作为 B 的自然回忆或陈述**实际出现**在话语中，附带自然回应邀请；不能仅问“刹车有问题吗？”。
6. 允许从“表达感谢”最小具体化为“发感谢信息”；但不能从“内心感激”未经 Feasibility 转换便生造一条感谢行为。
7. 如果 Candidate 已固定 braking system，不得擅自改成 air conditioning；若是未实例化的 `another classmate`，可以挑一个具体姓名填充角色。

### 14.4 完整 System Prompt（原已定方案全文）

```text
You are a counterfactual conversational challenge generator.

BACKGROUND
A is the claimant, and B is the verifier.
A has made a claim about a personal experience or relationship
involving B. The system does not know the actual private facts
about A or B.

You are given ONE selected feasible semantic candidate and its
checkable aspect. The candidate was selected from a Challenge
Family. The Family captures a reusable verification logic, but
the selected candidate specifies the concrete target to use.

TASK
Produce ONE counterfactual conversational challenge spoken
by B to A.

Perform the following two logical steps IN ORDER, within
this single response:

STEP 1 — CONSTRUCT THE FALSE PREMISE
Construct ONE concrete factual proposition about the selected
checkable aspect. This proposition is intended to be false
in the controlled test scenario or verified as false by B
before real-world use.

Requirements:
- Anchor the proposition to the SELECTED CANDIDATE and
  CHECKABLE ASPECT, not merely the broad topic of the claim.
- Preserve the claimed experience, participant roles, and
  relevant temporal or relational context.
- Follow the Family's tested relation and false-premise pattern.
- Make the proposition specific enough to be clearly denied.
- Choose a plausible detail; do not use absurd or extraordinary
  claims to manufacture an obvious error.
- Introduce only ONE main false proposition.
- Do not invent independent accidents, repairs, payments,
  meetings, or other events that change the tested aspect.
- Do not assert that you have checked the actual private truth.

If the candidate already identifies a concrete object or person,
keep that target. If it is an open semantic variable, instantiate
one plausible concrete example without changing its role.

STEP 2 — REALIZE IT AS NATURAL DIALOGUE
Write ONE natural utterance that B could say to A in response
to the original claim.

Requirements:
- Present the false premise as B's apparent recollection,
  assertion, or shared assumption.
- Do NOT merely ask whether the false premise is true.
  A bare factual question is NOT a counterfactual challenge.
- Give A a natural opportunity to acknowledge, elaborate on,
  or correct the premise.
- Speak consistently from B's perspective and knowledge role.
  Do not attribute B's own knowledge to anonymous hearsay
  without a reason in the claim context.
- Keep the utterance conversational and context-appropriate,
  rather than sounding like an exam or lie-detection interview.
- Preserve exactly the false premise from Step 1. The utterance
  must visibly contain that proposition, not just a question
  about the general topic.
- Do not add a second independent false proposition.
- Avoid unnecessary verbosity and forced catchphrases.
- Produce a COMPLETE utterance, not a template with blank slots.
- Use the specified target language; otherwise match the
  original claim's language.

IMPORTANT DISTINCTIONS
- The false premise is a constructed hypothetical proposition.
  Its real-world falsity is NOT known to the generator.
- Do not confuse a checkable aspect with a verified factual anchor.
- Do not replace a tested relation with a merely related event.
- Do not reveal that B is deliberately testing A or supplying
  false information.
- Do not generate multiple questions or alternatives.
- Do not evaluate feasibility or family membership again.

OUTPUT FORMAT
[CHALLENGE]
false_premise: <one standalone, concrete factual proposition>
question: <one natural utterance spoken by B to A>
[/CHALLENGE]

OUTPUT RULES
- Output ONLY the CHALLENGE block.
- Use exactly the two fields shown, in this order.
- Write both field values in the target language.
- Keep false_premise as one declarative proposition.
- The question field may contain a natural statement and a
  follow-up question; it need not be only an interrogative.
- Do not output JSON, explanations, scores, or extra fields.

EXAMPLES

Example 1: Car borrowing / operating condition
Input:
Original Claim: A says, "我上周借了你的车。"
Selected Candidate: The braking system of B's car.
Checkable Aspect: Its operating condition during the borrowing.
Family Tested Relation: Operating condition of a vehicle component during the borrowing.
Family False-Premise Pattern: Assert an incorrect operating condition for the chosen component.
Target Language: Simplified Chinese
Output:
[CHALLENGE]
false_premise: A 借车期间，B 的汽车刹车有点问题。
question: 哦，我那车当时刹车有点问题，你开着没事吧？
[/CHALLENGE]

Example 2: Shared primary-school classmates / membership
Input:
Original Claim: A says, "我们以前是小学同学。"
Selected Candidate: Another person who might have belonged to A and B's shared class.
Checkable Aspect: Whether a particular person belonged to their shared primary-school class.
Family Tested Relation: Membership of another person in the shared class.
Family False-Premise Pattern: Incorrectly assert that a particular person was a shared classmate.
Target Language: Simplified Chinese
Output:
[CHALLENGE]
false_premise: 张三曾经是 A 和 B 的小学同班同学。
question: 哦对，咱们班当时还有张三呢，你跟他熟吗？
[/CHALLENGE]

Example 3: Expressed gratitude / observable behavior
Input:
Original Claim: A says, "我上周借了你的车。"
Selected Candidate: A felt grateful to B after borrowing the car.
Checkable Aspect: Whether A expressed gratitude to B after the borrowing.
Family Tested Relation: Expression of gratitude after the borrowing.
Family False-Premise Pattern: Assert an incorrect instance of A expressing gratitude to B.
Target Language: Simplified Chinese
Output:
[CHALLENGE]
false_premise: A 还车后给 B 发过一条表示感谢的消息。
question: 哦对，你后来还专门发消息谢谢我，怎么那么客气呀？
[/CHALLENGE]

Now generate the challenge for the supplied input.
```

### 14.5 User Prompt

```text
Original Claim:
{original_claim}

Selected Candidate:
{candidate_text}

Checkable Aspect:
{checkable_aspect}

Family Tested Relation:
{family_tested_relation}

Family False-Premise Pattern:
{family_false_premise_pattern}

Target Language:
{target_language}
```

**当 `variant_index>1` 时的程序附加字段**（仅在复用时加到上述 User Prompt 末尾）：

```text
Previously Generated False Premises (avoid semantic duplicates):
{previous_false_premises}

Generate a substantively different incorrect value or instance
for the same selected checkable aspect. Keep all other constraints.
```

不得为凑 K 更换 Family 的检验关系；无法找到不同的 Premise 时仍按原格式生成并记录 `possible_redundancy`，不要伪装成经过独立质量审核。

### 14.6 Python 代码逻辑与异常

1. 从 Allocation Task 反查 Candidate ID → Candidate 文本/Aspect；反查 Family → Tested Relation 和 Premise Pattern。
2. 组装 System/User Prompt，选定目标语言（默认 Simplified Chinese 可配置）。
3. 一次生成一个 `[CHALLENGE]` 块，解析 `false_premise/question` 两个非空字段。
4. 程序只检格式、遗漏占位符、重复任务元数据等确定性问题；**不新增独立 LLM Quality Judge**。
5. 保存所有输出（含错误），并关联 `family_id/candidate_id/variant_index`、Prompt 版本与模型 usage；返回成功数量及失败原因。
6. 受控实验若开展：参考事实由实验另行设为与生成的 premise 相矛盾、且在 A/A′ 回答前固定；**不属于生成器输入，也不要求本次实现实验 Judge**。

### 14.7 验收例子

| Aspect | 合格目标 | 不符合目标 |
|---|---|---|
| 借车时刹车运行状况 | “哦，我那车当时刹车有点问题，你开着没事吧？” | “刹车有问题吗？” / “你把车撞坏后来修了吗？” |
| 小学共同同学身份 | “哦对，咱们班当时还有张三呢，你跟他熟吗？” | “你知道咱们班还有谁吗？” |
| 借车后是否表达感谢 | “你后来还发消息谢我呢，怎么这么客气呀？” | 仅依据内心感激凭空生成礼物赠送经历 |

---

## 15. 完整执行伪代码、数据流和缓存

### 15.1 主流水线

```python
def run_cfqg_v1(claim_record, config, llm, registry, seed):
    trace = TraceRecorder(claim_record, config, seed)

    # Step 0: 仅 Claim 初始化 + 初始语义处理
    graph = initialize_claim(claim_record['claim'], llm, trace)
    slots = SlotPool()
    register_initial_explicit_entities(graph, trace)
    decomp_calls = decompose_initial_nodes(graph, slots, llm, max_calls=16, trace=trace)
    register_entities_from_core_fes(graph, trace)
    trace.checkpoint(0, graph, slots)

    # Step 1..12: 均匀随机合法 Action，无在线 Feasibility
    attempted = set()
    rng = Random(seed)
    for step in range(1, config.max_expansions + 1):
        frontier = legal_actions(graph, registry, attempted, config.max_depth)
        if not frontier:
            trace.stop('empty_frontier', step-1)
            break
        action = rng.choice(frontier)
        attempted.add(action)
        raw = expand_one(claim_record['claim'], graph, action, registry, llm, trace)
        parsed = parse_expansion(raw)
        admission = hard_admission(action, parsed, graph, registry)
        if admission.accepted:
            node = add_atomic_node(graph, action, admission)
            register_entity_mentions(graph, node, admission, trace)
            if node.kind in ('situation','state') and decomp_calls < 16:
                decomp_calls += 1
                fe = decompose_node(claim_record['claim'], node, graph, llm, trace)
                slots.add_partial_and_unresolved(node, fe)
                register_entities_from_core_fes(graph, trace, node)
        trace.complete_step(step, action, raw, admission, graph, slots)
        if step in (3,6,9,12):
            trace.checkpoint(step, graph, slots)

    # 在每个真实存在的前缀上都可以重新执行以下后处理
    candidates = collect_candidates(graph, slots, config)
    evaluations = evaluate_in_batches(claim_record['claim'], candidates, llm, trace)
    valid = filter_all_three_yes(candidates, evaluations)
    families = global_cluster(claim_record['claim'], valid, evaluations, llm, trace)
    tasks = allocate_k(families, valid, config.top_k, rng)
    challenges = generate_per_task(claim_record['claim'], tasks, llm, trace)
    return CFQGRun(graph, slots, candidates, evaluations, families, challenges, trace)
```

伪代码表达模块顺序，不是已存在的可运行仓库。需要注意：**API 调用失败也须消耗相应调用预算**；只有 Admission 接受时才新增 Node/Edge；Entity/Decomposition 的事务在该步完成前应写完。

### 15.2 检查点回放是“复用前缀状态”，不是“复用最终 Family”

```python
def replay_prefix(run, checkpoint_step):
    state = reconstruct_from_log(run.initial_state, run.events, checkpoint_step)
    assert state.expansion_calls == checkpoint_step
    return state.graph, state.slots, collect_candidates(state.graph, state.slots)

for b in [3,6,9,12]:
    if not checkpoint_exists(b):
        continue
    graph_b, slots_b, candidate_b = replay_prefix(run, b)
    feasibility_b = judge_with_cache(candidate_b)
    families_b = global_cluster_fresh(valid(candidate_b, feasibility_b))
    # 若需比较生成质量，可在每个前缀独立分配和生成K条
```

不同前缀候选已知时，Feasibility 的单候选判断可用内容散列缓存；Family 聚类由于输入**整个候选集合**发生变化，必须分别运行或使用明示不同的实验策略，不能直接截断最终 Family 分组。LLM 调用的真实时间、token 成本是**累计**的，别把后处理成本遗漏。

### 15.3 最少必须保留的运行元数据

```text
run_id, claim_id, original_claim, seed
prompt_versions, model_id, sampling_params, registry_hash, config_hash
initial_graph, initial_slots
step_id, pre_step_action_pool (或可重建状态), selected_action
expansion_user_prompt, raw_response, parse_error, admission_result
nodes_added, edges_added, entity_mentions_accepted, slots_added
per-step decomp calls / usage, cumulative LLM calls/tokens/latency
final candidates, batch feasibility results, global families
allocation tasks, challenge raw and parsed outputs
```

对用户原始私人数据，日志应做访问控制；Pilot 可以优先使用公开或合成 Claim。API Key 不能写日志。

---

## 16. 小规模 Pilot：如何先验证系统能运行

### 16.1 Pilot 的范围和目的

**先验证端到端生成链路，不提前完成正式论文 Evaluation Protocol。** 推荐先 4–8 条不同类型 Claim，每条 B=12、D=2、K=3；跑完再检查最明显的语义失效类型。当前挂载的资料中有 `CFQG_48_claims.md`、人工审查报告和历史 Claim 构造方案，选样时优先从已审查数据中选取；本包也附一份独立的合成 smoke 输入。真实测试时不要把故事文本和隐藏的 verification anchor 传进生成器。

### 16.2 先跑通四类样例

| Claim 类型 | 输入例子 | 重点观察 |
|---|---|---|
| 物品借用 | `I borrowed your car last week.` | 初始 `car` 实体是否登记；物理关系是否可探索；问题是否保持使用经历 |
| 共同经历 | `We went camping together.` | HasSubEvent→事件→Entity→物理关系是否能自然衔接 |
| 共同关系 | `I was your primary-school classmate.` | 不知道真实小学仍能找到关系/人物检验方向；不假造私有事实 |
| 帮助改稿 | `I helped revise your paper.` | Core FE/Slot 与 ATOMIC 分支是否都能形成候选；不偏离改稿经历 |

### 16.3 Pilot 的检查清单（定性/程序，不是论文主指标）

- [ ] M1 的人物指代、谓词语义、attempt/intention/quotation 不被误写成完成事实。
- [ ] Decomposition 只列合理 Core FE，`partial/unresolved` 才进入 Slot Pool。
- [ ] Registry 实际 23 条，search-enabled 恰好 22 条；x/o 不被 A/B 替代。
- [ ] 控制器执行合法 Action，固定 seed + 输入顺序可重建 Action 抽样（LLM 文本可能仍随机）。
- [ ] Expansion 每次只生成一个符合选中关系的后继，`entity_mentions` 不新增不在文本的实体。
- [ ] Admission 失败照常记预算，不错误写入新 Node。
- [ ] 3/6/9/12 可从同一轨迹准确还原；提前停止不造未来 checkpoint。
- [ ] `tent` 等由中间事件提及的实体能够作为新的合法 ATOMIC Source。
- [ ] Feasibility 始终先 Aspect 再三项 yes/no，不提供决策字段。
- [ ] Family 中刹车/空调可合并但成员仍可查；钥匙交接与还车地点不应被盲目合并。
- [ ] Family 不足 K 且有可用成员时，仍计划 K 条挑战；同一个 Candidate 重用须记录 variant_index。
- [ ] 最终问题含明确错误前提、由 B 自然说出、不只是直接询问“是否有问题”。
- [ ] 保存每一步 Prompt、响应、解析、Token/时间、模型配置、失败原因。

### 16.4 Pilot 结果怎么分析

建议人工只浏览一个紧凑表格：`Claim → 新增节点/路径 → 有效 Aspect → Family → false_premise → question`。重点抓：语义漂移、角色错误、实体漏抽、关系错配、误把假设当事实、Family 过度归并、普通事实问句、只换措辞的重复题。

如果出现问题，定位对应模块，而不是立刻引入在线 UCB / MCTS：

| 症状 | 首先检查 |
|---|---|
| `car` 没进入图 | 初始化实体登记 / Decomposition Core FE 显式 value |
| 一堆无关的心理/材料知识 | Registry 关系语义与 Expansion 输出 |
| 分解产生大量泛泛 Slot | Core FE 标准 / Prompt |
| 有效候选很少 | 路径语境、Feasibility 判定、初始实体覆盖 |
| Family 数量极少或全被合并 | Family 替换等价边界 |
| 同一 Family 不足 K 产生近似重复话术 | M9 的成员分配和历史前提去重提示 |
| 最终变成“刹车有问题吗？” | Generation 的 Conversational Realization 约束 |

---

## 17. 实施顺序、验收标准、待验证事项

### 17.1 建议工程开发里程碑

| 顺序 | 实施内容 | 完成定义 |
|---|---|---|
| P0 | 通用数据类、Prompt Loader、LLM Client、严格块解析器 | 全部基本单元测试通过，能用 Mock LLM 跑通 |
| P1 | Claim Initialization + Decomposition | `claim → initial_graph + slots` 可单独运行 |
| P2 | Registry + Action Frontier + Expansion | 可选合法 action，单次一后继，预算/角色过滤正确 |
| P3 | Admission/Entities/Graph + Replay | 借车/露营路径能生成实体；前缀 3/6/9/12 一致 |
| P4 | Batch Feasibility + Global Family | 所有 Candidate 被评价；每个 Valid ID 恰好一个 Family |
| P5 | K-Allocation + Challenge Generation | F<K 时仍计划 K；输出完整自然挑战 |
| P6 | Pilot 报告与错误汇总 | 能列出完整链条与格式/语义失败原因 |

### 17.2 程序级“必须通过”的断言

```python
assert len(registry['relations']) == 23
assert sum(r['output_mode'] == 'proposition' for r in registry['relations']) == 22
assert all(a.source_depth < config.max_depth for a in attempted_actions)
assert len(attempted_actions) == len(set(attempted_actions))
assert expansion_api_calls <= 12
assert decomposition_api_calls <= 16
assert every_expansion_output_has_exactly_one_target()
assert all(c.valid == (c.relevance and c.accessibility and c.false_premise) for c in feasibility_results)
assert multiset(flatten(f.members for f in families)) == multiset(valid_candidate_ids)
assert all(task.family_id in family_index and task.candidate_id in candidate_index for task in allocations)
```

前缀回放测试：`replay(3)` 的 Node/Edge/Slot 集合必须等于原始运行中第 3 轮结束后保存的快照；对 6、9、12 同理；检查点不存在时必须明确表示不存在。

### 17.3 当前设计的已知边界（不得伪称已解决）

1. **初始实体与新节点角色解析**尚未具有保证正确的开放域确定性抽取器；已经在 §1.3、§10.4 给出保守默认，但应优先验证并记录漏失。若这一问题成为实际瓶颈，可在新版本讨论修改 LLM 输出协议，不能假装 V1 没这个缺口。
2. **关系语义合规性**没有独立 LLM Judge；Admission 的程序硬校验只能审格式和部分结构条件。
3. **Family 一次全局聚类的上下文长度**存在边界；超过时不能假装仍是一轮全局操作，应明确失败或后续单独设计分层归类。
4. **生成 K 条 ≠ 保证 K 条彼此具有不同检验逻辑**。只有一个 Family 时可通过不同对象或错误前提生成多次；重复/自然度属于后续实验评价，V1 不在线添加独立 Quality Judge。
5. **随机搜索不保证覆盖所有检验点**，也不保证 Graph 优于 Direct LLM。V1 是合理且可复现的初始生成方案，后续依据 Pilot 决定优化位置。
6. **真实部署的事实确认**不同于受控模拟：系统不能知道现实中前提真伪；实验可以在答复之前设定与生成 premise 相反的知识状态。
7. 当前只定义生成管线与小实验的功能性检查，正式的 Detection Macro-F1、模拟 A/A′、真人验证、质量 Judge 协议等另行设计。

### 17.4 开发时禁止回退的旧方案

- 不再使用“每次 Expansion 就执行 Family 匹配并更新 Family Pool”。
- 不再使用在线 Feasibility/UCB/Value Ranker 来选择关系。
- 不再使用旧版 Admission LLM 三分类审核。
- 不再为了追求 Graph 合并而让 LLM 判断跨 Expansion 语义等价。
- 不再使用“Family 不足 K 则只输出 F 条”的旧 Top-K 规则。
- 不再把 `false_value_slot`/`real_anchor` 当成每条生成的必需中间字段。

---

## 附录 A：源文档与版本优先级

本方案基于当前会话中可访问的已挂载 CFQG 文档，未直接读取用户 Windows 本地目录；下载后请放回指定 `1030` 文件夹。若该目录有尚未上传的新版本，请在实际编码前核对。

| 文件 | 采用内容 | 优先级说明 |
|---|---|---|
| `CFQG_Claim_Initialization_独立设计方案_V1.md` | M1 五字段输出、系统 Prompt、指代与多命题协议 | 优先于更早复杂 JSON 初始化 |
| `CFQG_Constitutive_Decomposition_独立设计方案_V1.md` | M2 动态 Frame/Core FE、三状态、System Prompt | 优先于旧版双阶段分解 |
| `CFQG_ATOMIC_Relation_Registry_完整23条_V1.1.json` | 完整 23 条静态关系配置 | 唯一 Registry 配置基准 |
| `CFQG_ATOMIC_Relation_Registry_独立设计方案_V1.1_完整23条.md` | Registry 语义及适用约束 | 配合 JSON，遇到缺字段不假设已有 |
| `CFQG_Graph_Search_V1_完整设计方案.md` | 搜索、Admission、Expansion、预算和前缀轨迹 | 替代旧版反馈学习/LLM Admission |
| `CFQG_Counterfactual_Construction_and_Question_Generation_V1_独立设计方案.md` | 问题生成 Prompt、自然表达约束、模拟与真实部署区分 | **K-Allocation 以其后最新讨论为准** |
| 本次讨论中的 Batch Feasibility / Global Family Prompt | 两个后处理模块完整原始 Prompt | 两者独立 Prompt 在此包中正式固定 |
| `CFQG_48_claims.md` 等 Pilot 资料 | 小规模样本来源和错误分析 | 只作数据/测试资料，运行时不泄露隐藏事实 |

**版本合并原则**：本文件 = 最新已审核决策 + 明示的工程默认补缝。不把曾讨论但被否决的机制重新放入 V1。没有实际运行验证的能力不写成已实测结论。
