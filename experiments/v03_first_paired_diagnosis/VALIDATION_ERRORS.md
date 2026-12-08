# 原始校验失败索引

每个条目提供实际事件序号及完整错误文本。显式调用号来自原始事件。推定调用号取同推理步内、对应阶段最近的模型请求。没有调用号的本地事件仍完整保留。
使用 sample、method、call_id 三字段在 [model_outputs.jsonl](model_outputs.jsonl) 中定位原始 response。该文件保留全部 151 次请求。空字符串表示日志未捕获正文。response_sha256 针对已存的 UTF-8 原文。
同一次输出可先通过 JSON/schema 然后个别对象被拒绝，因而这里的事件数量和请求账本的失败计数是不同口径。

## MSC · Co-Explore

[结构化运行记录](runs/msc/co_explore_v03.json) · [事件流](traces/msc__co_explore_v03.jsonl)

### 事件 8 · 步 1 · reasoning · L00002

call_link=preceding_call_in_same_step · local_id=P1

```text
FGD does not accept relation or scope
```

### 事件 9 · 步 1 · reasoning · L00002

call_link=preceding_call_in_same_step · local_id=P2

```text
FGD does not accept relation or scope
```

### 事件 51 · 步 4 · reasoning · L00008

call_link=recorded_call_id · status=invalid · retry=True

```text
Expecting value: line 1 column 1 (char 0)
```

### 事件 54 · 步 4 · reasoning · L00009

call_link=recorded_call_id · status=invalid · retry=False

```text
1 validation error for ReasoningResult
continuations.0.explanation
  String should have at most 300 characters [type=string_too_long, input_value='The delivered slots S4 a...structural information.', input_type=str]
    For further information visit https://errors.pydantic.dev/2.12/v/string_too_long
```

### 事件 55 · 步 4 · reasoning · L00009

call_link=preceding_call_in_same_step · delivery=D4

```text
reasoning_invalid
```

### 事件 68 · 步 5 · reasoning · L00011

call_link=recorded_call_id · status=invalid · retry=True

```text
1 validation error for ReasoningResult
direct_targets.0.knowledge_basis
  String should have at most 300 characters [type=string_too_long, input_value='The claim specifies a vi...e the animals are kept.', input_type=str]
    For further information visit https://errors.pydantic.dev/2.12/v/string_too_long
```

### 事件 71 · 步 5 · reasoning · L00012

call_link=preceding_call_in_same_step · request=['N0', 1]

```text
stale or unsolicited decision
```

### 事件 92 · 步 6 · expand · L00015

call_link=preceding_call_in_same_step · action_id=A6

```text
relation has no distinguished subject
```

### 事件 93 · 步 6 · expand · L00015

call_link=preceding_call_in_same_step · action_id=A6

```text
relation has no distinguished subject
```

### 事件 94 · 步 6 · expand · L00015

call_link=preceding_call_in_same_step · action_id=A6

```text
relation has no distinguished subject
```

### 事件 100 · 步 7 · reasoning · L00016

call_link=preceding_call_in_same_step

```text
discover proposals on a continuation-only delivery
```

### 事件 144 · 步 10 · generation · L00023

call_link=recorded_call_id · status=invalid · retry=True

```text
2 validation errors for Generation
rejected.1.reason
  String should have at most 300 characters [type=string_too_long, input_value="The claim 'visit... your...identical to the claim.", input_type=str]
    For further information visit https://errors.pydantic.dev/2.12/v/string_too_long
rejected.3.reason
  String should have at most 300 characters [type=string_too_long, input_value="Redundant with T3, T6, T...he others as redundant.", input_type=str]
    For further information visit https://errors.pydantic.dev/2.12/v/string_too_long
```

### 事件 147 · 步 10 · generation · L00024

call_link=recorded_call_id · status=invalid · retry=False

