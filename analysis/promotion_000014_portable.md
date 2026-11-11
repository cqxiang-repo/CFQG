# 获奖后晋升：完整Mermaid图（公共字段引用版）

全部283个图形节点与434条连线保留。公共调用参数、重复的节点文本和语义输入通过来源框引用；原始Node、FE、Aspect、判断理由、Family定义及最终前提/话语均保留。

```mermaid
%%{init: {"theme": "base", "htmlLabels": true, "fontFamily": "Microsoft YaHei, Arial, sans-serif", "flowchart": {"useMaxWidth": false, "curve": "linear", "nodeSpacing": 24, "rankSpacing": 40}, "maxTextSize": 200000, "maxEdges": 2000}}%%
flowchart TB
%% 完整真实轨迹：14 Node / 52 Core FE / 18 Slot / 31 Candidate / 16 Family / 35 LLM calls
%% 实线：处理顺序或归属；虚线：语义来源/交叉引用；粗线：本次选中的三条生成任务
subgraph CONTEXT["00｜原始输入、角色、边界与本次配置"]
direction TB
v1["ROCStories-train-story_000014<br>You promoted me after I won awards for transcribing data quickly.<br>A 因快速转录数据获奖后，B 提拔了 A。<br>只把 Claim 作为初始化 user<br>输入，不传故事正文、真实职位、核验答案或私人事实。"]:::s1
v2["A/B 与输入地位<br>A=Claim 说话者、获奖者、被晋升者<br>B=听取 Claim 的验证者、被声称曾提拔 A 的人<br>Claim 是 A<br>的声称；扩展是探索假设；生成前提拟在受控测试中设为错误。"]:::s2
v3["本次执行参数<br>模型：qwen3.7-flash-2026-07-15；enable_thinking=false；超时180秒；无自动重试<br>原始批次：48条中以 sampling_seed=42<br>抽3条；这里完整展示其中第2条<br>本 Claim 的搜索/分配 seed=4755914447064256806<br>B=12次扩展；D=2；targets_per_expansion=1；每个动作最多尝试1次<br>分解最多16次（含初始与失败），每节点最多1次；目标语言=Simplif<br>ied Chinese；K=3<br>共享调用参数：初始化/分解 T=0.2 Max=2500；扩展 T=0.7 Max=1000；Feasibility T=0 Max=6000；Family T=0 Max=9000；生成 T=0.7<br>Max=1500<br>所有扩展Node predicate=none、x=none、others=[]；N1/N2的predicate和角色另列。所有35次HTTP请求均返回成功。"]:::s2
v4["图例与计数口径<br>蓝色：LLM 调用；灰色：程序；青色：语义节点；米色：Core<br>FE；橙色：Slot<br>绿色：模型判定可行；红色：未通过或解析失败；紫色：Family；深绿粗线<br>：选中任务<br>R=经历相关性；A=亲历者可知性；F=错误前提可构造性；valid由程序<br>计算 R且A且F<br>所有52项Core FE、18个Slot、31个候选及Aspect/判断<br>理由、16个Family及成员、35次调用均展开<br>共享规则：filled FE不建Slot，partial/unresolved FE才建Slot；Slot的value_hint=其来源FE的value。<br>候选节点文本=来源Node原文；Slot候选文本=role+meanin<br>g+已有partial value_hint；全部值在所连源节点中保留。<br>语义来源沿atomic创建链与FE-Slot边追溯；初始before只记<br>录明示先后。生成输入框引用原图字段，未删语义输入。<br>FE中文字段：状态=status；值=value；释义=meaning；<br>role在框标题中。"]:::s2
v1 -.-> v2
v3 -.-> v1
end
subgraph INITIAL["01｜M1 初始化 + M2 初始分解：调用 L00001—L00003"]
direction TB
v5["LLM L00001 / initialization<br>1.19s | input=1231 | output=98"]:::s3
v1 --> v5
v6["N1 / A 因快速转录数据获奖<br>A won awards for transcribing data quickly.<br>kind=situation | depth=0 | step=0<br>predicate=win_awards<br>x=A | others=none"]:::s4
v7["N2 / A 获奖后，B 提拔 A<br>B promoted A after A won awards for transcribing data quickly.<br>kind=situation | depth=0 | step=0<br>predicate=promote<br>x=B | others=A"]:::s4
v5 --> v6
v5 --> v7
v6 -.->|"initial_structural: before；仅记录明示先后"| v7
v8["初始实体登记：本地程序<br>以明确文本跨度和 FE value 为依据；跳过 A/B<br>单独指代、抽象属性、时间或不确定短语<br>本条实际未登记额外 Entity；初始两个节点均为 situation"]:::s5
v6 -.-> v8
v7 -.-> v8
v9["LLM L00002 / decomposition<br>1.31s | input=1522 | output=75"]:::s3
v6 --> v9
v10["N1 的动态 Frame<br>award_recognition"]:::s6
v9 --> v10
v11["N1 / recipient<br>状态=filled<br>值=A<br>释义=The person receiving the awards."]:::s7
v10 --> v11
v12["N1 / award_type<br>状态=partial<br>值=awards<br>释义=The general category of recognition received."]:::s8
v10 --> v12
v13["S1 / 具体奖项种类<br>source=N1 | role=award_type | step=0<br>status/value_hint/meaning继承所连FE；未填具体错误值"]:::s9
v12 --> v13
v14["N1 / reason_for_award<br>状态=filled<br>值=transcribing data quickly<br>释义=The specific achievement or performance that led to the awards."]:::s7
v10 --> v14
v15["N1：分解完成并登记 Slot<br>新增：S1"]:::s5
v10 --> v15
v8 --> v9
v16["LLM L00003 / decomposition<br>1.26s | input=1528 | output=110"]:::s3
v7 --> v16
v17["N2 的动态 Frame<br>promotion"]:::s6
v16 --> v17
v18["N2 / promoter<br>状态=filled<br>值=B<br>释义=The person granting the promotion."]:::s7
v17 --> v18
v19["N2 / promoted_person<br>状态=filled<br>值=A<br>释义=The person receiving the promotion."]:::s7
v17 --> v19
v20["N2 / promotion_reason<br>状态=partial<br>值=after A won awards for transcribing data quickly<br>释义=The circumstance or justification for the promotion."]:::s8
v17 --> v20
v21["S2 / 晋升背景或理由<br>source=N2 | role=promotion_reason | step=0<br>status/value_hint/meaning继承所连FE；未填具体错误值"]:::s9
v20 --> v21
v22["N2 / new_position<br>状态=unresolved<br>值=none<br>释义=The specific position or rank granted to A."]:::s8
v17 --> v22
v23["S3 / 晋升后的职位<br>source=N2 | role=new_position | step=0<br>status/value_hint/meaning继承所连FE；未填具体错误值"]:::s9
v22 --> v23
v24["N2 / previous_position<br>状态=unresolved<br>值=none<br>释义=The position or rank held by A before the promotion."]:::s8
v17 --> v24
v25["S4 / 晋升前的职位<br>source=N2 | role=previous_position | step=0<br>status/value_hint/meaning继承所连FE；未填具体错误值"]:::s9
v24 --> v25
v26["N2：分解完成并登记 Slot<br>新增：S2, S3, S4"]:::s5
v17 --> v26
v15 -->|"随后分解第二根节点"| v16
v27["checkpoint 0 / 同一轨迹的真实前缀<br>nodes=2 / slots=4<br>expansion_calls=0 / decomposition_calls=2<br>累计 API calls=3 / tokens=4564"]:::s10
v26 --> v27
end
subgraph SEARCH_POLICY["02｜M3—M6 搜索控制规则：程序执行，不额外请求关系评分"]
direction TB
v28["完整 ATOMIC Registry<br>登记23条；22条output_mode=proposition可搜索；isFilledBy为filler-only，不进入动作池<br>event: isAfter, HasSubEvent, isBefore, HinderedBy, Causes, xReason, isFilledBy<br>social: xNeed, xAttr, xEffect, xReact, xWant, xIntent, oEffect, oReact, oWant<br>physical: ObjectUse, AtLocation, MadeUpOf, HasProperty, CapableOf, Desires, NotDesires<br>按source kind、required roles、entity_subkind、depth&lt;2、未尝试过滤；稳定排序后全局均匀抽样"]:::s5
v29["逐轮规则与预算<br>每轮重建全部合法(Node,<br>Relation)动作；抽中后立即标记attempted，固定动作不重复<br>一次扩展只请求1个目标；失败/格式拒绝也消耗一次扩展预算<br>ATOMIC边使depth+1；实体引用/FE-Slot不增加ATOMIC深度；depth=2不再扩展<br>搜索阶段不做Feasibility/Family反馈、不按价值排序、不跨<br>扩展合并语义节点<br>本次12个扩展均通过结构接纳；随后各做1次分解；第9步仅分解解析失败<br>每次扩展输入原Claim、源文本/kind、发现路径、角色绑定、当前单条<br>关系及其目标约束。"]:::s5
v30["M6 接纳、实体登记与分解顺序<br>严格解析EXPANSION三个字段：text / kind /<br>entity_mentions；校验输入、角色、深度和目标kind<br>文本非空且与源文本不完全相同；Registry未给更窄目标kind时只校<br>验三种基本kind并记warning<br>mention必须有文本跨度；无依据者忽略并记warning；A/B单独<br>指代不登记<br>接纳 → 新Node/Edge → 实体登记 →<br>Situation/State预算内分解 → Slot/FE实体核对 →<br>完成本轮<br>程序检查结构；未额外执行关系语义LLM<br>Judge；未确认任何假设为现实事实"]:::s5
v27 --> v28
v28 --> v29
v29 -.-> v30
end
subgraph STEP_GROUP_01["搜索第01步｜N2 + HasSubEvent → N3"]
direction TB
v31["第1次扩展尝试 / 全局均匀抽样<br>动作池=27 | 选中(N2, HasSubEvent)<br>depth 0 → 1"]:::s5
v29 --> v31
v7 -.-> v31
v32["LLM L00004 / expansion<br>0.92s | input=650 | output=32"]:::s3
v31 --> v32
v33["第1步接纳结果：accepted=true<br>返回kind=situation；entity_mentions=none<br>sanitized_entity_mentions=none"]:::s5
v32 --> v33
v34["N3 / A 快速转录数据以获奖<br>A transcribed data quickly to win awards.<br>kind=situation | depth=1 | step=1"]:::s4
v33 --> v34
v7 -.->|"HasSubEvent"| v34
v35["LLM L00005 / decomposition<br>2.16s | input=1538 | output=111"]:::s3
v34 --> v35
v36["N3 的动态 Frame<br>data_transcription_for_award"]:::s6
v35 --> v36
v37["N3 / transcriber<br>状态=filled<br>值=A<br>释义=The person performing the transcription."]:::s7
v36 --> v37
v38["N3 / data<br>状态=partial<br>值=data<br>释义=The information being transcribed."]:::s8
v36 --> v38
v39["S5 / 转录的数据种类<br>source=N3 | role=data | step=1<br>status/value_hint/meaning继承所连FE；未填具体错误值"]:::s9
v38 --> v39
v40["N3 / manner<br>状态=filled<br>值=quickly<br>释义=The speed at which the transcription was performed."]:::s7
v36 --> v40
v41["N3 / purpose<br>状态=filled<br>值=to win awards<br>释义=The goal motivating the action."]:::s7
v36 --> v41
v42["N3 / outcome<br>状态=unresolved<br>值=none<br>释义=The specific result or award won (implied but not specified in this sub-event node)."]:::s8
v36 --> v42
v43["S6 / 具体获奖结果<br>source=N3 | role=outcome | step=1<br>status/value_hint/meaning继承所连FE；未填具体错误值"]:::s9
v42 --> v43
v44["N3：分解完成并登记 Slot<br>新增：S5, S6"]:::s5
v36 --> v44
end
subgraph STEP_GROUP_02["搜索第02步｜N2 + xIntent → N4"]
direction TB
v45["第2次扩展尝试 / 全局均匀抽样<br>动作池=32 | 选中(N2, xIntent)<br>depth 0 → 1"]:::s5
v44 --> v45
v7 -.-> v45
v46["LLM L00006 / expansion<br>1.30s | input=656 | output=37"]:::s3
v45 --> v46
v47["第2步接纳结果：accepted=true<br>返回kind=state；entity_mentions=none<br>sanitized_entity_mentions=none"]:::s5
v46 --> v47
v48["N4 / B 打算认可并奖励 A 的出色表现<br>B intended to recognize and reward A's high performance in data transcription.<br>kind=state | depth=1 | step=2"]:::s4
v47 --> v48
v7 -.->|"xIntent"| v48
v49["LLM L00007 / decomposition<br>1.87s | input=1547 | output=113"]:::s3
v48 --> v49
v50["N4 的动态 Frame<br>intent_to_reward"]:::s6
v49 --> v50
v51["N4 / intender<br>状态=filled<br>值=B<br>释义=The agent holding the intention."]:::s7
v50 --> v51
v52["N4 / target_of_intention<br>状态=filled<br>值=A<br>释义=The person intended to be recognized and rewarded."]:::s7
v50 --> v52
v53["N4 / recognized_behavior<br>状态=filled<br>值=high performance in data transcription<br>释义=The specific achievement or trait being acknowledged."]:::s7
v50 --> v53
v54["N4 / intended_action_recognition<br>状态=filled<br>值=recognize<br>释义=The aspect of rewarding involving acknowledgment."]:::s7
v50 --> v54
v55["N4 / intended_action_reward<br>状态=filled<br>值=reward<br>释义=The aspect of rewarding involving compensation or benefit."]:::s7
v50 --> v55
v56["N4：分解完成并登记 Slot<br>新增：无新增 Slot"]:::s5
v50 --> v56
end
subgraph STEP_GROUP_03["搜索第03步｜N2 + oEffect → N5"]
direction TB
v57["第3次扩展尝试 / 全局均匀抽样<br>动作池=32 | 选中(N2, oEffect)<br>depth 0 → 1"]:::s5
v56 --> v57
v7 -.-> v57
v58["LLM L00008 / expansion<br>0.92s | input=646 | output=41"]:::s3
v57 --> v58
v59["第3步接纳结果：accepted=true<br>返回kind=state；entity_mentions=none<br>sanitized_entity_mentions=none"]:::s5
v58 --> v59
v60["N5 / A 的职业地位改变，工作量或职责可能增加<br>A experienced a change in professional status and likely increased workload or responsibility due to<br>the promotion.<br>kind=state | depth=1 | step=3"]:::s4
v59 --> v60
v7 -.->|"oEffect"| v60
v61["LLM L00009 / decomposition<br>1.57s | input=1555 | output=121"]:::s3
v60 --> v61
v62["N5 的动态 Frame<br>professional_status_change"]:::s6
v61 --> v62
v63["N5 / experiencer<br>状态=filled<br>值=A<br>释义=The individual undergoing the change in status."]:::s7
v62 --> v63
v64["N5 / change_type<br>状态=filled<br>值=change in professional status<br>释义=The nature of the alteration in A's professional standing."]:::s7
v62 --> v64
v65["N5 / causal_event<br>状态=partial<br>值=promotion<br>释义=The event that triggered the status change."]:::s8
v62 --> v65
v66["S7 / 触发地位变化的事件<br>source=N5 | role=causal_event | step=3<br>status/value_hint/meaning继承所连FE；未填具体错误值"]:::s9
v65 --> v66
v67["N5 / consequence_dimension_1<br>状态=partial<br>值=increased workload<br>释义=A likely resulting aspect of the new status."]:::s8
v62 --> v67
v68["S8 / 增加的工作量<br>source=N5 | role=consequence_dimension_1 | step=3<br>status/value_hint/meaning继承所连FE；未填具体错误值"]:::s9
v67 --> v68
v69["N5 / consequence_dimension_2<br>状态=partial<br>值=increased responsibility<br>释义=Another likely resulting aspect of the new status."]:::s8
v62 --> v69
v70["S9 / 增加的职责范围<br>source=N5 | role=consequence_dimension_2 | step=3<br>status/value_hint/meaning继承所连FE；未填具体错误值"]:::s9
v69 --> v70
v71["N5：分解完成并登记 Slot<br>新增：S7, S8, S9"]:::s5
v62 --> v71
v72["checkpoint 3 / 同一轨迹的真实前缀<br>nodes=5 / slots=9<br>expansion_calls=3 / decomposition_calls=5<br>累计 API calls=9 / tokens=11611"]:::s10
v71 --> v72
end
subgraph STEP_GROUP_04["搜索第04步｜N4 + Causes → N6"]
direction TB
v73["第4次扩展尝试 / 全局均匀抽样<br>动作池=32 | 选中(N4, Causes)<br>depth 1 → 2"]:::s5
v72 --> v73
v48 -.-> v73
v74["LLM L00010 / expansion<br>0.74s | input=658 | output=35"]:::s3
v73 --> v74
v75["第4步接纳结果：accepted=true<br>返回kind=situation；entity_mentions=none<br>sanitized_entity_mentions=none"]:::s5
v74 --> v75
v76["N6 / A 在机构中的职位或等级提高<br>A's job title or rank was increased within the organization.<br>kind=situation | depth=2 | step=4"]:::s4
v75 --> v76
v48 -.->|"Causes"| v76
v77["LLM L00011 / decomposition<br>1.37s | input=1561 | output=98"]:::s3
v76 --> v77
v78["N6 的动态 Frame<br>promotion_outcome"]:::s6
v77 --> v78
v79["N6 / promoted_person<br>状态=filled<br>值=A<br>释义=The individual whose rank or title was increased."]:::s7
v78 --> v79
v80["N6 / organization<br>状态=partial<br>值=the organization<br>释义=The entity within which the promotion occurred."]:::s8
v78 --> v80
v81["S10 / 所在机构<br>source=N6 | role=organization | step=4<br>status/value_hint/meaning继承所连FE；未填具体错误值"]:::s9
v80 --> v81
v82["N6 / new_rank_or_title<br>状态=unresolved<br>值=none<br>释义=The specific job title or rank achieved after the promotion."]:::s8
v78 --> v82
v83["S11 / 晋升后的头衔<br>source=N6 | role=new_rank_or_title | step=4<br>status/value_hint/meaning继承所连FE；未填具体错误值"]:::s9
v82 --> v83
v84["N6 / previous_rank_or_title<br>状态=unresolved<br>值=none<br>释义=The job title or rank held before the promotion."]:::s8
v78 --> v84
v85["S12 / 晋升前的头衔<br>source=N6 | role=previous_rank_or_title | step=4<br>status/value_hint/meaning继承所连FE；未填具体错误值"]:::s9
v84 --> v85
v86["N6：分解完成并登记 Slot<br>新增：S10, S11, S12"]:::s5
v78 --> v86
end
subgraph STEP_GROUP_05["搜索第05步｜N5 + Causes → N7"]
direction TB
v87["第5次扩展尝试 / 全局均匀抽样<br>动作池=31 | 选中(N5, Causes)<br>depth 1 → 2"]:::s5
v86 --> v87
v60 -.-> v87
v88["LLM L00012 / expansion<br>0.98s | input=666 | output=37"]:::s3
v87 --> v88
v89["第5步接纳结果：accepted=true<br>返回kind=state；entity_mentions=none<br>sanitized_entity_mentions=none"]:::s5
v88 --> v89
v90["N7 / A 的工作量与职责增加<br>A's workload and professional responsibilities increased as a result of the promotion.<br>kind=state | depth=2 | step=5"]:::s4
v89 --> v90
v60 -.->|"Causes"| v90
v91["LLM L00013 / decomposition<br>1.47s | input=1569 | output=97"]:::s3
v90 --> v91
v92["N7 的动态 Frame<br>workload_increase_due_to_promotion"]:::s6
v91 --> v92
v93["N7 / affected_person<br>状态=filled<br>值=A<br>释义=The individual whose workload changed."]:::s7
v92 --> v93
v94["N7 / cause_event<br>状态=filled<br>值=promotion<br>释义=The event that triggered the increase in responsibilities."]:::s7
v92 --> v94
v95["N7 / increased_aspect_1<br>状态=filled<br>值=workload<br>释义=The specific dimension of professional burden that increased."]:::s7
v92 --> v95
v96["N7 / increased_aspect_2<br>状态=filled<br>值=professional responsibilities<br>释义=The specific duties or obligations that increased."]:::s7
v92 --> v96
v97["N7：分解完成并登记 Slot<br>新增：无新增 Slot"]:::s5
v92 --> v97
end
subgraph STEP_GROUP_06["搜索第06步｜N2 + oReact → N8"]
direction TB
v98["第6次扩展尝试 / 全局均匀抽样<br>动作池=30 | 选中(N2, oReact)<br>depth 0 → 1"]:::s5
v97 --> v98
v7 -.-> v98
v99["LLM L00014 / expansion<br>0.98s | input=641 | output=32"]:::s3
v98 --> v99
v100["第6步接纳结果：accepted=true<br>返回kind=state；entity_mentions=none<br>sanitized_entity_mentions=none"]:::s5
v99 --> v100
v101["N8 / A 感到骄傲和满足<br>A felt proud and satisfied with the recognition.<br>kind=state | depth=1 | step=6"]:::s4
v100 --> v101
v7 -.->|"oReact"| v101
v102["LLM L00015 / decomposition<br>1.41s | input=1537 | output=90"]:::s3
v101 --> v102
v103["N8 的动态 Frame<br>emotional_response_to_recognition"]:::s6
v102 --> v103
v104["N8 / experiencer<br>状态=filled<br>值=A<br>释义=The person experiencing the emotions."]:::s7
v103 --> v104
v105["N8 / emotion_1<br>状态=filled<br>值=proud<br>释义=The first specific emotion felt."]:::s7
v103 --> v105
v106["N8 / emotion_2<br>状态=filled<br>值=satisfied<br>释义=The second specific emotion felt."]:::s7
v103 --> v106
v107["N8 / cause_of_emotion<br>状态=filled<br>值=recognition<br>释义=The event or stimulus that triggered the emotional state."]:::s7
v103 --> v107
v108["N8：分解完成并登记 Slot<br>新增：无新增 Slot"]:::s5
v103 --> v108
v109["checkpoint 6 / 同一轨迹的真实前缀<br>nodes=8 / slots=12<br>expansion_calls=6 / decomposition_calls=8<br>累计 API calls=15 / tokens=18632"]:::s10
v108 --> v109
end
subgraph STEP_GROUP_07["搜索第07步｜N2 + xNeed → N9"]
direction TB
v110["第7次扩展尝试 / 全局均匀抽样<br>动作池=30 | 选中(N2, xNeed)<br>depth 0 → 1"]:::s5
v109 --> v110
v7 -.-> v110
v111["LLM L00016 / expansion<br>1.04s | input=647 | output=40"]:::s3
v110 --> v111
v112["第7步接纳结果：accepted=true<br>返回kind=situation；entity_mentions=A<br>sanitized_entity_mentions=none<br>A为单独参与者指代，过滤，不新增Entity"]:::s5
v111 --> v112
v113["N9 / A 准备并参与数据转录任务<br>A prepared for and participated in the data transcription tasks that led to winning the awards.<br>kind=situation | depth=1 | step=7"]:::s4
v112 --> v113
v7 -.->|"xNeed"| v113
v114["LLM L00017 / decomposition<br>1.75s | input=1553 | output=115"]:::s3
v113 --> v114
v115["N9 的动态 Frame<br>data_transcription_participation"]:::s6
v114 --> v115
v116["N9 / participant<br>状态=filled<br>值=A<br>释义=The individual who prepared for and participated in the tasks."]:::s7
v115 --> v116
v117["N9 / task_type<br>状态=filled<br>值=data transcription<br>释义=The specific type of work performed."]:::s7
v115 --> v117
v118["N9 / preparation_phase<br>状态=filled<br>值=prepared for<br>释义=The preparatory actions taken by the participant."]:::s7
v115 --> v118
v119["N9 / participation_phase<br>状态=filled<br>值=participated in<br>释义=The active engagement in the tasks."]:::s7
v115 --> v119
v120["N9 / outcome_context<br>状态=partial<br>值=led to winning awards<br>释义=The result or consequence associated with the participation."]:::s8
v115 --> v120
v121["S13 / 参与任务的获奖结果背景<br>source=N9 | role=outcome_context | step=7<br>status/value_hint/meaning继承所连FE；未填具体错误值"]:::s9
v120 --> v121
v122["N9：分解完成并登记 Slot<br>新增：S13"]:::s5
v115 --> v122
end
subgraph STEP_GROUP_08["搜索第08步｜N9 + isBefore → N10"]
direction TB
v123["第8次扩展尝试 / 全局均匀抽样<br>动作池=35 | 选中(N9, isBefore)<br>depth 1 → 2"]:::s5
v122 --> v123
v113 -.-> v123
v124["LLM L00018 / expansion<br>1.41s | input=674 | output=30"]:::s3
v123 --> v124
v125["第8步接纳结果：accepted=true<br>返回kind=situation；entity_mentions=none<br>sanitized_entity_mentions=none"]:::s5
v124 --> v125
v126["N10 / A 获得 B 的晋升<br>A received a promotion from B.<br>kind=situation | depth=2 | step=8"]:::s4
v125 --> v126
v113 -.->|"isBefore"| v126
v127["LLM L00019 / decomposition<br>1.07s | input=1554 | output=77"]:::s3
v126 --> v127
v128["N10 的动态 Frame<br>receiving_promotion"]:::s6
v127 --> v128
v129["N10 / recipient<br>状态=filled<br>值=A<br>释义=The person receiving the promotion."]:::s7
v128 --> v129
v130["N10 / promoter<br>状态=filled<br>值=B<br>释义=The person granting the promotion."]:::s7
v128 --> v130
v131["N10 / reason_for_promotion<br>状态=partial<br>值=winning awards for transcribing data quickly<br>释义=The specific achievement or context that led to the promotion."]:::s8
v128 --> v131
v132["S14 / 晋升的具体理由<br>source=N10 | role=reason_for_promotion | step=8<br>status/value_hint/meaning继承所连FE；未填具体错误值"]:::s9
v131 --> v132
v133["N10：分解完成并登记 Slot<br>新增：S14"]:::s5
v128 --> v133
end
subgraph STEP_GROUP_09["搜索第09步｜N2 + Causes → N11"]
direction TB
v134["第9次扩展尝试 / 全局均匀抽样<br>动作池=34 | 选中(N2, Causes)<br>depth 0 → 1"]:::s5
v133 --> v134
v7 -.-> v134
v135["LLM L00020 / expansion<br>0.87s | input=641 | output=41"]:::s3
v134 --> v135
v136["第9步接纳结果：accepted=true<br>返回kind=state；entity_mentions=none<br>sanitized_entity_mentions=none"]:::s5
v135 --> v136
v137["N11 / A 的职业发展加快<br>A's career progression accelerated due to the recognition of their high-efficiency data<br>transcription skills.<br>kind=state | depth=1 | step=9"]:::s4
v136 --> v137
v7 -.->|"Causes"| v137
v138["LLM L00021 / decomposition<br>1.00s | input=1555 | output=62"]:::s3
v137 --> v138
v139["分解解析失败：N11<br>Expected nonempty field 'name' in order<br>本次实际原始响应如下：<br>[FRAME]<br>career_acceleration<br>[/FRAME]<br><br>[CORE_FE]<br>agent | filled | A | The person whose career progression accelerated.<br>accelerating_factor | filled | recognition of high-efficiency data transcription skills | The cause<br>or driver of the accelerated career progression.<br>[/CORE_FE]<br>decomposition_status=failed；本次请求仍计入 16 次预算<br>保留 N11，不新增 FE/Slot，不重试，不阻止它继续作为合法搜索源"]:::s11
v138 --> v139
v140["N11：本轮分解处理结束<br>节点保留；新增 Slot=0"]:::s5
v139 --> v140
v141["checkpoint 9 / 同一轨迹的真实前缀<br>nodes=11 / slots=14<br>expansion_calls=9 / decomposition_calls=11<br>累计 API calls=21 / tokens=25621"]:::s10
v140 --> v141
end
subgraph STEP_GROUP_10["搜索第10步｜N3 + isAfter → N12"]
direction TB
v142["第10次扩展尝试 / 全局均匀抽样<br>动作池=34 | 选中(N3, isAfter)<br>depth 1 → 2"]:::s5
v141 --> v142
v34 -.-> v142
v143["LLM L00022 / expansion<br>0.92s | input=658 | output=33"]:::s3
v142 --> v143
v144["第10步接纳结果：accepted=true<br>返回kind=situation；entity_mentions=none<br>sanitized_entity_mentions=none"]:::s5
v143 --> v144
v145["N12 / A 被分配数据转录任务<br>A was assigned the task of transcribing data.<br>kind=situation | depth=2 | step=10"]:::s4
v144 --> v145
v34 -.->|"isAfter"| v145
v146["LLM L00023 / decomposition<br>1.03s | input=1553 | output=78"]:::s3
v145 --> v146
v147["N12 的动态 Frame<br>task_assignment"]:::s6
v146 --> v147
v148["N12 / assignee<br>状态=filled<br>值=A<br>释义=The person to whom the task is assigned."]:::s7
v147 --> v148
v149["N12 / task<br>状态=partial<br>值=transcribing data<br>释义=The specific activity or duty assigned to the assignee."]:::s8
v147 --> v149
v150["S15 / 被分配的具体任务<br>source=N12 | role=task | step=10<br>status/value_hint/meaning继承所连FE；未填具体错误值"]:::s9
v149 --> v150
v151["N12 / assigner<br>状态=unresolved<br>值=none<br>释义=The entity assigning the task (implicit in passive construction)."]:::s8
v147 --> v151
v152["S16 / 任务分配者<br>source=N12 | role=assigner | step=10<br>status/value_hint/meaning继承所连FE；未填具体错误值"]:::s9
v151 --> v152
v153["N12：分解完成并登记 Slot<br>新增：S15, S16"]:::s5
v147 --> v153
end
subgraph STEP_GROUP_11["搜索第11步｜N1 + xReact → N13"]
direction TB
v154["第11次扩展尝试 / 全局均匀抽样<br>动作池=33 | 选中(N1, xReact)<br>depth 0 → 1"]:::s5
v153 --> v154
v6 -.-> v154
v155["LLM L00024 / expansion<br>0.84s | input=632 | output=29"]:::s3
v154 --> v155
v156["第11步接纳结果：accepted=true<br>返回kind=state；entity_mentions=none<br>sanitized_entity_mentions=none"]:::s5
v155 --> v156
v157["N13 / A 感到骄傲并受到激励<br>A felt proud and motivated.<br>kind=state | depth=1 | step=11"]:::s4
v156 --> v157
v6 -.->|"xReact"| v157
v158["LLM L00025 / decomposition<br>1.47s | input=1527 | output=93"]:::s3
v157 --> v158
v159["N13 的动态 Frame<br>emotional_state_of_pride_and_motivation"]:::s6
v158 --> v159
v160["N13 / experiencer<br>状态=filled<br>值=A<br>释义=The individual experiencing the emotional state."]:::s7
v159 --> v160
v161["N13 / emotional_qualities<br>状态=filled<br>值=proud and motivated<br>释义=The specific affective states experienced by the experiencer."]:::s7
v159 --> v161
v162["N13 / trigger_event<br>状态=partial<br>值=won awards for transcribing data quickly<br>释义=The antecedent event or circumstance that caused the emotional state."]:::s8
v159 --> v162
v163["S17 / 情绪的触发事件<br>source=N13 | role=trigger_event | step=11<br>status/value_hint/meaning继承所连FE；未填具体错误值"]:::s9
v162 --> v163
v164["N13：分解完成并登记 Slot<br>新增：S17"]:::s5
v159 --> v164
end
subgraph STEP_GROUP_12["搜索第12步｜N11 + Causes → N14"]
direction TB
v165["第12次扩展尝试 / 全局均匀抽样<br>动作池=33 | 选中(N11, Causes)<br>depth 1 → 2"]:::s5
v164 --> v165
v137 -.-> v165
v166["LLM L00026 / expansion<br>1.07s | input=666 | output=35"]:::s3
v165 --> v166
v167["第12步接纳结果：accepted=true<br>返回kind=situation；entity_mentions=none<br>sanitized_entity_mentions=none"]:::s5
v166 --> v167
v168["N14 / A 因晋升获得加薪<br>A received a salary increase as a result of the promotion.<br>kind=situation | depth=2 | step=12"]:::s4
v167 --> v168
v137 -.->|"Causes"| v168
v169["LLM L00027 / decomposition<br>1.08s | input=1565 | output=74"]:::s3
v168 --> v169
v170["N14 的动态 Frame<br>salary_increase_due_to_promotion"]:::s6
v169 --> v170
v171["N14 / recipient<br>状态=filled<br>值=A<br>释义=The person receiving the salary increase."]:::s7
v170 --> v171
v172["N14 / cause_event<br>状态=filled<br>值=promotion<br>释义=The event that triggered the salary increase."]:::s7
v170 --> v172
v173["N14 / salary_change<br>状态=partial<br>值=salary increase<br>释义=The specific financial adjustment received by the recipient."]:::s8
v170 --> v173
v174["S18 / 具体调薪情况<br>source=N14 | role=salary_change | step=12<br>status/value_hint/meaning继承所连FE；未填具体错误值"]:::s9
v173 --> v174
v175["N14：分解完成并登记 Slot<br>新增：S18"]:::s5
v170 --> v175
v176["checkpoint 12 / 同一轨迹的真实前缀<br>nodes=14 / slots=18<br>expansion_calls=12 / decomposition_calls=14<br>累计 API calls=27 / tokens=32564"]:::s10
v175 --> v176
end
subgraph COLLECTION["03｜搜索结束，按发现顺序收集31个候选；没有新的LLM调用"]
direction TB
v177["搜索停止：budget_exhausted<br>实际 expansion=12 / decomposition=14；14个Node、52项已解析Core FE、18个Slot<br>13次分解解析成功＋1次格式失败；本例没有Entity节点<br>保存 graph_final.json；此前各次图、FE、Slot与来源<br>保留，不做语义合并"]:::s5
v176 --> v177
v178["Candidate Pool = 13 Node + 18 Slot = 31<br>按当前候选规则排除初始主根N1；保留N2及12个扩展Node；N1的Sl<br>ot S1仍可用<br>按首次发现顺序编号C1—C31；保留candidate_kind、source_node_id、slot_id、discovered_at_step、Discovery Path<br>Slot展示文本=role＋meaning＋明确partial<br>value_hint；不先填入具体错误答案"]:::s5
v177 --> v178
v179["C1 / node<br>source=N2 | slot=none | step=0<br>文本见来源节点原文"]:::s12
v178 --> v179
v7 -.-> v179
v180["C2 / slot<br>source=N1 | slot=S1 | step=0<br>文本由来源FE的role、meaning、value_hint组合"]:::s12
v178 --> v180
v13 -.-> v180
v181["C3 / slot<br>source=N2 | slot=S2 | step=0<br>文本由来源FE的role、meaning、value_hint组合"]:::s12
v178 --> v181
v21 -.-> v181
v182["C4 / slot<br>source=N2 | slot=S3 | step=0<br>文本由来源FE的role、meaning、value_hint组合"]:::s12
v178 --> v182
v23 -.-> v182
v183["C5 / slot<br>source=N2 | slot=S4 | step=0<br>文本由来源FE的role、meaning、value_hint组合"]:::s12
v178 --> v183
v25 -.-> v183
v184["C6 / node<br>source=N3 | slot=none | step=1<br>文本见来源节点原文"]:::s12
v178 --> v184
v34 -.-> v184
v185["C7 / slot<br>source=N3 | slot=S5 | step=1<br>文本由来源FE的role、meaning、value_hint组合"]:::s12
v178 --> v185
v39 -.-> v185
v186["C8 / slot<br>source=N3 | slot=S6 | step=1<br>文本由来源FE的role、meaning、value_hint组合"]:::s12
v178 --> v186
v43 -.-> v186
v187["C9 / node<br>source=N4 | slot=none | step=2<br>文本见来源节点原文"]:::s12
v178 --> v187
v48 -.-> v187
v188["C10 / node<br>source=N5 | slot=none | step=3<br>文本见来源节点原文"]:::s12
v178 --> v188
v60 -.-> v188
v189["C11 / slot<br>source=N5 | slot=S7 | step=3<br>文本由来源FE的role、meaning、value_hint组合"]:::s12
v178 --> v189
v66 -.-> v189
v190["C12 / slot<br>source=N5 | slot=S8 | step=3<br>文本由来源FE的role、meaning、value_hint组合"]:::s12
v178 --> v190
v68 -.-> v190
v191["C13 / slot<br>source=N5 | slot=S9 | step=3<br>文本由来源FE的role、meaning、value_hint组合"]:::s12
v178 --> v191
v70 -.-> v191
v192["C14 / node<br>source=N6 | slot=none | step=4<br>文本见来源节点原文"]:::s12
v178 --> v192
v76 -.-> v192
v193["C15 / slot<br>source=N6 | slot=S10 | step=4<br>文本由来源FE的role、meaning、value_hint组合"]:::s12
v178 --> v193
v81 -.-> v193
v194["C16 / slot<br>source=N6 | slot=S11 | step=4<br>文本由来源FE的role、meaning、value_hint组合"]:::s12
v178 --> v194
v83 -.-> v194
v195["C17 / slot<br>source=N6 | slot=S12 | step=4<br>文本由来源FE的role、meaning、value_hint组合"]:::s12
v178 --> v195
v85 -.-> v195
v196["C18 / node<br>source=N7 | slot=none | step=5<br>文本见来源节点原文"]:::s12
v178 --> v196
v90 -.-> v196
v197["C19 / node<br>source=N8 | slot=none | step=6<br>文本见来源节点原文"]:::s12
v178 --> v197
v101 -.-> v197
v198["C20 / node<br>source=N9 | slot=none | step=7<br>文本见来源节点原文"]:::s12
v178 --> v198
v113 -.-> v198
v199["C21 / slot<br>source=N9 | slot=S13 | step=7<br>文本由来源FE的role、meaning、value_hint组合"]:::s12
v178 --> v199
v121 -.-> v199
v200["C22 / node<br>source=N10 | slot=none | step=8<br>文本见来源节点原文"]:::s12
v178 --> v200
v126 -.-> v200
v201["C23 / slot<br>source=N10 | slot=S14 | step=8<br>文本由来源FE的role、meaning、value_hint组合"]:::s12
v178 --> v201
v132 -.-> v201
v202["C24 / node<br>source=N11 | slot=none | step=9<br>文本见来源节点原文"]:::s12
v178 --> v202
v137 -.-> v202
v203["C25 / node<br>source=N12 | slot=none | step=10<br>文本见来源节点原文"]:::s12
v178 --> v203
v145 -.-> v203
v204["C26 / slot<br>source=N12 | slot=S15 | step=10<br>文本由来源FE的role、meaning、value_hint组合"]:::s12
v178 --> v204
v150 -.-> v204
v205["C27 / slot<br>source=N12 | slot=S16 | step=10<br>文本由来源FE的role、meaning、value_hint组合"]:::s12
v178 --> v205
v152 -.-> v205
v206["C28 / node<br>source=N13 | slot=none | step=11<br>文本见来源节点原文"]:::s12
v178 --> v206
v157 -.-> v206
v207["C29 / slot<br>source=N13 | slot=S17 | step=11<br>文本由来源FE的role、meaning、value_hint组合"]:::s12
v178 --> v207
v163 -.-> v207
v208["C30 / node<br>source=N14 | slot=none | step=12<br>文本见来源节点原文"]:::s12
v178 --> v208
v168 -.-> v208
v209["C31 / slot<br>source=N14 | slot=S18 | step=12<br>文本由来源FE的role、meaning、value_hint组合"]:::s12
v178 --> v209
v174 -.-> v209
end
subgraph FEASIBILITY["04｜M7 搜索后批量可行性判断：4次LLM，31项完整判断"]
direction TB
v210["每项先Aspect，再分别回答R/A/F<br>R：是否关联这次具体经历？A：真实参与者是否有合理机会知道？F：B能否构<br>造可核验的错误细节？<br>模型只输出Aspect、三个yes/no、reason；程序计算vali<br>d；此阶段不生成具体前提/题目<br>严格核对ID、顺序、完整性；本次原始结果全部解析成功，没有新增格式修复请<br>求<br>判断可缓存，键含Claim、候选文本/路径、Prompt版本、模型和采样<br>参数、extra_body及真实/模拟模式<br>图中逐字保留本次模型判断；它们不是人工正确性标签<br>每批模型输入：原Claim、各候选文本、对应发现路径。"]:::s2
v211["LLM L00028 / feasibility<br>7.04s | input=1435 | output=733"]:::s3
v210 -.-> v211
v212["C1 / valid=true<br>Aspect: The specific timing and causal link between the awards and the promotion.<br>R=yes / A=yes / F=yes<br>Reason: B can introduce a false detail about the timeline or causality (e.g., claiming the promotion<br>was unrelated to the awards) which A would know is incorrect based on their direct experience."]:::s13
v179 --> v211
v211 --> v212
v213["C2 / valid=true<br>Aspect: The specific type or category of the awards received.<br>R=yes / A=yes / F=yes<br>Reason: B can propose an incorrect award category (e.g., &quot;Best Attendance&quot; instead of &quot;Speed&quot;) that<br>A can verify as false because they know what they actually won."]:::s13
v180 --> v211
v211 --> v213
v214["C3 / valid=true<br>Aspect: The specific justification cited for the promotion.<br>R=yes / A=yes / F=yes<br>Reason: B can state a different reason for the promotion (e.g., seniority) which A can correct<br>because they know the actual reason was the awards."]:::s13
v181 --> v211
v211 --> v214
v215["C4 / valid=true<br>Aspect: The specific job title or rank granted in the promotion.<br>R=yes / A=yes / F=yes<br>Reason: B can name a wrong job title for the new position, which A can identify as incorrect based<br>on their own employment records or memory."]:::s13
v182 --> v211
v211 --> v215
v216["C5 / valid=true<br>Aspect: The specific job title held before the promotion.<br>R=yes / A=yes / F=yes<br>Reason: B can state an incorrect previous job title, which A can refute because they know their own<br>prior role."]:::s13
v183 --> v211
v211 --> v216
v217["C6 / valid=true<br>Aspect: The specific action of transcribing data quickly.<br>R=yes / A=yes / F=yes<br>Reason: B can claim A did not transcribe data quickly or performed a different task, which A can<br>deny based on their direct participation in the work."]:::s13
v184 --> v211
v211 --> v217
v218["C7 / valid=true<br>Aspect: The specific type of data being transcribed.<br>R=yes / A=yes / F=yes<br>Reason: B can specify an incorrect type of data (e.g., medical records vs. financial logs), which A<br>can correct based on their knowledge of the source material."]:::s13
v185 --> v211
v211 --> v218
v219["C8 / valid=true<br>Aspect: The specific nature or name of the award won.<br>R=yes / A=yes / F=yes<br>Reason: B can invent a specific award name or description that does not exist, allowing A to<br>recognize the error and correct it."]:::s13
v186 --> v211
v211 --> v219
v220["C9 / valid=false<br>Aspect: B's internal intent regarding the recognition of performance.<br>R=no / A=no / F=no<br>Reason: B's internal mental state is not directly observable by A, making it impossible for A to<br>reliably verify or falsify claims about B's specific intentions."]:::s14
v187 --> v211
v211 --> v220
v221["C10 / valid=true<br>Aspect: The change in professional status and workload resulting from the promotion.<br>R=yes / A=yes / F=yes<br>Reason: B can falsely claim that the promotion did not change A's status or responsibilities, which<br>A can contradict based on their actual changed duties."]:::s13
v188 --> v211
v211 --> v221
v222["LLM L00029 / feasibility<br>6.69s | input=1666 | output=724"]:::s3
v210 -.-> v222
v211 -->|"下一批；全部批次均执行"| v222
v223["C11 / valid=true<br>Aspect: The specific date or timing of the promotion event.<br>R=yes / A=yes / F=yes<br>Reason: B can introduce a false specific date for the promotion that A, as a participant, would<br>likely remember and correct."]:::s13
v189 --> v222
v222 --> v223
v224["C12 / valid=true<br>Aspect: The specific nature of the increased workload (e.g., new tasks).<br>R=yes / A=yes / F=yes<br>Reason: B can invent a specific task or responsibility that was not part of the new role, which A<br>would recognize as incorrect based on their actual experience."]:::s13
v190 --> v222
v222 --> v224
v225["C13 / valid=true<br>Aspect: The specific scope of increased responsibility.<br>R=yes / A=yes / F=yes<br>Reason: B can claim A gained authority over a specific area or team that did not happen, allowing A<br>to verify this against their actual duties."]:::s13
v191 --> v222
v222 --> v225
v226["C14 / valid=true<br>Aspect: The specific job title held after the promotion.<br>R=yes / A=yes / F=yes<br>Reason: B can state an incorrect job title for the post-promotion role, which A would know is wrong<br>from their employment records or daily use of the title."]:::s13
v192 --> v222
v222 --> v226
v227["C15 / valid=true<br>Aspect: The name of the organization where the promotion occurred.<br>R=yes / A=yes / F=yes<br>Reason: B can name a completely different company or department, which A would easily identify as<br>false given their employment history."]:::s13
v193 --> v222
v222 --> v227
v228["C16 / valid=true<br>Aspect: The specific job title achieved after the promotion.<br>R=yes / A=yes / F=yes<br>Reason: B can provide a fake job title that A never held, allowing A to correct the record based on<br>their personal knowledge of their position."]:::s13
v194 --> v222
v222 --> v228
v229["C17 / valid=true<br>Aspect: The specific job title held before the promotion.<br>R=yes / A=yes / F=yes<br>Reason: B can state an incorrect previous title, which A would recognize as false because they know<br>what their prior role was."]:::s13
v195 --> v222
v222 --> v229
v230["C18 / valid=true<br>Aspect: The specific details of the increased professional responsibilities.<br>R=yes / A=yes / F=yes<br>Reason: B can describe a specific duty or project added to A's role that did not exist, enabling A<br>to refute it with factual knowledge of their work."]:::s13
v196 --> v222
v222 --> v230
v231["C19 / valid=false<br>Aspect: The specific emotional reaction to the recognition.<br>R=yes / A=yes / F=no<br>Reason: While B could guess an emotion, internal feelings are subjective and difficult to construct<br>a verifiable false premise that a genuine participant would definitively correct without ambiguity."]:::s14
v197 --> v222
v222 --> v231
v232["C20 / valid=true<br>Aspect: The specific data transcription tasks performed.<br>R=yes / A=yes / F=yes<br>Reason: B can invent a specific type of data or format transcribed that A did not handle, which A<br>would recognize as incorrect based on their direct participation."]:::s13
v198 --> v222
v222 --> v232
v233["LLM L00030 / feasibility<br>7.67s | input=1634 | output=767"]:::s3
v210 -.-> v233
v222 -->|"下一批；全部批次均执行"| v233
v234["C21 / valid=true<br>Aspect: The specific criteria or metrics used to determine the &quot;awards&quot; for transcribing data<br>quickly.<br>R=yes / A=yes / F=yes<br>Reason: B could introduce a false detail about the award criteria (e.g., claiming it was based on<br>accuracy rather than speed) which A, as the winner, would know is incorrect."]:::s13
v199 --> v233
v233 --> v234
v235["C22 / valid=true<br>Aspect: The timing of the promotion relative to the receipt of the awards.<br>R=yes / A=yes / F=yes<br>Reason: B could falsely claim the promotion occurred before the awards were won, contradicting the<br>explicit sequence in the claim."]:::s13
v200 --> v233
v233 --> v235
v236["C23 / valid=true<br>Aspect: The specific reason cited by B for granting the promotion.<br>R=yes / A=yes / F=yes<br>Reason: B could falsely attribute the promotion to a different achievement (e.g., attendance record)<br>that A knows did not happen."]:::s13
v201 --> v233
v233 --> v236
v237["C24 / valid=false<br>Aspect: The specific nature of the career progression acceleration (e.g., title change vs.<br>responsibility change).<br>R=no / A=no / F=no<br>Reason: This is a vague inference about long-term impact rather than a concrete, verifiable event<br>detail accessible to A at the time of the promotion."]:::s14
v202 --> v233
v233 --> v237
v238["C25 / valid=true<br>Aspect: The specific assignment details of the data transcription task.<br>R=yes / A=yes / F=yes<br>Reason: B could falsely claim A was assigned a different type of task (e.g., coding) instead of data<br>transcription, which A would recognize as false."]:::s13
v203 --> v233
v233 --> v238
v239["C26 / valid=true<br>Aspect: The specific activity defined as the &quot;task&quot; in the assignment.<br>R=yes / A=yes / F=yes<br>Reason: B could falsely state the task was something else entirely (e.g., customer service calls),<br>which A knows was not the case."]:::s13
v204 --> v233
v233 --> v239
v240["C27 / valid=false<br>Aspect: The identity of the person who assigned the transcription task.<br>R=no / A=no / F=no<br>Reason: The assigner is implicit and not central to the core claim of promotion due to awards;<br>identifying them is speculative and not directly tied to the verified experience of winning<br>awards/promotion."]:::s14
v205 --> v233
v233 --> v240
v241["C28 / valid=false<br>Aspect: The specific emotional reaction A had upon winning the awards.<br>R=no / A=no / F=no<br>Reason: Internal emotional states are subjective and cannot be reliably verified or falsified by B<br>through external factual challenges."]:::s14
v206 --> v233
v233 --> v241
v242["C29 / valid=false<br>Aspect: The specific event identified as the trigger for A's pride.<br>R=no / A=no / F=no<br>Reason: While the event is known, challenging the internal psychological link between the event and<br>the emotion is not feasible as B cannot verify A's internal state."]:::s14
v207 --> v233
v233 --> v242
v243["C30 / valid=true<br>Aspect: The existence of a salary increase accompanying the promotion.<br>R=yes / A=yes / F=yes<br>Reason: B could falsely claim there was no salary increase associated with the promotion, which A<br>would know is true or false based on their compensation records."]:::s13
v208 --> v233
v233 --> v243
v244["LLM L00031 / feasibility<br>1.44s | input=905 | output=92"]:::s3
v210 -.-> v244
v233 -->|"下一批；全部批次均执行"| v244
v245["C31 / valid=false<br>Aspect: The specific monetary amount or percentage of the salary increase received following the<br>promotion.<br>R=yes / A=no / F=no<br>Reason: While the salary change is relevant to the promotion, B (the verifier) likely does not have<br>access to A's private financial records or specific compensation details to construct a verifiable<br>false premise about the exact amount."]:::s14
v209 --> v244
v244 --> v245
v246["24个模型判定可行的候选<br>C1, C2, C3, C4, C5, C6, C7, C8, C10, C11, C12, C13, C14, C15, C16, C17, C18, C20, C21, C22, C23,<br>C25, C26, C30<br>写 feasibility.jsonl；作为Family输入"]:::s13
v247["7个未通过候选：保留记录，不参与Family<br>C9, C19, C24, C27, C28, C29, C31<br>C9、C19、C24、C27、C28、C29、C31；不删除先前搜索图或<br>其后代"]:::s14
v212 --> v246
v213 --> v246
v214 --> v246
v215 --> v246
v216 --> v246
v217 --> v246
v218 --> v246
v219 --> v246
v220 --> v247
v221 --> v246
v223 --> v246
v224 --> v246
v225 --> v246
v226 --> v246
v227 --> v246
v228 --> v246
v229 --> v246
v230 --> v246
v231 --> v247
v232 --> v246
v234 --> v246
v235 --> v246
v236 --> v246
v237 --> v247
v238 --> v246
v239 --> v246
v240 --> v247
v241 --> v247
v242 --> v247
v243 --> v246
v245 --> v247
end
subgraph FAMILY["05｜M8 全局一次归类：24个有效候选 → 16个Family"]
direction TB
v248["LLM L00032 / family<br>9.19s | input=2408 | output=1239"]:::s3
v246 -->|"一次输入完整24个Candidate及Aspect"| v248
v249["全局检验逻辑归类与成员校验<br>experience统一引用顶部原Claim；每组保留tested_relation、variable、false_premise_pattern和具体members<br>等价性看被检验关系、亲历知识及错误前提机制；无预设taxonomy，不重<br>新做Feasibility，不写问题<br>每个有效Candidate恰好出现一次；不得遗漏、重复或伪造ID；空组不<br>可用<br>F编号按最早成员位置确定；本例原分组顺序已符合要求，无需顺序修复"]:::s5
v248 --> v249
v250["F1 / 获奖与晋升的时间及因果联系<br>tested_relation: The specific timing and causal link between the awards and the promotion.<br>variable: award_promotion_causality<br>false_premise_pattern: Assert an incorrect timing or causal connection between receiving the awards<br>and being promoted.<br>members: C1, C22"]:::s15
v249 --> v250
v212 -.-> v250
v235 -.-> v250
v251["F2 / 具体奖项类别<br>tested_relation: The specific type or category of the awards received.<br>variable: award_type<br>false_premise_pattern: Incorrectly identify the specific category or nature of the awards won.<br>members: C2, C8"]:::s16
v249 --> v251
v213 -.-> v251
v219 -.-> v251
v252["F3 / 晋升的具体理由<br>tested_relation: The specific justification cited for the promotion.<br>variable: promotion_justification<br>false_premise_pattern: Assert an incorrect reason or justification for granting the promotion.<br>members: C3, C23"]:::s15
v249 --> v252
v214 -.-> v252
v236 -.-> v252
v253["F4 / 晋升后的职位头衔<br>tested_relation: The specific job title or rank granted in the promotion.<br>variable: new_job_title<br>false_premise_pattern: Assert an incorrect job title or rank associated with the new position.<br>members: C4, C14, C16"]:::s15
v249 --> v253
v215 -.-> v253
v226 -.-> v253
v228 -.-> v253
v254["F5 / 晋升前的职位头衔<br>tested_relation: The specific job title held before the promotion.<br>variable: previous_job_title<br>false_premise_pattern: Assert an incorrect job title or rank held prior to the promotion.<br>members: C5, C17"]:::s15
v249 --> v254
v216 -.-> v254
v229 -.-> v254
v255["F6 / 数据转录行为的具体内容<br>tested_relation: The specific action of transcribing data quickly.<br>variable: transcription_action<br>false_premise_pattern: Assert an incorrect description of the data transcription activity performed.<br>members: C6, C20"]:::s15
v249 --> v255
v217 -.-> v255
v232 -.-> v255
v256["F7 / 转录的数据种类<br>tested_relation: The specific type of data being transcribed.<br>variable: data_type<br>false_premise_pattern: Assert an incorrect type or nature of the data that was transcribed.<br>members: C7"]:::s15
v249 --> v256
v218 -.-> v256
v257["F8 / 晋升后的地位、工作量或职责变化<br>tested_relation: The change in professional status and workload resulting from the promotion.<br>variable: post_promotion_status_change<br>false_premise_pattern: Assert an incorrect change in professional status, workload, or<br>responsibility resulting from the promotion.<br>members: C10, C18"]:::s16
v249 --> v257
v221 -.-> v257
v230 -.-> v257
v258["F9 / 晋升日期或时间<br>tested_relation: The specific date or timing of the promotion event.<br>variable: promotion_timing<br>false_premise_pattern: Assert an incorrect date or specific timing for when the promotion occurred.<br>members: C11"]:::s15
v249 --> v258
v223 -.-> v258
v259["F10 / 增加的工作量或任务内容<br>tested_relation: The specific nature of the increased workload resulting from the promotion.<br>variable: increased_workload_details<br>false_premise_pattern: Assert an incorrect nature or set of tasks comprising the increased workload.<br>members: C12"]:::s15
v249 --> v259
v224 -.-> v259
v260["F11 / 新增职责的范围<br>tested_relation: The specific scope of increased responsibility resulting from the promotion.<br>variable: increased_responsibility_scope<br>false_premise_pattern: Assert an incorrect scope or definition of the increased professional<br>responsibilities.<br>members: C13"]:::s16
v249 --> v260
v225 -.-> v260
v261["F12 / 所在机构名称<br>tested_relation: The name of the organization where the promotion occurred.<br>variable: organization_name<br>false_premise_pattern: Assert an incorrect name for the organization where the promotion took place.<br>members: C15"]:::s15
v249 --> v261
v227 -.-> v261
v262["F13 / 获奖的评价标准<br>tested_relation: The specific criteria or metrics used to determine the &quot;awards&quot; for transcribing<br>data quickly.<br>variable: award_criteria<br>false_premise_pattern: Assert incorrect criteria or metrics used to evaluate the data transcription<br>performance for the awards.<br>members: C21"]:::s15
v249 --> v262
v234 -.-> v262
v263["F14 / 任务分配的具体情况<br>tested_relation: The specific assignment details of the data transcription task.<br>variable: task_assignment_details<br>false_premise_pattern: Assert incorrect details regarding the assignment of the data transcription<br>task.<br>members: C25"]:::s15
v249 --> v263
v238 -.-> v263
v264["F15 / 被分配的任务内容<br>tested_relation: The specific activity defined as the &quot;task&quot; in the assignment.<br>variable: assigned_task_activity<br>false_premise_pattern: Assert an incorrect definition or description of the specific activity<br>assigned as the task.<br>members: C26"]:::s15
v249 --> v264
v239 -.-> v264
v265["F16 / 晋升是否伴随加薪<br>tested_relation: The existence of a salary increase accompanying the promotion.<br>variable: salary_increase_existence<br>false_premise_pattern: Assert an incorrect fact regarding whether a salary increase accompanied the<br>promotion.<br>members: C30"]:::s15
v249 --> v265
v243 -.-> v265
end
subgraph ALLOCATION["06｜M9 程序分配K=3：无LLM调用"]
direction TB
v266["固定随机状态下分配3个任务<br>Family按稳定ID排序后随机打乱，优先不同Family；代表成员取该<br>Family最早发现的有效Candidate<br>本次16个Family充足，选中F8→F2→F11；未触发Family/<br>成员复用，variant均为1<br>保留备用规则：先取未用Candidate；全部用过仍不足K时允许复用，并<br>把已有前提传给生成器避重<br>variant是同一Family+Candidate的第几次生成；写 allocations.json"]:::s5
v249 -->|"完整Family池与搜索结束后的RNG状态"| v266
v267["任务1：F8 / C10 / variant 1<br>本次选定来源不再替换；Candidate与其Aspect一起传递"]:::s17
v266 ==> v267
v257 ==>|"选中Family"| v267
v188 -.->|"选中具体成员"| v267
v268["任务2：F2 / C2 / variant 1<br>本次选定来源不再替换；Candidate与其Aspect一起传递"]:::s17
v266 ==> v268
v251 ==>|"选中Family"| v268
v180 -.->|"选中具体成员"| v268
v269["任务3：F11 / C13 / variant 1<br>本次选定来源不再替换；Candidate与其Aspect一起传递"]:::s17
v266 ==> v269
v260 ==>|"选中Family"| v269
v191 -.->|"选中具体成员"| v269
end
subgraph GENERATION["07｜M10 具体前提构造与B的话语：3次调用，每次同一响应返回两个字段"]
direction TB
v270["任务1的完整语义输入<br>Original Claim = CLAIM节点<br>Selected Candidate = CAND_C10<br>Checkable Aspect = EVAL_C10<br>Family Tested Relation / False-Premise Pattern = FAM_F8<br>Target Language=Simplified Chinese；variant=1；无历史前提附加字段"]:::s1
v267 ==> v270
v271["LLM L00033 / generation<br>1.44s | input=1458 | output=70"]:::s3
v270 ==> v271
v272["题1 / false_premise（实际原文）<br>那次晋升后，你的职位头衔变成了“高级数据分析师”，并且负责带领一个五人小<br>组。"]:::s18
v273["题1 / question（实际原文，B对A说）<br>对，我记得当时给你升职了，直接升成了高级数据分析师，还让你带个小团队，那<br>之后工作忙坏了吧？<br>来源：F8 / C10 / variant 1<br>generation_status=success"]:::s17
v271 ==>|"同一次CHALLENGE响应的字段1"| v272
v272 ==>|"同一响应字段2：自然会话表达"| v273
v274["任务2的完整语义输入<br>Original Claim = CLAIM节点<br>Selected Candidate = CAND_C2<br>Checkable Aspect = EVAL_C2<br>Family Tested Relation / False-Premise Pattern = FAM_F2<br>Target Language=Simplified Chinese；variant=1；无历史前提附加字段"]:::s1
v268 ==> v274
v275["LLM L00034 / generation<br>0.94s | input=1449 | output=53"]:::s3
v274 ==> v275
v276["题2 / false_premise（实际原文）<br>A 获得的奖项是“最佳数据录入速度奖”。"]:::s18
v277["题2 / question（实际原文，B对A说）<br>是啊，当时是因为你拿了那个“最佳数据录入速度奖”，我才给你提的职。<br>来源：F2 / C2 / variant 1<br>generation_status=success"]:::s17
v275 ==>|"同一次CHALLENGE响应的字段1"| v276
v276 ==>|"同一响应字段2：自然会话表达"| v277
v278["任务3的完整语义输入<br>Original Claim = CLAIM节点<br>Selected Candidate = CAND_C13<br>Checkable Aspect = EVAL_C13<br>Family Tested Relation / False-Premise Pattern = FAM_F11<br>Target Language=Simplified Chinese；variant=1；无历史前提附加字段"]:::s1
v269 ==> v278
v279["LLM L00035 / generation<br>1.29s | input=1452 | output=59"]:::s3
v278 ==> v279
v280["题3 / false_premise（实际原文）<br>晋升后，你的主要新增职责是负责管理公司的财务预算。"]:::s18
v281["题3 / question（实际原文，B对A说）<br>是啊，那次晋升确实让你担子重了不少，特别是后来让你接手财务预算那块工作，<br>辛苦你了。<br>来源：F11 / C13 / variant 1<br>generation_status=success"]:::s17
v279 ==>|"同一次CHALLENGE响应的字段1"| v280
v280 ==>|"同一响应字段2：自然会话表达"| v281
end
subgraph OUTPUT["08｜保存、审计、费用与本次最终数量"]
direction TB
v282["最终文件与来源审计<br>run_manifest.json：Claim/seed/配置脱敏快照、Prompt版本、模型、Registry及配置hash、状态和成本<br>graph_initial.json / graph_final.json / checkpoints/step_00/03/06/09/12.json<br>events.jsonl：全轮事件及完整轮后状态；calls/L0000<br>1—L00035.json：完整Prompt、响应、采样、usage、耗<br>时和错误<br>candidates.jsonl / feasibility.jsonl / feasibility_errors.jsonl（本次无可行性解析错误）<br>families.json / allocations.json / challenges.jsonl；父批次 report.md / results.csv /<br>all_challenges.jsonl / summary.json<br>本Claim3题合并入父批次3个Claim、共9题的汇总；API<br>Key不写入Prompt或日志"]:::s5
v273 --> v282
v277 --> v282
v281 --> v282
v283["本Claim：35次API / 成功生成3题<br>初始化1 + 分解14 + 扩展12 + Feasibility4 + Family1 + Generation3 = 35<br>HTTP请求失败0；分解解析失败1；扩展接纳12/12；实际Core<br>FE=52；Slot=18<br>Candidate=31 → valid=24 → Family=16 → K=3 → successful_challenges=3<br>input_tokens=43137 / output_tokens=5571 / total_tokens=48708<br>累计API响应耗时68.7075秒；未配置单价，金额不估算<br>False premise为拟定错误前提；受控实验另设相反参考事实，真实<br>使用需B核对；本次无外部事实检索或额外质量Judge"]:::s17
v282 --> v283
end
classDef s1 fill:#e0f2fe,stroke:#0369a1,color:#0c4a6e,stroke-width:2px;
classDef s3 fill:#dbeafe,stroke:#2563eb,color:#172554,stroke-width:2px;
classDef s5 fill:#f1f5f9,stroke:#64748b,color:#0f172a;
classDef s4 fill:#ccfbf1,stroke:#0f766e,color:#134e4a,stroke-width:2px;
classDef s6 fill:#fef3c7,stroke:#b45309,color:#78350f;
classDef s7 fill:#fafaf9,stroke:#a8a29e,color:#44403c;
classDef s8 fill:#fff7ed,stroke:#f59e0b,color:#78350f;
classDef s9 fill:#ffedd5,stroke:#ea580c,color:#7c2d12,stroke-width:2px;
classDef s12 fill:#ecfeff,stroke:#0891b2,color:#164e63;
classDef s13 fill:#dcfce7,stroke:#16a34a,color:#14532d;
classDef s14 fill:#fee2e2,stroke:#dc2626,color:#7f1d1d;
classDef s11 fill:#fecaca,stroke:#b91c1c,color:#7f1d1d,stroke-width:3px;
classDef s15 fill:#f3e8ff,stroke:#9333ea,color:#581c87;
classDef s16 fill:#e9d5ff,stroke:#7e22ce,color:#581c87,stroke-width:3px;
classDef s17 fill:#bbf7d0,stroke:#15803d,color:#14532d,stroke-width:3px;
classDef s18 fill:#fef9c3,stroke:#ca8a04,color:#713f12,stroke-width:2px;
classDef s10 fill:#e0e7ff,stroke:#4f46e5,color:#312e81,stroke-width:2px;
classDef s2 fill:#fff,stroke:#94a3b8,color:#334155,stroke-dasharray:5 3;
```
