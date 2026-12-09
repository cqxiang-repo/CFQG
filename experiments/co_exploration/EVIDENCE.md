# 六条完整离线走查

语言模型应答来自固定脚本。Frame 与 FE 来自实际本地 FST/FrameNet。以下是运行记录和人工对照的入口。

## school · 我是你的小学同学。

根为 `N0` · A and B were elementary school classmates. · situation · X=A · Other=['B']。
停止为 `reasoning_stop`。脚本请求 6，估算输入 6147，输出 801，合计 6948。失败重试 0。

| 节点 | 语义与条件 | 真实 Frame 与 FE 数量 | FGD 秒 |
| --- | --- | --- | --- |
| N0 | A and B were elementary school classmates. · claim_asserted · — | Aggregate (2)、Education_teaching (19) | 23.043 |
| N1 | A and B attended a classroom lesson together. · hypothetical · They attended at least one lesson together. | Attending (7)、Education_teaching (19)、Collaboration (10) | 4.465 |
| N2 | A and B worked on a small-group classroom exercise. · hypothetical · They attended at least one lesson together.、They were assigned to the same group. | Work (10)、Practice (8) | 4.540 |

实测根 FE 填充值。其余值及未填、未知状态见快照。

Aggregate/Aggregate = school、Education_teaching/Student = classmates、Education_teaching/Level = elementary school

| 轮次 | 投递新节点与 FGD | Idea 和 Need 更新 | 本轮决定 |
| --- | --- | --- | --- |
| 1 | N0 · N0 FGD 10 个 FE | add  A may know details of ordinary shared school experiences. Find a concrete opportunity to share such information. | N0 HasSubEvent · H1 · Look for ordinary school activities actually experienced together if the relation is true. |
| 2 | N1 · N1 FGD 10 个 FE | branch H1 A may remember the format of a classroom task they experienced together. Look for a concrete shared classroom task that B might independently verify. | N1 HasSubEvent · H2 · Find a more concrete classroom activity. |
| 3 | N2 · N2 FGD 10 个 FE | ready H2 The format of a particular classroom exercise they both attended. Ask about the format without supplying it, then compare with B's independent recall. | A conditional classroom direction is sufficient for this replay. |

| 动作 | 结果 | 新节点/边 | 拒绝 |
| --- | --- | --- | --- |
| N0 HasSubEvent | ok | N1/E1 | {} |
| N1 HasSubEvent | ok | N2/E2 | {} |

### 按协议 Ready 的条件化检验方向

- The format of a particular classroom exercise they both attended. 亲历依据为 Direct participation would expose A to the task instructions and format. 检验设想为 Ask about the format without supplying it, then compare with B's independent recall.
- 条件 They attended at least one lesson together.、If this possible event or state occurred: A and B attended a classroom lesson together.、They were assigned to the same group.、If this possible event or state occurred: A and B worked on a small-group classroom exercise.。
- 未确认前提 B needs independent recall of the same exercise.、A and B must both have participated.。来源 N0、N1、N2。

[快照](evidence/local_fgd/school/semantic_run.json) · [逐次输入输出与 Token](evidence/local_fgd/school/llm_calls.jsonl) · [逐轮轨迹](evidence/local_fgd/school/trace.jsonl)

## car · 我之前买过一辆二手车。

根为 `N0` · A previously bought a used car. · situation · X=A · Other=[]。
停止为 `reasoning_stop`。脚本请求 6，估算输入 6512，输出 766，合计 7278。失败重试 0。

| 节点 | 语义与条件 | 真实 Frame 与 FE 数量 | FGD 秒 |
| --- | --- | --- | --- |
| N0 | A previously bought a used car. · claim_asserted · — | Commerce_buy (11)、Vehicle (5) | 3.162 |
| N1 | A inspected the condition of the used car. · hypothetical · — | Inspecting (10)、State_of_entity (1)、Using (7)、Vehicle (5) | 4.742 |
| N2 | A discussed the price with the seller. · hypothetical · — | Discussion (13)、Commerce_sell (11) | 4.077 |
| N3 | A compared the visible wear of the car's tires. · hypothetical · — | Assessing (10)、Wearing (8)、Vehicle (5)、Vehicle_subpart (5) | 6.305 |

实测根 FE 填充值。其余值及未填、未知状态见快照。

Commerce_buy/Goods = a used car、Commerce_buy/Time = previously、Vehicle/Vehicle = car

