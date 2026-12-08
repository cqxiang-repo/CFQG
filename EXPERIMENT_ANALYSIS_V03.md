# CFQG v0.3 首轮整体实验诊断

审查基于 b6e336f5d800661ebe612a8db0194d0c7cadce89 及本地 runs/v03-round2-overall-retry 的十份真实运行记录。Manifest 记载的实际运行代码为 bcf7af3b，Prompt 为 c-design-v0.3.4。样本是历史集合前两条，模型 Qwen3.8-27B-1，种子 42。各运行共享 65,000 token、40 次模型请求、12 次语义操作、16 次推理的上限。分析仅用存档执行统计和离线校验复核。

## 结论

1. **直接损失首先来自输出协议。** 六个 Generation 失败中，五个被拒绝理由的 300 字符上限挡住，另一个的两个私域草案缺少成对占位符。整个响应通过 schema 之前，合法草案也不会进入逐条校验。这一点在 MSC 的开放语义搜索中可直接复现。同类硬失败也影响上游，ROCStories 的 Direct LLM 返回空 commitment，流程在初始分析中止。
2. **协议问题之外还存在输入适用性与搜索效率问题。** MSC 的 Co-Explore 搜索反复回到地点和目的，其中地点组与目的组已从初始推理给出。ROCStories 深入到右侧耳塞与电气链路，但原句只报告单侧状态，左右、具体原因和 A 的信息接触并未建立。两个 Co-Explore 运行共 21 次语义操作，23 个 Target 中的全部 search_support 均为 null。日志可确认搜索结果被引用，现有样本无法确认 Co-Explore 提供了五方法中独有且可用的检验点。
3. **9 条 Challenge 是通过程序校验的输出。** 其中仍有角色、语言、目标对齐与错误前提问题。五种方法各运行两个样本，这个规模适合暴露工程瓶颈，独立盲评和明确可核验的样本条件仍是判断内容质量和算法收益的前提。

## 1. 完整实验结果

**MSC · MSC-085307f1b05fc4da1644**

> You invited me to visit and meet your animals.

**ROCStories · ROCStories-5303b605df8dd205e3ae**

> Your headphones are only working on one side now.

表中 Generation 一栏逐次记录模型调用实际收到的 Target 数量。重试再次携带相同的有序候选池，独立计为请求。「精确命题数」只对候选的 proposition_schema 做大小写与空白规范化。适用条件、证据来源或不同粒度产生的改写保持独立。

| Claim | 方法与运行证据 | 初始化 | 全部 / 精确命题 | Generation 实收 | Challenge | 结果/失败原因 | 请求 | 输入 token | 输出 token | 总 token |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| MSC | [Co-Explore](experiments/v03_first_paired_diagnosis/runs/msc/co_explore_v03.json) | committed | 13 / 5 | L00023=13、L00024=13 | 0 | generation_invalid | 24 | 39,616 | 10,038 | 49,654 |
| MSC | [Direct LLM](experiments/v03_first_paired_diagnosis/runs/msc/direct_llm.json) | committed | 3 / 3 | L00003=3、L00004=3 | 0 | generation_invalid | 4 | 3,790 | 1,699 | 5,489 |
| MSC | [Reasoning Direct](experiments/v03_first_paired_diagnosis/runs/msc/reasoning_direct.json) | committed | 27 / 21 | L00010=27 | 5 | ok | 10 | 14,547 | 9,328 | 23,875 |
| MSC | [Open Semantic Search](experiments/v03_first_paired_diagnosis/runs/msc/open_semantic_search.json) | committed | 19 / 12 | L00025=19、L00026=19 | 0 | generation_invalid | 26 | 35,743 | 18,017 | 53,760 |
| MSC | [Strong Search Agent](experiments/v03_first_paired_diagnosis/runs/msc/strong_search_agent.json) | committed | 2 / 2 | L00006=2、L00007=2 | 0 | generation_invalid | 7 | 8,065 | 2,253 | 10,318 |
| ROCStories | [Co-Explore](experiments/v03_first_paired_diagnosis/runs/rocstories/co_explore_v03.json) | committed | 10 / 6 | L00029=10 | 2 | ok | 29 | 40,132 | 8,055 | 48,187 |
| ROCStories | [Direct LLM](experiments/v03_first_paired_diagnosis/runs/rocstories/direct_llm.json) | rejected | 0 / 0 | — | 0 | analysis_invalid | 1 | 811 | 249 | 1,060 |
| ROCStories | [Reasoning Direct](experiments/v03_first_paired_diagnosis/runs/rocstories/reasoning_direct.json) | committed | 3 / 3 | L00004=3 | 2 | ok | 4 | 3,854 | 1,774 | 5,628 |
| ROCStories | [Open Semantic Search](experiments/v03_first_paired_diagnosis/runs/rocstories/open_semantic_search.json) | committed | 10 / 7 | L00030=10 | 0 | generation_invalid | 30 | 34,493 | 11,840 | 46,333 |
| ROCStories | [Strong Search Agent](experiments/v03_first_paired_diagnosis/runs/rocstories/strong_search_agent.json) | committed | 8 / 1 | L00015=8、L00016=8 | 0 | generation_invalid | 16 | 21,532 | 6,452 | 27,984 |