```text
2 validation errors for Generation
rejected.0.reason
  String should have at most 300 characters [type=string_too_long, input_value="The claim 'You invited m...t of the claim's truth.", input_type=str]
    For further information visit https://errors.pydantic.dev/2.12/v/string_too_long
rejected.1.reason
  String should have at most 300 characters [type=string_too_long, input_value="The claim implies the vi...of the claim's context.", input_type=str]
    For further information visit https://errors.pydantic.dev/2.12/v/string_too_long
```

## MSC · Direct LLM

[结构化运行记录](runs/msc/direct_llm.json) · [事件流](traces/msc__direct_llm.jsonl)

### 事件 15 · 步 1 · generation · L00003

call_link=recorded_call_id · status=invalid · retry=True

```text
3 validation errors for Generation
rejected.0.reason
  String should have at most 300 characters [type=string_too_long, input_value="The target requires B to...h wall of the roleplay.", input_type=str]
    For further information visit https://errors.pydantic.dev/2.12/v/string_too_long
rejected.1.reason
  String should have at most 300 characters [type=string_too_long, input_value="The target relies on B n...r alternative scenario.", input_type=str]
    For further information visit https://errors.pydantic.dev/2.12/v/string_too_long
rejected.2.reason
  String should have at most 300 characters [type=string_too_long, input_value="The target suggests the ...e to the claim's truth.", input_type=str]
    For further information visit https://errors.pydantic.dev/2.12/v/string_too_long
```

### 事件 18 · 步 1 · generation · L00004

call_link=recorded_call_id · status=invalid · retry=False

```text
3 validation errors for Generation
rejected.0.reason
  String should have at most 300 characters [type=string_too_long, input_value="The target requires B to...onfirmed private value.", input_type=str]
    For further information visit https://errors.pydantic.dev/2.12/v/string_too_long
rejected.1.reason
  String should have at most 300 characters [type=string_too_long, input_value="The target assumes B doe...-assumed false premise.", input_type=str]
    For further information visit https://errors.pydantic.dev/2.12/v/string_too_long
rejected.2.reason
  String should have at most 300 characters [type=string_too_long, input_value='The target assumes the i...-assumed false premise.', input_type=str]
    For further information visit https://errors.pydantic.dev/2.12/v/string_too_long
```

## MSC · Reasoning Direct

[结构化运行记录](runs/msc/reasoning_direct.json) · [事件流](traces/msc__reasoning_direct.jsonl)

### 事件 10 · 步 1 · target · L00002

call_link=preceding_call_in_same_step

```text
condition requires visible source references
```

### 事件 11 · 步 1 · target · L00002

call_link=preceding_call_in_same_step

```text
condition requires visible source references
```

### 事件 29 · 步 3 · target · L00004

call_link=preceding_call_in_same_step

```text
condition requires visible source references
```

### 事件 68 · 步 7 · reasoning_direct · L00008

call_link=recorded_call_id · status=invalid · retry=True

```text
1 validation error for DirectResult
observations.0.refs
  List should have at most 4 items after validation, not 5 [type=too_long, input_value=['T27', 'T26', 'T25', 'T24', 'T23'], input_type=list]
    For further information visit https://errors.pydantic.dev/2.12/v/too_long
```

## MSC · Open Semantic Search

[结构化运行记录](runs/msc/open_semantic_search.json) · [事件流](traces/msc__open_semantic_search.jsonl)

### 事件 24 · 步 2 · target · L00004

call_link=preceding_call_in_same_step

```text
search support must cite actual delivered evidence also referenced by the target
```

### 事件 30 · 步 2 · expand · L00005

call_link=preceding_call_in_same_step · action_id=A2

```text
unknown entity binding
```

### 事件 36 · 步 3 · semantic_search · L00006

call_link=recorded_call_id · status=invalid · retry=True

```text
Expecting value: line 1 column 1 (char 0)
```

### 事件 39 · 步 3 · semantic_search · L00007

call_link=recorded_call_id · status=invalid · retry=False

