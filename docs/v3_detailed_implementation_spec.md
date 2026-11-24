# CFQG V3 详细修改方案（供 Codex 直接实施）

> **审阅基线**：GitHub `cqxiang-repo/CFQG`，分支 `fix/random-objective-contracts`，提交 `1fd811ea45d765c01c616f6deef71fc7e54031ec`，原软件版本 `1.2.0`、`objective_v2`、`scoped_targets_v3`。**这是待实施的修改规格，并非已提交的代码。**
>
> **交付目标**：保持“Claim → Initialization → Node/Decomposition ↔ Random ATOMIC Search → Slot Pool → Feasibility → Family → 每 Family 一个英文 Challenge”的研究主线，删除与任务无关的 Prompt 文本、冗余数据字段与人为 K=3 限制；保证可复现、可解析、可测试、不会将假设提升成事实。
>
> **直接给 Codex 的总指令**：一次性按以下契约修改所有受影响模块；不要仅替换 Prompt 文件。新的 Prompt 及完整英文 Registry 已随本方案提供。实现后运行新协议测试，并单独验证原始 legacy V1 回归；不得伪称已做真实模型或人工实验。

## 0. 全局设计决定（不再自行新增模块）

| 项目 | V3 决定 | 工程约束 |
|---|---|---|
| Objective | Initialization 在**同一次** LLM 调用中预测 `identity / veracity / ambiguous` | 正常输入只需要 Claim；有标签的数据不得把标签作为推理特征 |
| 版本 | `auto_objective_v3` / `minimal_prompt_v3` 为**程序内部**合同标识 | 不再写到任何 LLM Prompt；与旧运行、缓存隔离 |
| Initialization | 输出 Objective + 事件/状态 Node，固定简洁字段 | 不输出实体跨度、实体子类型、模态词表 |
| Decomposition | Core FE 四列 + 同次调用附带简短 ENTITIES Block | 保留全部有依据的 Core FE；实体提取不新增 API 调用 |
| Graph | ATOMIC 对 **Node** 扩展；Slot 不进行 ATOMIC 扩展 | 接纳新 Node 后继续分解，Slot Pool 增长 |
| Registry | 23 个原有关系，22 可搜索，`isFilledBy` filler-only | 英文定义；删掉无运行意义的字段 |
| Candidate Pool | 默认仅 `partial_slot` / `unresolved_slot` | Filled Anchor 可显式开关用于消融；Node/Entity 不进默认后处理候选池 |
| Feasibility | 每候选一个可核实方面 + 3 个判断 + 条件 | 不声称真实区分力，不给实际真值 |
| Family | 按检验机制对全部合格 Slot 进行全局聚类 | 每候选恰好一个 Family；同一机制不重复拆分 |
| Generation | 每个 Family 仅选一个代表 Candidate，生成**一个**英文问题 | 不使用 top-K、同 Family 变体和历史重复填充 |
| Provenance | 程序层保留 `source_type`、`discovery_path`、`epistemic_status` | 不把完整对象 JSON 反复发送给 LLM |
| 实验 | 保留随机动作搜索、预算、调用和成本日志 | 新协议结果不得与旧协议结果静默比较或混合 |

### 范围：什么不改

- **不新增搜索策略**：仍然是从排序合法 `(node, relation)` 动作中以固定 RNG 均匀随机选择。
- **不新增模型调用**：Objective 与 Initialization 合并；Entity Mentions 与 Decomposition 合并。
- **不增加新 ATOMIC 关系**：保留现有 23 类，不建立新的知识图谱、本体或通用 Modality 分类法。
- **不新增在线 Judge、价值网络、RL 或额外生成重试**。
- **不假定系统了解 A、B 的私人真实经历**：新生成内容仅为待 B 核实的假设前提。
- **不要把软件 Mock 通过描述为语义质量或区分能力已验证**。

---

## P0-01. Objective 不能再作为正常推理的必填输入

**问题：** 当前 `dataset.py` 在加载数据时要求显式 `verification_objective`；`objectives.py::resolve_objective()` 只读取样本字段或默认值；`cli.py` 提供 `--objective`；`TraceRecorder` 在 Initialization 之前就写入 Objective。当前代码不存在 LLM 自动判别。这不符合新的研究定义。

**如何修改：**

1. 在 Initialization 的同一次 LLM 输出最前面增加 `[OBJECTIVE]` Block，`type` **严格枚举** `identity`、`veracity`、`ambiguous`。
2. `identity`：Claim 主要声称与验证者的私人共享关系、身份或共同经历；`veracity`：主要验证某项经历/事件内容的真实性；**仅仅出现 B 不能自动判为 identity**。
3. 同一句 Claim 可能同时支持两个不同验证任务，例如 `I helped you revise your paper.`；如果输入没有能区分目标的语境，则允许输出 `ambiguous`。不能为了让程序继续运行而无依据强行二选一。
4. 当输出 `ambiguous` 时仍保存 Initialization 原始输出、已解析 Node 和 Objective 结果，Claim 级状态设为 `objective_ambiguous`；**默认不做后续 Feasibility/Generation**，也不默默回退到 identity。后续要覆盖此类数据时必须使用真实附加语境或在评价中单独研究。
5. 如果数据集原有 `verification_objective` 字段用于人工标签，则在数据导入时重命名为 `gold_verification_objective`（或存入 `annotations`），**永不注入任何推理 Prompt，也不驱动推理分支**。在结果里保存 `predicted_objective`、`gold_objective`（如存在）以供离线准确率评价。
6. 运行时的 `verification_objective` 一律为 LLM 预测，`objective_source=llm_initialization`。在不影响正常执行的前提下，可以在纯单元测试中显式注入 stub 预测，不提供人为默认值。
7. `dataset.py`、`cli.py`、`objectives.py`、`initialize.py`、`pipeline.py`、`logging.py`、`report.py`、`replay.py`、`recover.py`、`mock.py` 同步修改；删除正常推理对 `default_verification_objective` 和 `--objective` 的依赖。
8. 更改 `run_claim` 的顺序：建立待定 Objective 的 trace → 调用 Initialization → 解析 Objective → 更新 manifest → 后续阶段使用该预测值；别在初始化前调用 `resolve_objective()` 报错。

**验收：** 输入只有 `claim_id + claim` 的 JSONL、TXT 均可启动；一次 Initialization API 调用产生节点和预测；包含旧标签的 JSONL 得到相同推理输入；`ambiguous` 不产生误导性默认挑战。

## P0-02. 从所有 Prompt 删除协议版本和内部元数据

**问题：** 六类 Prompt 中存在 `Protocol: objective_v2`、`SCOPED CONTRACT REVISION`、内部兼容别名和大量“历史修改说明”，不帮助模型完成语义任务。当前 `config.py::validate_assets()` 甚至检验初始化 Prompt 中是否存在固定协议字样。

**如何修改：**

1. Prompt **只保留任务、必要约束、输入数据与严格输出格式**。不要出现 `Protocol`、`contract_revision`、代码版本、缓存、计数口径、软件测试、Candidate 来源指标、实验报告说明等工程文本。
2. 版本、hash、结构兼容性都在 `config.py`、`prompts.py`、`logging.py` 和 Parser 中处理。
3. `validate_assets()` 改为检查当前内部合同是否对应正确的模板文件集合/模板 digest；格式契约由 Parser 单元测试保障，不得通过搜索一段自然语言判断协议是否匹配。
4. Prompt 中不要出现“你是某某模块”一类没有实际约束的角色介绍。

