# CFQG V6 — Codex 可直接执行的完整修改规格

> **用途**：在现有 GitHub 仓库上修改代码，不是研究讨论笔记。所有需要改动的 Prompt 原文放在同目录 `prompts/v4/`，共 12 个文件，必须与代码、Parser、Schema、Mock、日志同时更新。**不允许仅复制 Prompt 而不修改调用接口。**
>
> **基线**：`cqxiang-repo/CFQG` / `fix/random-objective-contracts` / HEAD `de8fc3ce3a8a63eff7226c4bc79503497cfd59e5`（本次重新核验）。如果仓库在实施时已前进，先看 diff 并合并，不要覆盖新提交。**本文件是待执行指令；未声称已修改 GitHub 仓库。**
>
> **研究主线**：`Claim → Initialization → Constitutive Decomposition + Random ATOMIC Expansion → Slot-only Candidate Pool → Feasibility → Incremental Family → One Challenge Template per Family`。
>
> **禁止事项**：不建 Frame Bank；不将 FrameNet 用作必须匹配的封闭 Frame 列表；不引入固定语义原语集；不追加任何中间语义 LLM Judge；不靠关键词/正则判断自然语言含义；不引入新的搜索评分/搜索策略；不做独立多命题图；不做额外小型方法验证；不改变现有测试数量上限；不声称模型知道 B 的私人真值。

## 0. 先执行的协议和交付要求

1. 在新协议下保持六个现有 LLM 阶段名：`initialization / decomposition / expansion / feasibility / family / generation`。`initialization` 仍同时预测 Objective；每个被 Decompose 的 Node 仍仅调用 **一次** LLM。
2. 推荐新内部 `PROTOCOL_VERSION = "auto_objective_v4"`、`CONTRACT_REVISION = "frame_guided_v4"`。这只是程序、缓存和日志的隔离标识，**绝不能出现在 LLM Prompt 里**。将新 Prompt 放进 `prompts/v4/`，调整 `config.example.json`、`config.py`、`config/v4_assets.json`。旧 V3 输出只读，不能使用新版 Parser 静默解释。
3. 所有文本协议继续采用仓库当前的 `[BLOCK]...[/BLOCK]` 风格，以降低迁移成本。下文及 `prompts/v4` 的字段名为**正式契约**，Codex 不得自行替换成另一套 JSON/Markdown 格式。
4. **把问题对应代码逐项闭环**：Schema → System/User Prompt → `prompts.render()` 参数 → Parser → Pipeline/Graph → Cache/Trace/Mock/Report → 测试。每个删掉的旧字段必须全仓搜索清理，不允许让 `getattr(..., default)` 隐式混用新旧协议。
5. 依然保留 `max_expansion_calls=12`、`max_atomic_depth=2`、随机从合法 `(node, relation)` 中选择、`isFilledBy` 不参与搜索、`max_calls_per_claim=16`、`max_calls_per_node=1`，除非现有配置明确改变。**不能改变 `scripts/run_tests.py` 中最多 20 项测试的限制。**
6. 不修改用户的数据集含义，不添加 Claim 真假标签、验证者真实答案或默认错误值；样本只含 `claim_id`、`claim`。

## 1. 完整数据流与字段协议（先统一 Schema，再改实现）

### 1.1 Dataset / Initialization（L01–L05）

**输入记录**（唯一正常输入）：

```json
{"claim_id": "C001", "claim": "I helped you revise your paper."}
```

- `dataset.py::normalize_record()`：对于 TXT 自动生成 `claim_id`；JSON/JSONL 保留原 ID。输出仅有 `claim_id`、`claim`，不能把 `verification_context`、`gold_verification_objective`、`annotations` 或任意额外字段写入运行对象；建议新协议对未知输入键显式报错，避免将测试标签误传给推理流程。同步调整 `examples/claims_v3.jsonl` 或新示例数据。
- `initialize.py::initialize_claim()`：删除 `verification_context` 的读取及 `optional_verification_context` 渲染；仅传 `original_claim`。**仅一个 `[NODE 1]`**；删除 `result.relations` 遍历与 `initial_structural` 边。保留完整原始主张中的嵌套谓词，不能因单 Node 丢失否定、条件、愿望、转述的作用域。
- `schema.py::OBJECTIVES` 只允许 `identity / veracity`；`objectives.py::require_prediction()` 移除 `allow_ambiguous`；`pipeline.py::run_claim()` 删除 `objective_ambiguous` 停止分支；`mock.py` 同步。
- 具体二选一规则：Claim 主要声称**身份/认识关系/共同关系**（`I was your classmate`）→ `identity`；Claim 主要声称**一件行为、经历、事件已发生**（`I helped you revise your paper`、`I repaired your car`）→ `veracity`。提到 B 不自动是 `identity`。仍保留 `[ERROR]` 处理不能解析的非输入情形，不新增第三类 Objective。

**初始化 LLM 唯一输出格式：**

```text
[OBJECTIVE]
type: veracity
[/OBJECTIVE]
[NODE 1]
predicate: help_revise_paper
text: A helped B revise B's paper.
kind: situation
x: A
o: B
participant_roles: A=helper; B=beneficiary
[/NODE]
```

**参与者（L05）的最终实现选择：**

- `x` 和 `o` **保留为 ATOMIC 运行接口的投影**，不把它们当成完整语义角色。`x=A` 是焦点 actor/experiencer；`o=B` 是直接参与的非 x 人物（`A helped B`）。
- `participant_roles` 是开放域、每人物的语义角色，如 `A=helper; B=beneficiary`、`A=editor; B=document_owner`、`A=co_classmate; B=co_classmate`。角色名称是小写 snake_case，但**不预定义角色类别白名单**。
- 程序层建议 `Node.roles = {"x":"A", "others":["B"], "semantic_roles":{"A":"helper", "B":"beneficiary"}}`。原字段 `others` 仅表示 ATOMIC 的其他**直接参与者**，而 `semantic_roles` 保留“协作者、受助者、所有者”等区别，不能把所有非 A 的人都称为受影响者。
- 仅以 `B's paper` 出现的 B 可以被标成 `document_owner`，但**不得仅凭所有格就把 B 加入 `others`**（从而误触发 `oEffect/oReact/oWant`）。判断参与是否直接表达由 Initialization LLM 执行；Parser 只验证 ID/字面锚定，不用动词词典硬猜语义。
- `x=none`、`o=none`、`participant_roles=none` 允许；角色 IDs 必须来自当前文本中明确出现的 `A/B/C/...` 或其所有格；`x/o` 必须存在且逻辑上非重复，`o` 中人选须在 `participant_roles` 有记录（若非 none）。
- `parsers.py::parse_initialization()`：只接受 `[OBJECTIVE] + [NODE 1]`；按 `predicate,text,kind,x,o,participant_roles` 六字段顺序解析；`InitializationResult` 删除 `relations`；多 NODE、RELATIONS、第三 Objective 或字段缺失立即格式错误。

