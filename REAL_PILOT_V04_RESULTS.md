# CFQG v0.4 最小真实语义实验

| Claim | 实际生成并接纳的语义节点 | 人工判断 | 请求 / 输入 / 输出 / 总 Token |
| --- | --- | --- | --- |
| 我是你的小学同学。 | N0 同学关系 State。没有 Situation。 | 根节点忠实，但没有形成可执行 HasSubEvent 的情境。 | 2 / 692 / 39 / **731** |
| 我之前买过一辆二手车。 | N0 购买二手车。N1 购买前检查车况。 | 验车是合理的购车过程假设。议价候选的 B 绑定不成立，未入图。 | 2 / 752 / 159 / **911** |

实验于 2026-12-08 21:46:43（北京时间）在 `fix/v04-semantic-correctness` 执行，代码提交 `485ec567716fc68892ff44a01f5eb263c7a1bd54`。实际模型为 Qwen3.8-27B-1，FGD 关闭。实际用量为 4 次请求、1,642 token。预算是学校最多 3 次、购车最多 2 次、两条共最多 5 次，每条 6,000 token，单请求输出上限 512 token。动作按指定路径选择。四次服务端均返回 stop 并提供真实 usage。

## Claim Analysis 修复与验证

根校验只移除错放的 `grounding`、`condition` 和 `basis`，原文留存并写告警。核心字段和未知字段仍用严格 Schema。情境逐项校验。根提交后若内联结果为空，可按需请求一次情境化。提示给出彼此分开的根对象和 Episode 字段规则及完整示例。原始失败 JSON 在回归中保留 X=B 并成功接纳根。本次两条真实 Analysis 未触发错位字段告警，购车响应的完整 Markdown 围栏由既有解析器处理。

45 项 v0.4 软件测试和 146 项根目录测试通过。原始学校日志将一次新 `grounding` 错记为 `retry=true`，因为内联空情境记录上的 Analysis 调用号被沿用为同一动作的重试 ID。对照阶段、请求和服务端记录，实际为一次 Analysis 和一次首次 Grounding，没有重发。归档保留原始标志。随后修正重试关联并通过离线测试，没有再次调用模型。

## 实际请求与用量

| Claim | 调用 / 阶段 | Schema 结果 | Provider 模型 / finish_reason | 输入 | 输出 | 总计 |
| --- | --- | --- | --- | ---: | ---: | ---: |
| CFQG_PILOT_001 | L00001 / analysis | 通过 | Qwen3.8-27B-1 / stop | 432 | 29 | 461 |
| CFQG_PILOT_001 | L00002 / grounding | 通过 | Qwen3.8-27B-1 / stop | 260 | 10 | 270 |
| CFQG_PILOT_002 | L00001 / analysis | 通过 | Qwen3.8-27B-1 / stop | 433 | 45 | 478 |
| CFQG_PILOT_002 | L00002 / expansion | 容器通过，1 项候选未通过 | Qwen3.8-27B-1 / stop | 319 | 114 | 433 |

<details>
<summary>实际 Claim Analysis 系统提示（两条相同）</summary>

~~~text
Normalize the claim's asserted content in English. Preserve who does what, polarity, time, uncertainty and reported speech already in the claim. Do not add a speech wrapper or invented information. Return one JSON object with separate root and episode field scopes.
Root keys: text, kind, x, others, and optional episodes. text (plain English), kind ("situation" for an event or "state"), x ("A", "B" or null) and others (list of distinct "A"/"B"). Roles must be in the text. A is the claimant; B is the addressee. X is the ATOMIC focus and can be either participant when supported. For a state, episodes may be an empty array or omitted. Omit episodes for a situation.
Each episodes[i] object has text, x, others, grounding, basis, and condition. Only an episode object may contain grounding, basis, or condition. Basis briefly links the episode to the state. Propose zero to two concrete, relevant activity contexts for the source state. Use grounding=claim_conditioned and condition=null only for activity background directly supported assuming the source and the original claim hold. Any added assumption, including resolving uncertainty or moving beyond negative or reported content, needs grounding=conditional_hypothesis and one explicit minimal condition. Keep the original polarity, modality and roles. Do not convert hypothetical events into observations or fabricate private details. Describe a concrete type of activity, not the state in different words or a generic 'took part in an activity'. Return no candidates if weakly supported.
Example complete response: {"text":"A and B share a studio.","kind":"state","x":"A","others":["B"],"episodes":[{"text":"A and B arrange equipment together.","x":"A","others":["B"],"grounding":"conditional_hypothesis","basis":"Shared facilities may require coordination.","condition":"They schedule a joint setup session."}]}
For an unrepresentable claim return {"unsupported":"short reason"}.
~~~

</details>

## CFQG_PILOT_001 · 我是你的小学同学。

> 我是你的小学同学。