**验收：** 新 Prompt 全部不含 `Protocol:`、`SCOPED CONTRACT REVISION`、`valid_definition`、`discriminability_assessment` 等运行元数据；配置版本仍可完整追踪。

## P0-03. Initialization Schema 减负，且严格定义节点取值

**问题：** 当前初始化每个 Node 都输出 `entity_subkind`、`entity_mentions`、`modality`，还要求 `kind/x/o/predicate/text`。实体分类、角色识别和复杂模态被错误地捆绑在同一个 Schema 中。`modality={want,intent,attempt,reported,possible,negated,obligation,conditional}` 混合意图、尝试、极性、转述和条件，既不完备也不包含作用域，不能作为可靠语义表示。

**如何修改：**

1. 新的输出：`[OBJECTIVE] type: ...`；多个 `[NODE i]`，每个 Node 恰好五个字段 `predicate, text, kind, x, o`；可选 `[RELATIONS]`，用于**原文显式支持**的跨命题关系。
2. `predicate` 为开放域 snake_case；`text` 为保持原句事实性与作用域的完整英文命题；`kind` 只用 `situation/state`；`x/o` 为 A/B/C/D 等稳定参与者 ID 或 none。
3. 不再在 Initialization 创建 Entity Node 或要求 `entity_mentions`，Entity Node 改由 Decomposition 已显式提出的实体跨度构造（P0-04）。
4. 删除 Node 的平铺 `modality/local_modality/inherited_scope` 作为**模型输出契约**；相关“是否否定/尝试/转述”的语义通过当前命题文本和来源路径保留，**不能把愿望等同发生**。如需保留旧字段用于 Legacy 快照，只放在兼容读取路径，新协议不作为核心分类体系。
5. 对多子句，显式报告只包含两种情况：真实多个被 Claim 直接表达的命题，或者具有转述/愿望作用域的主命题。**不能把 `A said C climbed` 拆成 `C climbed` 的独立已发生事实**；若无法有损安全地拆分，保留单个完整文本节点。
6. `parse_initialization()` 重写为解析 `[OBJECTIVE] + [NODE 1..n] + optional [RELATIONS]`，检查枚举、编号连续、snake_case、x/o 是否出现于当前 Node text、不允许未定义参与者；明确拒绝多余字段。
7. 如果 `kind=state` 但下游某条 Relation 需要 situation，靠 Registry 的 `input_kinds` 决定其不可用，不要偷偷改类型。

**验收：** 简单帮改论文、否定、尝试、愿望、转述、被动、多主体、无 B 的 Claim 均有 Parser Fixture；没有多余实体/模态字段。

## P0-04. Decomposition 缩短，并在同次调用恢复 Entity Node 覆盖

**问题：** 当前 Decomposition System Prompt 含长篇重复规则和七个示例；每条 Claim 默认最多 16 次分解调用，静态 Prompt 会重复计入输入 Token。若直接删 Initialization 的实体跨度，会使物品/地点类 ATOMIC 行为严重退化。

**如何修改：**

1. 使用本包的 `decomposition_system.txt` 和 `decomposition_user.txt`，保留 Core FE 的语义定义、`filled / partial / unresolved`、四列格式和 **两个对比示例**。
2. 额外增加一个极短 `[ENTITIES]` Block，提取**当前目标 Node 文本中明确出现**的实体跨度与类型，格式 `verbatim span | entity_type`，空集输出 `NONE`。
3. Entity 类型固定为 `object, artifact, tool, place, person, animal, natural_force`。严格验证实体跨度是当前 Node 文本的字面片段，且不是孤立的 A/B/C、时间、属性或未经声称的事件。`tool` 可在 Registry 判断时兼容 `artifact/object`，但不能将普通 Entity 推断成私人事实。
4. `parse_decomposition()` 返回 `frame, core_fes, entity_mentions`；Core FE 为四列：`role | status | value | meaning`。禁止额外第五列或自动补填私人取值。
5. `decompose_node()` 在保存 `frame/core_fes` 和 Slot 后，用 `[ENTITIES]` 结果创建 Entity Node，并添加 `entity_reference` 创建边。**不新增单独的实体提取 API 调用**。
6. 保证同一个 `(source_node_id, normalized_mention)` 不重复建 Entity Node；不要仅凭很短的硬编码词表删掉模型明确识别的合法新实体；含歧义的 Entity 可以跳过并留日志。
7. Entity Node 和 Slot 都不会执行 Decomposition；Entity Node 可以通过相关实体类 ATOMIC 关系继续图搜索。Entity Node 的来源继承父 Node 的认识状态（Claim 来源 / Hypothetical 来源）。
8. Decomposition 的 User Prompt 尽量简化为原 Claim、Target Node、`source_status` 和必要的简短发现路径；不要序列化整张图、全量模态 JSON、缓存信息。
9. 对同一 Claim 的原长版 Prompt 与新短版 Prompt 进行静态字符/Token 预算对比，并通过少量人工验证 FE 是否受损。不要在没有真实测试时称“质量不下降”。

**验收：** `A helped B revise B's paper.` 可得到 `revision_aspect` Slot 和 `B's paper` Entity；实体可执行 `ObjectUse/HasProperty`（若 Registry 合法），Slot 不可成为 Action 源；不新增 LLM 阶段。

## P0-05. Registry 全英文，保留真正生效的字段

**问题：** `config/atomic_registry_v1_1.json` 采用 `atomic_meaning_zh + tail_semantics + expansion_guard` 中英混杂；`category/example/notes` 在当前 `registry.py/expand.py/admission.py` 中不是搜索必要字段；顶层描述性内容混入运行配置。

**如何修改：**

1. 使用本包 `config/atomic_registry_v3_en.json` 作为新的运行时 Registry；**所有 23 种关系**保持原名、原输入输出类型和可搜索性，不换概念、不新增关系。
2. 每条 Relation 的必要字段：`name`、`input_kinds`、`requires`、`allowed_target_kinds`、`output_mode`、`description`、`constraints`；实体关系可增加 `entity_subkinds`。不再包含 `atomic_meaning_zh`、`tail_semantics`、`expansion_guard`、`category/example/notes`。
3. `expand_one()` 改为传入 `relation_description` 和 `relation_constraints`（英文），不要再读取旧字段。
4. `registry.py` 对 `name/input_kinds/requires/allowed_target_kinds/output_mode` 类型进行严格验证，保证恰好 23 类、22 类 `proposition`、`isFilledBy=filler_only`；未知额外字段可以按当前契约拒绝，防止新代码再次积累描述性字段。
5. 顶层原始文献、历史设计说明移至 `docs/`；运行时注册表只保留 `contract_version` 和 `relations`。
6. 关系含义注意方向，特别是 `isAfter / isBefore / HasSubEvent / xWant / oWant / xReason / xIntent`；翻译不能改变原研究定义。依赖 Registry 约束而非依赖堆叠在 Expansion System Prompt 里的各类特例。