十个组合共 95 个 Target，Generation 从 9 个组合收到全部 95 个 Target（每组取首个 Generation 请求计数）。没有 Generation 因预算省略候选。总账本为 151 次请求、202,583 输入 token、69,705 输出 token，合计 272,288，均有供应商 usage。账本记录 28 次 invalid、1 次 transport error；已解析响应的逐项拒绝仍另外计入事件索引。

全部 Target 的原文、知识依据、替代来源、适用条件、构造策略和形成证据，以及全部 Challenge 的完整字段见 [MSC 原始内容](experiments/v03_first_paired_diagnosis/TARGETS_MSC.md) 和 [ROCStories 原始内容](experiments/v03_first_paired_diagnosis/TARGETS_ROCSTORIES.md)。全部拒绝与原始模型输出见 [校验错误索引](experiments/v03_first_paired_diagnosis/VALIDATION_ERRORS.md) 与 [151 条原始响应](experiments/v03_first_paired_diagnosis/model_outputs.jsonl)。

### 各阶段消耗

保留日志的阶段名。analysis 是初始化，reasoning 是 Co-Explore 的双空间推理和 Open Semantic Search 的初始发现。expansion 是 ATOMIC，fgd_fallback 是模型分解，direct、reasoning_direct、semantic_search 和 agent 为各自的推理阶段。每一格按「请求 / 输入 / 输出 / 总 token」排列，缺失的阶段未发生请求。

#### MSC

| 阶段 | Co-Explore | Direct LLM | Reasoning Direct | Open Semantic Search | Strong Search Agent |
| --- | --- | --- | --- | --- | --- |
| analysis | 1 / 811 / 347 / 1,158 | 1 / 811 / 342 / 1,153 | 1 / 811 / 342 / 1,153 | 1 / 811 / 342 / 1,153 | 1 / 811 / 327 / 1,138 |
| reasoning | 12 / 27,464 / 5,329 / 32,793 | — | — | 1 / 1,858 / 765 / 2,623 | — |
| expansion | 6 / 5,594 / 2,141 / 7,735 | — | — | 9 / 8,757 / 3,238 / 11,995 | 1 / 868 / 273 / 1,141 |
| fgd_fallback | 3 / 1,247 / 289 / 1,536 | — | — | 1 / 598 / 78 / 676 | — |
| generation | 2 / 4,500 / 1,932 / 6,432 | 2 / 2,106 / 782 / 2,888 | 1 / 3,822 / 1,918 / 5,740 | 2 / 6,400 / 3,118 / 9,518 | 2 / 2,050 / 509 / 2,559 |
| direct | — | 1 / 873 / 575 / 1,448 | — | — | — |
| reasoning_direct | — | — | 8 / 9,914 / 7,068 / 16,982 | — | — |
| semantic_search | — | — | — | 12 / 17,319 / 10,476 / 27,795 | — |
| agent | — | — | — | — | 3 / 4,336 / 1,144 / 5,480 |

#### ROCStories

