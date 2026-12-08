# CFQG v0.3.5 第二轮整体实验

本轮只有两个构造的中文诊断 Claim 和三种方法。模型 Qwen3.8-27B-1，种子 42，提交 7e6ee0f7，Prompt c-design-v0.3.5-r1。共用 65,000 token、40 次请求、12 次语义操作、16 次推理与 5 条 Challenge 上限。图搜索沿用模型 FGD fallback。分析表中的质量判断来自轨迹和文本审读。

## 总体比较

| Claim | Method | 原始 Target | 精确去重后 Target | 合并 | Challenge | Guided/Open | Token | Calls | 状态 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| CFQG_PILOT_001 | Reasoning-enhanced Direct | 6 | 6 | 0 | 0 | 0/0 | 11,111 | 7 | generation_invalid |
| CFQG_PILOT_001 | Open Semantic Search | 13 | 0 | 0 | 0 | 0/12 | 43,032 | 33 | reasoning_invalid |
| CFQG_PILOT_001 | Co-Explore | 6 | 1 | 0 | 0 | 1/8 | 47,682 | 29 | generation_invalid |
| CFQG_PILOT_002 | Reasoning-enhanced Direct | 3 | 3 | 0 | 0 | 0/0 | 7,078 | 5 | generation_invalid |
| CFQG_PILOT_002 | Open Semantic Search | 1 | 1 | 0 | 0 | 0/9 | 47,423 | 31 | generation_invalid |
| CFQG_PILOT_002 | Co-Explore | 1 | 1 | 0 | 0 | 2/6 | 47,395 | 27 | generation_invalid |

原始 Target 指通过外层推理响应解析、进入程序审查的提议，包含之后被拒或被上限挡住的条目。附表另列从留档 JSON 可识别的提议数（含失败重试），不可解析请求单独计数。

## 两个 Claim 的全部 Target

### CFQG_PILOT_001

> 我是你的小学同学。

**Reasoning-enhanced Direct**

- **T1** A can name a specific elementary school and a specific shared event or teacher that B can confirm.
- **T2** A can specify the exact class or grade level they shared with B.
- **T3** A can name another mutual classmate from the same elementary school.
- **T4** A can describe a specific physical feature of the elementary school that B can confirm.
- **T5** A can name a specific teacher from the elementary school that B can confirm.
- **T6** A can name a specific shared activity or unique nickname from elementary school that B can confirm.

**Open Semantic Search**

无入池 Target。

**Co-Explore**

- **T1** A and B attended the same elementary school during the same academic year.

### CFQG_PILOT_002

> 我之前买过一辆二手车。

**Reasoning-enhanced Direct**

- **T1** A can provide specific, verifiable details about the used car purchase (e.g., model, year, price, dealer name) that are consistent with a real transaction.
- **T2** A can produce a vehicle title or registration document in their name for a used car.
- **T3** A can describe the specific condition of the used car at the time of purchase (e.g., mileage, damage, features).

**Open Semantic Search**

- **T1** A purchased a specific used car at a specific time and place.

**Co-Explore**

- **T1** A personally executed the act of buying a used car.

[完整支持、替代知识来源、核验依据、条件与 Challenge 原文](experiments/v035_second_paired/TARGETS_AND_CHALLENGES.md)

## 双空间逐轮轨迹

### CFQG_PILOT_001