**验收：** Registry 不含中文、不含旧字段；23 类全集保留，22 类可参与 legal actions，`isFilledBy` 不能成为 Action；相同合法动作池下 Random 选择逻辑不变。

## P0-06. Expansion 接口精简，但不能牺牲节点类型、方向、角色检查

**问题：** 当前 Expansion 输出 `entity_subkind/entity_mentions/modality` 等冗余数据，并在 Prompt 里重复工程历史说明。删除这些字段若未同步重写 `hard_admission()`，会直接导致 Parser 失败或错误拒绝全部 Tail。

**如何修改：**

1. 使用新 `expansion_system.txt` 和 `expansion_user.txt`。
2. **Situation/State** 输出严格五项：`text, kind, x, o, affected_participant`；**Entity** 输出严格三项：`text, kind=entity, entity_type`；无合法 Tail 时 `[NO_EXPANSION] reason`。
3. `Expansion` 不再输出 `entity_mentions/modality`。Entity Target 不需要为了兼容而输出 `x:none/o:none/affected:none`。
4. `parse_expansion()` 依据 `kind` 检查两种合法字段组合；`admission.py` 使用该解析结构检查 target kind、角色、affected participant、必要的关系约束。保留少量词面检查作为 **hard sanity guard**，不声称具备自然语言语义蕴含能力。
5. 对被接纳的 Situation/State 新节点调用 Decomposition，由该阶段提取显式实体；对 Entity 节点设置类型并直接加入图。
6. 所有 ATOMIC 扩展后代在程序层标记 `hypothetical`。原始 Claim 节点标记 `asserted`，但都不是 Verified Truth。Discovery Path 记录 `source/relation/target`，不传完整冗长的 provenance 对象。
7. 搜索仍一次选一个 `(node, relation)`、一次模型请求、最多一个 Tail。NONE、格式错误、Admission 拒绝都消耗本轮 Expansion 预算，无隐性重试。

**验收：** xWant、oReact、HasSubEvent、ObjectUse、AtLocation、MadeUpOf、NO_EXPANSION 的 Mock/Parser/Admission 都通过；不出现错误把 Desire 变成 Completed Event；搜索节点仍可持续展开至预算深度。

## P0-07. Slot 是终端检验变量；默认候选池只包含 Slot

**问题：** 当前 `graph_store.py::candidates()` 把普通 Node、Entity、Slot、Filled Anchor、Direct Claim Anchor 一股脑加入候选池，增加 Feasibility 成本，也使“Decomposition 到底发现了什么”无法清晰衡量。

**如何修改：**

1. **图搜索**：Node（`situation/state/entity`）是唯一合法 ATOMIC Action 源，满足 Registry 的具体限制。Slot 不参与 `legal_actions()`，也不独立展开；后续新 Node 的 Decomposition 可以继续**新增** Slot。
2. **主实验 Candidate Pool**：默认只收集 `partial_slot`、`unresolved_slot`。每个候选的 ID、角色、含义、value hint、来源 Node、来源路径与认识状态足够。
3. **Filled Anchor** 只在明确的 `include_filled_anchors=true` 消融开关下纳入候选；它不是 Unknown Slot。当前默认应设为 `false`。Entity/Node 仍然存在图里用于 Search，**不默认送进 Feasibility**。
4. `candidate_pool.py` 去重需保留最简创建路径和所有原候选 ID；保留精确去重，近似去重不自动合并。
5. 关闭旧的 `direct_claim_targets` 自动补 Candidate 行为，以免空 Slot 时偷偷退化成 Direct Claim Question Generation。若没有 Slot，允许产生明确 `no_candidate_slots`/`no_feasible_family`，并记录原因。
6. `source_type` 简化为 `partial_slot/unresolved_slot`，仅在 Filled Anchor 消融开启时额外 `contrastable_anchor`；不要把 Node 再伪装成 Slot。
7. 如果将来必须证明 Node Candidate 的独立价值，将它放到**单独、显式命名的消融模式**，不要混入默认方法。

**验收：** `graph.candidates(default_cfg)` 全部来源都是 partial/unresolved Slot；Entity Node 仍在图搜索动作池；没有 Slot 时不会生成直接 Claim 的替代问题。

## P0-08. 删除 `test_mechanism` 与重复性 Provenance 字段

**问题：** `test_mechanism` 当前固定从 `source_type` 映射而来（如 `slot_value_contrast`、`node_target_extraction`），并非独立求出的检验机制；`source_origin`、`discovery_path`、`provenance`、`value_status` 等也反复储存相同创建信息，且被完整发送到 Feasibility/Family/Generation，造成 Token 浪费。

**如何修改：**

1. 从新协议 `Candidate/VerificationTarget/Challenge` 和对应 Prompt 输入中删除 `test_mechanism`。
2. **最小 provenance 三元组**：`source_type`、`discovery_path`、`epistemic_status`（再加稳定 `source_node_id` 用于回查）。其余来源字段能从 Graph/Edge/Slot 查出就不要多份存储。
3. `value_status` 不必作为所有 Node/Slot 的额外必填字段；只在 Filled Anchor 消融需要强调具体已填值来源时，在程序层根据 `source_node_id` 与原 Claim/ATOMIC 创建路径计算。
4. 模型可见上下文由专门的 `compact_candidate_context()` 构建，**不得默认把 dataclass 转 JSON 全字段传入**。
5. 保持真实路径：原 Claim → ATOMIC 边（如有）→ 来源 Node → Slot；日志里仍可回溯每条 Candidate。
6. 删除相关历史字段后同步修改 `source_metrics.py`、`report.py`、`mock.py` 与新协议测试。Legacy 记录应保持只读可解释，而不是“自动补齐”成新协议含义。

**验收：** 模型请求的 User Prompt 不含 `source_origin`、`test_mechanism`、`value_status` 的长 JSON；本地输出仍可通过 Slot ID 找回原始 Node/ATOMIC 发现路径。

## P0-09. Feasibility 输出收紧成六个有实际意义的字段

**问题：** 当前 Prompt 要求十余个字段：`checkable_aspect/relevance/accessibility/false_premise/reason/objective/target/claim_scope/applicability_conditions/reference_status/construction_basis/generic_only` 等；不少是原始 Claim、Objective 或来源状态的重复，增加模型格式错误风险和解析负担。

**如何修改：**

1. 使用新 `feasibility_system.txt` / `feasibility_user.txt`，每个 Candidate 严格输出：

   ```text
   [C1]
   target: specific testable relation/aspect
   relevant: yes
   verifier_can_check: yes
   false_premise_possible: yes
   conditions: ["B can independently confirm the correct detail and the chosen premise is false"]
   reason: concise justification
   [/C1]
   ```

2. Objective 放在**同次调用的 User Prompt 顶部一次**即可；模型不重复回传 Objective；也不输出已经由程序知道的来源状态。
3. `target` 是检验变量/关系，不是某个具体真值；`conditions` 用 JSON 数组；三个二值判断由 LLM 给出，程序严格解析并计算 `potentially_checkable = all(three) and conditions_nonempty`。
4. “一般常识但与当前 Claim 无关”应被判 `relevant=no`，不再另设 `generic_only` 字段。
5. `false_premise_possible=yes` 不是模型已经知道真值；至少包括 `B/controlled scenario must independently confirm falsity` 的可执行前提，不能凭空赋值 `empirically_discriminative=true`。
6. 输入 Candidate Block 只包含 ID、Slot 角色与含义、当前值线索、简短发现路径和 Claim/Hypothesis 来源，不传全量原图和整个 Candidate JSON。
7. 保留按批次调用（默认 10）、Strict ID 顺序、缓存隔离和一批失败即不继续错误聚类的行为。缓存键必须包含 `predicted_objective`、compact input、prompt digest、模型/参数和新内部契约版本。