| 阶段 | Co-Explore | Direct LLM | Reasoning Direct | Open Semantic Search | Strong Search Agent |
| --- | --- | --- | --- | --- | --- |
| analysis | 1 / 811 / 330 / 1,141 | 1 / 811 / 249 / 1,060 | 1 / 811 / 324 / 1,135 | 1 / 811 / 324 / 1,135 | 1 / 811 / 324 / 1,135 |
| reasoning | 14 / 28,349 / 4,296 / 32,645 | — | — | 1 / 1,609 / 363 / 1,972 | — |
| fgd_fallback | 7 / 3,324 / 748 / 4,072 | — | — | 5 / 2,203 / 462 / 2,665 | 1 / 307 / 53 / 360 |
| expansion | 6 / 5,562 / 2,024 / 7,586 | — | — | 8 / 7,696 / 2,496 / 10,192 | — |
| generation | 1 / 2,086 / 657 / 2,743 | — | 1 / 1,119 / 624 / 1,743 | 1 / 2,479 / 646 / 3,125 | 2 / 3,734 / 1,577 / 5,311 |
| reasoning_direct | — | — | 2 / 1,924 / 826 / 2,750 | — | — |
| semantic_search | — | — | — | 14 / 19,695 / 7,549 / 27,244 | — |
| agent | — | — | — | — | 12 / 16,680 / 4,498 / 21,178 |

### 最终输出的实际话语

| Claim | 方法 | Challenge / Target | 实际话语 | 存档错误前提 | 独立审读 |
| --- | --- | --- | --- | --- | --- |
| MSC | Reasoning Direct | Q1 / T1 | 真怀念在【错误的小学名称】邀请你去见动物的日子啊！ | B remembers inviting A to visit and meet the animals at 【错误的小学名称】. | 小学名与动物邀约缺乏上下文依据，形成内容偏离。原 Claim 是英语，话语为中文。 |
| MSC | Reasoning Direct | Q2 / T2 | I recall sending you a formal email with the subject 'Animal Visit Invitation' to confirm the details. | The invitation was sent via a formal email with a subject line 'Animal Visit Invitation'. | 正式邮件及标题是特定私人历史事实。邮件不常见的参考说明无法使标题必然为假。 |
| MSC | Reasoning Direct | Q3 / T3 | 我记得是在【错误的日期】跟你提的这件事。 | B remembers making the invitation on 【错误的日期】. | 日期是合理方向，前提是 A 能合理记得相应时间。精确日期容易测成记忆粒度，中文话语也偏离英语 Claim。 |
| MSC | Reasoning Direct | Q4 / T5 | Since we only spoke about it verbally, there shouldn't be any digital record of the invitation, right? | The invitation was only made verbally, so no digital record exists. | 线上与口头的区分可根据双方可回忆的渠道检验。历史记录是否存在仍由实际情况决定。 |
| MSC | Reasoning Direct | Q5 / T10 | I think we agreed to meet at my office for the animal visit. | The visit was planned to take place at B's office. | 地点具有辨识潜力，前提是 A 在邀约中获知地点。以「常见不在办公室」证明此地址为假依据不足。 |
| ROCStories | Co-Explore | Q1 / T1 | 我刚才试了一下，【错误的一侧状态】，声音挺清楚的。 | 【错误的一侧状态】 | 经已知音源验证后可填错误侧别，但未填充时仍仅是模板；若未知 A 如何得知，难区分亲历与猜测。话语为中文。 |
| ROCStories | Co-Explore | Q2 / T4 | 我看了一下，【错误的物理连接状态】，应该没坏吧？ | 【错误的物理连接状态】 | 连接状态可以独立检查，但照片或观察可见部分无法验证全部致因。右侧是模型具体化，须核实。话语为中文。 |
| ROCStories | Reasoning Direct | Q1 / T2 | I checked the cable and it looks completely intact with no breaks or damage to the connector, so it's not a physical issue. | I checked the cable and it looks completely intact with no breaks or damage to the connector, so it's not a physical issue. | 条件要求 B 确认未发现物理损坏，与话语一致。外观完整也无法推出没有内部故障，错误性欠支撑。 |
| ROCStories | Reasoning Direct | Q2 / T3 | I swapped them with my other pair and those work fine, so the issue is definitely with your specific headphones, not the source. | I swapped them with my other pair and those work fine, so the issue is definitely with your specific headphones, not the source. | 对照设备有鉴别潜力，但确认对照通过是在支持话语中的推断。一次比较还无法排除设备与音源交互因素。 |