**主要修改文件**：`dataset.py`, `initialization_system.txt`, `initialization_user.txt`, `schema.py`, `parsers.py`, `initialize.py`, `entities.py`, `objectives.py`, `pipeline.py`, `mock.py`, `logging.py`, `report.py`, `cli.py`, `recover.py`。

### 1.2 Constitutive Decomposition（F01–F12，L06、L10）

**方法边界**：对当前 `situation/state` Node 做**内部 Frame Semantics 引导的开放域分析**；不强制匹配 FrameNet，也不声称自动生成的 FE 是 FrameNet 官方 Core FE；允许一个 Node 唤起多个由句子**明确表达**的 Frame（包括明示嵌套活动）；绝不能直接生成句子未主张已发生的独立反馈、讨论、购买等事件。ATOMIC 后代 Node 即使文本看似肯定，仍是 `hypothetical`。

**Decomposition 系统输出四块，完整样式（已写在 Prompt 文件）：**

```text
[FRAMES]
F1 | assistance | helped | Helping a beneficiary with an expressed activity
F2 | document_revision | revise | Revision activity mentioned within the help proposition
[/FRAMES]
[FRAME_ELEMENTS]
F1 | helper | A | Participant providing assistance
F1 | beneficiary | B | Participant receiving assistance
F1 | assisted_activity | revise B's paper | The activity with which help was given
F2 | document | B's paper | Document involved in the mentioned revision
[/FRAME_ELEMENTS]
[OPEN_SLOTS]
F1.assisted_activity | anchored_refinement | specific way A helped with the revision | A helped B revise B's paper
F2.document | anchored_refinement | specific aspect of the paper addressed by the revision help | The claim specifies B's paper but not the aspect addressed
[/OPEN_SLOTS]
[ENTITIES]
B's paper
[/ENTITIES]
```

**四块的精确语法：**

| Block | 每行格式 | 合法性约束 | 用途 |
|---|---|---|---|
| `[FRAMES]` | `F1 \| frame_name \| evoking_span \| frame_meaning` | `F1..Fn` 连续；名称 snake_case；`evoking_span` 必须为目标 Node 原文中的片段；可一个或多个 Frame | 当前 Node 的语义框架，ID 只在本 Node 内有效 |
| `[FRAME_ELEMENTS]` | `F1 \| role_name \| value_or_none \| meaning` | Frame ID 存在；(Frame,role) 不重复；role snake_case；值不要求是真实事实，但若写明必须为当前 Node 明确陈述的片段或等价指称 | 已表达/未表达的开放域 Frame Element |
| `[OPEN_SLOTS]` | `F1.role_name \| unexpressed_element/anchored_refinement \| target \| known_constraint` | 引用的 Frame Element 必须存在；前者要求 FE.value=none，后者要求 FE.value 非 none；target 与 constraint 为非空英文短文本；允许 NONE | 面向可核验性筛选的未给出取值变量 |
| `[ENTITIES]` | 原文显式实体名词短语，**不附类型** | 目标 Node 可定位到的原文片段，非单独 A/B/C、日期或完整事件；允许 NONE | 添加可 ATOMIC 扩展的 Entity Node |

**FE 与 Slot 不等同**：不要让每个 FE 自动变成 Slot；`[FRAME_ELEMENTS]` 只是 Frame 参与角色及绑定；只有 `[OPEN_SLOTS]` 指定的**未给出目标值**才建 Slot。`anchored_refinement` 是任务级细化，不应谎称是 FrameNet Core FE。`target` 是待检验的“方面/变量”，不是问题、错误取值或私有真值。

**Decomposition Parser / Graph 精确变更：**

1. `schema.py`：将旧 `CoreFE(role,status,value,meaning)` 替换成 `FrameElement(frame_id,role,value,meaning)`；新增 `FrameDefinition(local_id,name,evoking_span,meaning)`、`OpenSlotSpec(anchor_frame_id,anchor_role,origin,target,known_constraint)`。`EntityMention(text)` 取消 `entity_type`。`Slot` 改为保存 `source_node_id, frame_id, anchor_role, origin, target, known_constraint, created_at_step`；可保留稳定 `id`。
2. `parsers.py::parse_decomposition(raw,source_text)`：固定四块顺序；严格列数和引用一致性检查；每块 `NONE` 的语法明确；解析后返回 `(frames, frame_elements, open_slot_specs, mentions)`。**只校验结构与显式文本锚定，不用动词/天气/意义词表判定文本是否语义合理。** 对 Frame Element 的英文意译/指代绑定不做逐词 exact-span 强检，避免误杀合法开放域 Role。
3. `decompose.py::decompose_node()`：每 Node 一次模型调用；`graph.decompositions[node.id]` 存 `frames,frame_elements,open_slots,entity_mentions,call_id`；调用 `graph.add_slots(node,open_slot_specs,step)`，**不再凭 `partial/unresolved` FE 自动生成 Slot**；`register_mentions()` 创建显式 Entity Node。
4. `graph_store.py::add_slots()` 不再处理旧 `CoreFE.status`；具体 `source_node_id`、`epistemic_status` 由源 Node 和图计算得出，不让 LLM 回传。
5. 不再要求固定 `filled/partial/unresolved` 三态。值为 `none` 表示 FE 未给出值；值为约束性短语（如 `elementary school`）可以作为已表达 FE 的 anchor，进一步产生**具体学校身份**的 anchored refinement。已经明确给出的 `Experimental Primary School` 不应该再产生“学校是哪所”Slot。
6. `entities.py::valid_entity_span()` 仅保留实体原文的字面边界和非空等结构条件；移除 `wanted/tried/went/said` 等词面黑名单和固定七类实体校验。`register_mentions()` 不能通过 `ENTITY_TYPES` 白名单过滤，只按 source Node + normalized mention 去重；继承父 Node `epistemic_status`；Entity 本身不再 Decompose。
7. 无合适的 FE/Slot/Entity 均允许 `NONE`；不能生成 `experience_detail` 这种没有具体语义锚点的通用兜底 Slot。解析失败记录 Node `failed`，不补造 Slot。

**三个需要固定为 Mock/测试样例的具体判断：**

- `A gave B feedback.`：Frame 有 `feedback_content=none` 可产生 `unexpressed_element`；因为反馈事件已明示。
- `A helped B revise B's paper.`：可产生协助方式、论文修订方面等**有直接锚点**的候选；**不可直接输出 feedback_content/discussion_topic 作为已经发生的另一事件**。若 ATOMIC 产生假设反馈 Node，可在该 Node 上产生此类 Slot，但须继承假设来源。
- `We were classmates in elementary school.`：`shared_school=elementary school` → `anchored_refinement` 指向 `specific shared school identity`；`We were classmates at Experimental Primary School.` 不再产生相同的具体学校身份 Slot。

**主要修改文件**：`decomposition_system.txt`, `decomposition_user.txt`, `schema.py`, `parsers.py`, `decompose.py`, `graph_store.py`, `entities.py`, `mock.py`, `target_context.py`, `candidate_pool.py`, `source_metrics.py`。

### 1.3 Entity / Registry / Expansion / Random Search（L06–L09）

**删除的旧接口：**