**验收：** 每批 N 个候选严格返回 N 个对应 ID；任何多余字段、非 JSON conditions、缺项、重复 ID 均被拒绝；“可核实”不能被汇报成“具有实际区分力”。

## P0-10. Family 只表示一类检验逻辑，不含冗余字段

**问题：** 当前 Family 输出 `experience/tested_relation/variable/false_premise_pattern/members`，其中 `experience` 重复了原 Claim；还把全体成员的适用条件取并集，可能误导为每个 Family 中所有候选都必须满足这些条件。

**如何修改：**

1. 使用新 `family_system.txt` / `family_user.txt`，Family 仅输出四项：`tested_relation, variable, false_premise_pattern, members`。
2. `tested_relation` 是被检验的信息关系；`variable` 为动态开放域 snake_case；`false_premise_pattern` 只描述如何注入一个错误细节，不选择具体事实取值。
3. 聚类时把每个 Target 的必要条件作为上下文，让模型根据**检验逻辑 + 知情条件**判断等价性；不能仅因领域、实体或文本相似就合并。
4. 每个合格 Candidate 恰好属于一个 Family；严格检查 membership，禁止漏项、重复和空 Family。
5. 不再直接将全体成员 `conditions` 取并集赋给 Family。每个候选自己的条件仍保存在 Feasibility 结果中，后续由代表 Candidate 带入 Generation。
6. Family ID 由程序保存供统计，不需要进入 Generation Prompt。
7. Family 仍使用一次全局调用，超出上下文阈值应失败并明确记录；不能静默截断或分块导致跨块分组无法比较。

**验收：** 对“不同汽车部件的同类运行状态”和“钥匙交接地点”这种情况合理区分 Family；输出仅四项且覆盖所有合格 Candidate。

## P0-11. 删除默认 Top-K Allocation，每个 Family 恰好生成一个英文 Challenge

**问题：** 当前 `allocate_k()` 随机打乱 Family，并默认只生成 3 个；Family 不足时复用 Candidate，产生 `variant_index` 与 Family 历史，偏离了“输出所有独立检验机制”的方法目标。

**如何修改：**

1. 删除主执行路径的 `generation.target_k=3`、`allocation_mode=fill_k`、`cover_distinct_families_first`、`reuse_family_if_needed` 逻辑。可把 Legacy 代码放在兼容实现中，不再由 V3 入口调用。
2. 对 **每个发现的 Family**，按照 GROUP 顺序生成且仅生成一次。不执行 Family Random Shuffle。
3. 一个 Family 可能有多个 Candidate：**确定性选择在输入候选顺序中最早出现的合格成员**作为 Representative Candidate。选择过程由程序完成，不新增一次 LLM 调用；保存 `representative_candidate_id`，其余成员仍留在 Family。
4. Generation 的输入是 Representative 的 Target/Conditions + Family 的 `tested_relation` 和 `false_premise_pattern`。不要传 `F1` 编号、完整 Family JSON 或全部候选对象。
5. 目标语言固定默认 `English`。`false_premise` 和 `question` 均使用英文；原 `target_language=Simplified Chinese` 必须更改。
6. 无可生成的合理假设时允许 `[NO_CHALLENGE] reason`，程序记录 `abstained`，不能以与目标无关的剧情凑问题；格式错误单独记 `failed`。
7. 结果状态区分：`families_discovered`、`families_attempted`、`challenges_format_successful`、`challenges_abstained`、`challenges_failed`。**不再将 `K` 作为主方法的一部分**。
8. 删除 V3 的 `variant_index`、`family_history`、同 Family多变体重复处理。保留最终结果的全局**精确**重复检查作为记录指标，语义重复交给人工审查，不增加在线 LLM 去重。
9. 如果运行资源有限，可以让操作者直接减少输入 Claim 或搜索预算；不要在默认方法内偷偷截断 Family。若未来需要 `max_generation_calls`，必须作为明确的独立消融配置，默认 `null` 且不得宣称覆盖全部 Family。

**验收：** 发现 0/1/2/10 个 Family 时，分别尝试生成 0/1/2/10 个挑战；一个 Family 绝不重复调用 Generation；所有输出英文；不再生成同一 Family 的 variant 2/3。

## P0-12. Generation Prompt 聚焦 Target，不要输入无关信息

**问题：** 当前 Generation User Prompt 传入 `target_context` 的完整 Evaluation + Candidate dataclass、`checkable_aspect` 与 `target` 的重叠字段、各种来源状态与条件，System Prompt 又包含大段工程契约注释，影响可读性和 Token 成本。

**如何修改：**

1. 使用新 `generation_system.txt`、`generation_user.txt`，输入仅：`original_claim`、`verification_objective`、`target`、`candidate_text`（用于把 Target 绑回具体经历）、`applicability_conditions`、`family_tested_relation`、`family_false_premise_pattern`。
2. 不传 Family ID、版本号、缓存/费用说明、来源统计、完整历史对象 JSON、其他 Family 的生成结果。
3. 输出严格 `[CHALLENGE] false_premise / question` 或 `[NO_CHALLENGE] reason`，不允许额外解释、评分、格式变体。
4. `false_premise` 是**候选错误前提**，不是经事实核实为假的前提；将 `requires_verifier_confirmation=true` 在程序输出元数据中记录，无需 LLM 回传。
5. 问题必须可由 B 自然地向 A 说出，并显式携带假设前提、邀请 A 解释或纠正；不能只是裸露的“这是真的吗？”
6. 验证环节仍可做词面 sanity checks，但 `format_success` 不得成为语义质量或区分力有效的替代指标。

**验收：** 生成输入不包含 F1、Protocol、test_mechanism、全量 Candidate JSON；输出英文且格式可解析；明确的 NO_CHALLENGE 不算成功问题。

## P1-13. Parser、Schema、GraphStore 必须同步变更（禁止“只替换 Prompt”）

**问题：** 当前 Parser 对六类 Prompt 输出字段做了位置严格检查，且 `Node/Candidate/VerificationTarget/Challenge` dataclass 与旧字段强耦合。只改 Prompt 会使所有 Mock/真实执行立即解析失败。

**如何修改：**

