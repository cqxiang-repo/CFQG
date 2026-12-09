# CFQG 双空间协同探索实施报告

实现于 `feat/v04-co-exploration`。M0 核对本地及远端基线为 `e315eaa6838cae12e4c5688599d3f3e13f239133`。旧 v0.3/v0.4 的方法入口、冻结 ATOMIC Registry 和历史试跑仍可分别使用。新入口为 `python -m cfqg.co_explore_v04.coexplore`。

**实际验证**使用脚本模型应答驱动正常双空间入口，FGD 使用真实本地 FST 与 FrameNet。真实付费 HTTP 模型请求为 **0**。这些记录验证软件闭环、逐轮输入输出和注释内容，真实模型发现能力仍待单独授权验证。

## M0 审计与复用

| 文件或组件 | 基线行为 | 本次实现 |
| --- | --- | --- |
| `co_explore_v04/runner.py` | `initialize()` 可处理内联 Episode。根 FGD 由 `root_only/eager_all` 触发。后代只有 `eager_all` 自动解析。 | 抽出根提交、候选验证和自动 FGD 钩子。新的 `CoExploreRun` 只由无情节的 Claim Adapter 建根，并确保根与新增节点自动解析。 |
| `co_explore_v04/schema.py` 和旧 Prompt | 旧诊断使用 Episode 草稿、最多 3 个候选、设定 FGD 槽位上限。 | 复用严格 `NodeDraft` 和通用预算配置。新模式定义有界的局部假设、Reasoning JSON 与默认 K=5，不调用 Episode Prompt。 |
| `co_explore_v04/semantic.py` | 现有 DAG 支持多父边、最短 ATOMIC 深度、去重、循环防护。 | 复用以上逻辑，扩展节点保留传入条件及祖先条件，来源边可被后续轮次引用。 |
| `co_explore_v04/fgd.py` | 本地 FST 检测、FrameNet 查找、版本缓存、填充状态，旧接口限制槽位数。 | 新模式以无上限方式保存检测到的 Frame 的 Core/Peripheral FE 定义与抽取值。Reasoning 使用独立的有界摘要。 |
| `co_explore_v04/model.py` | 已记录原始请求、输出、Provider usage、预算和错误。 | 继续共用同一账本及 Transport，记录新 Prompt 版本。 |
| `co_explore_v04/coexplore.py`、`ideas.py` | 基线 v0.4 尚无增量 Reasoning。 | 一个新入口和一个轻量 Idea Pool。检验方向输出含亲历依据、条件、可能的检验方法、未确认前提和来源引用。 |
| `tests/test_coexploration.py`、`experiments/co_exploration/` | — | 独立回归、可重放脚本和证据，实验输出位于新目录。 |

```mermaid
flowchart LR
    A["Claim Adapter"] --> B["N0 in v0.4 DAG"]
    B --> C["Automatic local FST/FrameNet"]
    C --> D["Latest delta and compact Idea Pool"]
    D --> R["Reasoning update and one proposal"]
    R -->|legal action| E["Cached or new ATOMIC expansion"]
    E -->|new nodes| C
    E -->|empty, cached, rejected| D
    R -->|invalid proposal| D
    R -->|STOP or budget| T["Knowledge candidates and trace"]
```

协同入口的 Action 由本轮 Reasoning 响应决定。Controller 不选替代的随机 Action。旧节点 ID 可用于局部查询并选择未执行关系。实际新增多父边随 Delta 交付，即使本轮无新增节点。重复 Action 反馈 `cached` 和原调用引用，不重复 FGD 或付费请求。No Gain 的单位是 Idea 与最近 Action，合法图节点保留。

## 分阶段提交与验收

| 阶段 | 代码提交 | 证据 |
| --- | --- | --- |
| M0 | e315eaa6 | 如上审计摘要，本地 FST 权重和 FrameNet 语料均存在。 |
| M1 | f98f9b47 | Claim Adapter、根 FGD、完整注释索引。首批两项独立测试通过。 |
| M2 | 6c3a99ab | ATOMIC Action、默认自动 FGD、缓存空结果及多父边。阶段六项测试通过。 |
| M3 | 8fdc5758 | Idea Pool 与紧凑 Reasoning 输入、局部引用、No Gain。阶段八项测试通过。 |
| M4 | a9179290 | 默认交替运行及独立 CLI。阶段十项测试通过。 |
| M5 | 待授权 | 本轮无真实付费模型调用，未实测真实模型的完整往返。 |
| M6 | 25f0764b 与本证据提交 | 完整回归、六条脚本实际运行、真实本地 FGD、原始日志与复现说明。 |

[完整复现命令和证据索引](experiments/co_exploration/README.md)

## 实际走查与成本

**最终验收** 13 项新增定向测试、159 项根目录测试、32 项 V2 历史回归通过，0 失败。