```text
1 validation error for DirectResult
observations.0.explanation
  String should have at most 300 characters [type=string_too_long, input_value='N4 and N5 are marked as ...l or planning scenario.', input_type=str]
    For further information visit https://errors.pydantic.dev/2.12/v/string_too_long
```

### 事件 40 · 步 3 · semantic_search · L00007

call_link=preceding_call_in_same_step · delivery=D3

```text
reasoning_invalid
```

### 事件 61 · 步 4 · expand · L00010

call_link=preceding_call_in_same_step · action_id=A4

```text
relation subject must be Head X
```

### 事件 62 · 步 4 · expand · L00010

call_link=preceding_call_in_same_step · action_id=A4

```text
relation subject must be Head X
```

### 事件 63 · 步 4 · expand · L00010

call_link=preceding_call_in_same_step · action_id=A4

```text
relation subject must be Head X
```

### 事件 69 · 步 5 · target · L00011

call_link=preceding_call_in_same_step

```text
search support must cite actual delivered evidence also referenced by the target
```

### 事件 70 · 步 5 · target · L00011

call_link=preceding_call_in_same_step

```text
search support must cite actual delivered evidence also referenced by the target
```

### 事件 76 · 步 5 · expand · L00012

call_link=preceding_call_in_same_step · action_id=A5

```text
relation has no distinguished subject
```

### 事件 77 · 步 5 · expand · L00012

call_link=preceding_call_in_same_step · action_id=A5

```text
relation has no distinguished subject
```

### 事件 78 · 步 5 · expand · L00012

call_link=preceding_call_in_same_step · action_id=A5

```text
relation has no distinguished subject
```

### 事件 97 · 步 7 · target · L00015

call_link=preceding_call_in_same_step

```text
search support must cite actual delivered evidence also referenced by the target
```

### 事件 98 · 步 7 · target · L00015

call_link=preceding_call_in_same_step

```text
search support must cite actual delivered evidence also referenced by the target
```

### 事件 99 · 步 7 · target · L00015

call_link=preceding_call_in_same_step

```text
search support must cite actual delivered evidence also referenced by the target
```

### 事件 105 · 步 7 · expand · L00016

call_link=preceding_call_in_same_step · action_id=A7

```text
relation has no distinguished subject
```

### 事件 106 · 步 7 · expand · L00016

call_link=preceding_call_in_same_step · action_id=A7

```text
relation has no distinguished subject
```

### 事件 107 · 步 7 · expand · L00016

call_link=preceding_call_in_same_step · action_id=A7

```text
relation has no distinguished subject
```

### 事件 124 · 步 9 · semantic_search · L00019

call_link=recorded_call_id · status=invalid · retry=True

```text
1 validation error for DirectResult
observations.0.explanation
  String should have at most 300 characters [type=string_too_long, input_value="N11 is marked as 'hypoth...hysical access modeled.", input_type=str]
    For further information visit https://errors.pydantic.dev/2.12/v/string_too_long
```

### 事件 127 · 步 9 · target · L00020

call_link=preceding_call_in_same_step

```text
search support must cite actual delivered evidence also referenced by the target
```

### 事件 138 · 步 10 · target · L00022

call_link=preceding_call_in_same_step

```text
search support must cite actual delivered evidence also referenced by the target
```

### 事件 139 · 步 10 · target · L00022

call_link=preceding_call_in_same_step

```text
search support must cite actual delivered evidence also referenced by the target
```

### 事件 142 · 步 10 · target · L00022

call_link=preceding_call_in_same_step

```text
search support must cite actual delivered evidence also referenced by the target
```

### 事件 148 · 步 10 · expand · L00023

call_link=preceding_call_in_same_step · action_id=A10

```text
ATOMIC roles must reference declared participants of this node
```

### 事件 149 · 步 10 · expand · L00023

call_link=preceding_call_in_same_step · action_id=A10

```text
relation subject must be a Head Other
```

### 事件 150 · 步 10 · expand · L00023

call_link=preceding_call_in_same_step · action_id=A10

```text
ATOMIC roles must reference declared participants of this node
```