### Claim Analysis

**L00001 原始响应**

~~~text
{"text":"A and B were classmates in elementary school.","kind":"state","x":"A","others":["B"],"episodes":[]}
~~~

**规范化并通过校验的根对象**

~~~json
{
  "text": "A and B were classmates in elementary school.",
  "kind": "state",
  "x": "A",
  "others": [
    "B"
  ],
  "episodes": []
}
~~~

### 下一次实际请求

内联情境数组为空。按指定路径从 N0 调用一次 State Contextualization。这一步不是 ATOMIC 关系。结果仍为空，因此没有发送 HasSubEvent。

<details>
<summary>L00002 原始 system 输入</summary>

~~~text
Use the original claim, current state and upstream context as data. Give each episode text, x ("A", "B" or null) and others (list of distinct "A"/"B"). Roles must be in the text. A is the claimant; B is the addressee. Also give grounding, a short basis linking it to the source state, and condition. Propose zero to two concrete, relevant activity contexts for the source state. Use grounding=claim_conditioned and condition=null only for activity background directly supported assuming the source and the original claim hold. Any added assumption, including resolving uncertainty or moving beyond negative or reported content, needs grounding=conditional_hypothesis and one explicit minimal condition. Keep the original polarity, modality and roles. Do not convert hypothetical events into observations or fabricate private details. Describe a concrete type of activity, not the state in different words or a generic 'took part in an activity'. Return no candidates if weakly supported. Return a JSON object with a candidates array, or {"candidates":[]}.
~~~

</details>

**原始 user 输入**

~~~text
Original claim: 我是你的小学同学。
Current node N0 (state, claim_asserted): A and B were classmates in elementary school.
~~~

**原始模型输出**

~~~text
{
  "candidates": []
}
~~~

### 最终语义图

| ID | 类型 | 文本 | X / Other | 深度 | 认识状态 | 额外条件 |
| --- | --- | --- | --- | ---: | --- | --- |
| N0 | state | A and B were classmates in elementary school. | A / B | 0 | claim_asserted | — |

图无边，未生成 Episode 或附加条件。N0 的合法 ATOMIC 关系为 Causes。本次焦点是 A、Other 是 B，但节点的 state 类型仍使 HasSubEvent 及 x/o 关系不可用。

### 候选语义审读

| 项目 | Schema | 程序接纳 | 关系正确性 | Claim 一致性 | 具体性 | 新增信息 |
| --- | --- | --- | --- | --- | --- | --- |
| Analysis 根 | 通过 | N0 | —（未扩展） | 忠实保留小学同学关系，A/B 身份正确 | 关系状态明确 | 无，重述 Claim |
| 内联和按需情境 | 两处空数组均通过 | 无候选 | 无可评估候选 | 无可评估候选 | 无 | 无 |

**Reasoning Space 可用性** 只有初始 State 可作输入锚点，未发现可交付的语义扩展。软件运行完成，探索目标未达到。

[请求及响应](experiments/v04_phase1_repair/real_pilot_protocol_evidence/co_explore_v04/CFQG_PILOT_001/seed_42/53feb9c2dfdb42f9b1257cd778ca2951/llm_calls.jsonl) · [Provider 记录](experiments/v04_phase1_repair/real_pilot_protocol_evidence/co_explore_v04/CFQG_PILOT_001/seed_42/53feb9c2dfdb42f9b1257cd778ca2951/provider_responses.jsonl) · [轨迹](experiments/v04_phase1_repair/real_pilot_protocol_evidence/co_explore_v04/CFQG_PILOT_001/seed_42/53feb9c2dfdb42f9b1257cd778ca2951/trace.jsonl) · [最终快照](experiments/v04_phase1_repair/real_pilot_protocol_evidence/co_explore_v04/CFQG_PILOT_001/seed_42/53feb9c2dfdb42f9b1257cd778ca2951/semantic_run.json)

## CFQG_PILOT_002 · 我之前买过一辆二手车。

> 我之前买过一辆二手车。

### Claim Analysis

**L00001 原始响应**

~~~text
```json
{
  "text": "A previously bought a used car.",
  "kind": "situation",
  "x": "A",
  "others": []
}
```
~~~

**规范化并通过校验的根对象**

~~~json
{
  "text": "A previously bought a used car.",
  "kind": "situation",
  "x": "A",
  "others": []
}
~~~

### 下一次实际请求

实际执行 N0 的 HasSubEvent，方向是购买过程（Head）指向可能的组成活动（Tail）。

<details>
<summary>L00002 原始 system 输入</summary>