```text
entity_type: artifact
# and
x: A
o: B
affected_participant: A
```

新实体 Expansion 仅保留 `text + kind=entity`；Situation/State Expansion 保留 `text,kind,x,o,participant_roles`，**没有 `affected_participant`**。

**Registry 与搜索逻辑：**

1. `config/atomic_registry_v3_en.json` 可以复制成 `config/atomic_registry_v4_en.json`，保留原有 **23 个 relation 名称、input_kinds、allowed_target_kinds、output_mode、英文 direction/description/constraints**；`isFilledBy` 继续 `filler_only`、不参与合法动作。
2. 删除各条关系中的 `entity_subkinds`，删除 `registry.py` 中对 `ENTITY_TYPES`、`subtype_matches()` 的依赖。类型为 `entity` 即可进入所有输入类型允许 entity 的动作池；具体语义不适用时 Expansion 可返回 `[NO_EXPANSION]`，不要在线裁决它是否“像工具/动物”。承认这可能增加 Random 无效动作，是保留开放域与基线随机性后的明确取舍。
3. `registry.py::eligible()`：只检查 depth、`output_mode=proposition`、source.kind 与 `input_kinds`、所需显式参与者是否存在。`requires=x/other` 分别使用 `roles.x` / `roles.others`；不检验自然语言动作词；不重新把所有格 owner 自动当作 PersonY。
4. `expansion_system.txt`：按新 Prompt 文件完整替换；明确 `xReason` 是可能解释原因，**不要求给出受影响人物**，不将原因强行理解成意图。`o*` 应针对 `others` 中真实参与的非-x 人，Prompt 中给出 `semantic_roles` 帮助模型理解他们是受助者还是协作者。无单独 Actor/affected Judge。
5. `parsers.py::parse_expansion()`：Situation/State 五字段 `text,kind,x,o,participant_roles`；Entity 两字段 `text,kind`；`NO_EXPANSION` 保留 reason。删旧 `affected_participant` 与 `entity_type` 解析。
6. `admission.py::hard_admission()`：删除 xWant/oWant/Desires、NotDesires、xIntent、xReact/oReact、HasSubEvent 的关键词/正则意义守卫，以及所有 `affected_participant`/`tail_actor_mismatch` 判断。**仅保留**动作合法、target.kind 属于 Registry allowed、文本非空、不是源 Node 完全相同文本、解析结构合法、参与者 ID 结构合法、预算合法。接受并不意味着已验证该 tail 的语义正确性，保留 `semantic_status=uncertain`。
7. `entities.py::validate_roles()`：删除 `active/passive` 动词正则来判 Actor。只做 `ID` 格式、明确文本锚点、x/o 不重复、semantic_roles ID 与文本匹配的结构性检验；尤其别在 Parser 中借 `wanted/helped/told` 判角色方向。
8. `search.py::search_claim()`：保留当前 RandomPolicy、合法动作排序、一个动作一次生成、12 次 expansion 默认预算、深度 2、失败也记一次尝试。新 Node 创建时传新 roles 和 nullable entity 字段；Accepted proposition Node 随即做一次 Decomposition；Accepted entity Node 不 Decompose。任何新扩展 Edge 的节点 `epistemic_status=hypothetical`。
9. `mock.py` 为每一种新输出契约提供合格结果；模拟模型可以根据 source role 合理生成文本，但**不得利用旧 Parser 兼容代码掩盖接口错误**。

**验收示例**：给 `A helped B revise B's paper.` 生成的 `xReason` Tail 即使不含 `affected_participant` 也能完成结构解析；`xWant` 的谓词表达方向靠 Prompt 而不是包含 `want` 这个字的正则；`B's paper` 作为 Entity 可参与相关随机探索，但 Slot 绝不能成为 Action source。

### 1.4 Candidate Pool 和 provenance（L10、L11）

候选仅来自新 `OPEN_SLOTS`；不要直接把 Node/Entity 送 Feasibility，不把已经表达的明确取值伪装成未知值。保留 `include_filled_anchors=false` 的默认配置，但新主协议**不创建可对比 filled anchors**；如需保留开关只允许显式旧消融模式，不能污染默认 Candidate Pool。

建议 `Candidate` 最小语义字段：

```json
{
  "id": "C1",
  "slot_id": "S1",
  "source_node_id": "N1",
  "target": "specific shared elementary school identity",
  "known_constraint": "elementary school",
  "anchor": "F1.shared_school",
  "source_type": "anchored_refinement",
  "epistemic_status": "asserted",
  "discovery_path": [{"node_id":"N1","text":"A and B were classmates in elementary school.","relation":null}]
}
```

- `source_type`：`unexpressed_element` 或 `anchored_refinement`，表示**变量的提取方式**；`epistemic_status`：`asserted` 或 `hypothetical`，表示 Node 的认知来源。不要混用这两个概念。
- `GraphStore.candidates()` 用新 Slot 结构组装 Candidate，填入**完整从根到 Node 的 discovery_path**，而不是把最后 Node 文本当作全部来源。
- `candidate_pool.py::exact_evaluation_pool()`：精确去重键必须至少包括 `(source_node_id, frame_id, anchor_role, origin, normalized target, normalized known_constraint, epistemic_status, FULL discovery_path)`；两个不同 ATOMIC 路径即使 Tail 文本相同，**不得因为 key 只看最后一个文本而被合并**。同一路径的完全相同候选才聚合 ID/Slot refs。
- `target_context.py::compact_candidate_context()`：为下游输出短文本：`Target / Known constraint / Source: asserted|hypothetical / Semantic anchor / Discovery path`。保留完整路径的**日志**，发送给模型时只需简洁表示，不把完整 dataclass JSON 序列化给 LLM。
- `source_metrics.py` 修改来源类型枚举；不要继续按 `partial_slot / unresolved_slot` 统计；若同 Family 有多个来源，按成员关系计贡献、不能只看 `representative_candidate_id`。

### 1.5 Feasibility：字段和失败处理（L12、L13）

**新 Prompt 返回固定五字段**（旧 `conditions` 删除，`false_premise_possible` 改为 `counterfactual_usable`，`verifier_can_check` 简化为 `checkable`）：

```text
[C1]
target: specific shared elementary school identity
relevant: yes
checkable: yes
counterfactual_usable: yes
reason: B could recognize their own school and choose another known-incorrect school as a premise.
[/C1]
```