### 事件 163 · 步 11 · generation · L00025

call_link=recorded_call_id · status=invalid · retry=True

```text
2 validation errors for Generation
rejected.0.reason
  String should have at most 300 characters [type=string_too_long, input_value="Domain-generated mode re... B's current inventory.", input_type=str]
    For further information visit https://errors.pydantic.dev/2.12/v/string_too_long
rejected.2.reason
  String should have at most 300 characters [type=string_too_long, input_value="The target concerns the ...the details (T1) first.", input_type=str]
    For further information visit https://errors.pydantic.dev/2.12/v/string_too_long
```

### 事件 166 · 步 11 · generation · L00026

call_link=recorded_call_id · status=invalid · retry=False

```text
2 validation errors for Generation
rejected.0.reason
  String should have at most 300 characters [type=string_too_long, input_value="Domain-generated mode re... B's current inventory.", input_type=str]
    For further information visit https://errors.pydantic.dev/2.12/v/string_too_long
rejected.2.reason
  String should have at most 300 characters [type=string_too_long, input_value="The target concerns the ...the details (T1) first.", input_type=str]
    For further information visit https://errors.pydantic.dev/2.12/v/string_too_long
```

## MSC · Strong Search Agent

[结构化运行记录](runs/msc/strong_search_agent.json) · [事件流](traces/msc__strong_search_agent.jsonl)

### 事件 8 · 步 1 · agent · L00002

call_link=recorded_call_id · status=invalid · retry=True

```text
Expecting value: line 1 column 1 (char 0)
```

### 事件 17 · 步 1 · expand · L00004

call_link=preceding_call_in_same_step · action_id=A1

```text
unknown entity binding
```

### 事件 18 · 步 1 · expand · L00004

call_link=preceding_call_in_same_step · action_id=A1

```text
unknown entity binding
```

### 事件 29 · 步 2 · generation · L00006

call_link=recorded_call_id · status=invalid · retry=True

```text
2 validation errors for Generation
rejected.0.reason
  String should have at most 300 characters [type=string_too_long, input_value="The target requires B to... scoped reference rule.", input_type=str]
    For further information visit https://errors.pydantic.dev/2.12/v/string_too_long
rejected.1.reason
  String should have at most 300 characters [type=string_too_long, input_value="The target proposes an a...verified private facts.", input_type=str]
    For further information visit https://errors.pydantic.dev/2.12/v/string_too_long
```

### 事件 32 · 步 2 · generation · L00007

call_link=recorded_call_id · status=invalid · retry=False

```text
2 validation errors for Generation
rejected.0.reason
  String should have at most 300 characters [type=string_too_long, input_value="The target requires B to...rification of B's mind.", input_type=str]
    For further information visit https://errors.pydantic.dev/2.12/v/string_too_long
rejected.1.reason
  String should have at most 300 characters [type=string_too_long, input_value="The target proposes an a...onfirmable false value.", input_type=str]
    For further information visit https://errors.pydantic.dev/2.12/v/string_too_long
```

## ROCStories · Co-Explore

[结构化运行记录](runs/rocstories/co_explore_v03.json) · [事件流](traces/rocstories__co_explore_v03.jsonl)

### 事件 56 · 步 5 · reasoning · L00010

call_link=preceding_call_in_same_step · request=['P1', 1]

```text
stale or unsolicited decision
```

### 事件 75 · 步 6 · fgd · L00013

call_link=preceding_call_in_same_step · action_id=A6

```text
unknown slot binding
```

### 事件 105 · 步 9 · reasoning · L00018

call_link=recorded_call_id · status=invalid · retry=True

```text
1 validation error for ReasoningResult
continuations.0.explanation
  String should have at most 300 characters [type=string_too_long, input_value="The delivered fragment p...quences is established.", input_type=str]
    For further information visit https://errors.pydantic.dev/2.12/v/string_too_long
```

### 事件 122 · 步 10 · reasoning · L00021

call_link=preceding_call_in_same_step · request=['P1', 1]