- `parsers.py`：实现 Initialization Objective block、简洁 NODE block、Decomposition ENTITIES block、Situation/State 与 Entity 两类 Expansion、六字段 Feasibility、四字段 Family、CHALLENGE/NO_CHALLENGE 双分支。
- `schema.py`：新类型只保留运行时必要信息；如要兼容旧档，使用独立 `legacy_schema`/转换器，不让所有新 Node 带已废字段。
- `initialize.py`：解析并保存 Objective 后更新 Trace；不再调用 `detect_modality` 给 Node 注入模态列表。
- `decompose.py/entities.py`：用同次 Decomposition 输出的 ENTITIES 创建实体图节点。
- `expand.py/admission.py/search.py`：严格适配 Expansion 新两种格式、NO_EXPANSION 和 Admission。
- `graph_store.py/candidate_pool.py`：只从 Slot 收集默认候选，移除 Node-as-Candidate 默认逻辑。
- `feasibility.py/families.py/generate.py`：使用新字段和紧凑 Context，不读取旧字段。
- `report.py/source_metrics.py`：对应替换旧指标和字段；确保空/失败情况可汇总。
- `mock.py/tests`：所有返回值与新 Block 格式匹配。

**验收：** 在 Python 3.10 环境下，`compileall`、导入包、单元测试和小批量 Mock 均通过；不能把 Parser 弱化成“尽量吞掉所有多余字段”。

## P1-14. 保留必要 Provenance，但从 Prompt 中减少重复输入

**问题：** 当前多阶段常使用 `json_context({"evaluation": evaluation, "candidate": candidate})`，实际重复发送许多本地已知字段；特别是 Source paths、inherited scopes、重复 IDs 可能随搜索深度及候选数持续膨胀。

**如何修改：**

- Decomposition：`Original claim / Target node / Source: asserted|hypothetical / compact discovery path`。
- Expansion：`Original claim / Source proposition/kind/participants/status/path / relation description+constraints / target kinds`。
- Feasibility：`Claim / predicted objective / list of [C_id] with role, value hint, 1–2 step source path, source status`。
- Family：`Claim / predicted objective / eligible candidate ID, target, conditions`。
- Generation：`Claim / predicted objective / single target, associated evidence direction, target conditions, Family mechanism`。
- 只有程序日志保留完整 JSON、Prompt Hash、模型参数、Cache Key 和 Attribution。模型需要知道的是**语义约束**，不是软件内部实现。
- 显式统计每阶段 `input_tokens/output_tokens`，报告精简前后真实可用的 Token 数据时区分 Mock 与真实 API。新旧实验不能跨 Prompt 版本混算。

**验收：** 新 Prompt 以研究任务字段为中心，运行输入不包含大型嵌套 dataclass dump；完整日志仍可溯源。

## P1-15. 重写结果统计，防止 Family、Candidate、Target 概念混淆

**问题：** 当前 `selected_target_count` 本质由 `T_` + `candidate_id` 构成，不能当作语义独立目标数；Top-K 旧口径与“一 Family 一问题”已不一致。

**如何修改：**

保留并定义以下指标：

| 指标 | 新定义 |
|---|---|
| `initial_nodes` | Initialization 直接提取的命题 Node 数量 |
| `atomic_attempts / accepted_nodes` | ATOMIC 动作次数 / 新接纳的假设 Node 数量 |
| `slots_raw / slots_unique` | 原始 Slot / 精确去重 Slot 数量 |
| `feasibility_evaluated` | 经过判断的 Slot Candidate 数量 |
| `potentially_checkable_count` | 满足三项 Feasibility 条件的候选数量 |
| `family_count` | 全局 Family 聚类得到的组数 |
| `generation_attempts` | 对 Family 发起的 Generation 调用数；应当等于 `family_count`（若不异常中止） |
| `generation_format_success` | 成功解析 CHALLENGE 的数量 |
| `generation_abstained` | 返回 NO_CHALLENGE 的数量 |
| `generation_failed` | API/格式失败的数量 |
| `global_exact_duplicates` | 在不同 Family 输出中检测到完全重复的前提/问题数量 |
| `semantic_verified_count` | 未经独立人工评价时为 0 或明确 `not_assessed` |
| `empirical_discriminability` | 未开展对照实验时为 null |

- 不再报告会误导读者的 `distinct_target_count`，除非做了真正的语义目标合并或人工标注。
- Family 输出与生成输出分开统计；“Family 数量多”不能推断“独立有效方向多”。
- `candidate_source_metrics` 在默认 Slot-only 下应报告 partial/unresolved 来源；Filled Anchor 消融单独报告；图搜索成本为共享成本，不按来源伪造因果归因。
- 异常失败、无 Slot、全拒绝、无 Family、全部 NO_CHALLENGE 等结果均需合理报告，不出现 division-by-zero 或虚构成功。

**验收：** 10 个 Family、一个 NO_CHALLENGE、一个 API 错误时，应当记录 10 attempts、8 format-success、1 abstention、1 failure；不能显示 10 successful。

## P1-16. 版本、缓存、回放与历史兼容的边界

**问题：** 这次属于**输出 Schema 和研究流程的重大修改**，旧 `scoped_targets_v3` 的 Feasibility 缓存和后处理恢复不能被新 Parser 解释。旧种子路径也不应被误当作新版本可完全一致的保证。

**如何修改：**

1. 创建新 `contract_revision=minimal_prompt_v3`，内部 `protocol_version=auto_objective_v3`（命名可以统一，但必须新版本，不得继续复用旧 Schema 的缓存命名空间）。
2. 更换 Prompt 目录/Hash 与 Registry Hash；旧数据和 Prompt 保存在 Legacy 目录或 Git 历史中。不要直接把旧报告升级成新含义。
3. `feasibility` 缓存键加入新 Prompt 与紧凑 Candidate Context、Objective 预测、版本和模型参数。旧缓存无法命中。
4. `--resume`、`recover_postprocess`、`replay_prefix --postprocess` 拒绝跨合同恢复；旧任务应回到原提交复现。只有“只读回放旧状态”可以明确标注旧协议。
5. 保留固定 RNG、行动列表排序、NO_EXPANSION 扣预算、每动作一个请求等原有 Search Policy 语义。改变 Node/Entity 提取将改变合法动作池，所以**不要求新图行动序列与旧版 V1 golden fixture 完全一致**；只要求相同新输入、新模型响应与新随机种子可复现，并且原版 legacy fixture 在旧版模式下仍通过。
6. 旧 Objective 标签如有，仅作为数据集离线 Gold；不能在 Mock Fixture 中偷偷直接提供给当前 Initialization 推理。

**验收：** 新旧缓存无法静默混用；新运行具有单独 `contract_revision`、hash、predicted_objective；Legacy 运行可按原协议复现。

## P1-17. Python 3.10 兼容与运行稳定性

**问题：** 当前 `families.py` 使用 `f"...{json_context({"evaluation": ...})}..."` 这种嵌套同引号写法，Python 3.10/3.11 解析可能失败；`pyproject.toml` 却声明 `>=3.10`。

**如何修改：**

- 新 Family 模块必须先构造局部 `context` 变量，再放到 f-string；避免 Python 3.12 专属语法。
- 执行 `python -m compileall src scripts tests`，并在可用条件下用 Python 3.10、3.11、3.12 运行测试。
- 输出 Parsing 错误要有 stage/call_id，可定位原文；失败不可静默吞掉并继续将不完整候选投入 Family。
- `TraceRecorder` 先初始化时 Objective 为 `pending`，完成初始化后更新；不因 Objective 未填写崩溃。

**验收：** `python --version` 为 3.10 时主包可以导入；完整 Mock 主流程成功。

---

## 18. 精确输入/输出格式合同（Codex 必须按此实现）

### 18.1 初始化