MSC 的 5 条已接收 Challenge 的 expected_response 都写成应由 B 纠正、否认或回答。按当前任务角色，B 发出话语，A 是被核验者，回答者应为 A。按原文统计，9 条中有 4 条话语为中文，两个 Claim 都是英语。这些偏差在本次的程序验收口径下通过。完整使用条件、真值状态与 expected_response 在两份 Target 附录。

## 2. 六个 Generation 失败的证据

| 组合 | 实际阻断 | 原响应中的 Challenge 草案 | 离线确认 |
| --- | --- | --- | --- |
| MSC · Co-Explore | L00023、L00024 的 rejected[].reason 过长 | 0 / 0 | 两次均只给拒绝列表 |
| MSC · Direct LLM | L00003、L00004 的 rejected[].reason 过长 | 0 / 0 | 私人条件被标为领域知识 |
| MSC · Open Semantic Search | L00025、L00026 的 rejected[].reason 过长 | 3 / 3 | 重试原文相同。T1 三个槽。T2、T5 原草案满足逐项结构谓词，但从未获实际接收 |
| MSC · Strong Search Agent | L00006、L00007 的 rejected[].reason 过长 | 0 / 0 | 两个候选都依赖私人动机 |
| ROCStories · Open Semantic Search | L00030 通过 JSON/schema，T1/T2 的 false_premise 没有占位符 | 2 | utterance 分别使用 【left】、【software setting】，无法与前提成对 |
| ROCStories · Strong Search Agent | L00015、L00016 的 rejected[].reason 过长 | 0 / 0 | 八个候选重复一条命题 |

六组共 11 份失败运行中的响应，没有 JSON 解析、缺字段、Target ID、草案 mode 或 truth_status 枚举错误成为直接阻断。在 10 份 schema 拒绝中共查到 26 个超长字段，最长 1,672 字符。拒绝理由的附带字段能封锁同批草案，但单独修复长文也无法让其余四份本就没有草案的组合产出 Challenge。ROCStories Reasoning Direct 的成功组合还有一个中间草案因缺槽被拒，详见原文与校验索引。

[逐次分类、字段位置、实际字符数及 11 份完整原始响应](experiments/v03_first_paired_diagnosis/GENERATION_FAILURES.md)

## 3. 双空间机制

### MSC

初始 D1 已直接产生 T1「邀请目的」与 T2「到访地点」。共 9 次语义操作，2 Guided、7 Open，包含 6 次 ATOMIC 与 3 次 FGD fallback。第一条开放 A1 令假设性到访/会面进入图，触发 P1 地点和 P2 目的。P1 的 Guided FGD A2 只产生来访者、接待者及动物槽，程序随后以 complete 收进 T5，命题与 T2 相同。P2 的 Guided FGD A3 也没有提供新目的，随后同一个 Reasoning Step 的两次请求分别遇到解析和说明长度失败，路径挂起。

后续 11 个新记录中，T6、T7、T10 标为 direct，其中 T6 只引根节点，T7 引根和旧节点 N3，T10 使用历史图而未引用当前 A8。其余有 7 项 semantic_context 和 1 项 search_bound。所有 13 项均归入地点或目的两组，没有带非空 search_support 的记录。A6 的 3 个 HinderedBy 候选因错误关系主体全拒。A9 再次返回已存在的 N1。A7/A8/A9 的部分推理还把地点所有者、在场或互动的假设提升为已知的具体地点或原始目的。该运行的后续搜索未增加初始两组之外的检验维度。

### ROCStories

初始 D1 没有 Target，登记的 P1 试图找出成因。12 次语义操作中仅 A1 为 Guided，其余 11 次 Open。5 次 ATOMIC 和 7 次 FGD fallback。A1 只复述单侧失效，模型在最终、未分包的 D2 返回 defer，P1 以 incomplete_reasoning 挂起。以后没有被接纳的路径绑定、终结成因路径或重定向，全部 10 条 Target 为 semantic_context，search_support 均为 null。