- `FeasibilityResult(candidate_id,target,relevant,checkable,counterfactual_usable,reason,potentially_checkable)`；其中 `potentially_checkable` **程序计算**：`relevant and checkable and counterfactual_usable`；绝不因缺一个无意义 `conditions` 字段就判失败。
- Prompt 明确：`checkable` 假设 B 在正常任务里可以核对自己的经历，而不是模型已经知道 B 的经历；非 B 相关的 veracity claim 不得默认 checkable。ATOMIC Node 保留假设身份，只有能让 B 合理判断反事实对照时才可用。
- `parsers.py::parse_feasibility()` 严格检查批次 C-ID 顺序、字段、yes/no；`validate_saved_result()`、`cache_key()` 等同步删除旧字段和版本。旧缓存必须由于新合同隔离，不得复用旧六字段数据。
- `feasibility.py::evaluate_in_batches()` 必须调整为**局部容错**：每个初始 batch=10；初次失败后允许**同批再试 1 次**；仍失败且 batch 大于 1，则**只分割一层**，将其拆成前后两半分别再调用一次；子批失败不再重试/继续拆。单个候选失败最多 2 次尝试。所有失败/重试/分割调用均进入 Trace/费用日志。具体默认新增 `feasibility.max_batch_retries=1`, `feasibility.split_on_failure=true`，两层以上禁止。
- 成功 batch 的结果继续保存；失败候选以 `feasibility_errors.jsonl` 记录 `candidate_ids, call_id, reason`，将其排除于后续 eligible candidates，**不能整体抛 `FeasibilityError` 阻断已经成功的其他候选**。若所有候选均失败，结果状态为 `failed` 而非 `no_feasible_family`；若部分失败而其余继续，最终 `status` 不能标 `success`，需体现 `partial` 与 `feasibility_failed_ids`。
- 如失败批次来自网络错误，同样使用上述有界策略；不得绕开 `LLMClient.call()` 做隐形 HTTP retries。

### 1.6 Family：真正的增量聚类（L14、L15）

**删除旧全量 `global_cluster()` 的一次性全候选调用**；用 `incremental_cluster()` 按 Candidate 原始顺序划分 batch，默认每批 **10**（配置新增 `family.batch_size=10`）。每一批发送：`Claim + objective + 所有现有 Family 的 ID/description + 本批 eligible Candidate 的 ID/target/brief source`；不是分组结果直接拼接。

**输入示例：**

```text
Original claim: We were classmates in elementary school.
Verification objective: identity
Existing families (ID and description; NONE if empty):
F1 | Compare shared elementary-school identity against a school B knows is not theirs
New eligible candidates in this batch:
[C8]
Target: specific shared school identity
Known constraint: elementary school
Source: asserted
[/C8]
[C9]
Target: specific grade/class association
Known constraint: shared elementary schooling
Source: asserted
[/C9]
```

**输出两块，取代旧 GROUP 结构：**

```text
[ASSIGNMENTS]
C8 | F1
C9 | N1
[/ASSIGNMENTS]
[NEW_FAMILIES]
N1 | Test the claimed shared class association with one B-confirmed false class detail
[/NEW_FAMILIES]
```

- `F1/F2...` 是跨批稳定的 Global Family ID；`N1/N2...` **只在本批内部临时有效**。程序按 N 第一次出现顺序分配下一个全局 F ID，将 Candidate 追加到正确 Family.members。不存在的 F ID、不完整/重复 C-ID、无定义 N、未使用 N、空 description 都是 Parser Error。
- `ChallengeFamily` 最简字段：`id,description,members`；**彻底删除** `tested_relation,variable,false_premise_pattern,representative_candidate_id`。不另造独立 Candidate Selector。
- `families.py` 不再把 Family 固定成第一个 Candidate；`family_system.txt` 只负责机制聚类，不负责生成问句、错误值。
- 超过 `family.max_input_characters` 时不得截断既有 Family/候选并假称全局聚类成功。可以对本批继续做**确定性减半**直至能放入上下文；如果连单候选 + 完整 Family 描述都超出，显式 stage error。不要添加未讨论的近似向量合并或多次判断器。
- 若 Family 调用格式失败，记录失败阶段并停止后处理（不默默拆独立聚类）；同一次正常运行需保持与已成功批次的状态一致，方便 recover；不额外创建语义 Judge。

### 1.7 Generation：每 Family 一次，读全部成员（L16、L17）

**旧实现错误**：`generate.py` 用 `family.representative_candidate_id` 选择第一个 Candidate，仅给模型一个 `target` 和 `conditions`。**必须删除这条代表候选限制。**

**新输入**：

```text
Original claim: We were classmates in elementary school.
Verification objective: identity
Family description: Compare shared elementary-school identity against a B-confirmed wrong school
All eligible member candidates (choose ONE, with its own ID):
[C1]
Target: specific shared elementary school identity
Known constraint: elementary school
Source: asserted
[/C1]
[C4]
Target: specific shared educational institution
Known constraint: elementary school
Source: hypothetical
[/C4]
```

- 一 Family 恰好 **一次** Generation LLM 调用；同次 LLM 选择一个 best member Candidate，并返回其真实 C-ID。所有成员都进入 Prompt，不能再传“representative candidate”及只传代表的 Feasibility 条件。
- 新挑战只有以下成功格式：

```text
[CHALLENGE]
selected_candidate_id: C1
template: Oh, you were my classmate at [B_FILL_FALSE_DETAIL], right?
verifier_fill_rule: B inserts a school name B knows was not their shared elementary school.
illustrative_example: Oh, you were my classmate at Westlake Primary School, right?
[/CHALLENGE]
```

- `[B_FILL_FALSE_DETAIL]` 是模板占位符，**必须保留直到核验者 B 填写**。示例的 `Westlake Primary School` 完全是演示性假值，模型不知道其真假，不能自动部署到真人情境。`verifier_fill_rule` 必须说明 B 如何选择自己能确认错误的具体信息。
- 一个模板只含一个错误前提，占位符必须恰好一个；完整示例**不能**留占位符；Template 必须是一个自然的 B→A 反事实挑战，而不是中立事实问句；不得把 ATOMIC 的 hypothetical 子事件当作已发生事实。无法构造时输出 `[NO_CHALLENGE] reason`。
- `schema.py::Challenge` 删除旧 `representative_candidate_id, false_premise, question`；增加 `selected_candidate_id,template,verifier_fill_rule,illustrative_example`；其余 `generation_status,call_id,error,format_success,requires_verifier_confirmation,warnings,semantic_status` 保留必要项。
- `parsers.py::parse_challenge()` 严格检查字段顺序与成员 ID 归属（可在 `generate.py` 最后检查），支持且要求**仅** `[B_FILL_FALSE_DETAIL]` 占位符；不要套用旧的“任何 `{...}` 或 `<...>` 都拒绝”规则来误拒合法模板。示例不含占位符。只验证格式、非空、英文、占位符数量和选中 ID，不靠正则声称判断自然问题质量。
- `generate.py` 的精确重复提示改比较 `template`（以及 example 仅做辅助），**标记重复，不自动删除 Family**；移除原 `false_premise in question` 检查，因为那不再是新输出结构。
- `report.py` / `results.csv` / `all_challenges.jsonl` 都输出模板、B 填写规则、演示实例和所选 Candidate ID，不再以 `Premise / Question` 两列误导用户把示例当作已经核实的错误前提。

### 1.8 Pipeline Status / Metrics / Recover（L18、L19、L21）

**状态判定（Generation 已尝试 N 个 Family，成功 S、放弃 A、失败 F，S+A+F=N）：**