```text
stale or unsolicited decision
```

### 事件 141 · 步 11 · expansion · L00024

call_link=recorded_call_id · status=invalid · retry=True

```text
Expecting value: line 1 column 1 (char 0)
```

### 事件 161 · 步 13 · reasoning · L00028

call_link=preceding_call_in_same_step · request=['P1', 1]

```text
stale or unsolicited decision
```

## ROCStories · Direct LLM

[结构化运行记录](runs/rocstories/direct_llm.json) · [事件流](traces/rocstories__direct_llm.jsonl)

### 事件 3 · 步 0 · analysis · L00001

call_link=preceding_call_in_same_step

```text
supported claim lacks a commitment
```

## ROCStories · Reasoning Direct

[结构化运行记录](runs/rocstories/reasoning_direct.json) · [事件流](traces/rocstories__reasoning_direct.jsonl)

### 事件 20 · 步 2 · generation · L00004

call_link=preceding_call_in_same_step · target_id=T1

```text
invalid private template or truth metadata
```

## ROCStories · Open Semantic Search

[结构化运行记录](runs/rocstories/open_semantic_search.json) · [事件流](traces/rocstories__open_semantic_search.jsonl)

### 事件 33 · 步 3 · semantic_search · L00006

call_link=recorded_call_id · status=invalid · retry=True

```text
1 validation error for DirectResult
observations.0.explanation
  String should have at most 300 characters [type=string_too_long, input_value="The delivered nodes N4, ...r the general state N2.", input_type=str]
    For further information visit https://errors.pydantic.dev/2.12/v/string_too_long
```

### 事件 37 · 步 3 · target · L00007

call_link=preceding_call_in_same_step

```text
search support must cite actual delivered evidence also referenced by the target
```

### 事件 43 · 步 3 · expansion · L00008

call_link=recorded_call_id · status=error · retry=True

```text
LLMError: API returned no text content
```

### 事件 62 · 步 5 · target · L00012

call_link=preceding_call_in_same_step

```text
search support must cite actual delivered evidence also referenced by the target
```

### 事件 68 · 步 5 · expansion · L00013

call_link=recorded_call_id · status=invalid · retry=True

```text
Expecting value: line 1 column 1 (char 0)
```

### 事件 98 · 步 8 · target · L00019

call_link=preceding_call_in_same_step

```text
search support must cite actual delivered evidence also referenced by the target
```

### 事件 109 · 步 9 · semantic_search · L00021

call_link=recorded_call_id · status=invalid · retry=True

```text
Expecting value: line 1 column 1 (char 0)
```

### 事件 134 · 步 11 · semantic_search · L00026

call_link=recorded_call_id · status=invalid · retry=True

```text
Expecting value: line 1 column 1 (char 0)
```

### 事件 137 · 步 11 · target · L00027

call_link=preceding_call_in_same_step

```text
search support must cite actual delivered evidence also referenced by the target
```

### 事件 148 · 步 12 · target · L00029

call_link=preceding_call_in_same_step

```text
search support must cite actual delivered evidence also referenced by the target
```

### 事件 153 · 步 12 · generation · L00030

call_link=preceding_call_in_same_step · target_id=T1

```text
invalid private template or truth metadata
```

### 事件 154 · 步 12 · generation · L00030

call_link=preceding_call_in_same_step · target_id=T2

```text
invalid private template or truth metadata
```

## ROCStories · Strong Search Agent

[结构化运行记录](runs/rocstories/strong_search_agent.json) · [事件流](traces/rocstories__strong_search_agent.jsonl)

### 事件 22 · 步 2 · agent · L00004

call_link=preceding_call_in_same_step

```text
FGD does not accept relation or scope
```

### 事件 29 · 步 3 · agent · L00005

call_link=preceding_call_in_same_step

```text
action exhausted
```

### 事件 33 · 步 4 · agent · L00006

call_link=recorded_call_id · status=invalid · retry=True