| 轮次 | 投递新节点与 FGD | Idea 和 Need 更新 | 本轮决定 |
| --- | --- | --- | --- |
| 1 | N0 · N0 FGD 10 个 FE | add  A may know transaction or inspection details from direct participation. Look for steps where a buyer would encounter specific information. | N0 HasSubEvent · H1 · Explore possible buyer activities in the transaction. |
| 2 | N1、N2 · N1 FGD 10 个 FE、N2 FGD 10 个 FE | branch H1 A could know what they personally checked on the car. Identify inspection-level knowledge that is not just general vehicle knowledge. | N1 HasSubEvent · H2 · Look for specific features visible during inspection. |
| 3 | N3 · N3 FGD 10 个 FE | ready H2 Visible tire wear noticed during this inspection. Compare an independent description to inspection notes or photos from that visit. | The candidate remains tied to a concrete hypothetical observation. |

| 动作 | 结果 | 新节点/边 | 拒绝 |
| --- | --- | --- | --- |
| N0 HasSubEvent | ok | N1、N2/E1、E2 | {} |
| N1 HasSubEvent | ok | N3/E3 | {} |

### 按协议 Ready 的条件化检验方向

- Visible tire wear noticed during this inspection. 亲历依据为 Someone personally examining the tires can see the wear and its distribution. 检验设想为 Compare an independent description to inspection notes or photos from that visit.
- 条件 If this possible event or state occurred: A inspected the condition of the used car.、If this possible event or state occurred: A compared the visible wear of the car's tires.。
- 未确认前提 A must have examined the tires.、B needs records from that inspection.。来源 N0、N1、N3。

[快照](evidence/local_fgd/car/semantic_run.json) · [逐次输入输出与 Token](evidence/local_fgd/car/llm_calls.jsonl) · [逐轮轨迹](evidence/local_fgd/car/trace.jsonl)

## match · 我去年去看了比赛。

根为 `N0` · A went to watch a match last year. · situation · X=A · Other=[]。
停止为 `reasoning_stop`。脚本请求 4，估算输入 3688，输出 397，合计 4085。失败重试 0。

| 节点 | 语义与条件 | 真实 Frame 与 FE 数量 | FGD 秒 |
| --- | --- | --- | --- |
| N0 | A went to watch a match last year. · claim_asserted · — | Motion (12)、Perception_active (11)、Competition (13)、Relative_time (6)、Calendric_unit (5) | 7.568 |
| N1 | A watched part of the competition from the spectator area. · hypothetical · — | Perception_active (11)、Part_whole (2)、Competition (13)、Locale (2) | 6.484 |

实测根 FE 填充值。其余值及未填、未知状态见快照。

Motion/Time = last year、Perception_active/Perceiver_agentive = A、Perception_active/Phenomenon = a match、Competition/Competition = match、Relative_time/Focal_occasion = year、Calendric_unit/Relative_time = last、Calendric_unit/Unit = year

| 轮次 | 投递新节点与 FGD | Idea 和 Need 更新 | 本轮决定 |
| --- | --- | --- | --- |
| 1 | N0 · N0 FGD 10 个 FE | add  A may know details of an event they personally attended. Look for experience during attendance, with time as an annotation. | N0 HasSubEvent · H1 · Look for possible spectator activity without guessing the match or date. |
| 2 | N1 · N1 FGD 10 个 FE | refine H1  Look for an independently checkable description of what A could observe from their viewing position. | No independent record or viewpoint is provided. |

| 动作 | 结果 | 新节点/边 | 拒绝 |
| --- | --- | --- | --- |
| N0 HasSubEvent | ok | N1/E1 | {} |

[快照](evidence/local_fgd/match/semantic_run.json) · [逐次输入输出与 Token](evidence/local_fgd/match/llm_calls.jsonl) · [逐轮轨迹](evidence/local_fgd/match/trace.jsonl)

## assist · 我帮你改过论文。

根为 `N0` · A previously helped B revise a paper. · situation · X=A · Other=['B']。
停止为 `reasoning_stop`。脚本请求 4，估算输入 3607，输出 363，合计 3970。失败重试 0。

| 节点 | 语义与条件 | 真实 Frame 与 FE 数量 | FGD 秒 |
| --- | --- | --- | --- |
| N0 | A previously helped B revise a paper. · claim_asserted · — | Time_vector (4)、Assistance (12)、Cause_to_resume (9)、Text (5) | 5.766 |
| N1 | A suggested wording changes for B to review. · hypothetical · — | Statement (8)、Undergo_change (8) | 3.391 |

实测根 FE 填充值。其余值及未填、未知状态见快照。

Time_vector/Direction = previously、Time_vector/Event = helped B revise a paper、Assistance/Goal = B revise a paper、Assistance/Time = previously、Cause_to_resume/Agent = B、Cause_to_resume/Process = a paper、Text/Text = paper