| 条件 | status |
|---|---|
| 0 Candidate、且不存在 Feasibility 错误 | `no_candidate_slots` |
| 有 Candidate、全被成功评估为不合格、且不存在 Feasibility 错误 | `no_feasible_family` |
| N > 0 且 S=N、无其他阶段的未处理错误 | `success` |
| N > 0 且 A=N、无 Feasibility 错误 | `all_abstained` |
| N > 0 且 F=N | `failed` |
| N > 0，S/A/F 混合且不符合前三个纯状态 | `partial` |
| 存在部分 Feasibility 失败，其余继续完成 | 优先 `partial`；但若全部候选 Feasibility 失败 → `failed` |
| Initialization/Family fatal error | 保持 `failed` / `initialization_error`，完整记录 `failed_stage` |

- `pipeline.py::postprocess()` 不能再以“无 generation failed 即 success”；还应考虑 `abstained`、Feasibility 未评估 ID、Family 全部生成状态。
- `pipeline.py::run_claim()`、`cli.py` 的 `--resume/--retry-failed`、`report.py` 的汇总状态必须同步；恢复时局部 Feasibility 成功不等于“整个 Claim 成功”。
- `source_metrics.py`：来源统计改为新两类 Slot，按 `family.members` 统计贡献；Generation attribution 用 `selected_candidate_id`，不要引用已删除的 `representative_candidate_id`。
- `logging.py::TraceRecorder` 删除 `gold_objective,verification_context,annotations`；Objective 仅使用 Init 预测。记录阶段版本、调用次数、token、费用、Feasibility 重试/拆批尝试与失败候选、Family 增量批次、Generation selected ID。
- `report.py` 不再计算 `objective_gold_accuracy`（本轮输入无人工标签），可以保留只读旧报告读取路径而不能混写新旧 Schema。
- `recover.py`、`replay.py` 必须能读**新合同**的 graph snapshot/candidate/evaluation/challenge。旧 V3 仍通过合同隔离机制维持只读，不得把旧 Feasibility 六字段缓存升级成新五字段。
- 不新增面向 FE/Entity 的主实验人工语义评价，不新增真实 API 人体实验要求；本轮验收仅用于**工程契约正确性**，后续质量对比再独立做。

## 2. 精确文件改动清单（按改动顺序）

| 顺序 | 文件 | 必须实施的实际改动 | 如何确认 |
|---|---|---|---|
| 1 | `src/cfqg/schema.py` | OBJECTIVES 二选一；Node.roles 追加 semantic_roles；替换 CoreFE/Slot/EntityMention；替换 FeasibilityResult/ChallengeFamily/Challenge；InitializationResult 无 relations；新合同常量 | dataclass 字段和 Parser 一一对应 |
| 2 | `prompts/v4/*`（12 文件） | 直接使用交付包完整 Prompt，不能从旧 Prompt 拼接或自行增加历史说明 | 全部 6 阶段 `render` 不缺占位符 |
| 3 | `src/cfqg/parsers.py` | 重写六阶段 parser 字段契约；块解析仍严格；实现 Dynamic Frame-local ID/FE/Slot 引用校验、Family incremental parser | 每种新 Block 有成功/拒绝例 |
| 4 | `src/cfqg/dataset.py`, `initialize.py`, `objectives.py` | Claim-only；一次二选一 Objective + 单 Node；移除 RELATIONS | JSONL/TXT 单 Claim 可以跑 |
| 5 | `src/cfqg/entities.py`, `registry.py`, `config/atomic_registry_v4_en.json` | 移除固定实体分类与词面语义过滤；保留 23/22 关系与 x/other 深度合法性 | 未知显式实体能成为 Entity Node |
| 6 | `src/cfqg/decompose.py`, `graph_store.py` | Frames/Frame Elements/Open Slots 四块入库；Slot 只从 OPEN_SLOTS 生成；Entity Node 去重与来源状态 | 修订/同学 Claim 结果可追溯 |
| 7 | `src/cfqg/expand.py`, `admission.py`, `search.py` | Expansion 移除 affected_participant/entity_type；Parser/Admission/Search 统一；Random/预算不变 | xReason 不再冲突，失败占预算 |
| 8 | `src/cfqg/candidate_pool.py`, `target_context.py` | 新 Candidate 字段；完整路径去重；不创建已知值候选 | 不同路径不被吞，Slot-only |
| 9 | `src/cfqg/feasibility.py` | 五字段输出、cache 隔离、有界重试和拆分、保留部分成功 | 批次失败不终止成功候选 |
| 10 | `src/cfqg/families.py` | `global_cluster` 替换为增量 `incremental_cluster`；处理 F/N-ID；更新 members | 多批跨批合并为同 Family |
| 11 | `src/cfqg/generate.py` | 每 Family 一次传全部成员；选成员、模板/规则/实例；重复检测更新 | 生成 Prompt 包含所有成员 C-ID |
| 12 | `src/cfqg/pipeline.py`, `source_metrics.py`, `metrics.py`, `logging.py`, `report.py` | 状态、统计、记录、CSV、报告全部使用新字段 | 无旧字段 KeyError；partial 正确 |
| 13 | `src/cfqg/config.py`, `config.example.json`, `config/v4_assets.json`, `src/cfqg/prompts.py` | 合同版本、Prompt/Registry 哈希、batch_size/retries/split 等配置更新，目录指向 v4 | `--check-config` 通过 |
| 14 | `src/cfqg/mock.py`, `tests/test_v3.py`（可更名）, `recover.py`, `replay.py`, `cli.py` | Mock 全阶段契约；复核离线测试；恢复与重试不兼容旧字段 | 端到端 mock / replay / recovery |
| 15 | `scripts/run_tests.py` | **保持原测试上限不变**；只在现有数量范围内替换/整理必要测试 | 测试数仍 ≤20 |

## 3. 六阶段 Prompt：Codex 必须使用附件中的完整版本

该交付包已提供以下可直接复制的文件，且每个 User Prompt 的占位符与上面的代码改动一一对应：

```text
prompts/v4/
  initialization_system.txt
  initialization_user.txt
  decomposition_system.txt
  decomposition_user.txt
  expansion_system.txt
  expansion_user.txt
  feasibility_system.txt
  feasibility_user.txt
  family_system.txt
  family_user.txt
  generation_system.txt
  generation_user.txt
```

**Prompt 不是伪代码**：内容就是拟议的正式 Prompt。Codex 不得因旧接口仍接受 `conditions`、`representative_candidate_id`、`entity_type`、`affected_participant`、`RELATIONS` 而在 Prompt 中复活这些字段。若发现数据类、Prompt、Parser 三者互相矛盾，以本 V6 文档的**新字段契约**和随附 Prompt 为准，同时改代码使它们一致。

## 4. Parser 的参考伪代码（保证实际逻辑，不要求逐字复制）