```text
1 validation error for AgentResult
memory
  String should have at most 300 characters [type=string_too_long, input_value='Claim: Headphones only w...further actions needed.', input_type=str]
    For further information visit https://errors.pydantic.dev/2.12/v/string_too_long
```

### 事件 39 · 步 4 · agent · L00007

call_link=preceding_call_in_same_step

```text
action exhausted
```

### 事件 46 · 步 5 · agent · L00008

call_link=preceding_call_in_same_step

```text
action exhausted
```

### 事件 53 · 步 6 · agent · L00009

call_link=preceding_call_in_same_step

```text
action exhausted
```

### 事件 57 · 步 7 · agent · L00010

call_link=recorded_call_id · status=invalid · retry=True

```text
Expecting value: line 1 column 1 (char 0)
```

### 事件 63 · 步 7 · agent · L00011

call_link=preceding_call_in_same_step

```text
action exhausted
```

### 事件 70 · 步 8 · agent · L00012

call_link=preceding_call_in_same_step

```text
action exhausted
```

### 事件 74 · 步 9 · agent · L00013

call_link=recorded_call_id · status=invalid · retry=True

```text
1 validation error for AgentResult
memory
  String should have at most 300 characters [type=string_too_long, input_value='Claim: Headphones only w...r deeper decomposition.', input_type=str]
    For further information visit https://errors.pydantic.dev/2.12/v/string_too_long
```

### 事件 77 · 步 9 · agent · L00014

call_link=recorded_call_id · status=invalid · retry=False

```text
1 validation error for AgentResult
memory
  String should have at most 300 characters [type=string_too_long, input_value='Claim: Headphones only w...his simple state claim.', input_type=str]
    For further information visit https://errors.pydantic.dev/2.12/v/string_too_long
```

### 事件 78 · 步 9 · agent · L00014

call_link=preceding_call_in_same_step · delivery=D9

```text
reasoning_invalid
```

### 事件 83 · 步 9 · generation · L00015

call_link=recorded_call_id · status=invalid · retry=True

```text
4 validation errors for Generation
rejected.0.reason
  String should have at most 300 characters [type=string_too_long, input_value="The target requires a pr...-existing private fact.", input_type=str]
    For further information visit https://errors.pydantic.dev/2.12/v/string_too_long
rejected.1.reason
  String should have at most 300 characters [type=string_too_long, input_value="Similar to T1, this targ...for this type of claim.", input_type=str]
    For further information visit https://errors.pydantic.dev/2.12/v/string_too_long
rejected.2.reason
  String should have at most 300 characters [type=string_too_long, input_value="This target is redundant...lenge moot or circular.", input_type=str]
    For further information visit https://errors.pydantic.dev/2.12/v/string_too_long
rejected.3.reason
  String should have at most 300 characters [type=string_too_long, input_value="This target uses 'domain...B would plausibly hold.", input_type=str]
    For further information visit https://errors.pydantic.dev/2.12/v/string_too_long
```

### 事件 86 · 步 9 · generation · L00016

call_link=recorded_call_id · status=invalid · retry=False

```text
4 validation errors for Generation
rejected.0.reason
  String should have at most 300 characters [type=string_too_long, input_value="The target requires a pr...ependently of the test.", input_type=str]
    For further information visit https://errors.pydantic.dev/2.12/v/string_too_long
rejected.1.reason
  String should have at most 300 characters [type=string_too_long, input_value="Similar to T1, this targ...like a guess or a test.", input_type=str]
    For further information visit https://errors.pydantic.dev/2.12/v/string_too_long
rejected.2.reason
  String should have at most 300 characters [type=string_too_long, input_value="This target is redundant...a current device state.", input_type=str]
    For further information visit https://errors.pydantic.dev/2.12/v/string_too_long
rejected.3.reason
  String should have at most 300 characters [type=string_too_long, input_value="This target is marked as...using a reference rule.", input_type=str]
    For further information visit https://errors.pydantic.dev/2.12/v/string_too_long
```