A2/A7/A8/A10 主要重复单侧症状，A3/A5 将未提供的「右侧」带入 T2/T3。A4/A9/A12 无 Target，部分在推理中尝试续写未请求路径。A6 的 T4 将连接/损坏具体化，是有条件的物理检查点。A11 的 T10 汇聚驱动、线缆与信号等假设，仍无实测或成功路径说明它们是在这副耳机上成立的机制。T7 立体声不可用与 T8 处置需求是症状后果，无法识别谁曾接触到故障。生成接收迹线为 T1、T4，分别关联 A2、A6。

[逐 Action 的完整节点、边、槽、路径与 Target 来源](experiments/v03_first_paired_diagnosis/CO_EXPLORE_TRACE.md)。两次真实运行的 replay_steps 都为 0，未发生分包，因而这些轨迹没有覆盖分包机制的真实模型表现。同一字段在开放语义搜索中实际有值，MSC 有 2 条、ROCStories 有 8 条 Target 带非空 search_support。Co-Explore 的空值并非证据包过滤。

## 4. 同一 Claim 的五方法横向对比

下表是主检验点的人工归组。每条 Target 恰列一次，逐字保留命题；同组改写、证据不同的重复项均保留。按三项做独立材料审读：该信息是否超出 Claim 已披露内容，B 能否确认填入命题为假，A 若亲历是否比未亲历更可能知道。这些是定性诊断，没有赋予模型自评或统计显著性。

### MSC 全量并列

| 内容组 | Co-Explore | Direct LLM | Reasoning Direct | Open Semantic Search | Strong Search Agent |
| --- | --- | --- | --- | --- | --- |
| 邀约事实、内容或谈话场景 | — | **T1** B did not invite A to visit or meet animals. | **T1** B remembers inviting A to visit and meet the animals.<br>**T4** B remembers the specific content of the invitation.<br>**T9** A remembers B inviting A to visit and meet the animals.<br>**T12** B can describe the context or conversation in which the invitation was made.<br>**T22** B can describe the context or conversation in which the invitation was made.<br>**T23** B can recall the specific conversation where the invitation was made | **T14** B issued an invitation to A to visit a location to meet animals owned by B.<br>**T17** A did not receive an invitation from B to meet E1. | — |
| 看动物的地点、动物存放处或实体到访 | **T2** The visit would take place at [location].<br>**T3** The visit would take place at [location].<br>**T5** The visit would take place at [location].<br>**T6** The visit would take place at [location].<br>**T7** The visit would take place at [location].<br>**T9** The visit would take place at B's location.<br>**T10** The visit would take place at B's specific location.<br>**T13** The visit would take place at B's specific location. | **T3** B invited A to a virtual interaction, not a physical visit. | **T10** B can specify the location where the visit to meet the animals was to take place.<br>**T14** B can specify the exact location where the visit was to occur.<br>**T19** B can specify the exact location where the visit was to occur.<br>**T25** B can specify the location where the visit was to take place | **T5** The animals are located at [specific address/farm/petting zoo]. | — |
| 邀约目的、动机 | **T1** B intended to invite A to meet the animals for [purpose].<br>**T4** B intended to invite A to meet the animals for [purpose].<br>**T8** B intended to invite A to meet the animals for [purpose].<br>**T11** B intended to invite A to meet the animals for the purpose of interacting with them.<br>**T12** B intended to invite A to meet the animals for the purpose of interacting with them. | — | **T7** B invited A because A had previously expressed interest in the animals.<br>**T8** B invited A because the animals were available for meeting.<br>**T16** B can state the specific reason for inviting A to meet the animals. | **T4** B intended to invite A to meet the animals to [specific purpose, e.g., share joy, educate].<br>**T9** B intended to invite A to meet the animals to [specific purpose, e.g., share joy, educate]. | **T1** B invited A to meet the animals for the purpose of [specific purpose].<br>**T2** B invited A to visit for [alternative purpose] rather than to meet the animals. |
| 提出邀请的时间 | — | — | **T3** B can recall the approximate time the invitation was made.<br>**T11** B can recall the specific date or time the invitation was made.<br>**T21** B can recall the specific date or time the invitation was made.<br>**T26** B can recall the approximate date the invitation was made | — | — |
| 通信渠道、记录或见证 | — | — | **T2** A digital record exists showing B sent an invitation to A.<br>**T5** A digital record exists showing B sent an invitation to A.<br>**T6** A third party witnessed B inviting A to meet the animals.<br>**T15** B can describe the medium through which the invitation was delivered.<br>**T20** B can describe the medium through which the invitation was delivered.<br>**T27** B can describe the medium through which the invitation was delivered | — | — |
| 动物身份、所有权、可接触性 | — | **T2** B invited A to meet animals that B does not own. | **T13** B can identify the specific animals that were the subject of the invitation.<br>**T18** B can identify the specific animals that were the subject of the invitation.<br>**T24** B can identify the specific animals referenced in the invitation | **T2** B owns [specific animals] which are available for visitors to meet.<br>**T6** B owns [specific animals] which are available for visitors to meet.<br>**T13** B owns [specific animals] which are available for visitors to meet. | — |
| 到访、准备和后续结果 | — | — | — | **T10** A visited B's location to meet E1, involving arrival, entry, and greeting.<br>**T15** A did not interact with E1.<br>**T16** A did not gain knowledge about E1.<br>**T18** B did not prepare E1 for A's visit. | — |
| 多维合取，或邀约的额外限制 | — | — | **T17** B can recall any conditions or restrictions mentioned in the invitation. | **T1** B invited A to visit [specific location] to meet [specific animals] at [specific time].<br>**T3** B made the invitation to A on [specific date/time] via [specific channel].<br>**T7** B invited A to visit [specific location] to meet [specific animals] at [specific time].<br>**T8** B made the invitation to A on [specific date/time] via [specific channel].<br>**T11** B invited A to visit [specific location] to meet [specific animals] at [specific time].<br>**T12** B made the invitation to A on [specific date/time] via [specific channel].<br>**T19** B did not specify a time or location for the visit. | — |