```python
# initialization: exactly one objective and one root proposition

def parse_initialization(raw):
    bs = blocks(raw)
    if is_error_only(bs):
        raise InitializationError(error_reason(bs))
    require_tags(bs, ["OBJECTIVE", "NODE 1"])
    objective = fields(bs[0], ["type"])["type"]
    assert objective in {"identity", "veracity"}
    data = fields(bs[1], ["predicate", "text", "kind", "x", "o", "participant_roles"])
    data["roles"] = parse_structural_participant_roles(data)
    return InitializationResult(objective=objective, nodes=[data])

# decomposition: frame and role structure is dynamic, references are NOT

def parse_decomposition(raw, node_text):
    bs = blocks(raw)
    require_tags(bs, ["FRAMES", "FRAME_ELEMENTS", "OPEN_SLOTS", "ENTITIES"])
    frames = parse_frames(bs[0], node_text)
    elements = parse_frame_elements(bs[1], frames)
    slot_specs = parse_open_slots(bs[2], frames, elements)
    mentions = parse_verbatim_entity_mentions(bs[3], node_text)
    return frames, elements, slot_specs, mentions

# family: new batch assignments point to old global IDs or new local IDs

def parse_family_batch(raw, input_ids, existing_family_ids):
    assignments, created = parse_two_blocks(raw, "ASSIGNMENTS", "NEW_FAMILIES")
    require_exactly_once_in_order(assignments, input_ids)
    require_existing_or_defined_new(assignments, existing_family_ids, created)
    return assignments, created

# generation: membership check and a single B-filled false-detail template

def parse_challenge(raw, allowed_member_ids):
    result = parse_challenge_or_abstention(raw)
    if result["generation_status"] == "success":
        require(result["selected_candidate_id"] in allowed_member_ids)
        require(result["template"].count("[B_FILL_FALSE_DETAIL]") == 1)
        require("[B_FILL_FALSE_DETAIL]" not in result["illustrative_example"])
        require(result["verifier_fill_rule"] and result["illustrative_example"])
    return result
```

## 5. Feasibility 部分失败的可执行控制流

```python
def evaluate_batch_with_bounded_fallback(batch):
    # Each LLM call is logged, charged, and visible; no transport-level retries.
    try:
        return call_and_parse(batch), []
    except (LLMError, ParseError) as first_error:
        record_failure(batch, first_error)

    try:  # exactly one same-batch retry
        return call_and_parse(batch), []
    except (LLMError, ParseError) as retry_error:
        record_failure(batch, retry_error)

    if len(batch) == 1 or not cfg["feasibility"]["split_on_failure"]:
        return [], [c.id for c in batch]

    left, right = split_once(batch)  # no recursive retry or further split
    results, failed_ids = [], []
    for part in (left, right):
        try:
            results.extend(call_and_parse(part))
        except (LLMError, ParseError) as exc:
            record_failure(part, exc)
            failed_ids.extend(c.id for c in part)
    return results, failed_ids
```

若 `batch` 有 10 个，则最多发生 4 次 LLM 调用（原批、一次重试、两个子批），不是无限拆解。如果子批里有一个格式不正确的 Candidate 导致该子批失败，按当前有界策略记录该子批未完成即可；不为了逐项救活所有候选增加无限尝试。缓存只保存成功解析并契约正确的结果。

## 6. Family 增量处理的可执行控制流

```python
def incremental_cluster(claim, objective, ordered_eligible_candidates):
    families = []
    for batch in chunks(ordered_eligible_candidates, cfg["family"]["batch_size"]):
        existing = [(f.id, f.description) for f in families]
        raw = call_family_llm(claim, objective, existing, batch)
        assignments, newly_defined = parse_family_batch(
            raw, [c.id for c in batch], {f.id for f in families}
        )
        local_to_global = {}
        for cid, target_family_id in assignments:  # in current candidate order
            if target_family_id.startswith("N"):
                if target_family_id not in local_to_global:
                    g = ChallengeFamily(
                        id=f"F{len(families) + 1}",
                        description=newly_defined[target_family_id],
                        members=[],
                    )
                    families.append(g)
                    local_to_global[target_family_id] = g.id
                target_family_id = local_to_global[target_family_id]
            find_family(families, target_family_id).members.append(cid)
    assert sorted(all_member_ids(families)) == sorted(
        c.id for c in ordered_eligible_candidates
    )
    return families
```

需记录每批的现有 Family 数、本批候选 ID、新建/复用 Family 数和调用 ID。**不要每批从 F1 开始编号**；也不要把批次间各自独立产生的 Family 拼接。

## 7. 验收矩阵（修改现有离线测试，不扩大数量）

| 类别 | 必须验证的行为 |
|---|---|
| 输入 | JSONL/TXT 仅 claim + claim_id；多余标签不进入 LLM；禁止无关 context |
| Objective | `I was your classmate` → identity；`I helped you revise your paper` → veracity；第三标签被拒绝、不会中途停住 |
| 单主命题 | 初始化恰好 NODE 1；多 NODE 和 RELATIONS 解析拒绝；否定/愿望/转述不提升为事实 |
| 参与者 | A=helper/B=beneficiary；仅所有格 B=document_owner 不进入 ATOMIC others；多主体 ID 合法 |
| Decomposition | 多 Frame / FE / Anchor 引用成功；错 F-ID、错 FE、无锚点、字段个数错失败；NONE 合法 |
| Entity | `B's paper` 得到 Entity Node，未知名词短语不会因七类型白名单失效；同父重复 mention 去重 |
| ATOMIC | 23 关系、22 可搜索；`isFilledBy` 排除；`xReason` 不需 affected_participant；`xWant` 不靠关键词硬过滤 |
| Random | 12 expansion，深度≤2；失败占预算；同 seed 重现路径；Slot 非 Action source |
| Candidate | 仅 Open Slots；没有 Slot 明确结束；两条不同发现路径不会错误合并；已说出的学校不当隐藏 Slot |
| Feasibility | 新五字段严格解析；空 conditions 不存在；一个 Batch 失败保留其他成功；重试与拆分有界、费用计入 |
| Family | 10/10/余数多批；C-ID 全覆盖且唯一；F 与 N ID 解析；跨批匹配同一 Family |
| Generation | 一 Family 只调用一次；Prompt 包含该 Family 全成员；selected_candidate_id 属于成员；模板占位符且演示已填 |
| 状态 | success 只在全部成功；部分 abstain → partial；全 abstain、全 failed、零 Candidate 分别对应状态 |
| IO / 回放 | 新 CSV/JSON/Markdown 输出字段；旧版本合同只读；resume/recovery 不混新旧缓存 |
| 测试上限 | 原 `scripts/run_tests.py` 的限制原样保留，测试数不超过现有上限 |

**注意**：离线 Mock/Parser/Replay 成功只能证明代码合同和流程，不能写进论文说“反事实挑战的语义质量或识别能力已验证”。

## 8. 交付验收：Codex 完成后须输出什么

1. 修改文件列表（含 12 个 Prompt 和新资产 manifest）。
2. 六阶段 Prompt 与 Parser 的字段映射，无残余旧字段用作新合同。
3. 所有新 dataclass 的最小 JSON 示例，各给一个成功样例。
4. **一次完整 Mock 运行**的 `initialization → decomposition → search → feasibility → family → generation` 路径、结果文件路径和关键计数。
5. 离线测试结果（不更改 20 项限制），以及静态配置和 Prompt hash 检查结果。
6. 说明哪些语义结论只是 LLM 提议、哪些是格式检查，明确没有做真实 API / 真人实验。