| Round | Action | Semantic Result | Path Update | New Target | Duplicate | Token |
| --- | --- | --- | --- | --- | --- | --- |
| 0 | 初始直接发现 | — | — | — | — | 2,924 |
| 1 | A1 open expand(N0, Causes) | N1、N2、N3、E1、E2、E3 | — | — | — | 5,850 |
| 2 | A2 open expand(N2, Causes) | N4、N5、N6、E4、E5、E6 | — | — | — | 6,380 |
| 3 | A3 open expand(N1, isBefore) | — | — | — | — | 4,108 |
| 4 | A4 open expand(N5, HasSubEvent) | — | — | — | — | 3,209 |
| 5 | A5 open expand(N5, xWant) | N7、N8、N9、E7、E8、E9 | — | — | — | 5,806 |
| 6 | A6 open fgd(N8, —) | S1、S2 | P1 proposed | T1 | — | 2,907 |
| 7 | A7 guided fgd(N0, —) | S3、S4、S5 | P1 invalid_or_missing_decision、P2 proposed、P2 no_match | — | — | 6,765 |
| 8 | A8 open expand(N1, HinderedBy) | — | — | — | — | 4,701 |
| 9 | A9 open fgd(N2, —) | S6、S7、S8、S9、S10 | — | — | — | 4,210 |

### CFQG_PILOT_002

| Round | Action | Semantic Result | Path Update | New Target | Duplicate | Token |
| --- | --- | --- | --- | --- | --- | --- |
| 0 | 初始直接发现 | — | — | T1 | — | 4,857 |
| 1 | A1 open expand(N0, Causes) | N1、N2、E1、E2 | — | — | — | 5,908 |
| 2 | A2 open expand(N2, isBefore) | N3、N4、N5、E3、E4、E5 | P1 proposed、P2 proposed | — | — | 3,768 |
| 3 | A3 guided fgd(N2, —) | S1、S2 | P2 invalid_or_missing_decision、P3 proposed、P3 invalid_or_missing_decision | — | — | 9,436 |
| 4 | A4 guided fgd(N3, —) | S3、S4 | P1 invalid_or_missing_decision | — | — | 5,133 |
| 5 | A5 open expand(N4, xEffect) | N6、N7、N8、E6、E7、E8 | — | — | — | 3,646 |
| 6 | A6 open expand(N0, HasSubEvent) | N9、N10、N11、E9、E10、E11 | — | — | — | 3,739 |
| 7 | A7 open expand(N1, Causes) | N12、N13、N14、E12、E13、E14 | — | — | — | 5,693 |
| 8 | A8 open fgd(N11, —) | S5、S6 | — | — | — | 4,367 |

[逐轮实际语义、路径、Frontier、阻断原因、错误与 search_support](experiments/v035_second_paired/CO_EXPLORE_ROUNDS.md) · [累计 Token 与独立 Target](experiments/v035_second_paired/cumulative_targets.jsonl)

## Generation 的实际处置

| Claim | 方法 | 各次入参 Target | 模型拒绝 | 自报不可构造 | 整包 Schema/JSON 请求失败 | 项目 Schema | 程序逐项拒绝 | 附带字段错误 | 拒绝理由显示截断 | 成功 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| CFQG_PILOT_001 | Reasoning-enhanced Direct | 6 | 1 | 0 | 0 | 0 | 5 | 0 | 0 | 0 |
| CFQG_PILOT_001 | Open Semantic Search | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| CFQG_PILOT_001 | Co-Explore | 1 | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 0 |
| CFQG_PILOT_002 | Reasoning-enhanced Direct | 3 | 0 | 0 | 0 | 0 | 3 | 0 | 0 | 0 |
| CFQG_PILOT_002 | Open Semantic Search | 1 | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 0 |
| CFQG_PILOT_002 | Co-Explore | 1 | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 0 |

「自报不可构造」是模型拒绝的子集，包含在拒绝数内。程序仅判定结构及能机械确认的字段约束。逐项错误、已选支持、拒绝理由和未选择项均载于对应运行快照和原始事件。

## 成本和解析损失