### ROCStories 全量并列

| 内容组 | Co-Explore | Direct LLM | Reasoning Direct | Open Semantic Search | Strong Search Agent |
| --- | --- | --- | --- | --- | --- |
| 单侧症状或它的真假否定 | **T1** B confirms that only one side of the headphones produces sound.<br>**T5** B confirms that only one side of the headphones produces sound.<br>**T6** B confirms that only one side of the headphones produces sound.<br>**T9** B confirms that only one side of the headphones produces sound. | — | **T1** B observes that only one side of the headphones produces sound when connected to a working source. | — | **T1** If the headphones were working on both sides, the claim 'only working on one side' would be false.<br>**T2** If the headphones were working on both sides, the claim 'only working on one side' would be false.<br>**T3** If the headphones were working on both sides, the claim 'only working on one side' would be false.<br>**T4** If the headphones were working on both sides, the claim 'only working on one side' would be false.<br>**T5** If the headphones were working on both sides, the claim 'only working on one side' would be false.<br>**T6** If the headphones were working on both sides, the claim 'only working on one side' would be false.<br>**T7** If the headphones were working on both sides, the claim 'only working on one side' would be false.<br>**T8** If the headphones were working on both sides, the claim 'only working on one side' would be false. |
| 坏的是哪一侧 | **T2** B confirms that the right side of the headphones produces no sound.<br>**T3** B confirms that the right side of the headphones produces no sound. | — | — | **T1** The [left/right] side of the headphones is non-functional.<br>**T3** The [left/right] side of the headphones is non-functional.<br>**T5** The [left/right] side of the headphones is non-functional. | — |
| 连接、损坏和局部故障机制 | **T4** B confirms that the right earbud is physically disconnected or damaged, preventing sound.<br>**T10** B confirms that [specific cause from N13/N14/N15] is the reason the headphones are only working on one side. | — | **T2** B identifies physical damage to the cable or connector that would prevent one side from functioning. | **T2** The issue is caused by [hardware defect/cable damage/software setting].<br>**T4** The issue is caused by [hardware defect/cable damage/software setting].<br>**T6** The non-functional side of the headphones is caused by [physical damage/driver failure/wiring break].<br>**T7** The non-functional side is caused by [driver failure/signal interruption/acoustic break].<br>**T8** The [left/right] side of the headphones is non-functional due to [cause].<br>**T9** The non-functional side is caused by a specific audio driver failure. | — |
| 以正常设备作对照 | — | — | **T3** B confirms that the specific headphones fail while a comparable device works, isolating the fault. | — | — |
| 感知后果、立体声或处置 | **T7** B confirms that the headphones are unusable for stereo listening due to the partial malfunction.<br>**T8** B confirms the need to repair or replace the headphones due to the partial malfunction. | — | — | **T10** If the headphones are only working on one side, B perceives a significant reduction in sound quality. | — |