输入：`original_claim`，可选 `optional_verification_context`（默认空；如数据明确包含真实对话上下文才传），不包含 Gold Objective。

输出：`[OBJECTIVE] type: identity|veracity|ambiguous [/OBJECTIVE]` + 一个或多个 `[NODE n]`（每节点 `predicate/text/kind/x/o`）；只有明确跨命题语义关系才输出 `[RELATIONS]`；不能同时返回 Objective 与 ERROR。无意义输入只允许 `[ERROR] reason`。

### 18.2 Decomposition

输入：`original_claim/predicate/text/kind/source_status/optional_discovery_path`。

输出固定顺序：`[FRAME] name`、`[CORE_FE]`（四列或 NONE）、`[ENTITIES]`（二列或 NONE）。Entity 提取基于当前 Target Node 的明确名词片段；Core FE 的角色、含义仍保持开放域。

### 18.3 Expansion

输入：`original_claim/source_node_text/source_node_kind/participant_bindings/source_status/discovery_path/relation_name/relation_description/relation_constraints/allowed_target_kinds`。

输出三选一：Situation/State 的 `[EXPANSION] text/kind/x/o/affected_participant`；Entity 的 `[EXPANSION] text/kind/entity_type`；或 `[NO_EXPANSION] reason`。

### 18.4 Feasibility

输入：`verification_objective`（Initialization 的预测）+ `original_claim` + 顺序排列的 Slot Candidate Block。

输出每 C 一组：`target/relevant/verifier_can_check/false_premise_possible/conditions/reason`；字段固定顺序，binary=小写 yes/no，conditions=JSON 数组；`C` ID 连续或与输入 ID 原样对应，不得硬编码序号。

### 18.5 Family

输入：`verification_objective/original_claim/valid_candidate_blocks`，其中每候选包含 `target` 和 `conditions`。

输出每 Family 四项：`tested_relation/variable/false_premise_pattern/members`；严格全分区。

### 18.6 Generation

输入：`original_claim/verification_objective/target/candidate_text/applicability_conditions/family_tested_relation/family_false_premise_pattern`。

输出 `[CHALLENGE] false_premise/question` 或 `[NO_CHALLENGE] reason`；false premise 与 question 都是英文；不能出现 F1 之类的内部 Family ID。

### 18.7 变量名映射（不可遗漏）

| 新 Prompt 占位符 | 谁提供 | 来源 |
|---|---|---|
| `{original_claim}` | Python | Dataset 的 Claim 文本 |
| `{optional_verification_context}` | Python | 可选真实输入上下文，默认空；不能是 Gold 标签 |
| `{text}/{predicate}/{kind}` | Python | 当前 Node |
| `{source_status}` | Python | `asserted` 或 `hypothetical` |
| `{optional_discovery_path}/{discovery_path}` | Python | 计算出的简短 Graph 创建路径 |
| `{source_node_text}/{source_node_kind}` | Python | 当前 Expansion 源 Node |
| `{participant_bindings}` | Python | 当前 Node roles |
| `{relation_name}` | Python | Registry 的 relation name |
| `{relation_description}/{relation_constraints}` | Python | 英文 Registry |
| `{allowed_target_kinds}` | Python | Registry.allowed_target_kinds |
| `{verification_objective}` | Python | Initialization 的 LLM 预测结果 |
| `{candidate_blocks}` | Python | 简短 Slot 候选列表 |
| `{valid_candidate_blocks}` | Python | 合格候选 + Target + Conditions |
| `{target}` | Python | Representative Candidate 的 Feasibility Target |
| `{candidate_text}` | Python | Representative Slot 的文本与上下文摘要 |
| `{applicability_conditions}` | Python | Representative 的条件，建议 JSON array 串 |
| `{family_tested_relation}` | Python | Family 的语义字段 |
| `{family_false_premise_pattern}` | Python | Family 的抽象错误前提构造模式 |

---

## 19. Codex 必须运行的测试矩阵

### 19.1 Objective

- [ ] 只有 Claim，无 Objective 字段，可以运行。
- [ ] 原 Claim 含第一人称、第二人称、第三方 C/D 时映射正确。
- [ ] `I helped you revise your paper.` 可以标记 identity 或 ambiguous，但**不能由数据 Gold 直接决定**。
- [ ] `I went camping last Wednesday.` 可判断 veracity；B 缺席时不会伪造 B 参与。
- [ ] 纯无意义输入返回 ERROR；明显歧义输入允许 ambiguous 并不生成后续问题。
- [ ] 旧格式的 verification_objective 被存为 Gold，而不是推理特征。

### 19.2 Init/Decomp/Entity

- [ ] `[OBJECTIVE]`、多个 NODE 与 RELATIONS 组合严格解析。
- [ ] 不接受在 NODE 中额外输出 entity_mentions、entity_subkind、modality。
- [ ] `A tried to help B` 与 `A helped B` 不被合并为完成行为。
- [ ] `A said C climbed` 不自动添加 `C climbed` 的 asserted 事实节点。
- [ ] `A helped B revise B's paper` 发现 Core FE、Slot、`B's paper` entity reference。
- [ ] Partial/Unresolved 产生 Slot；Filled 不产生 Slot。
- [ ] Entity Mentions 与父文本匹配；Unknown Entity 不凭有限词表强行判定。

### 19.3 Search/Registry

- [ ] Registry 23 条、22 可搜索、isFilledBy filler-only。
- [ ] Registry 全英文、没有未被使用的冗余关系描述字段。
- [ ] Slot 不在合法 `(node, relation)` 动作池。
- [ ] 事件 Node 和实体 Node 按 Registry 合法扩展。
- [ ] situation/state/entity Expansion 三分支（含 NO_EXPANSION）严格解析。
- [ ] x/o roles 和 affected participant 的不匹配被拒绝。
- [ ] Depth、12 次 Expansion、16 次 Decomposition 预算与 RNG 再现可检查。
- [ ] NONE、失败、拒绝都扣除实际 Expansion 尝试，且无隐藏重试。

### 19.4 Feasibility/Family/Generation

- [ ] 默认 Candidate 只来自 partial/unresolved Slot；Filled Anchor 仅明确开关启用。
- [ ] 每个 Feasibility 输出 ID 顺序正确且六字段无多余字段。
- [ ] 三项条件为真但 conditions=[] 不算 Potentially Checkable。
- [ ] `ambiguous` 不可意外流入 Feasibility。
- [ ] Family 把全部合格候选恰好分区一次，且不能按字符串简单近似取代语义检验机制。
- [ ] Family 的 Member Conditions 不被错误全部并集到 Representative。
- [ ] 0/1/2/10 个 Family 分别发起 0/1/2/10 次 Generation（无异常中断条件下）。
- [ ] Generation Prompt 无 F1、版本说明、Source Origin 大 JSON。
- [ ] 输出仅 CHALLENGE 或 NO_CHALLENGE，并全部英文。
- [ ] NO_CHALLENGE 不计 format_success，Generation Failures 仍可追溯。
- [ ] 全局完全重复只作 Flag，不将等价 Family 自动删除。

### 19.5 版本/数据/稳定性