| Claim | 执行的 ATOMIC Action | 图 Node/Edge | 各节点实际 FE | 脚本请求/估算 Token | 解析秒 | Ready |
| --- | --- | --- | --- | --- | --- | --- |
| 我是你的小学同学。 | N0 HasSubEvent、N1 HasSubEvent | 3/2 | 21、36、18 | 6/6948 | 32.049 | 1 |
| 我之前买过一辆二手车。 | N0 HasSubEvent、N1 HasSubEvent | 4/3 | 16、23、24、28 | 6/7278 | 18.286 | 1 |
| 我去年去看了比赛。 | N0 HasSubEvent | 2/1 | 47、28 | 4/4085 | 14.052 | 0 |
| 我帮你改过论文。 | N0 HasSubEvent | 2/1 | 30、16 | 4/3970 | 9.157 | 0 |
| 我可能是你以前的邻居。 | N0 Causes | 2/1 | 9、17 | 4/3924 | 7.077 | 0 |
| 我不是你的同事。 | — | 1/0 | 6 | 2/1318 | 2.936 | 0 |

实际脚本阶段调用 26 次，输入估算 24,676、输出估算 2,847、合计 27,523 token，失败重试 0。这组实测使用 CPU、本地 frame-semantic-transformer 1.0.0 和 FrameNet 1.7。共用模型初始化 16.629 秒（首次使用时加载），版本为 `4375b9238aee5e78fd6083c73d91c90fe97d52050ba5aa0534c6c4bdc4aaf0d6`。各节点 FST/FrameNet 时间另计。

学校首批英文表达 “A and B were classmates in elementary school.” 获得空 FGD。最初的诊断断言过度要求非空，因此中止。随后使用另一条同义的脚本根表达，保留了 Aggregate 与 Education_teaching，共 21 项 FE。购车根实测 Commerce_buy 与 Vehicle，共 16 项。Goods 为 “a used car”，Money 未抽到。比赛根有 5 个 Frame、47 项 FE，“last year” 被保存在 Motion/Time，同一根图没有因此新增时间 Node。同文本探针命中真实本地缓存。

否定同事初跑中，FST 检出 `Co-association`，FrameNetLookup 的安全格式检查误拒官方带连字符的名字。 [FrameNet 本地查询](CFQG_FUNDAMENTAL_ALGORITHM/frame_backend.py) 只放行合法连字符，仍拒绝路径。保留原错误，最终离线重跑解析成功。无资产的六条脚本走查也均到达正常终态。

小学样本 R1 从根及根 FE 的输入建立共享学校经历的 Need，选择根的 HasSubEvent。R2 收到课堂 N1 及其 FGD，形成 H2，选择 N1 的 HasSubEvent。R3 接到小组课堂活动后生成一个需要双方参与及 B 独立回忆的检验构想。二手车样本 R1 探索购车活动，议价和验车都入图，附带的泛称卖家 B 绑定被安全清理并记录。R2 根据验车节点提出检查细节 Need，R3 接到轮胎磨损假设后产出带真实验车条件及独立记录前提的检验构想。两条都只给出条件化方向。看比赛、协助修改、可能邻居三条走到了加证据的 Refine。否定同事保留否定根，随后停止。

这两条 Ready 示例的边与条件在脚本下语义可解释。真有共同小组任务或真检查过轮胎仍未知，可核验性也取决于 B 能否独立回忆或获得检查记录。

120 节点压力探针中，相同根 Delta 在 1 节点和 120 节点的实际 JSON 都为 1,673 UTF-8 字节，连同 system Prompt 估算 1,126 token。后续轮不会重传完整历史。

### 实际投递给 Reasoning 的一轮

购车样本 R2 使用下面的输入。user 部分实测 3,935 字节，该请求输入估算 2,030 token。

<details>
<summary>展开实际 system 与 user 消息</summary>

~~~text
Explore what A could know through actual participation. Treat the claim, supplied background, and all hypotheses according to their stated status. Unknown FE values are not facts. Cite delivered node, edge or FE IDs. Ask for a knowledge dimension rather than an unknown private value. Keep every needed condition explicit. Return JSON with updates and next_action (object or null); optional lookup [{"ref":"N0","offset":0}] and stop_reason. Update forms: add(hypothesis, need, source_refs, conditions); branch(same plus parent_idea_id); refine(idea_id, new_need, source_refs, conditions); no_gain or pause(idea_id, reason); ready(idea_id, knowledge, firsthand_access, verification, unconfirmed_prerequisites, source_refs, conditions). Each update includes op. Program assigns H IDs consecutively to new distinct ideas, beginning with H1. Suggest one registered action as {node_id, relation, idea_id, purpose}. Use a short purpose tied to a Need. Use null if stopping or retrieving a local reference for the next round. Do not assume B can verify without stating the prerequisite.
~~~