~~~text
Generate concrete, context-relevant propositions for the specified ATOMIC relation in its indicated Head-to-Tail direction. Respect the specific activity and any branch assumptions. Generate possible associated events or states and keep them hypothetical. Do not claim that they happened. Do not make up private names, dates, amounts, or outcomes. Avoid restating the head and vague placeholders. The limit is a maximum; fewer candidates, including an empty array when uncertain, are valid. Return one JSON object with a candidates array. Each candidate has text (plain English), kind ("situation" for an event or "state"), x ("A", "B" or null) and others (list of distinct "A"/"B"). Roles must be in the text. A is the claimant; B is the addressee. Use the named Head subject if the relation requires one. Bind the subject in the Tail except for xNeed prerequisites with independent actors. Emotion, attribute, desire or intent use that subject as Tail X.
~~~

</details>

**原始 user 输入**

~~~text
Original claim: 我之前买过一辆二手车。
Current node N0 (situation, claim_asserted): A previously bought a used car.
Relation: HasSubEvent (Head → Tail)
Definition: 尾项描述头事件的可能组成活动
Guard: 要构成当前活动/持续性经历的可能内部活动，而非纯一般常识或值的细化；纯静态关系可能没有合格结果。
Generate up to 2 candidates with Tail kind: situation, state.
~~~

**原始模型输出**

~~~text
```json
{
  "candidates": [
    {
      "text": "A negotiated the price with the seller of the used car.",
      "kind": "situation",
      "x": "A",
      "others": ["B"]
    },
    {
      "text": "A inspected the condition of the used car before purchasing it.",
      "kind": "situation",
      "x": "A",
      "others": []
    }
  ]
}
```
~~~

### 最终语义图

| ID | 类型 | 文本 | X / Other | 深度 | 认识状态 | 额外条件 |
| --- | --- | --- | --- | ---: | --- | --- |
| N0 | situation | A previously bought a used car. | A / — | 0 | claim_asserted | — |
| N1 | situation | A inspected the condition of the used car before purchasing it. | A / — | 1 | hypothetical | — |

唯一图边 E1 为 N0 → HasSubEvent → N1。没有情境边、额外条件或 FGD 槽位。两个 Situation 都以 A 为焦点且 Other 为空，常规事件关系和相应 x 关系可用，依赖 Other 的 o 关系不可用。

### 候选语义审读

| 项目 | Schema | 程序接纳 | 关系正确性 | Claim 一致性 | 具体性 | 新增信息 |
| --- | --- | --- | --- | --- | --- | --- |
| Analysis 根 | 通过 | N0 | —（初始节点） | 保留过去买过二手车 | 交易事件明确 | 无，重述 Claim |
| 候选 0 · A 与卖方议价 | 单项失败 | 拒绝。文本未出现 B，不能把泛称卖家绑定到 B | 议价符合广义购车流程 | 可作为假设，原 Claim 不承诺议价或 B 参与 | 具体交易活动，无价格 | 提出谈价环节，未入图 |
| 候选 1 · A 在购买前验车 | 通过 | N1 / E1 | 将 Head 读作整个购车流程时合理。按成交这一瞬时事件理解时，更像较早事件 | 原 Claim 未验证是否验车，保留 hypothetical 正确 | 明确检查对象和时序，未提供具体检查项目 | 增加验车这个购前步骤及车况接触机会 |

候选 0 的原始校验错误为 `Value error, role binding is absent from node text`。**Reasoning Space 可用性** 验车可以作为带假设的语义线索，用来探索买家可能接触的车况信息。现有结果不足以断言真实验车或给出具体车况。

[请求及响应](experiments/v04_phase1_repair/real_pilot_protocol_evidence/co_explore_v04/CFQG_PILOT_002/seed_42/66419f3b1c114e80b81449bd81307a82/llm_calls.jsonl) · [Provider 记录](experiments/v04_phase1_repair/real_pilot_protocol_evidence/co_explore_v04/CFQG_PILOT_002/seed_42/66419f3b1c114e80b81449bd81307a82/provider_responses.jsonl) · [轨迹](experiments/v04_phase1_repair/real_pilot_protocol_evidence/co_explore_v04/CFQG_PILOT_002/seed_42/66419f3b1c114e80b81449bd81307a82/trace.jsonl) · [最终快照](experiments/v04_phase1_repair/real_pilot_protocol_evidence/co_explore_v04/CFQG_PILOT_002/seed_42/66419f3b1c114e80b81449bd81307a82/semantic_run.json)

## 结论

这次真实试跑的新增、可接纳语义只有二手车样本的一条验车假设。小学同学样本恢复了可用的根对象，但两次机会均未给出具体活动。Schema 通过、图接纳和人工认为有用分别计入报告，四次成功响应不等同于四次语义发现。

[实际预算与固定路径](experiments/v04_phase1_repair/real_pilot_protocol_evidence/pilot_settings.json) · [逐 Claim 运行结果](experiments/v04_phase1_repair/real_pilot_protocol_evidence/pilot_outcomes.json)