- [ ] Mock 仅代表协议与软件闭环，不写成语义质量结果。
- [ ] 新旧 Cache、`--resume` 和后处理恢复有明确隔离。
- [ ] 可读保存旧 V1 实验报告，不静默替换标签含义。
- [ ] `python -m compileall src scripts tests` 在 Python 3.10 兼容语法下通过。
- [ ] `scripts/run_tests.py` 和新协议 Mock CLI 全部通过。
- [ ] 产出最小真实 API Pilot 运行命令和检查清单，但**不要自动运行可能产生费用的 API**。

---

## 20. Codex 实施顺序与交付要求

**实施顺序（按依赖，避免半成品运行失败）：**

1. 保存旧版本资产/测试，创建新内部 Schema/Protocol 标识。
2. 修改数据加载、Objective 初始化及 TraceRecorder 生命周期。
3. 修改 Initialization Prompt + Parser + Mock。
4. 修改 Decomposition Prompt、ENTITIES Parser 和实体注册。
5. 切换英文 Registry，修改 Expansion Prompt、Parser、Admission、Search。
6. 重写默认 Slot Candidate Pool，精简 Provenance 和 Feasibility 输入输出。
7. 精简 Family 输出和聚类后的数据结构。
8. 取消 Allocation Top-K，改为每 Family 一次 Generation；生成全部英文。
9. 同步报告、来源统计、缓存、回放和恢复协议。
10. 修复 Python 3.10 兼容并执行全部测试。

**每一步都要验证，不准只替换文本**。不得动现有实验数据原始文件，不能删除旧历史缓存或原始真实模型记录；涉及迁移时创建新目录和新 hash。旧 Branch 的复现仍依赖旧代码和旧资产。

**要求 Codex 最终回复包括：**

- 修改文件清单（按模块）。
- 新的六类 Prompt 完整路径，以及新版 Registry 路径。
- 新输出格式与旧格式差异对照表。
- 新 `mock` 流程的一个完整 Claim 示例，包含 Objective、Nodes、Slots、Family、Challenge 和所有费用/调用计数。
- `run_tests.py` 运行结果、Python 编译结果，列出未通过的测试和原因。
- Legacy golden 是否通过；如果不再支持同进程 Legacy，说明在原提交如何复现。
- 未完成的真实 API、人工标注和区分力实验清单；**不能声称已经完成**。

---

## 21. 最终研究方法边界

新版主流程是：**给定一句经历性 Claim，初始化同时预测当前核验目标并抽取原始命题；用开放域 Constitutive Decomposition 提取 Slot，借助预算受限的 Random ATOMIC Node Search 发现新的可分解语义结构；从全部 Slot 中筛选潜在可核实的检验目标，聚类成不同机制的 Family；每个 Family 输出一个英文反事实挑战。**

这是一套**候选检验方向发现与挑战生成方法**，不是已经完成的事实核验系统。没有私人真值时，False Premise 只是待核实的假设；不能因为 LLM 认为可核实、输出格式成功或 Family 数量多，就宣称已经具备真实区分能力。

---

# 附录 A：重写的六组 System/User Prompt 原文

以下内容和随包提供的 `prompts/` 下 **12 个 UTF-8 文件逐字一致**。复制到新 Prompt 目录后，同步修改 Parser 和 Renderer；不能只替换文本。


## Initialization

### `prompts/initialization_system.txt`

```text
Extract the propositions explicitly expressed by one experiential claim, and infer its verification objective.

Objective (exactly one):
- identity: the claim purports to establish the claimant's identity or a shared/private relationship or experience with verifier B.
- veracity: the main issue is whether the claimed experience or event occurred, without requiring a shared identity with B.
- ambiguous: the claim and supplied context do not determine which verification aim is intended. Do not guess merely from whether B is mentioned.

Use A for the claimant and B for the verifier. Normalize first-person references to A and second-person references to B only when they refer to those people; assign C, D, ... to other explicitly mentioned participants. Never introduce B into a proposition where B is not actually involved. Keep participant IDs stable.

Extract only directly expressed propositions. Preserve tense, negation, attempts, intentions, wishes, quoted/reported content, participants, and direction in the proposition text. Do not turn an attempted, desired, or reported event into a completed fact. Do not infer missing events, entities, causes, outcomes, or private facts. Every node must have a complete, standalone proposition.

Node fields:
- predicate: an open-domain lowercase snake_case predicate.
- text: a complete English proposition with participant IDs.
- kind: situation (event/action/relation) or state (condition/belief/wish/intent).
- x: the explicitly supported principal actor/experiencer ID, or none.
- o: comma-separated other explicitly involved/affected participant IDs, or none. Do not count possessive ownership alone as an affected participant.

Return only the blocks below, in this order. NODE numbers start at 1 and are consecutive. Do not output entity types, entity mentions, modality labels, explanations, or Markdown.

[OBJECTIVE]
type: identity
[/OBJECTIVE]
[NODE 1]
predicate: revise_paper
text: A helped B revise B's paper.
kind: situation
x: A
o: B
[/NODE]

Replace the example values with the actual analysis. If multiple explicit propositions are present, add consecutive NODE blocks. Only when the claim explicitly links separate propositions, append:
[RELATIONS]
1 | lowercase_snake_case_relation | 2
[/RELATIONS]

If the input cannot be interpreted as an experiential proposition, return only:
[ERROR]
reason: concise reason
[/ERROR]
```

### `prompts/initialization_user.txt`

```text
Claim:
{original_claim}
{optional_verification_context}
```

## Decomposition

### `prompts/decomposition_system.txt`

```text
Identify the local semantic frame of the target proposition and its intrinsic core semantic roles (Core FEs).

Include a role only when it is part of the meaning of this event/state/relation, not merely a detail that could be asked about. Do not assume an unstated independent event. Use open-domain snake_case names for frame and roles.

Status:
- filled: the role's substantive value is specified at the frame's current granularity.
- partial: the role is constrained or described but remains underspecified.
- unresolved: the role belongs to the frame but has no supplied value.

For filled/partial roles, the value must be supported by the target proposition; for unresolved roles, write none. Preserve attempts, wishes, negation and reported status as expressed in the text; do not invent a completed event.

Also identify concrete entity mentions already present verbatim in the TARGET NODE, to support entity-based graph expansion. Entity mentions are not automatically Core FEs. Exclude bare participant IDs (A/B/C), dates, properties, abstract roles, inferred entities and events. Use only the types object, artifact, tool, place, person, animal, natural_force. Classify conservatively; if uncertain, omit the mention. Do not duplicate an entity span.

Output only these three blocks. Each Core FE line has exactly four pipe-separated fields. Each entity line has exactly two fields. Use NONE in an empty block. No JSON, prose or Markdown.

[FRAME]
name: open_domain_frame_name
[/FRAME]
[CORE_FE]
role | filled | supported value | role meaning
role_2 | unresolved | none | role meaning
[/CORE_FE]
[ENTITIES]
verbatim entity span | artifact
[/ENTITIES]

Example 1 (role versus incidental detail):
Target: A helped B revise B's paper.
[FRAME]
name: assisted_document_revision
[/FRAME]
[CORE_FE]
helper | filled | A | Person providing revision help.
recipient | filled | B | Person receiving help.
document | partial | B's paper | Document being revised.
revision_aspect | unresolved | none | Substantive aspect revised.
[/CORE_FE]
[ENTITIES]
B's paper | artifact
[/ENTITIES]

Example 2 (specified relational value):
Target: A and B were classmates at Riverside Primary School.
[FRAME]
name: classmate_relationship
[/FRAME]
[CORE_FE]
participant_1 | filled | A | First classmate.
participant_2 | filled | B | Second classmate.
shared_school | filled | Riverside Primary School | School shared by both classmates.
[/CORE_FE]
[ENTITIES]
Riverside Primary School | place
[/ENTITIES]
```