| Claim | 方法 | 分析 | ATOMIC | FGD | 推理 | 生成 | 重试请求/Token | 输入 | 输出 | 墙钟秒 | 推理占比 | 总 Token/独立 Target | 可读提议/不可读推理请求 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| CFQG_PILOT_001 | Reasoning-enhanced Direct | 1078 | 0 | 0 | 7871 | 2162 | 2 / 2554 | 7010 | 4101 | 67.7 | 70.8% | 1,852 | 9 / 0 |
| CFQG_PILOT_001 | Open Semantic Search | 1076 | 10326 | 3056 | 28574 | 0 | 7 / 9778 | 29494 | 13538 | 227.5 | 66.4% | — | 20 / 0 |
| CFQG_PILOT_001 | Co-Explore | 1053 | 8598 | 1650 | 35559 | 822 | 7 / 14033 | 37205 | 10477 | 177.6 | 74.6% | 47,682 | 11 / 0 |
| CFQG_PILOT_002 | Reasoning-enhanced Direct | 1084 | 0 | 0 | 4399 | 1595 | 1 / 1189 | 4418 | 2660 | 43.7 | 62.2% | 2,359 | 7 / 0 |
| CFQG_PILOT_002 | Open Semantic Search | 1097 | 8670 | 1270 | 35567 | 819 | 10 / 17369 | 31768 | 15655 | 223.3 | 75.0% | 47,423 | 27 / 0 |
| CFQG_PILOT_002 | Co-Explore | 1099 | 6067 | 1479 | 37902 | 848 | 7 / 14919 | 36954 | 10441 | 160.1 | 80.0% | 47,395 | 8 / 0 |

阶段费用均包含重试。重试列为交叉统计。墙钟为每次运行自身记录，方法并行开展，不能取六个时间直接相加。

## 初次协议失败与保留记录

初次冻结版中，模型把简明契约的 response 字样当实际 JSON 外壳，推理出现系统性缺字段/多字段错误。部分分析返回 x=null 同时把参与者放进 Other，导致初始化中止。第一次运行在发现接口问题后停止，保留已写出的原始响应和事件。重跑仅修复契约表述、无损 JSON 外壳解析和无焦点时的相对角色规范化。两条 Claim、三种方法、模型、预算、搜索配置与 FGD 保持同一实验设置。

首批共留下 5 个有运行目录的组合，其中 3 个已有终态。已捕获 23 次完成记账的请求和 34,113 token。2 个已开始请求没有完成记账，费用未知。首批成本不计入上面的重跑表。
[首批原始记录和错误清单](experiments/v035_second_paired/first_attempt/summary.json)

## 八项诊断

以下判断基于留档文本和实际状态。Target 的知识依据、Generation 对可构造性的判断，以及模型的 search_support 均为模型陈述。依据是否成立由下面的人工审读判断。