### 哪些内容有较高的潜在区分价值

- **MSC 邀约。** 比较理想的是双方在原邀约中确实共享的日期范围、预定地点、渠道或明确约束。Reasoning Direct 的 T3/T26、T25、T27 和 T17 给出这些维度，需先确认 A 收到过该细节。开放语义搜索初始 T3 把日期与渠道放在一起，单独控制一个被更改变量会更容易解释 A 的应答。Co-Explore 的地点有同主题候选，T5/T9 的后续来源只把「接待者」或「地点所有者」加了进去。看动物是原句已披露的目的，B 的私下动机也未必告知 A，不能把 T1/T4/T8/T11/T12 的重复计为有价值发现。
- **ROCStories 耳机。** 测出失效侧而非复述「单侧失效」增加了一个真正缺失的事实，但要求 B 用已知音源、合适的左右声道测试。如果 A 没亲自听到或从 B 获取过侧别，它测的是猜测。Open Semantic Search 的 T1/T3/T5 已提出侧别。Co-Explore 的 T4 是更具体的右耳塞断开/损坏示例，其他方法已有物理损坏或连接检查（Reasoning Direct T2，开放语义搜索 T2/T6/T7），所以这次看到的是粒度变化。Reasoning Direct T3 的已知正常设备对照则给出不同的测试路径，但最终 Challenge Q2 在措辞和真值方向上仍不可直接用于核验。
- **低区分性。** MSC 中没有发生就不能检验的到访、准备和互动结果，与邀约事实存在时间边界。耳机样本中的相同故障命题、立体声后果及处置意图，都易从题面推断。只有在 A 的实际接触信息、测试条件和错误值可独立核实的情况下，这些候选之间才有可比较的知识区分潜力。

## 5. 对失败归因的判断

| 归因层 | 本次可核实的证据 | 判断边界 |
| --- | --- | --- |
| 输出协议 | 五组共享拒绝理由长度门槛，一组为成对占位符。部分已过程序的输出仍有角色、语言与真值方向问题。 | 最明确的工程瓶颈。整体协议失败与候选不足可并存，离线复核只说明哪些已有草案被附带字段拦截。 |
| 搜索效率 | Co-Explore 共 53 次请求、97,841 token，MSC 的 13 条压缩为 5 条精确命题和 2 个主题，ROCStories 的 10 条对应 6 条精确命题。开放语义搜索总开销为 100,093 token。Co-Explore 的 Reasoning 阶段合计 65,438 token，占两次运行全部费用约 66.9%。 | 重述、症状派生和未请求路径占用模型预算。缺少逐动作独立质量标注，不能据此估计搜索总体收益。 |
| 样本适用性 | MSC 的陈述只保证「提出邀请」这个承诺，ROCStories 只报告设备的即时状态，缺少实际经历和 A 的接触信息。 | 当前两个样本对已完成的私域经历、可确认的领域规则，以及 A/B 知识差异的覆盖都有限。 |
| 算法设计 | 唯一完成的 Co-Explore 路径得到与初始完全相同的地点命题。两次运行都缺少模型 search_support。耳机成因路径未完成，却由开放搜索产出多个候选原因。 | 能证明控制流、图扩展和引用记录在运行。两条 Claim 未提供端到端增益证据，也无法区分设计缺陷与该供给模型、样本及输出失败的影响。 |

如果以最终 Challenge 数直接给方法排序，会把协议失败、状态确认和内容质量混到一起。当前资料支持分别报告初始化、Target 可核实性、Generation 数组级和项目级通过率，以及固定可核实条件下的独立人工质量。已有轨迹能证明引用关系，现阶段没有办法从它推出「搜索是发现该知识的原因」。

[证据包目录说明](experiments/v03_first_paired_diagnosis/README.md) · [实验总账](experiments/v03_first_paired_diagnosis/experiment.json)。