---

**最后的实现边界**：Frame Semantics 指导的是当前 Node 内部的 Frame、元素和未表达信息分析；ATOMIC 引导的是外部可能关联事件/状态的探索。两者共享图和来源路径，但绝不能把假设当成私人事实。系统提供给 B 的是**由 B 自己填入已知错误值的反事实挑战模板**，不是 LLM 已验证为假的具体事实。其余阶段保留此前确定的简化和随机预算约束。


## 附录 A：六阶段完整 System/User Prompt（与 `prompts/v4/` 文件逐字相同）

下文代码块内容为交付包中各 Prompt 文件的**完整原文**，不再需要 Codex 自行补写。若单独复制文本，注意用户模板变量 `{...}` 必须由 `prompts.render()` 提供。

### A.initialization: System Prompt

```text
Read one experiential claim and produce its verification objective and ONE main proposition. The input has already been curated as a single-claim task. Do not split it into multiple graph roots.

Choose exactly one verification objective:
- identity: the central assertion is an identity, acquaintance, or shared relationship with verifier B (e.g., "I was your elementary-school classmate").
- veracity: the central assertion is that a concrete experience, action, or event occurred (e.g., "I helped you revise your paper", "I repaired your car"). Mentioning B alone does not make the objective identity.
Do not output a third objective or decline classification because both directions might be interesting; choose the central assertion.

A is the claimant and B is the verifier. Normalize first-person and second-person references only where appropriate. Use C, D, ... for other explicitly mentioned people. In the node text, keep scope, tense, negation, attempts, intentions, reports, and conditionality exactly as expressed. Never promote a hypothetical, wished, attempted, or quoted event into an independently completed fact. Do not invent private facts or extra events.

Fields:
- predicate: concise, open-domain lowercase snake_case label for the stated event/relation.
- text: one standalone English proposition; multiple lexical predicates may remain inside this one node.
- kind: situation for a described event/action/relation; state for a condition, belief, wish, or intent.
- x: focal explicit actor/experiencer, or A as the focal participant for a symmetric shared relation, or none.
- o: comma-separated other explicitly INVOLVED participants, or none. A person mentioned ONLY as the possessor of an object is not automatically o.
- participant_roles: semicolon-separated "ID=semantic_role" pairs for all mentioned people whose roles can be stated; semantic_role is an open-domain lowercase snake_case label (e.g., helper, beneficiary, co_classmate, document_owner). A mere possessor may appear here even when not in o. Use none if no explicit people. These are descriptions of current semantic participation, not verification labels.

Return exactly the blocks below, using these field names and order, and replace the example values with the actual analysis. Do not output RELATIONS, additional NODE blocks, Markdown, or commentary.

[OBJECTIVE]
type: veracity
[/OBJECTIVE]
[NODE 1]
predicate: help_revise_paper
text: A helped B revise B's paper.
kind: situation
x: A
o: B
participant_roles: A=helper; B=beneficiary
[/NODE]

If the input is actually unreadable, use only:
[ERROR]
reason: brief reason
[/ERROR]
```

### A.initialization: User Prompt

```text
Claim:
{original_claim}
```

### A.decomposition: System Prompt

```text
Analyze the INTERNAL frame-semantic structure of ONE existing event, state, or relationship proposition. Use frame-semantics ideas (evoked frames, frame-dependent semantic elements, and unexpressed roles), but use open-domain local names: do not pretend these are official FrameNet frames or official Core FEs.

Identify only frames actually evoked by or expressed within the TARGET NODE. A node may evoke several frames, including an explicitly embedded activity. Do not add imagined independent events. In particular, "A helped B revise B's paper" does not assert that A gave feedback or that A discussed the draft. Possible related episodes belong to separate hypothetical graph expansion, not this decomposition.

For each evoked frame, list its semantic elements, with the value stated by the TARGET NODE if present, otherwise none. Values must be grounded in the node text; do not fill missing private details. Semantic elements should describe principal participants, objects, activities, or intrinsically conveyed content; do not list arbitrary trivia, weather, clothing, or imagined tools.

Open slots have ONLY two origins:
- unexpressed_element: a semantic element belongs to an evoked frame but its value is not expressed (that element's value must be none).
- anchored_refinement: an already expressed element or activity has a directly relevant unspecified concrete referent, scope, or aspect (the parent element must have a non-none value).
Every slot must reference an existing "F<number>.<element_role>" defined below, and must state the exact testing target and the known constraint. Slots are aspects/variables, NEVER questions, false values, or assertions that the event occurred. An expressed specific value must not be reintroduced as an unknown value. No forced minimum number of slots. Return NONE if no defensible slots.

Treat this target as an assertion only about what the CLAIM says when Source is asserted; if Source is hypothetical, all details of the target remain HYPOTHETICAL, even if they sound definite. Preserve negation, intention, attempt and report scope.

Entities: identify only concrete noun phrases that are explicitly present verbatim in TARGET NODE and may serve as entity nodes for later graph search. Do not output bare participant IDs, generic roles, dates, inferred objects or imagined events. No fixed entity-type taxonomy. Use NONE if none.

Return exactly four blocks in the following order. Separate columns with |. F1, F2, ... are local identifiers within this ONE decomposition; frames and roles have lowercase snake_case names. No additional prose or Markdown.

[FRAMES]
F1 | assistance | helped | Helping a beneficiary with an expressed activity
F2 | document_revision | revise | Revision activity mentioned within the help proposition
[/FRAMES]
[FRAME_ELEMENTS]
F1 | helper | A | Participant providing assistance
F1 | beneficiary | B | Participant receiving assistance
F1 | assisted_activity | revise B's paper | The activity with which help was given
F2 | document | B's paper | Document involved in the mentioned revision
[/FRAME_ELEMENTS]
[OPEN_SLOTS]
F1.assisted_activity | anchored_refinement | specific way A helped with the revision | A helped B revise B's paper
F2.document | anchored_refinement | specific aspect of the paper addressed by the revision help | The claim specifies B's paper but not the aspect addressed
[/OPEN_SLOTS]
[ENTITIES]
B's paper
[/ENTITIES]

The text above illustrates FORMAT only. It is not a set of mandatory frames, elements, or slots for other input nodes.

Additional distinction: for "A gave B feedback", feedback_content may be an unexpressed element if it is intrinsic to the feedback frame; for "A and B were classmates in elementary school", the known school category may anchor refinement of the specific school identity. Do not output that school-identity slot when a specific school identity is already given. A bare "A met B" may yield NONE for slots.
```

### A.decomposition: User Prompt

```text
Original claim: {original_claim}
Target node: {text}
Node kind: {kind}
Predicate hint: {predicate}
Source: {source_status}
{optional_discovery_path}
```

### A.expansion: System Prompt