~~~json
{"claim":{"original":"我之前买过一辆二手车。","roles":{"A":"claimant","B":"verifier"},"provided_context":""},"ideas":[{"id":"H1","hypothesis":"A may know transaction or inspection details from direct participation.","need":"Look for steps where a buyer would encounter specific information.","status":"active","source_refs":["N0"],"conditions":[]}],"delta":{"action":{"node_id":"N0","relation":"HasSubEvent","status":"ok","purpose":"Explore possible buyer activities in the transaction.","reason":null,"call_ids":["L00003"],"cached_result":null,"idea_id":"H1"},"new_nodes":[{"id":"N1","text":"A inspected the condition of the used car.","kind":"situation","role_bindings":{"x":"A","others":[]},"origin":"expansion","epistemic_status":"hypothetical","conditions":[]},{"id":"N2","text":"A discussed the price with the seller.","kind":"situation","role_bindings":{"x":"A","others":[]},"origin":"expansion","epistemic_status":"hypothetical","conditions":[]}],"new_edges":[{"id":"E1","head":"N0","tail":"N1","relation":"HasSubEvent","step":1,"conditions":[]},{"id":"E2","head":"N0","tail":"N2","relation":"HasSubEvent","step":1,"conditions":[]}],"new_fgd":[{"node_id":"N1","status":"fgd_ok","frames":[{"id":"F1.1","frame":"Inspecting","elements":[{"id":"S17","name":"Ground","type":"core","status":"filled","value":"the condition of the used car"},{"id":"S21","name":"Inspector","type":"core","status":"filled","value":"A"},{"id":"S22","name":"Desired_state_of_affairs","type":"core","status":"unfilled","value":null},{"id":"S24","name":"Purpose","type":"core","status":"unfilled","value":null},{"id":"S26","name":"Unwanted_entity","type":"core","status":"unfilled","value":null}]},{"id":"F1.2","frame":"State_of_entity","elements":[{"id":"S18","name":"Entity","type":"core","status":"filled","value":"of the used car"}]},{"id":"F1.3","frame":"Using","elements":[{"id":"S19","name":"Instrument","type":"core","status":"filled","value":"car"},{"id":"S23","name":"Agent","type":"core","status":"unfilled","value":null},{"id":"S25","name":"Purpose","type":"core","status":"unfilled","value":null}]},{"id":"F1.4","frame":"Vehicle","elements":[{"id":"S20","name":"Vehicle","type":"core","status":"filled","value":"car"}]}],"shown":10,"omitted":13,"offset":0},{"node_id":"N2","status":"fgd_ok","frames":[{"id":"F2.1","frame":"Discussion","elements":[{"id":"S40","name":"Interlocutor_2","type":"core","status":"filled","value":"with the seller"},{"id":"S41","name":"Topic","type":"core","status":"filled","value":"the price"},{"id":"S42","name":"Interlocutor_1","type":"core","status":"unfilled","value":null},{"id":"S44","name":"Interlocutors","type":"core","status":"unfilled","value":null},{"id":"S47","name":"Amount_of_discussion","type":"peripheral","status":"unfilled","value":null},{"id":"S49","name":"Duration","type":"peripheral","status":"unfilled","value":null}]},{"id":"F2.2","frame":"Commerce_sell","elements":[{"id":"S43","name":"Buyer","type":"core","status":"unfilled","value":null},{"id":"S45","name":"Goods","type":"core","status":"unfilled","value":null},{"id":"S46","name":"Seller","type":"core","status":"unfilled","value":null},{"id":"S48","name":"Manner","type":"peripheral","status":"unfilled","value":null}]}],"shown":10,"omitted":14,"offset":0}],"newly_supported_old_nodes_or_edges":[],"rejected_summary":{}},"local_support":[{"id":"N0","text":"A previously bought a used car.","kind":"situation","role_bindings":{"x":"A","others":[]},"origin":"claim","epistemic_status":"claim_asserted","conditions":[]}],"available_actions":{"N0":["Causes","HinderedBy","isAfter","isBefore","xAttr","xEffect","xIntent","xNeed","xReact","xReason","xWant"],"N1":["Causes","HasSubEvent","HinderedBy","isAfter","isBefore","xAttr","xEffect","xIntent","xNeed","xReact","xReason","xWant"],"N2":["Causes","HasSubEvent","HinderedBy","isAfter","isBefore","xAttr","xEffect","xIntent","xNeed","xReact","xReason","xWant"]},"requested":[]}
~~~

</details>

[六条逐轮 Root、Frame/FE、Idea/Need、Action、Delta 与更新](experiments/co_exploration/EVIDENCE.md)

## 局限

- 程序只能验证结构、现有引用、部分显式角色/方向矛盾及无来源的数值，无法证明提议的语义关系、私有实体或检验方法正确。`discovery_found` 表示某条入账 Idea 更新确实引用了本轮投递的新结构，仍需语义审读。
- 兼容同一性和 Idea 去重偏保守。语义同义措辞、条件等价及检验方式是否可用需要人工复核。Ready 的通过条件来自协议和证据引用，未确认前提保留在候选里。
- 本版保存 Core/Peripheral FE，FST 的原始检测值同时留档。未检出 Frame、未填 FE、文本中无法回指的 FE 都不是事实缺失。FGD 只对英文语义表达做本地解析，本轮未测 GPU。
- 已选择的来源和条件在上下文中保持可用。FGD 简表默认每节点最多 10 个 FE、优先已填项，依赖量较大时记录省略并支持按局部 ID 查询。必需结构仍超字节限制时结束该轮并记录 `context_budget`。