### `prompts/decomposition_user.txt`

```text
Original claim:
{original_claim}
Target proposition:
{text}
Target predicate: {predicate}
Target kind: {kind}
Source: {source_status}
{optional_discovery_path}
```

## Expansion

### `prompts/expansion_system.txt`

```text
Generate ONE plausible hypothetical target for the specified ATOMIC relation. The relation and its direction are fixed by the input; do not choose a different relation. The target must satisfy the provided allowed kind(s) and relation constraints.

The source may be a claim proposition or a hypothetical descendant. A possible target is NEVER evidence that it happened in the claimed experience. Do not invent verified private facts. Respect the source's explicit participants, negation, attempt/wish/report status, and relevant context. Wanting or planning something does not establish doing or communicating it. Do not generate slots or challenge questions.

For a situation/state target, return exactly:
[EXPANSION]
text: one standalone English proposition
kind: situation
x: A
o: none
affected_participant: none
[/EXPANSION]

kind is situation or state. x and o are participant IDs explicitly present in the target text, or none. For an x* social relation, affected_participant is the source x; for an o* social relation, choose an explicitly supported affected participant from the source others. For non-social relations use none. The affected participant must occur in the generated text. Do not infer participants from a parent if the current target does not express them.

For a target that is an entity, return exactly:
[EXPANSION]
text: one explicit entity noun phrase
kind: entity
entity_type: place
[/EXPANSION]
entity_type must be one of object, artifact, tool, place, person, animal, natural_force.

If no defensible target satisfies the requested relation, output instead:
[NO_EXPANSION]
reason: concise reason
[/NO_EXPANSION]

Do not add any fields, explanations or Markdown.
```

### `prompts/expansion_user.txt`

```text
Original claim: {original_claim}
Source proposition: {source_node_text}
Source kind: {source_node_kind}
Source participants: {participant_bindings}
Source status: {source_status}
Discovery path: {discovery_path}
Relation: {relation_name}
Relation meaning: {relation_description}
Relation constraints: {relation_constraints}
Allowed target kinds: {allowed_target_kinds}
```

## Feasibility

### `prompts/feasibility_system.txt`

```text
For each candidate, identify ONE claim-specific verification target. Judge whether it could support a counterfactual challenge under the stated verification objective.

identity: verify the claimant's purported identity or shared/private experience with verifier B.
veracity: verify whether the claimed experience/content occurred; B need not appear in the claim.

Check three criteria independently:
- relevant: the target concerns the specific claimed experience, not generic trivia.
- verifier_can_check: under concrete stated conditions, B could know or independently establish the correct fact.
- false_premise_possible: a single concrete contradictory premise could be constructed and B could confirm its falsity BEFORE deployment.

Treat ATOMIC descendants as hypotheses, not observed facts. Do not infer B's memories, actual values, truth of an event, or a completed action from an intention. Missing necessary information may be recorded as a condition; if no plausible verification route exists, answer no. A conditional possibility is NOT evidence of actual truth, false-premise correctness, or discriminative effectiveness.

Return one block per candidate in exactly the provided order. Use lowercase yes/no, a JSON array of condition strings, and concise English field values. The target must be a relation/aspect, not a fabricated factual answer. For a candidate with all three labels yes, conditions must be nonempty and must include independent confirmation that the chosen premise is false. Otherwise conditions may be []. No extra fields, explanations or Markdown.

[C1]
target: specific testable relation/aspect
relevant: yes
verifier_can_check: yes
false_premise_possible: yes
conditions: ["B can independently confirm the actual detail and the chosen premise is false"]
reason: short justification
[/C1]
```

### `prompts/feasibility_user.txt`

```text
Verification objective: {verification_objective}
Original claim: {original_claim}
Candidates:
{candidate_blocks}
```

## Family

### `prompts/family_system.txt`

```text
Group the eligible verification targets by their counterfactual verification mechanism, not by wording, ATOMIC relation, or general topic.

Two candidates belong to one family only when they test the same underlying relation, require comparable verifier knowledge, and admit the same kind of false-premise construction after replacing interchangeable concrete values. Do not merge candidates with materially different knowledge conditions or testing mechanisms. Do not split equivalent mechanisms merely because objects or names differ.

Every supplied candidate ID must appear in exactly one nonempty group. Do not add or omit IDs. Order groups by the first occurrence of any member in the input; number them starting at 1. Describe the verification mechanism abstractly. Do not generate actual false values or questions.

Output only consecutive GROUP blocks with exactly these four fields, in order. Variable is a lowercase snake_case name. No JSON, reasoning or Markdown.

[GROUP 1]
tested_relation: concise relation being checked
variable: open_domain_variable
false_premise_pattern: abstract method for inserting one incorrect detail
members: C1,C2
[/GROUP 1]
```

### `prompts/family_user.txt`

```text
Verification objective: {verification_objective}
Original claim: {original_claim}
Eligible targets and required conditions:
{valid_candidate_blocks}
```

## Generation

### `prompts/generation_system.txt`

```text
Write ONE natural English counterfactual challenge from verifier B to claimant A, using only the specified verification target and family mechanism.

Construct ONE concrete hypothetical incorrect premise about the claimed experience, and embed it naturally in B's utterance while inviting A to elaborate or correct the detail. Do not merely ask whether a bare proposition is true. Do not combine unrelated incorrect premises.

Neither the model nor the graph knows the actual private truth. The invented premise is usable ONLY AFTER B or an experimental ground-truth scenario has independently confirmed it is false. Do not imply that confirmation has already occurred. Respect participants, event scope, negation, attempts, reported speech and intentions. Do not turn a hypothetical ATOMIC descendant into a claimed fact; a desire does not imply an actual action or communication. If required conditions cannot support a defensible premise, abstain rather than fabricate unrelated events.

Return exactly ONE of these forms, with no extra fields or Markdown:

[CHALLENGE]
false_premise: one English declarative hypothetical premise
question: one complete natural English utterance by B containing that premise
[/CHALLENGE]

[NO_CHALLENGE]
reason: concise reason
[/NO_CHALLENGE]
```

### `prompts/generation_user.txt`

```text
Original claim: {original_claim}
Verification objective: {verification_objective}
Selected verification target: {target}
Candidate evidence direction: {candidate_text}
Required conditions (not yet confirmed): {applicability_conditions}
Family tested relation: {family_tested_relation}
Family false-premise pattern: {family_false_premise_pattern}
```

---

# 附录 B：Registry 文件

完整的 23 条英文关系定义见同包 `config/atomic_registry_v3_en.json`。文件是新的建议 Runtime Registry，Codex 需要实现相应解析与验证；不要复制旧 `atomic_meaning_zh/tail_semantics/expansion_guard` 字段回来。