| 轮次 | 投递新节点与 FGD | Idea 和 Need 更新 | 本轮决定 |
| --- | --- | --- | --- |
| 1 | N0 · N0 FGD 10 个 FE | add  A may know the part of the edit they helped with. Find the scope of A's contribution without treating it as sole authorship. | N0 HasSubEvent · H1 · Look for a collaborative revision action. |
| 2 | N1 · N1 FGD 10 个 FE | refine H1  Separate wording A suggested from wording B independently changed. | No revision records are supplied. |

| 动作 | 结果 | 新节点/边 | 拒绝 |
| --- | --- | --- | --- |
| N0 HasSubEvent | ok | N1/E1 | {} |

[快照](evidence/local_fgd/assist/semantic_run.json) · [逐次输入输出与 Token](evidence/local_fgd/assist/llm_calls.jsonl) · [逐轮轨迹](evidence/local_fgd/assist/trace.jsonl)

## modal · 我可能是你以前的邻居。

根为 `N0` · A may have been B's neighbor. · state · X=A · Other=['B']。
停止为 `reasoning_stop`。脚本请求 4，估算输入 3504，输出 420，合计 3924。失败重试 0。

| 节点 | 语义与条件 | 真实 Frame 与 FE 数量 | FGD 秒 |
| --- | --- | --- | --- |
| N0 | A may have been B's neighbor. · claim_asserted · — | Personal_relationship (9) | 2.975 |
| N1 | A became familiar with the shared residential entrance. · hypothetical · A actually lived in the same vicinity and used a shared entrance. | Becoming (4)、Familiarity (4)、Arriving (9) | 4.102 |

实测根 FE 填充值。其余值及未填、未知状态见快照。

Personal_relationship/Partner_1 = neighbor、Personal_relationship/Partner_2 = B's

| 轮次 | 投递新节点与 FGD | Idea 和 Need 更新 | 本轮决定 |
| --- | --- | --- | --- |
| 1 | N0 · N0 FGD 9 个 FE | add  A may know ordinary features of a shared residential area if they actually lived there. Keep any shared residential knowledge conditional. | N0 Causes · H1 · Look only for possible knowledge from shared residence. |
| 2 | N1 · N1 FGD 10 个 FE | refine H1  Verification would need a shared entrance that B can independently recognize. | The residential premise and verification are both unconfirmed. |

| 动作 | 结果 | 新节点/边 | 拒绝 |
| --- | --- | --- | --- |
| N0 Causes | ok | N1/E1 | {} |

[快照](evidence/local_fgd/modal/semantic_run.json) · [逐次输入输出与 Token](evidence/local_fgd/modal/llm_calls.jsonl) · [逐轮轨迹](evidence/local_fgd/modal/trace.jsonl)

## negation · 我不是你的同事。

根为 `N0` · A was not B's colleague. · state · X=A · Other=['B']。
停止为 `reasoning_stop`。脚本请求 2，估算输入 1218，输出 100，合计 1318。失败重试 0。

| 节点 | 语义与条件 | 真实 Frame 与 FE 数量 | FGD 秒 |
| --- | --- | --- | --- |
| N0 | A was not B's colleague. · claim_asserted · — | Co-association (6) | 2.936 |

实测根 FE 填充值。其余值及未填、未知状态见快照。

—

| 轮次 | 投递新节点与 FGD | Idea 和 Need 更新 | 本轮决定 |
| --- | --- | --- | --- |
| 1 | N0 · N0 FGD 6 个 FE | — | A denial does not assert shared employment experience. |

| 动作 | 结果 | 新节点/边 | 拒绝 |
| --- | --- | --- | --- |
| — | — | — | — |

[快照](evidence/local_fgd/negation/semantic_run.json) · [逐次输入输出与 Token](evidence/local_fgd/negation/llm_calls.jsonl) · [逐轮轨迹](evidence/local_fgd/negation/trace.jsonl)

## 对照

- [M1 学校空检测](evidence/m1/school_empty/semantic_run.json) · [M1 学校教育 Frame](evidence/m1/school/semantic_run.json) · [M1 二手车](evidence/m1/car/semantic_run.json) · [M1 看比赛](evidence/m1/match/semantic_run.json) · [同文本缓存](evidence/m1/school_cache/semantic_run.json)
- [FrameNet 连字符修复前的原错误](evidence/prior_fgd_error/negation/semantic_run.json) · [修复后](evidence/local_fgd/negation/semantic_run.json)
- [120 节点上下文探针](evidence/context_probe.json) · [无资产情况下的六条汇总](evidence/no_assets_summary.json)
