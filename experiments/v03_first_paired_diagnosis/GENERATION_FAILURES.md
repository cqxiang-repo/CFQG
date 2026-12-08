# 六个 Generation 失败组合

下面的直接失败以原 trace.jsonl 和原始响应为准。若整体止于 schema，后续逐项检查栏是按仓库谓词做的离线静态诊断。没有重新生成文本或请求模型。模型的 rejected[].reason 保留在原始响应中，每节末尾是独立内容审读。

| 校验类别 | 本次六个失败组合的实证 |
| --- | --- |
| JSON 解析 | 11 次 Generation 响应均可解析成单个 JSON 对象，未发现重复键。 |
| Schema 字段 | 5 个组合的 10 次响应均因 rejected[].reason 超出 300 字符失败，共 26 处。未见字段缺失、类型错误或额外字段实际挡住这 6 个组合。 |
| Target ID | 未发现未知、未发送、重复或同时出现在最终已接收列表与拒绝列表的 ID。 |
| 构造方式契约 | 已返回的草案 mode 与被发送的 Target 模式相符。有些 Target 本身把私人事实标注为领域构造，属于语义适用性。 |
| 占位符 | ROCStories 的 Open Semantic Search 有 2 条实际逐项拒绝。MSC 的 Open Semantic Search 在整体 schema 之前还潜伏 1 条多占位符草案，每次返回相同。 |
| 真值状态 | 已返回草案的真值枚举与所标构造模式相符。ROCStories 的实际拒绝使用复合错误文本，原始内容可将其细分为占位符失败。 |
| 内容和条件 | 存在循环条件、提前指定故障真值或把私人事实当领域断言。这些是审读发现或模型选择拒绝的理由，不能计成记录里的硬校验错误。 |
| 其他 | 5 个失败组合分别执行 1 次格式重试，无独立传输失败。Open Semantic Search 在 ROCStories 没有整体 schema 错误，也未触发格式重试。 |

## MSC · Co-Explore

| 请求 | 收到 Target | 草案 / 拒绝 | 请求账本 | 实际 schema | 逐项谓词 | 原文 |
| --- | --- | --- | --- | --- | --- | --- |
| L00023 | 13 | 0 / 13 | invalid | rejected.1.reason 对应 T3，1672 字符<br>rejected.3.reason 对应 T5，444 字符 | 无 | [原始响应](generation_raw/msc__co_explore_v03__L00023.txt) |
| L00024 | 13 | 0 / 13 | invalid | rejected.0.reason 对应 T1，313 字符<br>rejected.1.reason 对应 T3，342 字符 | 无 | [原始响应](generation_raw/msc__co_explore_v03__L00024.txt) |

两次均提交空 Challenge 列表，13 个 Target 全部进入拒绝列表。即使仅让拒绝理由通过长度约束，原响应仍无成品可接收。独立审读显示 13 条集中在地点与目的。称动物会面发生在 B 的具体地点、或把已说出的会面目的重新包装，缺失可核实且 A 可能知道的区分信息。

[送入的 Target 及有序 ID、错误字段与事件号](runs/msc/co_explore_v03.json)

## MSC · Direct LLM

| 请求 | 收到 Target | 草案 / 拒绝 | 请求账本 | 实际 schema | 逐项谓词 | 原文 |
| --- | --- | --- | --- | --- | --- | --- |
| L00003 | 3 | 0 / 3 | invalid | rejected.0.reason 对应 T1，614 字符<br>rejected.1.reason 对应 T2，523 字符<br>rejected.2.reason 对应 T3，622 字符 | 无 | [原始响应](generation_raw/msc__direct_llm__L00003.txt) |
| L00004 | 3 | 0 / 3 | invalid | rejected.0.reason 对应 T1，546 字符<br>rejected.1.reason 对应 T2，397 字符<br>rejected.2.reason 对应 T3，328 字符 | 无 | [原始响应](generation_raw/msc__direct_llm__L00004.txt) |

两次均提交空 Challenge 列表，3 个 Target 全部被模型列入拒绝。三个候选分别否定邀约、假定动物非 B 所有和把到访改为虚拟。这些属于当事人记忆、所有权与事实背景，实际候选都标为 domain_generated，通行规则不足以认定某一次邀请的内容。

[送入的 Target 及有序 ID、错误字段与事件号](runs/msc/direct_llm.json)

## MSC · Open Semantic Search

| 请求 | 收到 Target | 草案 / 拒绝 | 请求账本 | 实际 schema | 逐项谓词 | 原文 |
| --- | --- | --- | --- | --- | --- | --- |
| L00025 | 19 | 3 / 16 | invalid | rejected.0.reason 对应 T6，307 字符<br>rejected.2.reason 对应 T10，333 字符 | T1 placeholder_format_or_mismatch，前提槽 错误的具体地点、错误的动物种类、错误的时间，话语槽 错误的具体地点、错误的动物种类、错误的时间 | [原始响应](generation_raw/msc__open_semantic_search__L00025.txt) |
| L00026 | 19 | 3 / 16 | invalid | rejected.0.reason 对应 T6，307 字符<br>rejected.2.reason 对应 T10，333 字符 | T1 placeholder_format_or_mismatch，前提槽 错误的具体地点、错误的动物种类、错误的时间，话语槽 错误的具体地点、错误的动物种类、错误的时间 | [原始响应](generation_raw/msc__open_semantic_search__L00026.txt) |