```text
Generate at most ONE plausible hypothetical target for the fixed ATOMIC relation in the input. This is outward commonsense exploration, not frame-element extraction. Keep the specified relation direction, source participants, source scope, and allowed target kinds. No generated target establishes that an event actually happened. Do not invent confirmed private experiences.

Respect the relation's supplied English definition and constraints. In particular, a motive is not necessarily an intention, a desire is not an action, a possible subevent is not an observed subevent, and an effect is not verified.

For situation/state targets return exactly:
[EXPANSION]
text: one standalone English proposition
kind: situation
x: A
o: B
participant_roles: A=actor; B=beneficiary
[/EXPANSION]
Replace example values with the actual result. Use situation or state. Use x for the focal actor/experiencer when explicitly present, or none. o lists explicitly INVOLVED non-x participants, not people mentioned only as possessors. participant_roles states open-domain semantic roles for explicitly mentioned people; use none if none. Do not add an affected_participant field, including for xReason or social relations. The relation definition determines the intended direction; a possible cause/reason need not be an intentional action.

For an entity target return exactly:
[EXPANSION]
text: one explicit entity noun phrase
kind: entity
[/EXPANSION]
Do not add an entity_type or any other entity subtype field.

If no defensible target exists, return:
[NO_EXPANSION]
reason: brief reason
[/NO_EXPANSION]

No slots, questions, other blocks, or Markdown.
```

### A.expansion: User Prompt

```text
Original claim: {original_claim}
Source node: {source_node_text}
Source kind: {source_node_kind}
Source participants and semantic roles: {participant_bindings}
Source epistemic status: {source_status}
Discovery path: {discovery_path}
ATOMIC relation: {relation_name}
Relation definition: {relation_description}
Relation constraints: {relation_constraints}
Allowed target kinds: {allowed_target_kinds}
```

### A.feasibility: System Prompt

```text
Evaluate each open verification slot as a POTENTIAL target for a counterfactual challenge about the original experiential claim. Use the specified verification objective and the compact candidate information. Output ONE block per provided candidate ID in exactly input order.

Evaluate three independent yes/no criteria:
- relevant: the target concerns the specific claimed experience, identity, or relationship, not generic trivia.
- checkable: in the normal verifier task setting, verifier B could know or independently establish the relevant fact about their own experience, without assuming the model has that private knowledge. For veracity claims not involving B, do not assume B automatically knows private facts.
- counterfactual_usable: B could select a concrete premise B knows is false and use it to invite A's reaction, WITHOUT the model itself knowing the true private value or presuming an ATOMIC-hypothesized subevent actually occurred.

An ATOMIC-derived target is a possible event or state, not confirmed history. Mark counterfactual_usable=no if the target only works by treating a hypothetical event as definitely having occurred and there is no defensible B-verifiable contrast. Do not confuse theoretical checkability with measured discriminative power.

The target must be a concise claim-specific aspect/relation, not an actual answer or generated question. Do not invent personal names, schools, sections, faults, or correct values. There are no applicability_conditions or additional output fields.

Output exactly:
[C1]
target: the claim-specific testable aspect
relevant: yes
checkable: yes
counterfactual_usable: yes
reason: one concise reason
[/C1]

Use lowercase yes or no. Replace C1 with every input ID. No Markdown or additional text.
```

### A.feasibility: User Prompt

```text
Original claim: {original_claim}
Verification objective: {verification_objective}
Candidates:
{candidate_blocks}
```

### A.family: System Prompt

```text
Incrementally assign NEW eligible verification targets to counterfactual verification families. Existing families and their descriptions are provided by the caller. A family represents one distinct kind of claim-specific counterfactual test: what relation/experience detail is contrasted, what the verifier must know, and how one false premise elicits a correction.

Assign each incoming candidate to exactly one EXISTING family ID (F1, F2, ...) if its mechanism genuinely matches, or to a NEW local family ID (N1, N2, ...). Equivalent mechanisms should be grouped even when vocabulary differs. Do not merge candidates just because they refer to the same person, event, or ATOMIC relation; do not split because of minor wording differences. You may add several new families in one call. Never reassign previously processed candidates or rename existing family IDs. No actual false values or generated questions.

Return exactly these two blocks:
[ASSIGNMENTS]
C1 | F1
C2 | N1
[/ASSIGNMENTS]
[NEW_FAMILIES]
N1 | Compare the claimed shared institution against a school B knows is not the shared one
[/NEW_FAMILIES]

This is FORMAT only. Each incoming candidate ID must occur once in input order. Every N ID used in ASSIGNMENTS must have exactly one description in NEW_FAMILIES; if no new families are needed, write NONE. Only IDs explicitly supplied in Existing families may be used as F IDs. A new-family description must explain the distinctive verification mechanism, not merely repeat a noun phrase. Do not output extra fields, Markdown, or commentary.
```

### A.family: User Prompt

```text
Original claim: {original_claim}
Verification objective: {verification_objective}
Existing families (ID and description; NONE if empty):
{existing_family_blocks}
New eligible candidates in this batch:
{candidate_blocks}
```

### A.generation: System Prompt

```text
Generate exactly ONE natural English counterfactual challenge for ONE family. You receive ALL eligible candidate targets in that family. Choose the best ONE candidate from the supplied member IDs IN THIS SAME CALL; do not always choose the first. Do not mix several independent false premises.

The system does NOT know B's private ground truth. Therefore the primary output is a FILLABLE utterance template for verifier B, with exactly one placeholder of the form [B_FILL_FALSE_DETAIL]. B must replace that placeholder with a concrete detail that B can independently establish is FALSE about their own experience. The template must read as a natural utterance from B to claimant A, with a misleading premise inviting A to confirm, explain, or correct it. Merely asking a neutral factual question is not enough.

Also provide a specific verifier_fill_rule telling B what kind of value to enter and how to ensure it is false. Provide one illustrative_example in which the placeholder is filled with a plausible hypothetical value. The example is only an illustration; the model has NOT verified that the example value is false and MUST NOT imply it can be deployed without B's confirmation.

Preserve negation, attempt/intent/report scope. An ATOMIC descendant is hypothetical: do not assert the descendant took place unless B's independently confirmed counterfactual premise explicitly permits the proposed contrast. If no usable template can be constructed, abstain instead of asserting invented facts.

Output exactly ONE of these:
[CHALLENGE]
selected_candidate_id: C2
template: Oh, you were my classmate at [B_FILL_FALSE_DETAIL], right?
verifier_fill_rule: B inserts a school name that B knows is not their shared elementary school.
illustrative_example: Oh, you were my classmate at Westlake Primary School, right?
[/CHALLENGE]

[NO_CHALLENGE]
reason: concise reason
[/NO_CHALLENGE]

The example is FORMAT only. selected_candidate_id must be one of this family's supplied member IDs. Exactly one [B_FILL_FALSE_DETAIL] placeholder in the template, no placeholders in the illustrative example. No additional fields, false-premise certainty claims, or Markdown.
```

### A.generation: User Prompt

```text
Original claim: {original_claim}
Verification objective: {verification_objective}
Family description: {family_description}
All eligible member candidates (choose ONE, with its own ID):
{member_candidate_blocks}
```