1. **知识主体的混淆有所改善，替代来源仍是主要缺口。** 首轮曾将 B 检验车况的能力写成 A 的替代来源。本轮 Co-Explore 学校 T1 把 A 的共同经历记忆和 B 的核对分到各自字段。购车 T1 还明确写出未参与者可以从别人处听说。多数其他 Target 只写 A「没有直接记忆」或「不能说出」，没有考虑校友名录、公开照片、B 透露的往事、行驶或维修经历、公开车源和代办材料等替代来源。A/B 字段分开也未贯穿到最终话术。Direct 学校的 5 个候选都把 B 写成 expected_response 的回答者。
2. **私人真值仍流入标为 semantic_structure 的路径。** 学校 P1、P2 都在请求实际学校、年份或班级。P2 的 no_match 明说交付缺少具体校名和年份。程序按模型所给类别执行准入，类别本身无法保证文字语义。购车有一条明确标为现实真值的路径被拦截。获准路径中，P1/P2 对过户或付款凭据的**类型**有合理意图，但一旦要求实际凭据即超出语义空间。P3 写入了具体 VIN、车型或车牌，需要区分可探索的字段类型与待 B 核验的实际值。
3. **出现了可继续探索的结构，实际选择仍不够具体。** 购车 A6 的 N9–N11 给出了验车、议价、付款三个可区分环节。从这些环节寻找信息接触机会，比要求系统给出实际车牌、凭据或成交价更符合任务。P1/P2 的文档类型意图可以成为合法缺口，但定向 FGD 返回的只有付款人/付款对象、过户办理人/车辆，缺口未被填补。学校探索从同学关系多次转向 B 听到声明后的反应、记忆或求证意愿，再回到最初已有的同校信息。
4. **没有得到连续有效的路径延续。** Co-Explore 两次运行合计提出 5 条路径，执行 3 个 Guided Action，发生 2 次 exact 缓存交付，程序没有接受 Bind、Complete 或 Revise。学校 P1 因无有效决策暂停，P2 接受 no_match 后暂停。购车 P1–P3 均因无有效决策暂停；日志分别出现 FGD 携带不允许的 scope、继续响应缺字段或超长、Bind/Complete 缺少合法具体支持等失败。缓存复用和定向调度确实运行，但最终没有路径产出或路径确认的 Target。
5. **未观察到 Co-Explore 带来 Direct 未覆盖且有明确区分力的新 Target。** 学校 Co-Explore T1 在第 6 次语义操作、累计 31,184 token 后出现。它补充了「同一学年」这个范围，和 Direct 的学校、班级/年级及共同经历高度重叠。来源只引用 N0，search_support 为空，A6 的两个欲望框架槽不能证明它由搜索发现。「能核验的非公开共同活动」可以提供更好的区分线索，前提是 B 有独立记忆并能确认选定错误前提；公开校名、老师姓名和校园设施较容易从第三方学到。Direct 学校 T1/T5 在老师处重复，T6 将私人共同活动当成领域前提。购车 Co-Explore T1 在初始 4,857 token 就出现，基本复述了购买经历。Direct 的车辆状况、交易过程和凭据更具体，但二手车状况可从车源或维修记录获知，登记在本人名下也并非每次交易都成立。Open 的时间地点较具体，其区分力取决于 B 能否独立确认。语义图里有值得独立核实的步骤线索，最终池中没有以这些线索为依据的新 Target。
6. **当前记录未建立 Co-Explore 的效率优势。** 学校 Co-Explore 以 47,682 token 保留 1 个命题，Open 以 43,032 token 保留 0 个，后者 13 个进入程序审查的提议全部被拒，其中 10 条的 search_support 未能引用实际交付且该 Target 也引用的内容，另有 3 条使用未知范围实体。购车两种方法各保留 1 个初始 Target，后续搜索新增均为 0。Co-Explore 27 次、47,395 token，Open 31 次、47,423 token。28 token 的差额无法说明知识发现更有效。
7. **Generation 的已记录失败从整包格式转为逐项语言违规，并伴随构造问题。** 5 次实际 Generation 均解析成功，没有整包、项目 Schema 或超长拒绝理由错误。模型主动拒绝 1 项，其余 11 项均触发中文 Claim 的语言规则。这个校验同时检查前提、话语及 expected_response，不能凭话语里有中文就视为合规。人工再看这些已经被拦截的草稿，发现 Direct 学校把 B 写成回答者；Open 购车草稿自行给出「2019 年、5 万元」且没有机器占位符；Co-Explore 购车说明让 A 确认错误值；Direct 购车两条领域项把该次交易细节当作领域错误前提，所写参考规则均不足以证明这些私人细节为错。语言校验是第一个实际拦截点，单独解决语言仍无法使这些草稿满足内容要求。
8. **额外 Token 没有换取可核实的独立内容或 Challenge。** Co-Explore 两条 Claim 的推理占比分别为 74.6% 和 80.0%，均高于首轮 66.9%。本轮输入和流程不同，比例变化无法隔离 Prompt 压缩的效果。接口失败后的重试还分别消耗 14,033 和 14,919 token，其中包含不同阶段的调用。对应 Direct 每个入池命题的总成本约为 1,852 和 2,359 token，命题数也不等于独立质量。两条样本、每格一次，零可用 Challenge，无法据此做总体推断。

[包含原始 Generation、逐项目错误与最终状态的证据索引](experiments/v035_second_paired/README.md)