两次响应 SHA-256 相同。每次 3 个私域草案都随两个超长拒绝理由被整体挡在 schema 阶段。静态复核草案时，T1 的前提和话语分别含同样的 3 个占位符，超过每个字段只能 1 个的契约。T2 与 T5 满足已实现的逐项结构谓词。其候选语义仍有条件，动物身份和地址须由 B 确认，而 Claim 未说明会面是否发生，A 不一定获知这些细节。T1 同时错置地点、动物、时间，也无法从一次应答识别究竟是哪一项引起反应。

[送入的 Target 及有序 ID、错误字段与事件号](runs/msc/open_semantic_search.json)

## MSC · Strong Search Agent

| 请求 | 收到 Target | 草案 / 拒绝 | 请求账本 | 实际 schema | 逐项谓词 | 原文 |
| --- | --- | --- | --- | --- | --- | --- |
| L00006 | 2 | 0 / 2 | invalid | rejected.0.reason 对应 T1，331 字符<br>rejected.1.reason 对应 T2，407 字符 | 无 | [原始响应](generation_raw/msc__strong_search_agent__L00006.txt) |
| L00007 | 2 | 0 / 2 | invalid | rejected.0.reason 对应 T1，420 字符<br>rejected.1.reason 对应 T2，735 字符 | 无 | [原始响应](generation_raw/msc__strong_search_agent__L00007.txt) |

两次均提交空 Challenge 列表。两个候选都依赖 B 的私人意图，且用 domain_generated 表示。例如「展示动物行为」或「一般社交访问」须有这次邀约的沟通依据，无法从一般常识确定。

[送入的 Target 及有序 ID、错误字段与事件号](runs/msc/strong_search_agent.json)

## ROCStories · Open Semantic Search

| 请求 | 收到 Target | 草案 / 拒绝 | 请求账本 | 实际 schema | 逐项谓词 | 原文 |
| --- | --- | --- | --- | --- | --- | --- |
| L00030 | 10 | 2 / 8 | ok | 通过 | T1 placeholder_format_or_mismatch，前提槽 —，话语槽 left<br>T2 placeholder_format_or_mismatch，前提槽 —，话语槽 software setting | [原始响应](generation_raw/rocstories__open_semantic_search__L00030.txt) |

请求 L00030 的 JSON 与 schema 均通过，两个 Challenge 都在逐项规则中被拒。T1 的前提为普通句，话语含 【left】。T2 的前提为普通句，话语含 【software setting】。两个前提均无占位符，故不可能与话语成对匹配。T1 的原使用条件还要求 B 确认填入侧确实坏了，方向与错误前提相反。T2 要把软件设置当作错误原因时需要实际诊断。这两点属于独立语义审读，原记录的硬拒绝直接由占位符规则触发。

实际 trace 在事件 153 和 154 记录复合错误 invalid private template or truth metadata。日志中的 not selected 是程序为未接收项补写的结果，T1 和 T2 实际被校验拒绝。

[送入的 Target 及有序 ID、错误字段与事件号](runs/rocstories/open_semantic_search.json)

## ROCStories · Strong Search Agent

| 请求 | 收到 Target | 草案 / 拒绝 | 请求账本 | 实际 schema | 逐项谓词 | 原文 |
| --- | --- | --- | --- | --- | --- | --- |
| L00015 | 8 | 0 / 8 | invalid | rejected.0.reason 对应 T1，680 字符<br>rejected.1.reason 对应 T2，429 字符<br>rejected.2.reason 对应 T3，398 字符<br>rejected.3.reason 对应 T4，725 字符 | 无 | [原始响应](generation_raw/rocstories__strong_search_agent__L00015.txt) |
| L00016 | 8 | 0 / 8 | invalid | rejected.0.reason 对应 T1，508 字符<br>rejected.1.reason 对应 T2，424 字符<br>rejected.2.reason 对应 T3，335 字符<br>rejected.3.reason 对应 T4，571 字符 | 无 | [原始响应](generation_raw/rocstories__strong_search_agent__L00016.txt) |

两次均提交空 Challenge 列表，并列出 8 项拒绝。8 个 Target 的命题完全相同，都是「若两侧都工作则原陈述为假」。条件有可操作的音源检查，也有预先规定故障状态的循环条件。它们主要检验命题的否定关系，缺少独立的知识线索，但「当前状态」本身并不排除经实测填入错误值的私域模板。

[送入的 Target 及有序 ID、错误字段与事件号](runs/rocstories/strong_search_agent.json)

## 另外一个逐项失败与一个初始化失败

- ROCStories 的 Reasoning Direct 运行整体为 ok。L00004 的 T1 前提和话语都没有占位符，程序拒绝该项并接收 T2、T3。原始响应可用 rocstories / reasoning_direct / L00004 在 [model_outputs.jsonl](model_outputs.jsonl) 查阅，事件为 20。
- ROCStories 的 Direct LLM 在初始化中返回 scope_status=supported 和空 commitments。JSON/schema 通过，程序以 supported claim lacks a commitment 拒绝，未调用 Generation。原文键为 rocstories / direct_llm / L00001。
