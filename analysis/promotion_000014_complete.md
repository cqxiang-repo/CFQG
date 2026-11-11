# 获奖后晋升：完整真实运行图

Mermaid代码保留本次实际产生的14个节点、52项Core FE、18个Slot、31个候选及各项判断、16个Family及成员、全部35次模型调用与3条最终输出。英文原始语义、Aspect和判断理由保留；中文用于解释。虚线表示来源/交叉引用，实线表示处理或归属，粗线表示本次选中的任务。

该图严格复述实际轨迹，包括第9步分解失败及模型的原始判断；不将其中的推断或生成前提自动认定为现实事实。

```mermaid
%%{init: {"theme": "base", "htmlLabels": true, "fontFamily": "Microsoft YaHei, Arial, sans-serif", "flowchart": {"useMaxWidth": false, "curve": "linear", "nodeSpacing": 24, "rankSpacing": 40}, "maxTextSize": 200000, "maxEdges": 2000}}%%
flowchart TB
  %% 完整真实轨迹：14 Node / 52 Core FE / 18 Slot / 31 Candidate / 16 Family / 35 LLM calls
  %% 实线：处理顺序或归属；虚线：语义来源/交叉引用；粗线：本次选中的三条生成任务
  subgraph CONTEXT["00｜原始输入、角色、边界与本次配置"]
    direction TB
  CLAIM["<b>ROCStories-train-story_000014</b><br/>You promoted me after I won awards for transcribing data quickly.<br/>A 因快速转录数据获奖后，B 提拔了 A。<br/>只把 Claim 作为初始化 user<br/>输入，不传故事正文、真实职位、核验答案或私人事实。"]:::input
  IDENTITIES["<b>A/B 与输入地位</b><br/>A=Claim 说话者、获奖者、被晋升者<br/>B=听取 Claim 的验证者、被声称曾提拔 A 的人<br/>Claim 是 A<br/>的声称；扩展是探索假设；生成前提拟在受控测试中设为错误。"]:::note
  PARAMS["<b>本次执行参数</b><br/>模型：qwen3.7-flash-2026-07-15；enable_thinking=false；超时180秒；无自动重试<br/>原始批次：48条中以 sampling_seed=42<br/>抽3条；这里完整展示其中第2条<br/>本 Claim 的搜索/分配 seed=4755914447064256806<br/>B=12次扩展；D=2；targets_per_expansion=1；每个动作最多尝试1次<br/>分解最多16次（含初始与失败），每节点最多1次；目标语言=Simplif<br/>ied Chinese；K=3"]:::note
  LEGEND["<b>图例与计数口径</b><br/>蓝色：LLM 调用；灰色：程序；青色：语义节点；米色：Core<br/>FE；橙色：Slot<br/>绿色：模型判定可行；红色：未通过或解析失败；紫色：Family；深绿粗线<br/>：选中任务<br/>R=经历相关性；A=亲历者可知性；F=错误前提可构造性；valid由程序<br/>计算 R且A且F<br/>所有52项Core FE、18个Slot、31个候选及Aspect/判断<br/>理由、16个Family及成员、35次调用均展开"]:::note
  CLAIM -.-> IDENTITIES
  PARAMS -.-> CLAIM
  end
  subgraph INITIAL["01｜M1 初始化 + M2 初始分解：调用 L00001—L00003"]
    direction TB
  CALL_L00001["<b>LLM L00001 / initialization</b><br/>temperature=0.2 / max_tokens=2500<br/>实际响应 1.19s / input=1231 / output=98<br/>HTTP 响应成功；解析结果由后续节点表示"]:::llm
  CLAIM --> CALL_L00001
  NODE_N1["<b>N1 / A 因快速转录数据获奖</b><br/>A won awards for transcribing data quickly.<br/>kind=situation / predicate=win_awards<br/>ATOMIC depth=0 / created_step=0<br/>roles: x=A; others=none<br/>地位：A 的原始声称"]:::semantic
  NODE_N2["<b>N2 / A 获奖后，B 提拔 A</b><br/>B promoted A after A won awards for transcribing data quickly.<br/>kind=situation / predicate=promote<br/>ATOMIC depth=0 / created_step=0<br/>roles: x=B; others=A<br/>地位：A 的原始声称"]:::semantic
  CALL_L00001 --> NODE_N1
  CALL_L00001 --> NODE_N2
  NODE_N1 -.->|"initial_structural: before；仅记录明示先后"| NODE_N2
  INITIAL_ENTITY["<b>初始实体登记：本地程序</b><br/>以明确文本跨度和 FE value 为依据；跳过 A/B<br/>单独指代、抽象属性、时间或不确定短语<br/>本条实际未登记额外 Entity；初始两个节点均为 situation"]:::process
  NODE_N1 -.-> INITIAL_ENTITY
  NODE_N2 -.-> INITIAL_ENTITY
  CALL_L00002["<b>LLM L00002 / decomposition</b><br/>temperature=0.2 / max_tokens=2500<br/>实际响应 1.31s / input=1522 / output=75<br/>HTTP 响应成功；解析结果由后续节点表示"]:::llm
  NODE_N1 -->|"针对该节点进行分解"| CALL_L00002
  FRAME_N1["<b>N1 的动态 Frame</b><br/>award_recognition<br/>Core FE=3 项；逐项保存 role/status/value/meaning"]:::frame
  CALL_L00002 --> FRAME_N1
  FE_N1_01["<b>N1 / Core FE / recipient</b><br/>status=filled<br/>value=A<br/>meaning=The person receiving the awards.<br/>filled：保留信息，不建立 Slot"]:::filled
  FRAME_N1 --> FE_N1_01
  FE_N1_02["<b>N1 / Core FE / award_type</b><br/>status=partial<br/>value=awards<br/>meaning=The general category of recognition received.<br/>partial/unresolved：建立<br/>Slot，不提前抽取具体错误值"]:::slotfe
  FRAME_N1 --> FE_N1_02
  SLOT_S1["<b>S1 / 具体奖项种类</b><br/>source=N1 / role=award_type<br/>status=partial / value_hint=awards<br/>The general category of recognition received.<br/>created_step=0；挂靠来源节点，不增加 ATOMIC 深度"]:::slot
  FE_N1_02 -->|"生成待补语义位置"| SLOT_S1
  FE_N1_03["<b>N1 / Core FE / reason_for_award</b><br/>status=filled<br/>value=transcribing data quickly<br/>meaning=The specific achievement or performance that led to the<br/>awards.<br/>filled：保留信息，不建立 Slot"]:::filled
  FRAME_N1 --> FE_N1_03
  DECOMP_DONE_N1["<b>N1：分解完成并登记 Slot</b><br/>新增：S1<br/>本地核对 FE 值和显式实体；本例没有新增 Entity 节点"]:::process
  FRAME_N1 -->|"本次所有 FE/Slot 处理完成后"| DECOMP_DONE_N1
  INITIAL_ENTITY --> CALL_L00002
  CALL_L00003["<b>LLM L00003 / decomposition</b><br/>temperature=0.2 / max_tokens=2500<br/>实际响应 1.26s / input=1528 / output=110<br/>HTTP 响应成功；解析结果由后续节点表示"]:::llm
  NODE_N2 -->|"针对该节点进行分解"| CALL_L00003
  FRAME_N2["<b>N2 的动态 Frame</b><br/>promotion<br/>Core FE=5 项；逐项保存 role/status/value/meaning"]:::frame
  CALL_L00003 --> FRAME_N2
  FE_N2_01["<b>N2 / Core FE / promoter</b><br/>status=filled<br/>value=B<br/>meaning=The person granting the promotion.<br/>filled：保留信息，不建立 Slot"]:::filled
  FRAME_N2 --> FE_N2_01
  FE_N2_02["<b>N2 / Core FE / promoted_person</b><br/>status=filled<br/>value=A<br/>meaning=The person receiving the promotion.<br/>filled：保留信息，不建立 Slot"]:::filled
  FRAME_N2 --> FE_N2_02
  FE_N2_03["<b>N2 / Core FE / promotion_reason</b><br/>status=partial<br/>value=after A won awards for transcribing data quickly<br/>meaning=The circumstance or justification for the promotion.<br/>partial/unresolved：建立<br/>Slot，不提前抽取具体错误值"]:::slotfe
  FRAME_N2 --> FE_N2_03
  SLOT_S2["<b>S2 / 晋升背景或理由</b><br/>source=N2 / role=promotion_reason<br/>status=partial / value_hint=after A won awards for transcribing data<br/>quickly<br/>The circumstance or justification for the promotion.<br/>created_step=0；挂靠来源节点，不增加 ATOMIC 深度"]:::slot
  FE_N2_03 -->|"生成待补语义位置"| SLOT_S2
  FE_N2_04["<b>N2 / Core FE / new_position</b><br/>status=unresolved<br/>value=none<br/>meaning=The specific position or rank granted to A.<br/>partial/unresolved：建立<br/>Slot，不提前抽取具体错误值"]:::slotfe
  FRAME_N2 --> FE_N2_04
  SLOT_S3["<b>S3 / 晋升后的职位</b><br/>source=N2 / role=new_position<br/>status=unresolved / value_hint=none<br/>The specific position or rank granted to A.<br/>created_step=0；挂靠来源节点，不增加 ATOMIC 深度"]:::slot
  FE_N2_04 -->|"生成待补语义位置"| SLOT_S3
  FE_N2_05["<b>N2 / Core FE / previous_position</b><br/>status=unresolved<br/>value=none<br/>meaning=The position or rank held by A before the promotion.<br/>partial/unresolved：建立<br/>Slot，不提前抽取具体错误值"]:::slotfe
  FRAME_N2 --> FE_N2_05
  SLOT_S4["<b>S4 / 晋升前的职位</b><br/>source=N2 / role=previous_position<br/>status=unresolved / value_hint=none<br/>The position or rank held by A before the promotion.<br/>created_step=0；挂靠来源节点，不增加 ATOMIC 深度"]:::slot
  FE_N2_05 -->|"生成待补语义位置"| SLOT_S4
  DECOMP_DONE_N2["<b>N2：分解完成并登记 Slot</b><br/>新增：S2, S3, S4<br/>本地核对 FE 值和显式实体；本例没有新增 Entity 节点"]:::process
  FRAME_N2 -->|"本次所有 FE/Slot 处理完成后"| DECOMP_DONE_N2
  DECOMP_DONE_N1 -->|"随后分解第二根节点"| CALL_L00003
  CP_00["<b>checkpoint 0 / 同一轨迹的真实前缀</b><br/>nodes=2 / slots=4<br/>expansion_calls=0 / decomposition_calls=2<br/>累计 API calls=3 / tokens=4564<br/>保存 checkpoints/step_00.json；本轮入图、实体登<br/>记、分解、Slot 均已结束<br/>同步 events.jsonl：动作池、抽中动作、原始/解析响应、入图结<br/>果、增量、完整轮后状态与开销"]:::checkpoint
  DECOMP_DONE_N2 --> CP_00
  end
  subgraph SEARCH_POLICY["02｜M3—M6 搜索控制规则：程序执行，不额外请求关系评分"]
    direction TB
  REGISTRY["<b>完整 ATOMIC Registry</b><br/>登记23条；22条output_mode=proposition可搜索；isFilledBy为filler-only，不进入动作池<br/>event: isAfter, HasSubEvent, isBefore, HinderedBy, Causes, xReason,<br/>isFilledBy<br/>social: xNeed, xAttr, xEffect, xReact, xWant, xIntent, oEffect,<br/>oReact, oWant<br/>physical: ObjectUse, AtLocation, MadeUpOf, HasProperty, CapableOf,<br/>Desires, NotDesires<br/>按source kind、required roles、entity_subkind、depth&lt;2、未尝试过滤；稳定排序后全局均匀抽样"]:::process
  SEARCH_RULES["<b>逐轮规则与预算</b><br/>每轮重建全部合法(Node,<br/>Relation)动作；抽中后立即标记attempted，固定动作不重复<br/>一次扩展只请求1个目标；失败/格式拒绝也消耗一次扩展预算<br/>ATOMIC边使depth+1；实体引用/FE-Slot不增加ATOMIC深度；depth=2不再扩展<br/>搜索阶段不做Feasibility/Family反馈、不按价值排序、不跨<br/>扩展合并语义节点<br/>本次12个扩展均通过结构接纳；随后各做1次分解；第9步仅分解解析失败"]:::process
  ADMISSION_POLICY["<b>M6 接纳、实体登记与分解顺序</b><br/>严格解析EXPANSION三个字段：text / kind /<br/>entity_mentions；校验输入、角色、深度和目标kind<br/>文本非空且与源文本不完全相同；Registry未给更窄目标kind时只校<br/>验三种基本kind并记warning<br/>mention必须有文本跨度；无依据者忽略并记warning；A/B单独<br/>指代不登记<br/>接纳 → 新Node/Edge → 实体登记 →<br/>Situation/State预算内分解 → Slot/FE实体核对 →<br/>完成本轮<br/>程序检查结构；未额外执行关系语义LLM<br/>Judge；未确认任何假设为现实事实"]:::process
  CP_00 --> REGISTRY
  REGISTRY --> SEARCH_RULES
  SEARCH_RULES -.-> ADMISSION_POLICY
  end
  subgraph STEP_GROUP_01["搜索第01步｜N2 + HasSubEvent → N3"]
    direction TB
  STEP_01["<b>第1次扩展尝试 / 全局均匀抽样</b><br/>合法动作池=27；抽中(N2, HasSubEvent)；加入attempted<br/>源节点depth=0；新节点depth=1<br/>发送原Claim、源文本/kind、Discovery<br/>Path、角色绑定、当前单条关系说明及目标约束"]:::process
  SEARCH_RULES --> STEP_01
  NODE_N2 -.->|"本轮源节点"| STEP_01
  CALL_L00004["<b>LLM L00004 / expansion</b><br/>temperature=0.7 / max_tokens=1000<br/>实际响应 0.92s / input=650 / output=32<br/>HTTP 响应成功；解析结果由后续节点表示"]:::llm
  STEP_01 --> CALL_L00004
  ADMIT_01["<b>第1步接纳结果：accepted=true</b><br/>返回kind=situation；entity_mentions=none<br/>sanitized_entity_mentions=none<br/>本次无额外实体登记<br/>新节点predicate=none；明确恢复不足时roles.x=none、others=[]"]:::process
  CALL_L00004 --> ADMIT_01
  NODE_N3["<b>N3 / A 快速转录数据以获奖</b><br/>A transcribed data quickly to win awards.<br/>kind=situation / predicate=none<br/>ATOMIC depth=1 / created_step=1<br/>roles: x=none; others=none<br/>地位：模型生成的假设性语义内容"]:::semantic
  ADMIT_01 -->|"入图"| NODE_N3
  NODE_N2 -.->|"HasSubEvent / atomic creation edge"| NODE_N3
  CALL_L00005["<b>LLM L00005 / decomposition</b><br/>temperature=0.2 / max_tokens=2500<br/>实际响应 2.16s / input=1538 / output=111<br/>HTTP 响应成功；解析结果由后续节点表示"]:::llm
  NODE_N3 -->|"针对该节点进行分解"| CALL_L00005
  FRAME_N3["<b>N3 的动态 Frame</b><br/>data_transcription_for_award<br/>Core FE=5 项；逐项保存 role/status/value/meaning"]:::frame
  CALL_L00005 --> FRAME_N3
  FE_N3_01["<b>N3 / Core FE / transcriber</b><br/>status=filled<br/>value=A<br/>meaning=The person performing the transcription.<br/>filled：保留信息，不建立 Slot"]:::filled
  FRAME_N3 --> FE_N3_01
  FE_N3_02["<b>N3 / Core FE / data</b><br/>status=partial<br/>value=data<br/>meaning=The information being transcribed.<br/>partial/unresolved：建立<br/>Slot，不提前抽取具体错误值"]:::slotfe
  FRAME_N3 --> FE_N3_02
  SLOT_S5["<b>S5 / 转录的数据种类</b><br/>source=N3 / role=data<br/>status=partial / value_hint=data<br/>The information being transcribed.<br/>created_step=1；挂靠来源节点，不增加 ATOMIC 深度"]:::slot
  FE_N3_02 -->|"生成待补语义位置"| SLOT_S5
  FE_N3_03["<b>N3 / Core FE / manner</b><br/>status=filled<br/>value=quickly<br/>meaning=The speed at which the transcription was performed.<br/>filled：保留信息，不建立 Slot"]:::filled
  FRAME_N3 --> FE_N3_03
  FE_N3_04["<b>N3 / Core FE / purpose</b><br/>status=filled<br/>value=to win awards<br/>meaning=The goal motivating the action.<br/>filled：保留信息，不建立 Slot"]:::filled
  FRAME_N3 --> FE_N3_04
  FE_N3_05["<b>N3 / Core FE / outcome</b><br/>status=unresolved<br/>value=none<br/>meaning=The specific result or award won (implied but not specified<br/>in this sub-event node).<br/>partial/unresolved：建立<br/>Slot，不提前抽取具体错误值"]:::slotfe
  FRAME_N3 --> FE_N3_05
  SLOT_S6["<b>S6 / 具体获奖结果</b><br/>source=N3 / role=outcome<br/>status=unresolved / value_hint=none<br/>The specific result or award won (implied but not specified in this<br/>sub-event node).<br/>created_step=1；挂靠来源节点，不增加 ATOMIC 深度"]:::slot
  FE_N3_05 -->|"生成待补语义位置"| SLOT_S6
  DECOMP_DONE_N3["<b>N3：分解完成并登记 Slot</b><br/>新增：S5, S6<br/>本地核对 FE 值和显式实体；本例没有新增 Entity 节点"]:::process
  FRAME_N3 -->|"本次所有 FE/Slot 处理完成后"| DECOMP_DONE_N3
  end
  subgraph STEP_GROUP_02["搜索第02步｜N2 + xIntent → N4"]
    direction TB
  STEP_02["<b>第2次扩展尝试 / 全局均匀抽样</b><br/>合法动作池=32；抽中(N2, xIntent)；加入attempted<br/>源节点depth=0；新节点depth=1<br/>发送原Claim、源文本/kind、Discovery<br/>Path、角色绑定、当前单条关系说明及目标约束"]:::process
  DECOMP_DONE_N3 --> STEP_02
  NODE_N2 -.->|"本轮源节点"| STEP_02
  CALL_L00006["<b>LLM L00006 / expansion</b><br/>temperature=0.7 / max_tokens=1000<br/>实际响应 1.30s / input=656 / output=37<br/>HTTP 响应成功；解析结果由后续节点表示"]:::llm
  STEP_02 --> CALL_L00006
  ADMIT_02["<b>第2步接纳结果：accepted=true</b><br/>返回kind=state；entity_mentions=none<br/>sanitized_entity_mentions=none<br/>本次无额外实体登记<br/>新节点predicate=none；明确恢复不足时roles.x=none、others=[]"]:::process
  CALL_L00006 --> ADMIT_02
  NODE_N4["<b>N4 / B 打算认可并奖励 A 的出色表现</b><br/>B intended to recognize and reward A&#x27;s high performance in data<br/>transcription.<br/>kind=state / predicate=none<br/>ATOMIC depth=1 / created_step=2<br/>roles: x=none; others=none<br/>地位：模型生成的假设性语义内容"]:::semantic
  ADMIT_02 -->|"入图"| NODE_N4
  NODE_N2 -.->|"xIntent / atomic creation edge"| NODE_N4
  CALL_L00007["<b>LLM L00007 / decomposition</b><br/>temperature=0.2 / max_tokens=2500<br/>实际响应 1.87s / input=1547 / output=113<br/>HTTP 响应成功；解析结果由后续节点表示"]:::llm
  NODE_N4 -->|"针对该节点进行分解"| CALL_L00007
  FRAME_N4["<b>N4 的动态 Frame</b><br/>intent_to_reward<br/>Core FE=5 项；逐项保存 role/status/value/meaning"]:::frame
  CALL_L00007 --> FRAME_N4
  FE_N4_01["<b>N4 / Core FE / intender</b><br/>status=filled<br/>value=B<br/>meaning=The agent holding the intention.<br/>filled：保留信息，不建立 Slot"]:::filled
  FRAME_N4 --> FE_N4_01
  FE_N4_02["<b>N4 / Core FE / target_of_intention</b><br/>status=filled<br/>value=A<br/>meaning=The person intended to be recognized and rewarded.<br/>filled：保留信息，不建立 Slot"]:::filled
  FRAME_N4 --> FE_N4_02
  FE_N4_03["<b>N4 / Core FE / recognized_behavior</b><br/>status=filled<br/>value=high performance in data transcription<br/>meaning=The specific achievement or trait being acknowledged.<br/>filled：保留信息，不建立 Slot"]:::filled
  FRAME_N4 --> FE_N4_03
  FE_N4_04["<b>N4 / Core FE / intended_action_recognition</b><br/>status=filled<br/>value=recognize<br/>meaning=The aspect of rewarding involving acknowledgment.<br/>filled：保留信息，不建立 Slot"]:::filled
  FRAME_N4 --> FE_N4_04
  FE_N4_05["<b>N4 / Core FE / intended_action_reward</b><br/>status=filled<br/>value=reward<br/>meaning=The aspect of rewarding involving compensation or benefit.<br/>filled：保留信息，不建立 Slot"]:::filled
  FRAME_N4 --> FE_N4_05
  DECOMP_DONE_N4["<b>N4：分解完成并登记 Slot</b><br/>新增：无新增 Slot<br/>本地核对 FE 值和显式实体；本例没有新增 Entity 节点"]:::process
  FRAME_N4 -->|"本次所有 FE/Slot 处理完成后"| DECOMP_DONE_N4
  end
  subgraph STEP_GROUP_03["搜索第03步｜N2 + oEffect → N5"]
    direction TB
  STEP_03["<b>第3次扩展尝试 / 全局均匀抽样</b><br/>合法动作池=32；抽中(N2, oEffect)；加入attempted<br/>源节点depth=0；新节点depth=1<br/>发送原Claim、源文本/kind、Discovery<br/>Path、角色绑定、当前单条关系说明及目标约束"]:::process
  DECOMP_DONE_N4 --> STEP_03
  NODE_N2 -.->|"本轮源节点"| STEP_03
  CALL_L00008["<b>LLM L00008 / expansion</b><br/>temperature=0.7 / max_tokens=1000<br/>实际响应 0.92s / input=646 / output=41<br/>HTTP 响应成功；解析结果由后续节点表示"]:::llm
  STEP_03 --> CALL_L00008
  ADMIT_03["<b>第3步接纳结果：accepted=true</b><br/>返回kind=state；entity_mentions=none<br/>sanitized_entity_mentions=none<br/>本次无额外实体登记<br/>新节点predicate=none；明确恢复不足时roles.x=none、others=[]"]:::process
  CALL_L00008 --> ADMIT_03
  NODE_N5["<b>N5 / A 的职业地位改变，工作量或职责可能增加</b><br/>A experienced a change in professional status and likely increased<br/>workload or responsibility due to the promotion.<br/>kind=state / predicate=none<br/>ATOMIC depth=1 / created_step=3<br/>roles: x=none; others=none<br/>地位：模型生成的假设性语义内容"]:::semantic
  ADMIT_03 -->|"入图"| NODE_N5
  NODE_N2 -.->|"oEffect / atomic creation edge"| NODE_N5
  CALL_L00009["<b>LLM L00009 / decomposition</b><br/>temperature=0.2 / max_tokens=2500<br/>实际响应 1.57s / input=1555 / output=121<br/>HTTP 响应成功；解析结果由后续节点表示"]:::llm
  NODE_N5 -->|"针对该节点进行分解"| CALL_L00009
  FRAME_N5["<b>N5 的动态 Frame</b><br/>professional_status_change<br/>Core FE=5 项；逐项保存 role/status/value/meaning"]:::frame
  CALL_L00009 --> FRAME_N5
  FE_N5_01["<b>N5 / Core FE / experiencer</b><br/>status=filled<br/>value=A<br/>meaning=The individual undergoing the change in status.<br/>filled：保留信息，不建立 Slot"]:::filled
  FRAME_N5 --> FE_N5_01
  FE_N5_02["<b>N5 / Core FE / change_type</b><br/>status=filled<br/>value=change in professional status<br/>meaning=The nature of the alteration in A&#x27;s professional standing.<br/>filled：保留信息，不建立 Slot"]:::filled
  FRAME_N5 --> FE_N5_02
  FE_N5_03["<b>N5 / Core FE / causal_event</b><br/>status=partial<br/>value=promotion<br/>meaning=The event that triggered the status change.<br/>partial/unresolved：建立<br/>Slot，不提前抽取具体错误值"]:::slotfe
  FRAME_N5 --> FE_N5_03
  SLOT_S7["<b>S7 / 触发地位变化的事件</b><br/>source=N5 / role=causal_event<br/>status=partial / value_hint=promotion<br/>The event that triggered the status change.<br/>created_step=3；挂靠来源节点，不增加 ATOMIC 深度"]:::slot
  FE_N5_03 -->|"生成待补语义位置"| SLOT_S7
  FE_N5_04["<b>N5 / Core FE / consequence_dimension_1</b><br/>status=partial<br/>value=increased workload<br/>meaning=A likely resulting aspect of the new status.<br/>partial/unresolved：建立<br/>Slot，不提前抽取具体错误值"]:::slotfe
  FRAME_N5 --> FE_N5_04
  SLOT_S8["<b>S8 / 增加的工作量</b><br/>source=N5 / role=consequence_dimension_1<br/>status=partial / value_hint=increased workload<br/>A likely resulting aspect of the new status.<br/>created_step=3；挂靠来源节点，不增加 ATOMIC 深度"]:::slot
  FE_N5_04 -->|"生成待补语义位置"| SLOT_S8
  FE_N5_05["<b>N5 / Core FE / consequence_dimension_2</b><br/>status=partial<br/>value=increased responsibility<br/>meaning=Another likely resulting aspect of the new status.<br/>partial/unresolved：建立<br/>Slot，不提前抽取具体错误值"]:::slotfe
  FRAME_N5 --> FE_N5_05
  SLOT_S9["<b>S9 / 增加的职责范围</b><br/>source=N5 / role=consequence_dimension_2<br/>status=partial / value_hint=increased responsibility<br/>Another likely resulting aspect of the new status.<br/>created_step=3；挂靠来源节点，不增加 ATOMIC 深度"]:::slot
  FE_N5_05 -->|"生成待补语义位置"| SLOT_S9
  DECOMP_DONE_N5["<b>N5：分解完成并登记 Slot</b><br/>新增：S7, S8, S9<br/>本地核对 FE 值和显式实体；本例没有新增 Entity 节点"]:::process
  FRAME_N5 -->|"本次所有 FE/Slot 处理完成后"| DECOMP_DONE_N5
  CP_03["<b>checkpoint 3 / 同一轨迹的真实前缀</b><br/>nodes=5 / slots=9<br/>expansion_calls=3 / decomposition_calls=5<br/>累计 API calls=9 / tokens=11611<br/>保存 checkpoints/step_03.json；本轮入图、实体登<br/>记、分解、Slot 均已结束<br/>同步 events.jsonl：动作池、抽中动作、原始/解析响应、入图结<br/>果、增量、完整轮后状态与开销"]:::checkpoint
  DECOMP_DONE_N5 --> CP_03
  end
  subgraph STEP_GROUP_04["搜索第04步｜N4 + Causes → N6"]
    direction TB
  STEP_04["<b>第4次扩展尝试 / 全局均匀抽样</b><br/>合法动作池=32；抽中(N4, Causes)；加入attempted<br/>源节点depth=1；新节点depth=2<br/>发送原Claim、源文本/kind、Discovery<br/>Path、角色绑定、当前单条关系说明及目标约束"]:::process
  CP_03 --> STEP_04
  NODE_N4 -.->|"本轮源节点"| STEP_04
  CALL_L00010["<b>LLM L00010 / expansion</b><br/>temperature=0.7 / max_tokens=1000<br/>实际响应 0.74s / input=658 / output=35<br/>HTTP 响应成功；解析结果由后续节点表示"]:::llm
  STEP_04 --> CALL_L00010
  ADMIT_04["<b>第4步接纳结果：accepted=true</b><br/>返回kind=situation；entity_mentions=none<br/>sanitized_entity_mentions=none<br/>本次无额外实体登记<br/>新节点predicate=none；明确恢复不足时roles.x=none、others=[]"]:::process
  CALL_L00010 --> ADMIT_04
  NODE_N6["<b>N6 / A 在机构中的职位或等级提高</b><br/>A&#x27;s job title or rank was increased within the organization.<br/>kind=situation / predicate=none<br/>ATOMIC depth=2 / created_step=4<br/>roles: x=none; others=none<br/>地位：模型生成的假设性语义内容"]:::semantic
  ADMIT_04 -->|"入图"| NODE_N6
  NODE_N4 -.->|"Causes / atomic creation edge"| NODE_N6
  CALL_L00011["<b>LLM L00011 / decomposition</b><br/>temperature=0.2 / max_tokens=2500<br/>实际响应 1.37s / input=1561 / output=98<br/>HTTP 响应成功；解析结果由后续节点表示"]:::llm
  NODE_N6 -->|"针对该节点进行分解"| CALL_L00011
  FRAME_N6["<b>N6 的动态 Frame</b><br/>promotion_outcome<br/>Core FE=4 项；逐项保存 role/status/value/meaning"]:::frame
  CALL_L00011 --> FRAME_N6
  FE_N6_01["<b>N6 / Core FE / promoted_person</b><br/>status=filled<br/>value=A<br/>meaning=The individual whose rank or title was increased.<br/>filled：保留信息，不建立 Slot"]:::filled
  FRAME_N6 --> FE_N6_01
  FE_N6_02["<b>N6 / Core FE / organization</b><br/>status=partial<br/>value=the organization<br/>meaning=The entity within which the promotion occurred.<br/>partial/unresolved：建立<br/>Slot，不提前抽取具体错误值"]:::slotfe
  FRAME_N6 --> FE_N6_02
  SLOT_S10["<b>S10 / 所在机构</b><br/>source=N6 / role=organization<br/>status=partial / value_hint=the organization<br/>The entity within which the promotion occurred.<br/>created_step=4；挂靠来源节点，不增加 ATOMIC 深度"]:::slot
  FE_N6_02 -->|"生成待补语义位置"| SLOT_S10
  FE_N6_03["<b>N6 / Core FE / new_rank_or_title</b><br/>status=unresolved<br/>value=none<br/>meaning=The specific job title or rank achieved after the promotion.<br/>partial/unresolved：建立<br/>Slot，不提前抽取具体错误值"]:::slotfe
  FRAME_N6 --> FE_N6_03
  SLOT_S11["<b>S11 / 晋升后的头衔</b><br/>source=N6 / role=new_rank_or_title<br/>status=unresolved / value_hint=none<br/>The specific job title or rank achieved after the promotion.<br/>created_step=4；挂靠来源节点，不增加 ATOMIC 深度"]:::slot
  FE_N6_03 -->|"生成待补语义位置"| SLOT_S11
  FE_N6_04["<b>N6 / Core FE / previous_rank_or_title</b><br/>status=unresolved<br/>value=none<br/>meaning=The job title or rank held before the promotion.<br/>partial/unresolved：建立<br/>Slot，不提前抽取具体错误值"]:::slotfe
  FRAME_N6 --> FE_N6_04
  SLOT_S12["<b>S12 / 晋升前的头衔</b><br/>source=N6 / role=previous_rank_or_title<br/>status=unresolved / value_hint=none<br/>The job title or rank held before the promotion.<br/>created_step=4；挂靠来源节点，不增加 ATOMIC 深度"]:::slot
  FE_N6_04 -->|"生成待补语义位置"| SLOT_S12
  DECOMP_DONE_N6["<b>N6：分解完成并登记 Slot</b><br/>新增：S10, S11, S12<br/>本地核对 FE 值和显式实体；本例没有新增 Entity 节点"]:::process
  FRAME_N6 -->|"本次所有 FE/Slot 处理完成后"| DECOMP_DONE_N6
  end
  subgraph STEP_GROUP_05["搜索第05步｜N5 + Causes → N7"]
    direction TB
  STEP_05["<b>第5次扩展尝试 / 全局均匀抽样</b><br/>合法动作池=31；抽中(N5, Causes)；加入attempted<br/>源节点depth=1；新节点depth=2<br/>发送原Claim、源文本/kind、Discovery<br/>Path、角色绑定、当前单条关系说明及目标约束"]:::process
  DECOMP_DONE_N6 --> STEP_05
  NODE_N5 -.->|"本轮源节点"| STEP_05
  CALL_L00012["<b>LLM L00012 / expansion</b><br/>temperature=0.7 / max_tokens=1000<br/>实际响应 0.98s / input=666 / output=37<br/>HTTP 响应成功；解析结果由后续节点表示"]:::llm
  STEP_05 --> CALL_L00012
  ADMIT_05["<b>第5步接纳结果：accepted=true</b><br/>返回kind=state；entity_mentions=none<br/>sanitized_entity_mentions=none<br/>本次无额外实体登记<br/>新节点predicate=none；明确恢复不足时roles.x=none、others=[]"]:::process
  CALL_L00012 --> ADMIT_05
  NODE_N7["<b>N7 / A 的工作量与职责增加</b><br/>A&#x27;s workload and professional responsibilities increased as a result<br/>of the promotion.<br/>kind=state / predicate=none<br/>ATOMIC depth=2 / created_step=5<br/>roles: x=none; others=none<br/>地位：模型生成的假设性语义内容"]:::semantic
  ADMIT_05 -->|"入图"| NODE_N7
  NODE_N5 -.->|"Causes / atomic creation edge"| NODE_N7
  CALL_L00013["<b>LLM L00013 / decomposition</b><br/>temperature=0.2 / max_tokens=2500<br/>实际响应 1.47s / input=1569 / output=97<br/>HTTP 响应成功；解析结果由后续节点表示"]:::llm
  NODE_N7 -->|"针对该节点进行分解"| CALL_L00013
  FRAME_N7["<b>N7 的动态 Frame</b><br/>workload_increase_due_to_promotion<br/>Core FE=4 项；逐项保存 role/status/value/meaning"]:::frame
  CALL_L00013 --> FRAME_N7
  FE_N7_01["<b>N7 / Core FE / affected_person</b><br/>status=filled<br/>value=A<br/>meaning=The individual whose workload changed.<br/>filled：保留信息，不建立 Slot"]:::filled
  FRAME_N7 --> FE_N7_01
  FE_N7_02["<b>N7 / Core FE / cause_event</b><br/>status=filled<br/>value=promotion<br/>meaning=The event that triggered the increase in responsibilities.<br/>filled：保留信息，不建立 Slot"]:::filled
  FRAME_N7 --> FE_N7_02
  FE_N7_03["<b>N7 / Core FE / increased_aspect_1</b><br/>status=filled<br/>value=workload<br/>meaning=The specific dimension of professional burden that<br/>increased.<br/>filled：保留信息，不建立 Slot"]:::filled
  FRAME_N7 --> FE_N7_03
  FE_N7_04["<b>N7 / Core FE / increased_aspect_2</b><br/>status=filled<br/>value=professional responsibilities<br/>meaning=The specific duties or obligations that increased.<br/>filled：保留信息，不建立 Slot"]:::filled
  FRAME_N7 --> FE_N7_04
  DECOMP_DONE_N7["<b>N7：分解完成并登记 Slot</b><br/>新增：无新增 Slot<br/>本地核对 FE 值和显式实体；本例没有新增 Entity 节点"]:::process
  FRAME_N7 -->|"本次所有 FE/Slot 处理完成后"| DECOMP_DONE_N7
  end
  subgraph STEP_GROUP_06["搜索第06步｜N2 + oReact → N8"]
    direction TB
  STEP_06["<b>第6次扩展尝试 / 全局均匀抽样</b><br/>合法动作池=30；抽中(N2, oReact)；加入attempted<br/>源节点depth=0；新节点depth=1<br/>发送原Claim、源文本/kind、Discovery<br/>Path、角色绑定、当前单条关系说明及目标约束"]:::process
  DECOMP_DONE_N7 --> STEP_06
  NODE_N2 -.->|"本轮源节点"| STEP_06
  CALL_L00014["<b>LLM L00014 / expansion</b><br/>temperature=0.7 / max_tokens=1000<br/>实际响应 0.98s / input=641 / output=32<br/>HTTP 响应成功；解析结果由后续节点表示"]:::llm
  STEP_06 --> CALL_L00014
  ADMIT_06["<b>第6步接纳结果：accepted=true</b><br/>返回kind=state；entity_mentions=none<br/>sanitized_entity_mentions=none<br/>本次无额外实体登记<br/>新节点predicate=none；明确恢复不足时roles.x=none、others=[]"]:::process
  CALL_L00014 --> ADMIT_06
  NODE_N8["<b>N8 / A 感到骄傲和满足</b><br/>A felt proud and satisfied with the recognition.<br/>kind=state / predicate=none<br/>ATOMIC depth=1 / created_step=6<br/>roles: x=none; others=none<br/>地位：模型生成的假设性语义内容"]:::semantic
  ADMIT_06 -->|"入图"| NODE_N8
  NODE_N2 -.->|"oReact / atomic creation edge"| NODE_N8
  CALL_L00015["<b>LLM L00015 / decomposition</b><br/>temperature=0.2 / max_tokens=2500<br/>实际响应 1.41s / input=1537 / output=90<br/>HTTP 响应成功；解析结果由后续节点表示"]:::llm
  NODE_N8 -->|"针对该节点进行分解"| CALL_L00015
  FRAME_N8["<b>N8 的动态 Frame</b><br/>emotional_response_to_recognition<br/>Core FE=4 项；逐项保存 role/status/value/meaning"]:::frame
  CALL_L00015 --> FRAME_N8
  FE_N8_01["<b>N8 / Core FE / experiencer</b><br/>status=filled<br/>value=A<br/>meaning=The person experiencing the emotions.<br/>filled：保留信息，不建立 Slot"]:::filled
  FRAME_N8 --> FE_N8_01
  FE_N8_02["<b>N8 / Core FE / emotion_1</b><br/>status=filled<br/>value=proud<br/>meaning=The first specific emotion felt.<br/>filled：保留信息，不建立 Slot"]:::filled
  FRAME_N8 --> FE_N8_02
  FE_N8_03["<b>N8 / Core FE / emotion_2</b><br/>status=filled<br/>value=satisfied<br/>meaning=The second specific emotion felt.<br/>filled：保留信息，不建立 Slot"]:::filled
  FRAME_N8 --> FE_N8_03
  FE_N8_04["<b>N8 / Core FE / cause_of_emotion</b><br/>status=filled<br/>value=recognition<br/>meaning=The event or stimulus that triggered the emotional state.<br/>filled：保留信息，不建立 Slot"]:::filled
  FRAME_N8 --> FE_N8_04
  DECOMP_DONE_N8["<b>N8：分解完成并登记 Slot</b><br/>新增：无新增 Slot<br/>本地核对 FE 值和显式实体；本例没有新增 Entity 节点"]:::process
  FRAME_N8 -->|"本次所有 FE/Slot 处理完成后"| DECOMP_DONE_N8
  CP_06["<b>checkpoint 6 / 同一轨迹的真实前缀</b><br/>nodes=8 / slots=12<br/>expansion_calls=6 / decomposition_calls=8<br/>累计 API calls=15 / tokens=18632<br/>保存 checkpoints/step_06.json；本轮入图、实体登<br/>记、分解、Slot 均已结束<br/>同步 events.jsonl：动作池、抽中动作、原始/解析响应、入图结<br/>果、增量、完整轮后状态与开销"]:::checkpoint
  DECOMP_DONE_N8 --> CP_06
  end
  subgraph STEP_GROUP_07["搜索第07步｜N2 + xNeed → N9"]
    direction TB
  STEP_07["<b>第7次扩展尝试 / 全局均匀抽样</b><br/>合法动作池=30；抽中(N2, xNeed)；加入attempted<br/>源节点depth=0；新节点depth=1<br/>发送原Claim、源文本/kind、Discovery<br/>Path、角色绑定、当前单条关系说明及目标约束"]:::process
  CP_06 --> STEP_07
  NODE_N2 -.->|"本轮源节点"| STEP_07
  CALL_L00016["<b>LLM L00016 / expansion</b><br/>temperature=0.7 / max_tokens=1000<br/>实际响应 1.04s / input=647 / output=40<br/>HTTP 响应成功；解析结果由后续节点表示"]:::llm
  STEP_07 --> CALL_L00016
  ADMIT_07["<b>第7步接纳结果：accepted=true</b><br/>返回kind=situation；entity_mentions=A<br/>sanitized_entity_mentions=none<br/>A为单独参与者指代，过滤，不新增Entity<br/>新节点predicate=none；明确恢复不足时roles.x=none、others=[]"]:::process
  CALL_L00016 --> ADMIT_07
  NODE_N9["<b>N9 / A 准备并参与数据转录任务</b><br/>A prepared for and participated in the data transcription tasks that<br/>led to winning the awards.<br/>kind=situation / predicate=none<br/>ATOMIC depth=1 / created_step=7<br/>roles: x=none; others=none<br/>地位：模型生成的假设性语义内容"]:::semantic
  ADMIT_07 -->|"入图"| NODE_N9
  NODE_N2 -.->|"xNeed / atomic creation edge"| NODE_N9
  CALL_L00017["<b>LLM L00017 / decomposition</b><br/>temperature=0.2 / max_tokens=2500<br/>实际响应 1.75s / input=1553 / output=115<br/>HTTP 响应成功；解析结果由后续节点表示"]:::llm
  NODE_N9 -->|"针对该节点进行分解"| CALL_L00017
  FRAME_N9["<b>N9 的动态 Frame</b><br/>data_transcription_participation<br/>Core FE=5 项；逐项保存 role/status/value/meaning"]:::frame
  CALL_L00017 --> FRAME_N9
  FE_N9_01["<b>N9 / Core FE / participant</b><br/>status=filled<br/>value=A<br/>meaning=The individual who prepared for and participated in the<br/>tasks.<br/>filled：保留信息，不建立 Slot"]:::filled
  FRAME_N9 --> FE_N9_01
  FE_N9_02["<b>N9 / Core FE / task_type</b><br/>status=filled<br/>value=data transcription<br/>meaning=The specific type of work performed.<br/>filled：保留信息，不建立 Slot"]:::filled
  FRAME_N9 --> FE_N9_02
  FE_N9_03["<b>N9 / Core FE / preparation_phase</b><br/>status=filled<br/>value=prepared for<br/>meaning=The preparatory actions taken by the participant.<br/>filled：保留信息，不建立 Slot"]:::filled
  FRAME_N9 --> FE_N9_03
  FE_N9_04["<b>N9 / Core FE / participation_phase</b><br/>status=filled<br/>value=participated in<br/>meaning=The active engagement in the tasks.<br/>filled：保留信息，不建立 Slot"]:::filled
  FRAME_N9 --> FE_N9_04
  FE_N9_05["<b>N9 / Core FE / outcome_context</b><br/>status=partial<br/>value=led to winning awards<br/>meaning=The result or consequence associated with the participation.<br/>partial/unresolved：建立<br/>Slot，不提前抽取具体错误值"]:::slotfe
  FRAME_N9 --> FE_N9_05
  SLOT_S13["<b>S13 / 参与任务的获奖结果背景</b><br/>source=N9 / role=outcome_context<br/>status=partial / value_hint=led to winning awards<br/>The result or consequence associated with the participation.<br/>created_step=7；挂靠来源节点，不增加 ATOMIC 深度"]:::slot
  FE_N9_05 -->|"生成待补语义位置"| SLOT_S13
  DECOMP_DONE_N9["<b>N9：分解完成并登记 Slot</b><br/>新增：S13<br/>本地核对 FE 值和显式实体；本例没有新增 Entity 节点"]:::process
  FRAME_N9 -->|"本次所有 FE/Slot 处理完成后"| DECOMP_DONE_N9
  end
  subgraph STEP_GROUP_08["搜索第08步｜N9 + isBefore → N10"]
    direction TB
  STEP_08["<b>第8次扩展尝试 / 全局均匀抽样</b><br/>合法动作池=35；抽中(N9, isBefore)；加入attempted<br/>源节点depth=1；新节点depth=2<br/>发送原Claim、源文本/kind、Discovery<br/>Path、角色绑定、当前单条关系说明及目标约束"]:::process
  DECOMP_DONE_N9 --> STEP_08
  NODE_N9 -.->|"本轮源节点"| STEP_08
  CALL_L00018["<b>LLM L00018 / expansion</b><br/>temperature=0.7 / max_tokens=1000<br/>实际响应 1.41s / input=674 / output=30<br/>HTTP 响应成功；解析结果由后续节点表示"]:::llm
  STEP_08 --> CALL_L00018
  ADMIT_08["<b>第8步接纳结果：accepted=true</b><br/>返回kind=situation；entity_mentions=none<br/>sanitized_entity_mentions=none<br/>本次无额外实体登记<br/>新节点predicate=none；明确恢复不足时roles.x=none、others=[]"]:::process
  CALL_L00018 --> ADMIT_08
  NODE_N10["<b>N10 / A 获得 B 的晋升</b><br/>A received a promotion from B.<br/>kind=situation / predicate=none<br/>ATOMIC depth=2 / created_step=8<br/>roles: x=none; others=none<br/>地位：模型生成的假设性语义内容"]:::semantic
  ADMIT_08 -->|"入图"| NODE_N10
  NODE_N9 -.->|"isBefore / atomic creation edge"| NODE_N10
  CALL_L00019["<b>LLM L00019 / decomposition</b><br/>temperature=0.2 / max_tokens=2500<br/>实际响应 1.07s / input=1554 / output=77<br/>HTTP 响应成功；解析结果由后续节点表示"]:::llm
  NODE_N10 -->|"针对该节点进行分解"| CALL_L00019
  FRAME_N10["<b>N10 的动态 Frame</b><br/>receiving_promotion<br/>Core FE=3 项；逐项保存 role/status/value/meaning"]:::frame
  CALL_L00019 --> FRAME_N10
  FE_N10_01["<b>N10 / Core FE / recipient</b><br/>status=filled<br/>value=A<br/>meaning=The person receiving the promotion.<br/>filled：保留信息，不建立 Slot"]:::filled
  FRAME_N10 --> FE_N10_01
  FE_N10_02["<b>N10 / Core FE / promoter</b><br/>status=filled<br/>value=B<br/>meaning=The person granting the promotion.<br/>filled：保留信息，不建立 Slot"]:::filled
  FRAME_N10 --> FE_N10_02
  FE_N10_03["<b>N10 / Core FE / reason_for_promotion</b><br/>status=partial<br/>value=winning awards for transcribing data quickly<br/>meaning=The specific achievement or context that led to the<br/>promotion.<br/>partial/unresolved：建立<br/>Slot，不提前抽取具体错误值"]:::slotfe
  FRAME_N10 --> FE_N10_03
  SLOT_S14["<b>S14 / 晋升的具体理由</b><br/>source=N10 / role=reason_for_promotion<br/>status=partial / value_hint=winning awards for transcribing data<br/>quickly<br/>The specific achievement or context that led to the promotion.<br/>created_step=8；挂靠来源节点，不增加 ATOMIC 深度"]:::slot
  FE_N10_03 -->|"生成待补语义位置"| SLOT_S14
  DECOMP_DONE_N10["<b>N10：分解完成并登记 Slot</b><br/>新增：S14<br/>本地核对 FE 值和显式实体；本例没有新增 Entity 节点"]:::process
  FRAME_N10 -->|"本次所有 FE/Slot 处理完成后"| DECOMP_DONE_N10
  end
  subgraph STEP_GROUP_09["搜索第09步｜N2 + Causes → N11"]
    direction TB
  STEP_09["<b>第9次扩展尝试 / 全局均匀抽样</b><br/>合法动作池=34；抽中(N2, Causes)；加入attempted<br/>源节点depth=0；新节点depth=1<br/>发送原Claim、源文本/kind、Discovery<br/>Path、角色绑定、当前单条关系说明及目标约束"]:::process
  DECOMP_DONE_N10 --> STEP_09
  NODE_N2 -.->|"本轮源节点"| STEP_09
  CALL_L00020["<b>LLM L00020 / expansion</b><br/>temperature=0.7 / max_tokens=1000<br/>实际响应 0.87s / input=641 / output=41<br/>HTTP 响应成功；解析结果由后续节点表示"]:::llm
  STEP_09 --> CALL_L00020
  ADMIT_09["<b>第9步接纳结果：accepted=true</b><br/>返回kind=state；entity_mentions=none<br/>sanitized_entity_mentions=none<br/>本次无额外实体登记<br/>新节点predicate=none；明确恢复不足时roles.x=none、others=[]"]:::process
  CALL_L00020 --> ADMIT_09
  NODE_N11["<b>N11 / A 的职业发展加快</b><br/>A&#x27;s career progression accelerated due to the recognition of their<br/>high-efficiency data transcription skills.<br/>kind=state / predicate=none<br/>ATOMIC depth=1 / created_step=9<br/>roles: x=none; others=none<br/>地位：模型生成的假设性语义内容"]:::semantic
  ADMIT_09 -->|"入图"| NODE_N11
  NODE_N2 -.->|"Causes / atomic creation edge"| NODE_N11
  CALL_L00021["<b>LLM L00021 / decomposition</b><br/>temperature=0.2 / max_tokens=2500<br/>实际响应 1.00s / input=1555 / output=62<br/>HTTP 响应成功；解析结果由后续节点表示"]:::llm
  NODE_N11 -->|"针对该节点进行分解"| CALL_L00021
  FRAME_FAIL_N11["<b>分解解析失败：N11</b><br/>Expected nonempty field &#x27;name&#x27; in order<br/>本次实际原始响应如下：<br/>[FRAME]<br/>career_acceleration<br/>[/FRAME]<br/><br/>[CORE_FE]<br/>agent | filled | A | The person whose career progression<br/>accelerated.<br/>accelerating_factor | filled | recognition of high-efficiency data<br/>transcription skills | The cause or driver of the accelerated career<br/>progression.<br/>[/CORE_FE]<br/>decomposition_status=failed；本次请求仍计入 16 次预算<br/>保留 N11，不新增 FE/Slot，不重试，不阻止它继续作为合法搜索源"]:::failure
  CALL_L00021 --> FRAME_FAIL_N11
  DECOMP_DONE_N11["<b>N11：本轮分解处理结束</b><br/>节点保留；新增 Slot=0"]:::process
  FRAME_FAIL_N11 --> DECOMP_DONE_N11
  CP_09["<b>checkpoint 9 / 同一轨迹的真实前缀</b><br/>nodes=11 / slots=14<br/>expansion_calls=9 / decomposition_calls=11<br/>累计 API calls=21 / tokens=25621<br/>保存 checkpoints/step_09.json；本轮入图、实体登<br/>记、分解、Slot 均已结束<br/>同步 events.jsonl：动作池、抽中动作、原始/解析响应、入图结<br/>果、增量、完整轮后状态与开销"]:::checkpoint
  DECOMP_DONE_N11 --> CP_09
  end
  subgraph STEP_GROUP_10["搜索第10步｜N3 + isAfter → N12"]
    direction TB
  STEP_10["<b>第10次扩展尝试 / 全局均匀抽样</b><br/>合法动作池=34；抽中(N3, isAfter)；加入attempted<br/>源节点depth=1；新节点depth=2<br/>发送原Claim、源文本/kind、Discovery<br/>Path、角色绑定、当前单条关系说明及目标约束"]:::process
  CP_09 --> STEP_10
  NODE_N3 -.->|"本轮源节点"| STEP_10
  CALL_L00022["<b>LLM L00022 / expansion</b><br/>temperature=0.7 / max_tokens=1000<br/>实际响应 0.92s / input=658 / output=33<br/>HTTP 响应成功；解析结果由后续节点表示"]:::llm
  STEP_10 --> CALL_L00022
  ADMIT_10["<b>第10步接纳结果：accepted=true</b><br/>返回kind=situation；entity_mentions=none<br/>sanitized_entity_mentions=none<br/>本次无额外实体登记<br/>新节点predicate=none；明确恢复不足时roles.x=none、others=[]"]:::process
  CALL_L00022 --> ADMIT_10
  NODE_N12["<b>N12 / A 被分配数据转录任务</b><br/>A was assigned the task of transcribing data.<br/>kind=situation / predicate=none<br/>ATOMIC depth=2 / created_step=10<br/>roles: x=none; others=none<br/>地位：模型生成的假设性语义内容"]:::semantic
  ADMIT_10 -->|"入图"| NODE_N12
  NODE_N3 -.->|"isAfter / atomic creation edge"| NODE_N12
  CALL_L00023["<b>LLM L00023 / decomposition</b><br/>temperature=0.2 / max_tokens=2500<br/>实际响应 1.03s / input=1553 / output=78<br/>HTTP 响应成功；解析结果由后续节点表示"]:::llm
  NODE_N12 -->|"针对该节点进行分解"| CALL_L00023
  FRAME_N12["<b>N12 的动态 Frame</b><br/>task_assignment<br/>Core FE=3 项；逐项保存 role/status/value/meaning"]:::frame
  CALL_L00023 --> FRAME_N12
  FE_N12_01["<b>N12 / Core FE / assignee</b><br/>status=filled<br/>value=A<br/>meaning=The person to whom the task is assigned.<br/>filled：保留信息，不建立 Slot"]:::filled
  FRAME_N12 --> FE_N12_01
  FE_N12_02["<b>N12 / Core FE / task</b><br/>status=partial<br/>value=transcribing data<br/>meaning=The specific activity or duty assigned to the assignee.<br/>partial/unresolved：建立<br/>Slot，不提前抽取具体错误值"]:::slotfe
  FRAME_N12 --> FE_N12_02
  SLOT_S15["<b>S15 / 被分配的具体任务</b><br/>source=N12 / role=task<br/>status=partial / value_hint=transcribing data<br/>The specific activity or duty assigned to the assignee.<br/>created_step=10；挂靠来源节点，不增加 ATOMIC 深度"]:::slot
  FE_N12_02 -->|"生成待补语义位置"| SLOT_S15
  FE_N12_03["<b>N12 / Core FE / assigner</b><br/>status=unresolved<br/>value=none<br/>meaning=The entity assigning the task (implicit in passive<br/>construction).<br/>partial/unresolved：建立<br/>Slot，不提前抽取具体错误值"]:::slotfe
  FRAME_N12 --> FE_N12_03
  SLOT_S16["<b>S16 / 任务分配者</b><br/>source=N12 / role=assigner<br/>status=unresolved / value_hint=none<br/>The entity assigning the task (implicit in passive construction).<br/>created_step=10；挂靠来源节点，不增加 ATOMIC 深度"]:::slot
  FE_N12_03 -->|"生成待补语义位置"| SLOT_S16
  DECOMP_DONE_N12["<b>N12：分解完成并登记 Slot</b><br/>新增：S15, S16<br/>本地核对 FE 值和显式实体；本例没有新增 Entity 节点"]:::process
  FRAME_N12 -->|"本次所有 FE/Slot 处理完成后"| DECOMP_DONE_N12
  end
  subgraph STEP_GROUP_11["搜索第11步｜N1 + xReact → N13"]
    direction TB
  STEP_11["<b>第11次扩展尝试 / 全局均匀抽样</b><br/>合法动作池=33；抽中(N1, xReact)；加入attempted<br/>源节点depth=0；新节点depth=1<br/>发送原Claim、源文本/kind、Discovery<br/>Path、角色绑定、当前单条关系说明及目标约束"]:::process
  DECOMP_DONE_N12 --> STEP_11
  NODE_N1 -.->|"本轮源节点"| STEP_11
  CALL_L00024["<b>LLM L00024 / expansion</b><br/>temperature=0.7 / max_tokens=1000<br/>实际响应 0.84s / input=632 / output=29<br/>HTTP 响应成功；解析结果由后续节点表示"]:::llm
  STEP_11 --> CALL_L00024
  ADMIT_11["<b>第11步接纳结果：accepted=true</b><br/>返回kind=state；entity_mentions=none<br/>sanitized_entity_mentions=none<br/>本次无额外实体登记<br/>新节点predicate=none；明确恢复不足时roles.x=none、others=[]"]:::process
  CALL_L00024 --> ADMIT_11
  NODE_N13["<b>N13 / A 感到骄傲并受到激励</b><br/>A felt proud and motivated.<br/>kind=state / predicate=none<br/>ATOMIC depth=1 / created_step=11<br/>roles: x=none; others=none<br/>地位：模型生成的假设性语义内容"]:::semantic
  ADMIT_11 -->|"入图"| NODE_N13
  NODE_N1 -.->|"xReact / atomic creation edge"| NODE_N13
  CALL_L00025["<b>LLM L00025 / decomposition</b><br/>temperature=0.2 / max_tokens=2500<br/>实际响应 1.47s / input=1527 / output=93<br/>HTTP 响应成功；解析结果由后续节点表示"]:::llm
  NODE_N13 -->|"针对该节点进行分解"| CALL_L00025
  FRAME_N13["<b>N13 的动态 Frame</b><br/>emotional_state_of_pride_and_motivation<br/>Core FE=3 项；逐项保存 role/status/value/meaning"]:::frame
  CALL_L00025 --> FRAME_N13
  FE_N13_01["<b>N13 / Core FE / experiencer</b><br/>status=filled<br/>value=A<br/>meaning=The individual experiencing the emotional state.<br/>filled：保留信息，不建立 Slot"]:::filled
  FRAME_N13 --> FE_N13_01
  FE_N13_02["<b>N13 / Core FE / emotional_qualities</b><br/>status=filled<br/>value=proud and motivated<br/>meaning=The specific affective states experienced by the<br/>experiencer.<br/>filled：保留信息，不建立 Slot"]:::filled
  FRAME_N13 --> FE_N13_02
  FE_N13_03["<b>N13 / Core FE / trigger_event</b><br/>status=partial<br/>value=won awards for transcribing data quickly<br/>meaning=The antecedent event or circumstance that caused the<br/>emotional state.<br/>partial/unresolved：建立<br/>Slot，不提前抽取具体错误值"]:::slotfe
  FRAME_N13 --> FE_N13_03
  SLOT_S17["<b>S17 / 情绪的触发事件</b><br/>source=N13 / role=trigger_event<br/>status=partial / value_hint=won awards for transcribing data quickly<br/>The antecedent event or circumstance that caused the emotional<br/>state.<br/>created_step=11；挂靠来源节点，不增加 ATOMIC 深度"]:::slot
  FE_N13_03 -->|"生成待补语义位置"| SLOT_S17
  DECOMP_DONE_N13["<b>N13：分解完成并登记 Slot</b><br/>新增：S17<br/>本地核对 FE 值和显式实体；本例没有新增 Entity 节点"]:::process
  FRAME_N13 -->|"本次所有 FE/Slot 处理完成后"| DECOMP_DONE_N13
  end
  subgraph STEP_GROUP_12["搜索第12步｜N11 + Causes → N14"]
    direction TB
  STEP_12["<b>第12次扩展尝试 / 全局均匀抽样</b><br/>合法动作池=33；抽中(N11, Causes)；加入attempted<br/>源节点depth=1；新节点depth=2<br/>发送原Claim、源文本/kind、Discovery<br/>Path、角色绑定、当前单条关系说明及目标约束"]:::process
  DECOMP_DONE_N13 --> STEP_12
  NODE_N11 -.->|"本轮源节点"| STEP_12
  CALL_L00026["<b>LLM L00026 / expansion</b><br/>temperature=0.7 / max_tokens=1000<br/>实际响应 1.07s / input=666 / output=35<br/>HTTP 响应成功；解析结果由后续节点表示"]:::llm
  STEP_12 --> CALL_L00026
  ADMIT_12["<b>第12步接纳结果：accepted=true</b><br/>返回kind=situation；entity_mentions=none<br/>sanitized_entity_mentions=none<br/>本次无额外实体登记<br/>新节点predicate=none；明确恢复不足时roles.x=none、others=[]"]:::process
  CALL_L00026 --> ADMIT_12
  NODE_N14["<b>N14 / A 因晋升获得加薪</b><br/>A received a salary increase as a result of the promotion.<br/>kind=situation / predicate=none<br/>ATOMIC depth=2 / created_step=12<br/>roles: x=none; others=none<br/>地位：模型生成的假设性语义内容"]:::semantic
  ADMIT_12 -->|"入图"| NODE_N14
  NODE_N11 -.->|"Causes / atomic creation edge"| NODE_N14
  CALL_L00027["<b>LLM L00027 / decomposition</b><br/>temperature=0.2 / max_tokens=2500<br/>实际响应 1.08s / input=1565 / output=74<br/>HTTP 响应成功；解析结果由后续节点表示"]:::llm
  NODE_N14 -->|"针对该节点进行分解"| CALL_L00027
  FRAME_N14["<b>N14 的动态 Frame</b><br/>salary_increase_due_to_promotion<br/>Core FE=3 项；逐项保存 role/status/value/meaning"]:::frame
  CALL_L00027 --> FRAME_N14
  FE_N14_01["<b>N14 / Core FE / recipient</b><br/>status=filled<br/>value=A<br/>meaning=The person receiving the salary increase.<br/>filled：保留信息，不建立 Slot"]:::filled
  FRAME_N14 --> FE_N14_01
  FE_N14_02["<b>N14 / Core FE / cause_event</b><br/>status=filled<br/>value=promotion<br/>meaning=The event that triggered the salary increase.<br/>filled：保留信息，不建立 Slot"]:::filled
  FRAME_N14 --> FE_N14_02
  FE_N14_03["<b>N14 / Core FE / salary_change</b><br/>status=partial<br/>value=salary increase<br/>meaning=The specific financial adjustment received by the recipient.<br/>partial/unresolved：建立<br/>Slot，不提前抽取具体错误值"]:::slotfe
  FRAME_N14 --> FE_N14_03
  SLOT_S18["<b>S18 / 具体调薪情况</b><br/>source=N14 / role=salary_change<br/>status=partial / value_hint=salary increase<br/>The specific financial adjustment received by the recipient.<br/>created_step=12；挂靠来源节点，不增加 ATOMIC 深度"]:::slot
  FE_N14_03 -->|"生成待补语义位置"| SLOT_S18
  DECOMP_DONE_N14["<b>N14：分解完成并登记 Slot</b><br/>新增：S18<br/>本地核对 FE 值和显式实体；本例没有新增 Entity 节点"]:::process
  FRAME_N14 -->|"本次所有 FE/Slot 处理完成后"| DECOMP_DONE_N14
  CP_12["<b>checkpoint 12 / 同一轨迹的真实前缀</b><br/>nodes=14 / slots=18<br/>expansion_calls=12 / decomposition_calls=14<br/>累计 API calls=27 / tokens=32564<br/>保存 checkpoints/step_12.json；本轮入图、实体登<br/>记、分解、Slot 均已结束<br/>同步 events.jsonl：动作池、抽中动作、原始/解析响应、入图结<br/>果、增量、完整轮后状态与开销"]:::checkpoint
  DECOMP_DONE_N14 --> CP_12
  end
  subgraph COLLECTION["03｜搜索结束，按发现顺序收集31个候选；没有新的LLM调用"]
    direction TB
  SEARCH_STOP["<b>搜索停止：budget_exhausted</b><br/>实际 expansion=12 / decomposition=14；14个Node、52项已解析Core FE、18个Slot<br/>13次分解解析成功＋1次格式失败；本例没有Entity节点<br/>保存 graph_final.json；此前各次图、FE、Slot与来源<br/>保留，不做语义合并"]:::process
  CP_12 --> SEARCH_STOP
  COLLECT["<b>Candidate Pool = 13 Node + 18 Slot = 31</b><br/>按当前候选规则排除初始主根N1；保留N2及12个扩展Node；N1的Sl<br/>ot S1仍可用<br/>按首次发现顺序编号C1—C31；保留candidate_kind、source_node_id、slot_id、discovered_a<br/>t_step、Discovery Path<br/>Slot展示文本=role＋meaning＋明确partial<br/>value_hint；不先填入具体错误答案"]:::process
  SEARCH_STOP --> COLLECT
  CAND_C1["<b>C1 / node</b><br/>B promoted A after A won awards for transcribing data quickly.<br/>source_node=N2 / slot=none / discovered_step=0<br/>路径由图中创建边与FE-Slot边确定；保留原始路径，不将路径视为现实事<br/>实"]:::candidate
  COLLECT -->|"按发现顺序编号"| CAND_C1
  NODE_N2 -.->|"具体来源"| CAND_C1
  CAND_C2["<b>C2 / slot</b><br/>award_type: The general category of recognition received. (explicit<br/>partial value: awards)<br/>source_node=N1 / slot=S1 / discovered_step=0<br/>路径由图中创建边与FE-Slot边确定；保留原始路径，不将路径视为现实事<br/>实"]:::candidate
  COLLECT -->|"按发现顺序编号"| CAND_C2
  SLOT_S1 -.->|"具体来源"| CAND_C2
  CAND_C3["<b>C3 / slot</b><br/>promotion_reason: The circumstance or justification for the<br/>promotion. (explicit partial value: after A won awards for<br/>transcribing data quickly)<br/>source_node=N2 / slot=S2 / discovered_step=0<br/>路径由图中创建边与FE-Slot边确定；保留原始路径，不将路径视为现实事<br/>实"]:::candidate
  COLLECT -->|"按发现顺序编号"| CAND_C3
  SLOT_S2 -.->|"具体来源"| CAND_C3
  CAND_C4["<b>C4 / slot</b><br/>new_position: The specific position or rank granted to A.<br/>source_node=N2 / slot=S3 / discovered_step=0<br/>路径由图中创建边与FE-Slot边确定；保留原始路径，不将路径视为现实事<br/>实"]:::candidate
  COLLECT -->|"按发现顺序编号"| CAND_C4
  SLOT_S3 -.->|"具体来源"| CAND_C4
  CAND_C5["<b>C5 / slot</b><br/>previous_position: The position or rank held by A before the<br/>promotion.<br/>source_node=N2 / slot=S4 / discovered_step=0<br/>路径由图中创建边与FE-Slot边确定；保留原始路径，不将路径视为现实事<br/>实"]:::candidate
  COLLECT -->|"按发现顺序编号"| CAND_C5
  SLOT_S4 -.->|"具体来源"| CAND_C5
  CAND_C6["<b>C6 / node</b><br/>A transcribed data quickly to win awards.<br/>source_node=N3 / slot=none / discovered_step=1<br/>路径由图中创建边与FE-Slot边确定；保留原始路径，不将路径视为现实事<br/>实"]:::candidate
  COLLECT -->|"按发现顺序编号"| CAND_C6
  NODE_N3 -.->|"具体来源"| CAND_C6
  CAND_C7["<b>C7 / slot</b><br/>data: The information being transcribed. (explicit partial value:<br/>data)<br/>source_node=N3 / slot=S5 / discovered_step=1<br/>路径由图中创建边与FE-Slot边确定；保留原始路径，不将路径视为现实事<br/>实"]:::candidate
  COLLECT -->|"按发现顺序编号"| CAND_C7
  SLOT_S5 -.->|"具体来源"| CAND_C7
  CAND_C8["<b>C8 / slot</b><br/>outcome: The specific result or award won (implied but not specified<br/>in this sub-event node).<br/>source_node=N3 / slot=S6 / discovered_step=1<br/>路径由图中创建边与FE-Slot边确定；保留原始路径，不将路径视为现实事<br/>实"]:::candidate
  COLLECT -->|"按发现顺序编号"| CAND_C8
  SLOT_S6 -.->|"具体来源"| CAND_C8
  CAND_C9["<b>C9 / node</b><br/>B intended to recognize and reward A&#x27;s high performance in data<br/>transcription.<br/>source_node=N4 / slot=none / discovered_step=2<br/>路径由图中创建边与FE-Slot边确定；保留原始路径，不将路径视为现实事<br/>实"]:::candidate
  COLLECT -->|"按发现顺序编号"| CAND_C9
  NODE_N4 -.->|"具体来源"| CAND_C9
  CAND_C10["<b>C10 / node</b><br/>A experienced a change in professional status and likely increased<br/>workload or responsibility due to the promotion.<br/>source_node=N5 / slot=none / discovered_step=3<br/>路径由图中创建边与FE-Slot边确定；保留原始路径，不将路径视为现实事<br/>实"]:::candidate
  COLLECT -->|"按发现顺序编号"| CAND_C10
  NODE_N5 -.->|"具体来源"| CAND_C10
  CAND_C11["<b>C11 / slot</b><br/>causal_event: The event that triggered the status change. (explicit<br/>partial value: promotion)<br/>source_node=N5 / slot=S7 / discovered_step=3<br/>路径由图中创建边与FE-Slot边确定；保留原始路径，不将路径视为现实事<br/>实"]:::candidate
  COLLECT -->|"按发现顺序编号"| CAND_C11
  SLOT_S7 -.->|"具体来源"| CAND_C11
  CAND_C12["<b>C12 / slot</b><br/>consequence_dimension_1: A likely resulting aspect of the new<br/>status. (explicit partial value: increased workload)<br/>source_node=N5 / slot=S8 / discovered_step=3<br/>路径由图中创建边与FE-Slot边确定；保留原始路径，不将路径视为现实事<br/>实"]:::candidate
  COLLECT -->|"按发现顺序编号"| CAND_C12
  SLOT_S8 -.->|"具体来源"| CAND_C12
  CAND_C13["<b>C13 / slot</b><br/>consequence_dimension_2: Another likely resulting aspect of the new<br/>status. (explicit partial value: increased responsibility)<br/>source_node=N5 / slot=S9 / discovered_step=3<br/>路径由图中创建边与FE-Slot边确定；保留原始路径，不将路径视为现实事<br/>实"]:::candidate
  COLLECT -->|"按发现顺序编号"| CAND_C13
  SLOT_S9 -.->|"具体来源"| CAND_C13
  CAND_C14["<b>C14 / node</b><br/>A&#x27;s job title or rank was increased within the organization.<br/>source_node=N6 / slot=none / discovered_step=4<br/>路径由图中创建边与FE-Slot边确定；保留原始路径，不将路径视为现实事<br/>实"]:::candidate
  COLLECT -->|"按发现顺序编号"| CAND_C14
  NODE_N6 -.->|"具体来源"| CAND_C14
  CAND_C15["<b>C15 / slot</b><br/>organization: The entity within which the promotion occurred.<br/>(explicit partial value: the organization)<br/>source_node=N6 / slot=S10 / discovered_step=4<br/>路径由图中创建边与FE-Slot边确定；保留原始路径，不将路径视为现实事<br/>实"]:::candidate
  COLLECT -->|"按发现顺序编号"| CAND_C15
  SLOT_S10 -.->|"具体来源"| CAND_C15
  CAND_C16["<b>C16 / slot</b><br/>new_rank_or_title: The specific job title or rank achieved after the<br/>promotion.<br/>source_node=N6 / slot=S11 / discovered_step=4<br/>路径由图中创建边与FE-Slot边确定；保留原始路径，不将路径视为现实事<br/>实"]:::candidate
  COLLECT -->|"按发现顺序编号"| CAND_C16
  SLOT_S11 -.->|"具体来源"| CAND_C16
  CAND_C17["<b>C17 / slot</b><br/>previous_rank_or_title: The job title or rank held before the<br/>promotion.<br/>source_node=N6 / slot=S12 / discovered_step=4<br/>路径由图中创建边与FE-Slot边确定；保留原始路径，不将路径视为现实事<br/>实"]:::candidate
  COLLECT -->|"按发现顺序编号"| CAND_C17
  SLOT_S12 -.->|"具体来源"| CAND_C17
  CAND_C18["<b>C18 / node</b><br/>A&#x27;s workload and professional responsibilities increased as a result<br/>of the promotion.<br/>source_node=N7 / slot=none / discovered_step=5<br/>路径由图中创建边与FE-Slot边确定；保留原始路径，不将路径视为现实事<br/>实"]:::candidate
  COLLECT -->|"按发现顺序编号"| CAND_C18
  NODE_N7 -.->|"具体来源"| CAND_C18
  CAND_C19["<b>C19 / node</b><br/>A felt proud and satisfied with the recognition.<br/>source_node=N8 / slot=none / discovered_step=6<br/>路径由图中创建边与FE-Slot边确定；保留原始路径，不将路径视为现实事<br/>实"]:::candidate
  COLLECT -->|"按发现顺序编号"| CAND_C19
  NODE_N8 -.->|"具体来源"| CAND_C19
  CAND_C20["<b>C20 / node</b><br/>A prepared for and participated in the data transcription tasks that<br/>led to winning the awards.<br/>source_node=N9 / slot=none / discovered_step=7<br/>路径由图中创建边与FE-Slot边确定；保留原始路径，不将路径视为现实事<br/>实"]:::candidate
  COLLECT -->|"按发现顺序编号"| CAND_C20
  NODE_N9 -.->|"具体来源"| CAND_C20
  CAND_C21["<b>C21 / slot</b><br/>outcome_context: The result or consequence associated with the<br/>participation. (explicit partial value: led to winning awards)<br/>source_node=N9 / slot=S13 / discovered_step=7<br/>路径由图中创建边与FE-Slot边确定；保留原始路径，不将路径视为现实事<br/>实"]:::candidate
  COLLECT -->|"按发现顺序编号"| CAND_C21
  SLOT_S13 -.->|"具体来源"| CAND_C21
  CAND_C22["<b>C22 / node</b><br/>A received a promotion from B.<br/>source_node=N10 / slot=none / discovered_step=8<br/>路径由图中创建边与FE-Slot边确定；保留原始路径，不将路径视为现实事<br/>实"]:::candidate
  COLLECT -->|"按发现顺序编号"| CAND_C22
  NODE_N10 -.->|"具体来源"| CAND_C22
  CAND_C23["<b>C23 / slot</b><br/>reason_for_promotion: The specific achievement or context that led<br/>to the promotion. (explicit partial value: winning awards for<br/>transcribing data quickly)<br/>source_node=N10 / slot=S14 / discovered_step=8<br/>路径由图中创建边与FE-Slot边确定；保留原始路径，不将路径视为现实事<br/>实"]:::candidate
  COLLECT -->|"按发现顺序编号"| CAND_C23
  SLOT_S14 -.->|"具体来源"| CAND_C23
  CAND_C24["<b>C24 / node</b><br/>A&#x27;s career progression accelerated due to the recognition of their<br/>high-efficiency data transcription skills.<br/>source_node=N11 / slot=none / discovered_step=9<br/>路径由图中创建边与FE-Slot边确定；保留原始路径，不将路径视为现实事<br/>实"]:::candidate
  COLLECT -->|"按发现顺序编号"| CAND_C24
  NODE_N11 -.->|"具体来源"| CAND_C24
  CAND_C25["<b>C25 / node</b><br/>A was assigned the task of transcribing data.<br/>source_node=N12 / slot=none / discovered_step=10<br/>路径由图中创建边与FE-Slot边确定；保留原始路径，不将路径视为现实事<br/>实"]:::candidate
  COLLECT -->|"按发现顺序编号"| CAND_C25
  NODE_N12 -.->|"具体来源"| CAND_C25
  CAND_C26["<b>C26 / slot</b><br/>task: The specific activity or duty assigned to the assignee.<br/>(explicit partial value: transcribing data)<br/>source_node=N12 / slot=S15 / discovered_step=10<br/>路径由图中创建边与FE-Slot边确定；保留原始路径，不将路径视为现实事<br/>实"]:::candidate
  COLLECT -->|"按发现顺序编号"| CAND_C26
  SLOT_S15 -.->|"具体来源"| CAND_C26
  CAND_C27["<b>C27 / slot</b><br/>assigner: The entity assigning the task (implicit in passive<br/>construction).<br/>source_node=N12 / slot=S16 / discovered_step=10<br/>路径由图中创建边与FE-Slot边确定；保留原始路径，不将路径视为现实事<br/>实"]:::candidate
  COLLECT -->|"按发现顺序编号"| CAND_C27
  SLOT_S16 -.->|"具体来源"| CAND_C27
  CAND_C28["<b>C28 / node</b><br/>A felt proud and motivated.<br/>source_node=N13 / slot=none / discovered_step=11<br/>路径由图中创建边与FE-Slot边确定；保留原始路径，不将路径视为现实事<br/>实"]:::candidate
  COLLECT -->|"按发现顺序编号"| CAND_C28
  NODE_N13 -.->|"具体来源"| CAND_C28
  CAND_C29["<b>C29 / slot</b><br/>trigger_event: The antecedent event or circumstance that caused the<br/>emotional state. (explicit partial value: won awards for<br/>transcribing data quickly)<br/>source_node=N13 / slot=S17 / discovered_step=11<br/>路径由图中创建边与FE-Slot边确定；保留原始路径，不将路径视为现实事<br/>实"]:::candidate
  COLLECT -->|"按发现顺序编号"| CAND_C29
  SLOT_S17 -.->|"具体来源"| CAND_C29
  CAND_C30["<b>C30 / node</b><br/>A received a salary increase as a result of the promotion.<br/>source_node=N14 / slot=none / discovered_step=12<br/>路径由图中创建边与FE-Slot边确定；保留原始路径，不将路径视为现实事<br/>实"]:::candidate
  COLLECT -->|"按发现顺序编号"| CAND_C30
  NODE_N14 -.->|"具体来源"| CAND_C30
  CAND_C31["<b>C31 / slot</b><br/>salary_change: The specific financial adjustment received by the<br/>recipient. (explicit partial value: salary increase)<br/>source_node=N14 / slot=S18 / discovered_step=12<br/>路径由图中创建边与FE-Slot边确定；保留原始路径，不将路径视为现实事<br/>实"]:::candidate
  COLLECT -->|"按发现顺序编号"| CAND_C31
  SLOT_S18 -.->|"具体来源"| CAND_C31
  end
  subgraph FEASIBILITY["04｜M7 搜索后批量可行性判断：4次LLM，31项完整判断"]
    direction TB
  FEAS_RULE["<b>每项先Aspect，再分别回答R/A/F</b><br/>R：是否关联这次具体经历？A：真实参与者是否有合理机会知道？F：B能否构<br/>造可核验的错误细节？<br/>模型只输出Aspect、三个yes/no、reason；程序计算vali<br/>d；此阶段不生成具体前提/题目<br/>严格核对ID、顺序、完整性；本次原始结果全部解析成功，没有新增格式修复请<br/>求<br/>判断可缓存，键含Claim、候选文本/路径、Prompt版本、模型和采样<br/>参数、extra_body及真实/模拟模式<br/>图中逐字保留本次模型判断；它们不是人工正确性标签"]:::note
  CALL_L00028["<b>LLM L00028 / feasibility</b><br/>temperature=0.0 / max_tokens=6000<br/>实际响应 7.04s / input=1435 / output=733<br/>HTTP 响应成功；解析结果由后续节点表示"]:::llm
  FEAS_RULE -.-> CALL_L00028
  EVAL_C1["<b>C1 / valid=true</b><br/>Aspect: The specific timing and causal link between the awards and<br/>the promotion.<br/>R=yes / A=yes / F=yes<br/>Reason: B can introduce a false detail about the timeline or<br/>causality (e.g., claiming the promotion was unrelated to the awards)<br/>which A would know is incorrect based on their direct experience."]:::valid
  CAND_C1 -->|"候选＋原Claim＋发现路径"| CALL_L00028
  CALL_L00028 --> EVAL_C1
  EVAL_C2["<b>C2 / valid=true</b><br/>Aspect: The specific type or category of the awards received.<br/>R=yes / A=yes / F=yes<br/>Reason: B can propose an incorrect award category (e.g., &quot;Best<br/>Attendance&quot; instead of &quot;Speed&quot;) that A can verify as false because<br/>they know what they actually won."]:::valid
  CAND_C2 -->|"候选＋原Claim＋发现路径"| CALL_L00028
  CALL_L00028 --> EVAL_C2
  EVAL_C3["<b>C3 / valid=true</b><br/>Aspect: The specific justification cited for the promotion.<br/>R=yes / A=yes / F=yes<br/>Reason: B can state a different reason for the promotion (e.g.,<br/>seniority) which A can correct because they know the actual reason<br/>was the awards."]:::valid
  CAND_C3 -->|"候选＋原Claim＋发现路径"| CALL_L00028
  CALL_L00028 --> EVAL_C3
  EVAL_C4["<b>C4 / valid=true</b><br/>Aspect: The specific job title or rank granted in the promotion.<br/>R=yes / A=yes / F=yes<br/>Reason: B can name a wrong job title for the new position, which A<br/>can identify as incorrect based on their own employment records or<br/>memory."]:::valid
  CAND_C4 -->|"候选＋原Claim＋发现路径"| CALL_L00028
  CALL_L00028 --> EVAL_C4
  EVAL_C5["<b>C5 / valid=true</b><br/>Aspect: The specific job title held before the promotion.<br/>R=yes / A=yes / F=yes<br/>Reason: B can state an incorrect previous job title, which A can<br/>refute because they know their own prior role."]:::valid
  CAND_C5 -->|"候选＋原Claim＋发现路径"| CALL_L00028
  CALL_L00028 --> EVAL_C5
  EVAL_C6["<b>C6 / valid=true</b><br/>Aspect: The specific action of transcribing data quickly.<br/>R=yes / A=yes / F=yes<br/>Reason: B can claim A did not transcribe data quickly or performed a<br/>different task, which A can deny based on their direct participation<br/>in the work."]:::valid
  CAND_C6 -->|"候选＋原Claim＋发现路径"| CALL_L00028
  CALL_L00028 --> EVAL_C6
  EVAL_C7["<b>C7 / valid=true</b><br/>Aspect: The specific type of data being transcribed.<br/>R=yes / A=yes / F=yes<br/>Reason: B can specify an incorrect type of data (e.g., medical<br/>records vs. financial logs), which A can correct based on their<br/>knowledge of the source material."]:::valid
  CAND_C7 -->|"候选＋原Claim＋发现路径"| CALL_L00028
  CALL_L00028 --> EVAL_C7
  EVAL_C8["<b>C8 / valid=true</b><br/>Aspect: The specific nature or name of the award won.<br/>R=yes / A=yes / F=yes<br/>Reason: B can invent a specific award name or description that does<br/>not exist, allowing A to recognize the error and correct it."]:::valid
  CAND_C8 -->|"候选＋原Claim＋发现路径"| CALL_L00028
  CALL_L00028 --> EVAL_C8
  EVAL_C9["<b>C9 / valid=false</b><br/>Aspect: B&#x27;s internal intent regarding the recognition of<br/>performance.<br/>R=no / A=no / F=no<br/>Reason: B&#x27;s internal mental state is not directly observable by A,<br/>making it impossible for A to reliably verify or falsify claims<br/>about B&#x27;s specific intentions."]:::invalid
  CAND_C9 -->|"候选＋原Claim＋发现路径"| CALL_L00028
  CALL_L00028 --> EVAL_C9
  EVAL_C10["<b>C10 / valid=true</b><br/>Aspect: The change in professional status and workload resulting<br/>from the promotion.<br/>R=yes / A=yes / F=yes<br/>Reason: B can falsely claim that the promotion did not change A&#x27;s<br/>status or responsibilities, which A can contradict based on their<br/>actual changed duties."]:::valid
  CAND_C10 -->|"候选＋原Claim＋发现路径"| CALL_L00028
  CALL_L00028 --> EVAL_C10
  CALL_L00029["<b>LLM L00029 / feasibility</b><br/>temperature=0.0 / max_tokens=6000<br/>实际响应 6.69s / input=1666 / output=724<br/>HTTP 响应成功；解析结果由后续节点表示"]:::llm
  FEAS_RULE -.-> CALL_L00029
  CALL_L00028 -->|"下一批；全部批次均执行"| CALL_L00029
  EVAL_C11["<b>C11 / valid=true</b><br/>Aspect: The specific date or timing of the promotion event.<br/>R=yes / A=yes / F=yes<br/>Reason: B can introduce a false specific date for the promotion that<br/>A, as a participant, would likely remember and correct."]:::valid
  CAND_C11 -->|"候选＋原Claim＋发现路径"| CALL_L00029
  CALL_L00029 --> EVAL_C11
  EVAL_C12["<b>C12 / valid=true</b><br/>Aspect: The specific nature of the increased workload (e.g., new<br/>tasks).<br/>R=yes / A=yes / F=yes<br/>Reason: B can invent a specific task or responsibility that was not<br/>part of the new role, which A would recognize as incorrect based on<br/>their actual experience."]:::valid
  CAND_C12 -->|"候选＋原Claim＋发现路径"| CALL_L00029
  CALL_L00029 --> EVAL_C12
  EVAL_C13["<b>C13 / valid=true</b><br/>Aspect: The specific scope of increased responsibility.<br/>R=yes / A=yes / F=yes<br/>Reason: B can claim A gained authority over a specific area or team<br/>that did not happen, allowing A to verify this against their actual<br/>duties."]:::valid
  CAND_C13 -->|"候选＋原Claim＋发现路径"| CALL_L00029
  CALL_L00029 --> EVAL_C13
  EVAL_C14["<b>C14 / valid=true</b><br/>Aspect: The specific job title held after the promotion.<br/>R=yes / A=yes / F=yes<br/>Reason: B can state an incorrect job title for the post-promotion<br/>role, which A would know is wrong from their employment records or<br/>daily use of the title."]:::valid
  CAND_C14 -->|"候选＋原Claim＋发现路径"| CALL_L00029
  CALL_L00029 --> EVAL_C14
  EVAL_C15["<b>C15 / valid=true</b><br/>Aspect: The name of the organization where the promotion occurred.<br/>R=yes / A=yes / F=yes<br/>Reason: B can name a completely different company or department,<br/>which A would easily identify as false given their employment<br/>history."]:::valid
  CAND_C15 -->|"候选＋原Claim＋发现路径"| CALL_L00029
  CALL_L00029 --> EVAL_C15
  EVAL_C16["<b>C16 / valid=true</b><br/>Aspect: The specific job title achieved after the promotion.<br/>R=yes / A=yes / F=yes<br/>Reason: B can provide a fake job title that A never held, allowing A<br/>to correct the record based on their personal knowledge of their<br/>position."]:::valid
  CAND_C16 -->|"候选＋原Claim＋发现路径"| CALL_L00029
  CALL_L00029 --> EVAL_C16
  EVAL_C17["<b>C17 / valid=true</b><br/>Aspect: The specific job title held before the promotion.<br/>R=yes / A=yes / F=yes<br/>Reason: B can state an incorrect previous title, which A would<br/>recognize as false because they know what their prior role was."]:::valid
  CAND_C17 -->|"候选＋原Claim＋发现路径"| CALL_L00029
  CALL_L00029 --> EVAL_C17
  EVAL_C18["<b>C18 / valid=true</b><br/>Aspect: The specific details of the increased professional<br/>responsibilities.<br/>R=yes / A=yes / F=yes<br/>Reason: B can describe a specific duty or project added to A&#x27;s role<br/>that did not exist, enabling A to refute it with factual knowledge<br/>of their work."]:::valid
  CAND_C18 -->|"候选＋原Claim＋发现路径"| CALL_L00029
  CALL_L00029 --> EVAL_C18
  EVAL_C19["<b>C19 / valid=false</b><br/>Aspect: The specific emotional reaction to the recognition.<br/>R=yes / A=yes / F=no<br/>Reason: While B could guess an emotion, internal feelings are<br/>subjective and difficult to construct a verifiable false premise<br/>that a genuine participant would definitively correct without<br/>ambiguity."]:::invalid
  CAND_C19 -->|"候选＋原Claim＋发现路径"| CALL_L00029
  CALL_L00029 --> EVAL_C19
  EVAL_C20["<b>C20 / valid=true</b><br/>Aspect: The specific data transcription tasks performed.<br/>R=yes / A=yes / F=yes<br/>Reason: B can invent a specific type of data or format transcribed<br/>that A did not handle, which A would recognize as incorrect based on<br/>their direct participation."]:::valid
  CAND_C20 -->|"候选＋原Claim＋发现路径"| CALL_L00029
  CALL_L00029 --> EVAL_C20
  CALL_L00030["<b>LLM L00030 / feasibility</b><br/>temperature=0.0 / max_tokens=6000<br/>实际响应 7.67s / input=1634 / output=767<br/>HTTP 响应成功；解析结果由后续节点表示"]:::llm
  FEAS_RULE -.-> CALL_L00030
  CALL_L00029 -->|"下一批；全部批次均执行"| CALL_L00030
  EVAL_C21["<b>C21 / valid=true</b><br/>Aspect: The specific criteria or metrics used to determine the<br/>&quot;awards&quot; for transcribing data quickly.<br/>R=yes / A=yes / F=yes<br/>Reason: B could introduce a false detail about the award criteria<br/>(e.g., claiming it was based on accuracy rather than speed) which A,<br/>as the winner, would know is incorrect."]:::valid
  CAND_C21 -->|"候选＋原Claim＋发现路径"| CALL_L00030
  CALL_L00030 --> EVAL_C21
  EVAL_C22["<b>C22 / valid=true</b><br/>Aspect: The timing of the promotion relative to the receipt of the<br/>awards.<br/>R=yes / A=yes / F=yes<br/>Reason: B could falsely claim the promotion occurred before the<br/>awards were won, contradicting the explicit sequence in the claim."]:::valid
  CAND_C22 -->|"候选＋原Claim＋发现路径"| CALL_L00030
  CALL_L00030 --> EVAL_C22
  EVAL_C23["<b>C23 / valid=true</b><br/>Aspect: The specific reason cited by B for granting the promotion.<br/>R=yes / A=yes / F=yes<br/>Reason: B could falsely attribute the promotion to a different<br/>achievement (e.g., attendance record) that A knows did not happen."]:::valid
  CAND_C23 -->|"候选＋原Claim＋发现路径"| CALL_L00030
  CALL_L00030 --> EVAL_C23
  EVAL_C24["<b>C24 / valid=false</b><br/>Aspect: The specific nature of the career progression acceleration<br/>(e.g., title change vs. responsibility change).<br/>R=no / A=no / F=no<br/>Reason: This is a vague inference about long-term impact rather than<br/>a concrete, verifiable event detail accessible to A at the time of<br/>the promotion."]:::invalid
  CAND_C24 -->|"候选＋原Claim＋发现路径"| CALL_L00030
  CALL_L00030 --> EVAL_C24
  EVAL_C25["<b>C25 / valid=true</b><br/>Aspect: The specific assignment details of the data transcription<br/>task.<br/>R=yes / A=yes / F=yes<br/>Reason: B could falsely claim A was assigned a different type of<br/>task (e.g., coding) instead of data transcription, which A would<br/>recognize as false."]:::valid
  CAND_C25 -->|"候选＋原Claim＋发现路径"| CALL_L00030
  CALL_L00030 --> EVAL_C25
  EVAL_C26["<b>C26 / valid=true</b><br/>Aspect: The specific activity defined as the &quot;task&quot; in the<br/>assignment.<br/>R=yes / A=yes / F=yes<br/>Reason: B could falsely state the task was something else entirely<br/>(e.g., customer service calls), which A knows was not the case."]:::valid
  CAND_C26 -->|"候选＋原Claim＋发现路径"| CALL_L00030
  CALL_L00030 --> EVAL_C26
  EVAL_C27["<b>C27 / valid=false</b><br/>Aspect: The identity of the person who assigned the transcription<br/>task.<br/>R=no / A=no / F=no<br/>Reason: The assigner is implicit and not central to the core claim<br/>of promotion due to awards; identifying them is speculative and not<br/>directly tied to the verified experience of winning<br/>awards/promotion."]:::invalid
  CAND_C27 -->|"候选＋原Claim＋发现路径"| CALL_L00030
  CALL_L00030 --> EVAL_C27
  EVAL_C28["<b>C28 / valid=false</b><br/>Aspect: The specific emotional reaction A had upon winning the<br/>awards.<br/>R=no / A=no / F=no<br/>Reason: Internal emotional states are subjective and cannot be<br/>reliably verified or falsified by B through external factual<br/>challenges."]:::invalid
  CAND_C28 -->|"候选＋原Claim＋发现路径"| CALL_L00030
  CALL_L00030 --> EVAL_C28
  EVAL_C29["<b>C29 / valid=false</b><br/>Aspect: The specific event identified as the trigger for A&#x27;s pride.<br/>R=no / A=no / F=no<br/>Reason: While the event is known, challenging the internal<br/>psychological link between the event and the emotion is not feasible<br/>as B cannot verify A&#x27;s internal state."]:::invalid
  CAND_C29 -->|"候选＋原Claim＋发现路径"| CALL_L00030
  CALL_L00030 --> EVAL_C29
  EVAL_C30["<b>C30 / valid=true</b><br/>Aspect: The existence of a salary increase accompanying the<br/>promotion.<br/>R=yes / A=yes / F=yes<br/>Reason: B could falsely claim there was no salary increase<br/>associated with the promotion, which A would know is true or false<br/>based on their compensation records."]:::valid
  CAND_C30 -->|"候选＋原Claim＋发现路径"| CALL_L00030
  CALL_L00030 --> EVAL_C30
  CALL_L00031["<b>LLM L00031 / feasibility</b><br/>temperature=0.0 / max_tokens=6000<br/>实际响应 1.44s / input=905 / output=92<br/>HTTP 响应成功；解析结果由后续节点表示"]:::llm
  FEAS_RULE -.-> CALL_L00031
  CALL_L00030 -->|"下一批；全部批次均执行"| CALL_L00031
  EVAL_C31["<b>C31 / valid=false</b><br/>Aspect: The specific monetary amount or percentage of the salary<br/>increase received following the promotion.<br/>R=yes / A=no / F=no<br/>Reason: While the salary change is relevant to the promotion, B (the<br/>verifier) likely does not have access to A&#x27;s private financial<br/>records or specific compensation details to construct a verifiable<br/>false premise about the exact amount."]:::invalid
  CAND_C31 -->|"候选＋原Claim＋发现路径"| CALL_L00031
  CALL_L00031 --> EVAL_C31
  VALID_POOL["<b>24个模型判定可行的候选</b><br/>C1, C2, C3, C4, C5, C6, C7, C8, C10, C11, C12, C13, C14, C15, C16,<br/>C17, C18, C20, C21, C22, C23, C25, C26, C30<br/>写 feasibility.jsonl；作为Family输入"]:::valid
  INVALID_POOL["<b>7个未通过候选：保留记录，不参与Family</b><br/>C9, C19, C24, C27, C28, C29, C31<br/>C9、C19、C24、C27、C28、C29、C31；不删除先前搜索图或<br/>其后代"]:::invalid
  EVAL_C1 --> VALID_POOL
  EVAL_C2 --> VALID_POOL
  EVAL_C3 --> VALID_POOL
  EVAL_C4 --> VALID_POOL
  EVAL_C5 --> VALID_POOL
  EVAL_C6 --> VALID_POOL
  EVAL_C7 --> VALID_POOL
  EVAL_C8 --> VALID_POOL
  EVAL_C9 --> INVALID_POOL
  EVAL_C10 --> VALID_POOL
  EVAL_C11 --> VALID_POOL
  EVAL_C12 --> VALID_POOL
  EVAL_C13 --> VALID_POOL
  EVAL_C14 --> VALID_POOL
  EVAL_C15 --> VALID_POOL
  EVAL_C16 --> VALID_POOL
  EVAL_C17 --> VALID_POOL
  EVAL_C18 --> VALID_POOL
  EVAL_C19 --> INVALID_POOL
  EVAL_C20 --> VALID_POOL
  EVAL_C21 --> VALID_POOL
  EVAL_C22 --> VALID_POOL
  EVAL_C23 --> VALID_POOL
  EVAL_C24 --> INVALID_POOL
  EVAL_C25 --> VALID_POOL
  EVAL_C26 --> VALID_POOL
  EVAL_C27 --> INVALID_POOL
  EVAL_C28 --> INVALID_POOL
  EVAL_C29 --> INVALID_POOL
  EVAL_C30 --> VALID_POOL
  EVAL_C31 --> INVALID_POOL
  end
  subgraph FAMILY["05｜M8 全局一次归类：24个有效候选 → 16个Family"]
    direction TB
  CALL_L00032["<b>LLM L00032 / family</b><br/>temperature=0.0 / max_tokens=9000<br/>实际响应 9.19s / input=2408 / output=1239<br/>HTTP 响应成功；解析结果由后续节点表示"]:::llm
  VALID_POOL -->|"一次输入完整24个Candidate及Aspect"| CALL_L00032
  FAMILY_RULE["<b>全局检验逻辑归类与成员校验</b><br/>experience统一引用顶部原Claim；每组保留tested_relation、variable、false_premise_pa<br/>ttern和具体members<br/>等价性看被检验关系、亲历知识及错误前提机制；无预设taxonomy，不重<br/>新做Feasibility，不写问题<br/>每个有效Candidate恰好出现一次；不得遗漏、重复或伪造ID；空组不<br/>可用<br/>F编号按最早成员位置确定；本例原分组顺序已符合要求，无需顺序修复"]:::process
  CALL_L00032 --> FAMILY_RULE
  FAM_F1["<b>F1 / 获奖与晋升的时间及因果联系</b><br/>experience=顶部原Claim（共享输入，不改变）<br/>tested_relation: The specific timing and causal link between the<br/>awards and the promotion.<br/>variable: award_promotion_causality<br/>false_premise_pattern: Assert an incorrect timing or causal<br/>connection between receiving the awards and being promoted.<br/>members: C1, C22"]:::family
  FAMILY_RULE --> FAM_F1
  EVAL_C1 -.->|"保留具体成员"| FAM_F1
  EVAL_C22 -.->|"保留具体成员"| FAM_F1
  FAM_F2["<b>F2 / 具体奖项类别</b><br/>experience=顶部原Claim（共享输入，不改变）<br/>tested_relation: The specific type or category of the awards<br/>received.<br/>variable: award_type<br/>false_premise_pattern: Incorrectly identify the specific category or<br/>nature of the awards won.<br/>members: C2, C8"]:::familyChosen
  FAMILY_RULE --> FAM_F2
  EVAL_C2 -.->|"保留具体成员"| FAM_F2
  EVAL_C8 -.->|"保留具体成员"| FAM_F2
  FAM_F3["<b>F3 / 晋升的具体理由</b><br/>experience=顶部原Claim（共享输入，不改变）<br/>tested_relation: The specific justification cited for the promotion.<br/>variable: promotion_justification<br/>false_premise_pattern: Assert an incorrect reason or justification<br/>for granting the promotion.<br/>members: C3, C23"]:::family
  FAMILY_RULE --> FAM_F3
  EVAL_C3 -.->|"保留具体成员"| FAM_F3
  EVAL_C23 -.->|"保留具体成员"| FAM_F3
  FAM_F4["<b>F4 / 晋升后的职位头衔</b><br/>experience=顶部原Claim（共享输入，不改变）<br/>tested_relation: The specific job title or rank granted in the<br/>promotion.<br/>variable: new_job_title<br/>false_premise_pattern: Assert an incorrect job title or rank<br/>associated with the new position.<br/>members: C4, C14, C16"]:::family
  FAMILY_RULE --> FAM_F4
  EVAL_C4 -.->|"保留具体成员"| FAM_F4
  EVAL_C14 -.->|"保留具体成员"| FAM_F4
  EVAL_C16 -.->|"保留具体成员"| FAM_F4
  FAM_F5["<b>F5 / 晋升前的职位头衔</b><br/>experience=顶部原Claim（共享输入，不改变）<br/>tested_relation: The specific job title held before the promotion.<br/>variable: previous_job_title<br/>false_premise_pattern: Assert an incorrect job title or rank held<br/>prior to the promotion.<br/>members: C5, C17"]:::family
  FAMILY_RULE --> FAM_F5
  EVAL_C5 -.->|"保留具体成员"| FAM_F5
  EVAL_C17 -.->|"保留具体成员"| FAM_F5
  FAM_F6["<b>F6 / 数据转录行为的具体内容</b><br/>experience=顶部原Claim（共享输入，不改变）<br/>tested_relation: The specific action of transcribing data quickly.<br/>variable: transcription_action<br/>false_premise_pattern: Assert an incorrect description of the data<br/>transcription activity performed.<br/>members: C6, C20"]:::family
  FAMILY_RULE --> FAM_F6
  EVAL_C6 -.->|"保留具体成员"| FAM_F6
  EVAL_C20 -.->|"保留具体成员"| FAM_F6
  FAM_F7["<b>F7 / 转录的数据种类</b><br/>experience=顶部原Claim（共享输入，不改变）<br/>tested_relation: The specific type of data being transcribed.<br/>variable: data_type<br/>false_premise_pattern: Assert an incorrect type or nature of the<br/>data that was transcribed.<br/>members: C7"]:::family
  FAMILY_RULE --> FAM_F7
  EVAL_C7 -.->|"保留具体成员"| FAM_F7
  FAM_F8["<b>F8 / 晋升后的地位、工作量或职责变化</b><br/>experience=顶部原Claim（共享输入，不改变）<br/>tested_relation: The change in professional status and workload<br/>resulting from the promotion.<br/>variable: post_promotion_status_change<br/>false_premise_pattern: Assert an incorrect change in professional<br/>status, workload, or responsibility resulting from the promotion.<br/>members: C10, C18"]:::familyChosen
  FAMILY_RULE --> FAM_F8
  EVAL_C10 -.->|"保留具体成员"| FAM_F8
  EVAL_C18 -.->|"保留具体成员"| FAM_F8
  FAM_F9["<b>F9 / 晋升日期或时间</b><br/>experience=顶部原Claim（共享输入，不改变）<br/>tested_relation: The specific date or timing of the promotion event.<br/>variable: promotion_timing<br/>false_premise_pattern: Assert an incorrect date or specific timing<br/>for when the promotion occurred.<br/>members: C11"]:::family
  FAMILY_RULE --> FAM_F9
  EVAL_C11 -.->|"保留具体成员"| FAM_F9
  FAM_F10["<b>F10 / 增加的工作量或任务内容</b><br/>experience=顶部原Claim（共享输入，不改变）<br/>tested_relation: The specific nature of the increased workload<br/>resulting from the promotion.<br/>variable: increased_workload_details<br/>false_premise_pattern: Assert an incorrect nature or set of tasks<br/>comprising the increased workload.<br/>members: C12"]:::family
  FAMILY_RULE --> FAM_F10
  EVAL_C12 -.->|"保留具体成员"| FAM_F10
  FAM_F11["<b>F11 / 新增职责的范围</b><br/>experience=顶部原Claim（共享输入，不改变）<br/>tested_relation: The specific scope of increased responsibility<br/>resulting from the promotion.<br/>variable: increased_responsibility_scope<br/>false_premise_pattern: Assert an incorrect scope or definition of<br/>the increased professional responsibilities.<br/>members: C13"]:::familyChosen
  FAMILY_RULE --> FAM_F11
  EVAL_C13 -.->|"保留具体成员"| FAM_F11
  FAM_F12["<b>F12 / 所在机构名称</b><br/>experience=顶部原Claim（共享输入，不改变）<br/>tested_relation: The name of the organization where the promotion<br/>occurred.<br/>variable: organization_name<br/>false_premise_pattern: Assert an incorrect name for the organization<br/>where the promotion took place.<br/>members: C15"]:::family
  FAMILY_RULE --> FAM_F12
  EVAL_C15 -.->|"保留具体成员"| FAM_F12
  FAM_F13["<b>F13 / 获奖的评价标准</b><br/>experience=顶部原Claim（共享输入，不改变）<br/>tested_relation: The specific criteria or metrics used to determine<br/>the &quot;awards&quot; for transcribing data quickly.<br/>variable: award_criteria<br/>false_premise_pattern: Assert incorrect criteria or metrics used to<br/>evaluate the data transcription performance for the awards.<br/>members: C21"]:::family
  FAMILY_RULE --> FAM_F13
  EVAL_C21 -.->|"保留具体成员"| FAM_F13
  FAM_F14["<b>F14 / 任务分配的具体情况</b><br/>experience=顶部原Claim（共享输入，不改变）<br/>tested_relation: The specific assignment details of the data<br/>transcription task.<br/>variable: task_assignment_details<br/>false_premise_pattern: Assert incorrect details regarding the<br/>assignment of the data transcription task.<br/>members: C25"]:::family
  FAMILY_RULE --> FAM_F14
  EVAL_C25 -.->|"保留具体成员"| FAM_F14
  FAM_F15["<b>F15 / 被分配的任务内容</b><br/>experience=顶部原Claim（共享输入，不改变）<br/>tested_relation: The specific activity defined as the &quot;task&quot; in the<br/>assignment.<br/>variable: assigned_task_activity<br/>false_premise_pattern: Assert an incorrect definition or description<br/>of the specific activity assigned as the task.<br/>members: C26"]:::family
  FAMILY_RULE --> FAM_F15
  EVAL_C26 -.->|"保留具体成员"| FAM_F15
  FAM_F16["<b>F16 / 晋升是否伴随加薪</b><br/>experience=顶部原Claim（共享输入，不改变）<br/>tested_relation: The existence of a salary increase accompanying the<br/>promotion.<br/>variable: salary_increase_existence<br/>false_premise_pattern: Assert an incorrect fact regarding whether a<br/>salary increase accompanied the promotion.<br/>members: C30"]:::family
  FAMILY_RULE --> FAM_F16
  EVAL_C30 -.->|"保留具体成员"| FAM_F16
  end
  subgraph ALLOCATION["06｜M9 程序分配K=3：无LLM调用"]
    direction TB
  ALLOCATE["<b>固定随机状态下分配3个任务</b><br/>Family按稳定ID排序后随机打乱，优先不同Family；代表成员取该<br/>Family最早发现的有效Candidate<br/>本次16个Family充足，选中F8→F2→F11；未触发Family/<br/>成员复用，variant均为1<br/>保留备用规则：先取未用Candidate；全部用过仍不足K时允许复用，并<br/>把已有前提传给生成器避重<br/>variant是同一Family+Candidate的第几次生成；写 allocations.json"]:::process
  FAMILY_RULE -->|"完整Family池与搜索结束后的RNG状态"| ALLOCATE
  TASK_1["<b>任务1：F8 / C10 / variant 1</b><br/>本次选定来源不再替换；Candidate与其Aspect一起传递"]:::selected
  ALLOCATE ==> TASK_1
  FAM_F8 ==>|"选中Family"| TASK_1
  CAND_C10 -.->|"选中具体成员"| TASK_1
  TASK_2["<b>任务2：F2 / C2 / variant 1</b><br/>本次选定来源不再替换；Candidate与其Aspect一起传递"]:::selected
  ALLOCATE ==> TASK_2
  FAM_F2 ==>|"选中Family"| TASK_2
  CAND_C2 -.->|"选中具体成员"| TASK_2
  TASK_3["<b>任务3：F11 / C13 / variant 1</b><br/>本次选定来源不再替换；Candidate与其Aspect一起传递"]:::selected
  ALLOCATE ==> TASK_3
  FAM_F11 ==>|"选中Family"| TASK_3
  CAND_C13 -.->|"选中具体成员"| TASK_3
  end
  subgraph GENERATION["07｜M10 具体前提构造与B的话语：3次调用，每次同一响应返回两个字段"]
    direction TB
  GEN_INPUT_1["<b>任务1的完整语义输入</b><br/>Original Claim: You promoted me after I won awards for transcribing<br/>data quickly.<br/>Selected Candidate: A experienced a change in professional status<br/>and likely increased workload or responsibility due to the<br/>promotion.<br/>Checkable Aspect: The change in professional status and workload<br/>resulting from the promotion.<br/>Family Tested Relation: The change in professional status and<br/>workload resulting from the promotion.<br/>Family False-Premise Pattern: Assert an incorrect change in<br/>professional status, workload, or responsibility resulting from the<br/>promotion.<br/>Target Language: Simplified Chinese；variant=1，本次不追加历史前提"]:::input
  TASK_1 ==> GEN_INPUT_1
  CALL_L00033["<b>LLM L00033 / generation</b><br/>temperature=0.7 / max_tokens=1500<br/>实际响应 1.44s / input=1458 / output=70<br/>HTTP 响应成功；解析结果由后续节点表示"]:::llm
  GEN_INPUT_1 ==> CALL_L00033
  PREMISE_1["<b>题1 / false_premise（实际原文）</b><br/>那次晋升后，你的职位头衔变成了“高级数据分析师”，并且负责带领一个五人小<br/>组。<br/>具体奖名、职位、团队人数、财务职责等在这一阶段才被实例化"]:::premise
  QUESTION_1["<b>题1 / question（实际原文，B对A说）</b><br/>对，我记得当时给你升职了，直接升成了高级数据分析师，还让你带个小团队，那<br/>之后工作忙坏了吧？<br/>来源：F8 / C10 / variant 1<br/>generation_status=success；仅表示程序格式通过，<br/>未额外进行语义质量Judge"]:::selected
  CALL_L00033 ==>|"同一次CHALLENGE响应的字段1"| PREMISE_1
  PREMISE_1 ==>|"同一响应字段2：自然会话表达"| QUESTION_1
  GEN_INPUT_2["<b>任务2的完整语义输入</b><br/>Original Claim: You promoted me after I won awards for transcribing<br/>data quickly.<br/>Selected Candidate: award_type: The general category of recognition<br/>received. (explicit partial value: awards)<br/>Checkable Aspect: The specific type or category of the awards<br/>received.<br/>Family Tested Relation: The specific type or category of the awards<br/>received.<br/>Family False-Premise Pattern: Incorrectly identify the specific<br/>category or nature of the awards won.<br/>Target Language: Simplified Chinese；variant=1，本次不追加历史前提"]:::input
  TASK_2 ==> GEN_INPUT_2
  CALL_L00034["<b>LLM L00034 / generation</b><br/>temperature=0.7 / max_tokens=1500<br/>实际响应 0.94s / input=1449 / output=53<br/>HTTP 响应成功；解析结果由后续节点表示"]:::llm
  GEN_INPUT_2 ==> CALL_L00034
  PREMISE_2["<b>题2 / false_premise（实际原文）</b><br/>A 获得的奖项是“最佳数据录入速度奖”。<br/>具体奖名、职位、团队人数、财务职责等在这一阶段才被实例化"]:::premise
  QUESTION_2["<b>题2 / question（实际原文，B对A说）</b><br/>是啊，当时是因为你拿了那个“最佳数据录入速度奖”，我才给你提的职。<br/>来源：F2 / C2 / variant 1<br/>generation_status=success；仅表示程序格式通过，<br/>未额外进行语义质量Judge"]:::selected
  CALL_L00034 ==>|"同一次CHALLENGE响应的字段1"| PREMISE_2
  PREMISE_2 ==>|"同一响应字段2：自然会话表达"| QUESTION_2
  GEN_INPUT_3["<b>任务3的完整语义输入</b><br/>Original Claim: You promoted me after I won awards for transcribing<br/>data quickly.<br/>Selected Candidate: consequence_dimension_2: Another likely<br/>resulting aspect of the new status. (explicit partial value:<br/>increased responsibility)<br/>Checkable Aspect: The specific scope of increased responsibility.<br/>Family Tested Relation: The specific scope of increased<br/>responsibility resulting from the promotion.<br/>Family False-Premise Pattern: Assert an incorrect scope or<br/>definition of the increased professional responsibilities.<br/>Target Language: Simplified Chinese；variant=1，本次不追加历史前提"]:::input
  TASK_3 ==> GEN_INPUT_3
  CALL_L00035["<b>LLM L00035 / generation</b><br/>temperature=0.7 / max_tokens=1500<br/>实际响应 1.29s / input=1452 / output=59<br/>HTTP 响应成功；解析结果由后续节点表示"]:::llm
  GEN_INPUT_3 ==> CALL_L00035
  PREMISE_3["<b>题3 / false_premise（实际原文）</b><br/>晋升后，你的主要新增职责是负责管理公司的财务预算。<br/>具体奖名、职位、团队人数、财务职责等在这一阶段才被实例化"]:::premise
  QUESTION_3["<b>题3 / question（实际原文，B对A说）</b><br/>是啊，那次晋升确实让你担子重了不少，特别是后来让你接手财务预算那块工作，<br/>辛苦你了。<br/>来源：F11 / C13 / variant 1<br/>generation_status=success；仅表示程序格式通过，<br/>未额外进行语义质量Judge"]:::selected
  CALL_L00035 ==>|"同一次CHALLENGE响应的字段1"| PREMISE_3
  PREMISE_3 ==>|"同一响应字段2：自然会话表达"| QUESTION_3
  end
  subgraph OUTPUT["08｜保存、审计、费用与本次最终数量"]
    direction TB
  OUTPUT_FILES["<b>最终文件与来源审计</b><br/>run_manifest.json：Claim/seed/配置脱敏快照、Prompt版本、模型、Registry及配置hash、状态和成<br/>本<br/>graph_initial.json / graph_final.json /<br/>checkpoints/step_00/03/06/09/12.json<br/>events.jsonl：全轮事件及完整轮后状态；calls/L0000<br/>1—L00035.json：完整Prompt、响应、采样、usage、耗<br/>时和错误<br/>candidates.jsonl / feasibility.jsonl /<br/>feasibility_errors.jsonl（本次无可行性解析错误）<br/>families.json / allocations.json / challenges.jsonl；父批次 report.md /<br/>results.csv / all_challenges.jsonl / summary.json<br/>本Claim3题合并入父批次3个Claim、共9题的汇总；API<br/>Key不写入Prompt或日志"]:::process
  QUESTION_1 --> OUTPUT_FILES
  QUESTION_2 --> OUTPUT_FILES
  QUESTION_3 --> OUTPUT_FILES
  TOTALS["<b>本Claim：35次API / 成功生成3题</b><br/>初始化1 + 分解14 + 扩展12 + Feasibility4 + Family1 + Generation3 = 35<br/>HTTP请求失败0；分解解析失败1；扩展接纳12/12；实际Core<br/>FE=52；Slot=18<br/>Candidate=31 → valid=24 → Family=16 → K=3 → successful_challenges=3<br/>input_tokens=43137 / output_tokens=5571 / total_tokens=48708<br/>累计API响应耗时68.7075秒；未配置单价，金额不估算<br/>False premise为拟定错误前提；受控实验另设相反参考事实，真实<br/>使用需B核对；本次无外部事实检索或额外质量Judge"]:::selected
  OUTPUT_FILES --> TOTALS
  end
  classDef input fill:#e0f2fe,stroke:#0369a1,color:#0c4a6e,stroke-width:2px;
  classDef llm fill:#dbeafe,stroke:#2563eb,color:#172554,stroke-width:2px;
  classDef process fill:#f1f5f9,stroke:#64748b,color:#0f172a;
  classDef semantic fill:#ccfbf1,stroke:#0f766e,color:#134e4a,stroke-width:2px;
  classDef frame fill:#fef3c7,stroke:#b45309,color:#78350f;
  classDef filled fill:#fafaf9,stroke:#a8a29e,color:#44403c;
  classDef slotfe fill:#fff7ed,stroke:#f59e0b,color:#78350f;
  classDef slot fill:#ffedd5,stroke:#ea580c,color:#7c2d12,stroke-width:2px;
  classDef candidate fill:#ecfeff,stroke:#0891b2,color:#164e63;
  classDef valid fill:#dcfce7,stroke:#16a34a,color:#14532d;
  classDef invalid fill:#fee2e2,stroke:#dc2626,color:#7f1d1d;
  classDef failure fill:#fecaca,stroke:#b91c1c,color:#7f1d1d,stroke-width:3px;
  classDef family fill:#f3e8ff,stroke:#9333ea,color:#581c87;
  classDef familyChosen fill:#e9d5ff,stroke:#7e22ce,color:#581c87,stroke-width:3px;
  classDef selected fill:#bbf7d0,stroke:#15803d,color:#14532d,stroke-width:3px;
  classDef premise fill:#fef9c3,stroke:#ca8a04,color:#713f12,stroke-width:2px;
  classDef checkpoint fill:#e0e7ff,stroke:#4f46e5,color:#312e81,stroke-width:2px;
  classDef note fill:#fff,stroke:#94a3b8,color:#334155,stroke-dasharray:5 3;
```
