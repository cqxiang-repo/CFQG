# Co-Explore 逐轮轨迹

Round 0 包含初始化与首次 Reasoning。每个语义轮从 action_selected 到下一次 Action 或 Generation 输入前，费用含本轮推理、重放和重试。Frontier 数值分别记录程序判为可用与按预算可负担的候选数。

## CFQG_PILOT_001

[完整请求与答复](requests/CFQG_PILOT_001__co_explore_v03.jsonl) · [事件](traces/CFQG_PILOT_001__co_explore_v03.jsonl) · [语义图与路径快照](records/CFQG_PILOT_001__co_explore_v03.json)

| Round | Action | Semantic Result | Path Update | New Target | Duplicate | Token |
| --- | --- | --- | --- | --- | --- | --- |
| 0 | 初始化 + 直接发现 | — · — | — | — | — | 2,924 |
| 1 | A1 open expand(N0, Causes) | ok · N1、N2、N3、E1、E2、E3 | — | — | — | 5,850 |
| 2 | A2 open expand(N2, Causes) | ok · N4、N5、N6、E4、E5、E6 | — | — | — | 6,380 |
| 3 | A3 open expand(N1, isBefore) | invalid · — | — | — | — | 4,108 |
| 4 | A4 open expand(N5, HasSubEvent) | invalid · — | — | — | — | 3,209 |
| 5 | A5 open expand(N5, xWant) | ok · N7、N8、N9、E7、E8、E9 | — | — | — | 5,806 |
| 6 | A6 open fgd(N8, —) | ok · S1、S2 | P1 proposed | T1 | — | 2,907 |
| 7 | A7 guided fgd(N0, —) | ok · S3、S4、S5 | P1 invalid_or_missing_decision、P2 proposed、P2 no_match | — | — | 6,765 |
| 8 | A8 open expand(N1, HinderedBy) | invalid · — | — | — | — | 4,701 |
| 9 | A9 open fgd(N2, —) | ok · S6、S7、S8、S9、S10 | — | — | — | 4,210 |

### Frontier

| Reasoning 步 | 可用 Guided/Open | 可负担当时 Guided/Open | 活跃请求 | 无 Guided 原因 |
| --- | --- | --- | --- | --- |
| 1 | 0/2 | 0/2 | 0 | no_active_requests |
| 2 | 0/21 | 0/21 | 0 | no_active_requests |
| 3 | 0/37 | 0/37 | 0 | no_active_requests |
| 4 | 0/37 | 0/37 | 0 | no_active_requests |
| 5 | 0/37 | 0/37 | 0 | no_active_requests |
| 6 | 0/39 | 0/39 | 0 | no_active_requests |
| 7 | 1/37 | 1/37 | 1 | — |
| 9 | 0/37 | 0/37 | 0 | no_active_requests |
| 10 | 0/37 | 0/6 | 0 | no_active_requests |
| 11 | 0/36 | 0/0 | 0 | no_active_requests |

两个可负担 Frontier 同时非空 1 轮。

- **P1** suspended / invalid_or_missing_decision。缺口 Specific school name, year, or class details that would allow verification.。预期 Identification of specific verifiable details (school, year) that B can confirm or deny.。
  A 真实经历的获取 A can provide specific details about the school, year, or class.。A 的替代来源 A cannot provide accurate specific details if the relationship is false.。B 的核验 暂缺。
- **P2** suspended / no_match。缺口 The specific name of the elementary school and the academic year of attendance.。预期 A provides a specific school name and year, which B can verify against their own memory or records.。
  A 真实经历的获取 A can recall and state the specific school name and the academic year they attended together.。A 的替代来源 A cannot provide a specific school name or year that matches B's records if the relationship is false.。B 的核验 暂缺。

### Round 0 初始

- 错误事件 9 · target · verification scope cites unknown entities
- 错误事件 10 · reasoning · FGD does not accept relation or scope

### Round 1 A1

Action 规格 · {"actor_scope": [], "node_id": "N0", "object_scope": [], "operator": "expand", "relation": "Causes"} · 请求 —

- **N1** A claims to be B's elementary school classmate, causing B to verify the claim.
- **N2** A claims to be B's elementary school classmate, causing B to recall memories of elementary school.
- **N3** A claims to be B's elementary school classmate, causing B to feel surprised.
- **E1** N0 → Causes → N1 · 主体 —
- **E2** N0 → Causes → N2 · 主体 —
- **E3** N0 → Causes → N3 · 主体 —

- 错误事件 23 · reasoning · 1 validation error for ReasoningResult
- 错误事件 26 · target · verification scope cites unknown entities
- 错误事件 27 · reasoning · FGD does not accept relation or scope

### Round 2 A2

Action 规格 · {"actor_scope": [], "node_id": "N2", "object_scope": [], "operator": "expand", "relation": "Causes"} · 请求 —

- **N4** B feels a sense of nostalgia for their elementary school days.
- **N5** B begins to search for information about their former elementary school classmates.
- **N6** B becomes uncertain about the authenticity of A's claim.
- **E4** N2 → Causes → N4 · 主体 —
- **E5** N2 → Causes → N5 · 主体 —
- **E6** N2 → Causes → N6 · 主体 —

- 错误事件 41 · reasoning · 1 validation error for ReasoningResult
- 错误事件 44 · target · search support must cite actual delivered evidence also referenced by the target
- 错误事件 45 · reasoning · FGD does not accept relation or scope

### Round 3 A3

Action 规格 · {"actor_scope": [], "node_id": "N1", "object_scope": [], "operator": "expand", "relation": "isBefore"} · 请求 —

- 错误事件 53 · expansion · LLMError: API returned no text content
- 错误事件 56 · expand · ATOMIC Other requires an explicit X to contrast with
- 错误事件 57 · expand · ATOMIC Other requires an explicit X to contrast with
- 错误事件 58 · expand · ATOMIC Other requires an explicit X to contrast with
- 错误事件 64 · reasoning · discover proposals on a continuation-only delivery

### Round 4 A4

Action 规格 · {"actor_scope": [], "node_id": "N5", "object_scope": [], "operator": "expand", "relation": "HasSubEvent"} · 请求 —

- 错误事件 73 · expand · relation has no distinguished subject
- 错误事件 74 · expand · relation has no distinguished subject
- 错误事件 75 · expand · relation has no distinguished subject
- 错误事件 81 · reasoning · discover proposals on a continuation-only delivery

### Round 5 A5

Action 规格 · {"actor_scope": [], "node_id": "N5", "object_scope": [], "operator": "expand", "relation": "xWant"} · 请求 —

- **N7** B wants to verify the identity of the person claiming to be their classmate.
- **N8** B wants to find contact information for their former elementary school classmates.
- **N9** B wants to confirm the specific elementary school they attended together.
- **E7** N5 → xWant → N7 · 主体 B
- **E8** N5 → xWant → N8 · 主体 B
- **E9** N5 → xWant → N9 · 主体 B

- 错误事件 94 · reasoning · 1 validation error for ReasoningResult
- 错误事件 97 · target · search support must cite actual delivered evidence also referenced by the target

### Round 6 A6

Action 规格 · {"actor_scope": [], "node_id": "N8", "object_scope": [], "operator": "fgd", "relation": null} · 请求 —

- **S1** The individual who desires the outcome
- **S2** The specific information or entity sought

- 路径事件 111 · {"action": {"actor_scope": [], "node_id": "N0", "object_scope": [], "operator": "fgd", "relation": null}, "path_id": "P1", "path_version": 1}
- target_added **T1** A and B attended the same elementary school during the same academic year. · search_support []

### Round 7 A7

Action 规格 · {"actor_scope": [], "node_id": "N0", "object_scope": [], "operator": "fgd", "relation": null} · 请求 P1@1

- **S3** The person making the claim of being a classmate.
- **S4** The person to whom the claim of being a classmate is directed.
- **S5** The specific social relationship or status being asserted (elementary school classmate).

- 路径事件 125 · {"condition_ids": ["C2"], "from_version": 1, "path_id": "P1", "reason": "invalid_or_missing_decision", "status": "suspended", "version": 2}
- 路径事件 126 · {"action": {"actor_scope": [], "node_id": "N0", "object_scope": [], "operator": "expand", "relation": "Causes"}, "path_id": "P2", "path_version": 1}
- 路径事件 137 · {"condition_ids": [], "explanation": "The delivery D9 is a final fragment that does not provide the specific school name or year required to close the gap in P2. The claim remains unverified.", "from_version": 1, "path_id": "P2", "reason": "no_match", "status": "suspended", "version": 2}
- 错误事件 124 · reasoning · invalid bind/complete fields
- 错误事件 133 · reasoning · 1 validation error for ReasoningResult

### Round 8 A8

Action 规格 · {"actor_scope": [], "node_id": "N1", "object_scope": [], "operator": "expand", "relation": "HinderedBy"} · 请求 —

- 错误事件 145 · expand · relation has no distinguished subject
- 错误事件 146 · expand · relation has no distinguished subject
- 错误事件 147 · expand · relation has no distinguished subject
- 错误事件 153 · reasoning · 1 validation error for ReasoningResult
- 错误事件 156 · reasoning · stale or unsolicited decision

### Round 9 A9

Action 规格 · {"actor_scope": [], "node_id": "N2", "object_scope": [], "operator": "fgd", "relation": null} · 请求 —

- **S6** The person making the claim of being a classmate
- **S7** The person to whom the claim is addressed and who is the target of the classmate relationship
- **S8** The specific type of social relationship asserted (elementary school classmate)
- **S9** The epistemic status of the claim (asserted by A)
- **S10** The causal effect on the verifier (recalling memories)

- 错误事件 169 · reasoning · 2 validation errors for ReasoningResult
- 错误事件 172 · reasoning · 5 validation errors for ReasoningResult
- 错误事件 173 · reasoning · reasoning_invalid

## CFQG_PILOT_002

[完整请求与答复](requests/CFQG_PILOT_002__co_explore_v03.jsonl) · [事件](traces/CFQG_PILOT_002__co_explore_v03.jsonl) · [语义图与路径快照](records/CFQG_PILOT_002__co_explore_v03.json)

| Round | Action | Semantic Result | Path Update | New Target | Duplicate | Token |
| --- | --- | --- | --- | --- | --- | --- |
| 0 | 初始化 + 直接发现 | — · — | — | T1 | — | 4,857 |
| 1 | A1 open expand(N0, Causes) | ok · N1、N2、E1、E2 | — | — | — | 5,908 |
| 2 | A2 open expand(N2, isBefore) | ok · N3、N4、N5、E3、E4、E5 | P1 proposed、P2 proposed | — | — | 3,768 |
| 3 | A3 guided fgd(N2, —) | ok · S1、S2 | P2 invalid_or_missing_decision、P3 proposed、P3 invalid_or_missing_decision | — | — | 9,436 |
| 4 | A4 guided fgd(N3, —) | ok · S3、S4 | P1 invalid_or_missing_decision | — | — | 5,133 |
| 5 | A5 open expand(N4, xEffect) | ok · N6、N7、N8、E6、E7、E8 | — | — | — | 3,646 |
| 6 | A6 open expand(N0, HasSubEvent) | ok · N9、N10、N11、E9、E10、E11 | — | — | — | 3,739 |
| 7 | A7 open expand(N1, Causes) | ok · N12、N13、N14、E12、E13、E14 | — | — | — | 5,693 |
| 8 | A8 open fgd(N11, —) | ok · S5、S6 | — | — | — | 4,367 |

### Frontier

| Reasoning 步 | 可用 Guided/Open | 可负担当时 Guided/Open | 活跃请求 | 无 Guided 原因 |
| --- | --- | --- | --- | --- |
| 1 | 0/13 | 0/13 | 0 | no_active_requests |
| 2 | 0/27 | 0/27 | 0 | no_active_requests |
| 3 | 2/63 | 2/63 | 2 | — |
| 5 | 1/63 | 1/63 | 1 | — |
| 6 | 0/63 | 0/63 | 0 | no_active_requests |
| 7 | 0/65 | 0/65 | 0 | no_active_requests |
| 8 | 0/103 | 0/103 | 0 | no_active_requests |
| 9 | 0/108 | 0/13 | 0 | no_active_requests |
| 10 | 0/107 | 0/0 | 0 | no_active_requests |

两个可负担 Frontier 同时非空 2 轮。

- **P1** suspended / invalid_or_missing_decision。缺口 The specific administrative document or record confirming the transfer of ownership.。预期 A slot for the official registration certificate or transfer form, which serves as objective proof of the transaction.。
  A 真实经历的获取 A would possess the physical or digital copy of the vehicle registration certificate showing their name as the owner.。A 的替代来源 A non-participant would have no access to this private document and could only infer ownership from public records if available.。B 的核验 B can request to see the registration certificate or check the vehicle's public registration status to verify the transfer.。
- **P2** suspended / invalid_or_missing_decision。缺口 The financial transaction record or payment receipt for the used car.。预期 A slot for a bank statement, transfer receipt, or cash payment record that evidences the monetary exchange.。
  A 真实经历的获取 A would have access to their own bank statements or the receipt provided by the seller at the time of payment.。A 的替代来源 A non-participant would not have access to A's private financial records and would rely on A's disclosure or third-party verification.。B 的核验 B can ask A to provide a redacted bank statement or payment receipt to confirm the financial transaction occurred.。
- **P3** suspended / invalid_or_missing_decision。缺口 The specific vehicle identification (VIN, model, or license plate) associated with the purchase.。预期 A slot for the vehicle's unique identifier or registration details that links the payment to a specific car.。
  A 真实经历的获取 A would have access to the vehicle registration certificate or the title deed showing their name as the owner.。A 的替代来源 A non-participant would not have access to A's private vehicle registration documents and would rely on A's disclosure or DMV records.。B 的核验 B can ask A to provide a copy of the vehicle title or registration to confirm the specific car was purchased.。

### Round 0 初始

- 错误事件 8 · reasoning · 1 validation error for ReasoningResult
- 错误事件 12 · reasoning · FGD does not accept relation or scope
- target_added **T1** A personally executed the act of buying a used car. · search_support []

### Round 1 A1

Action 规格 · {"actor_scope": [], "node_id": "N0", "object_scope": [], "operator": "expand", "relation": "Causes"} · 请求 —

- **N1** A obtained ownership of the used car.
- **N2** A paid money to the seller for the used car.
- **E1** N0 → Causes → N1 · 主体 —
- **E2** N0 → Causes → N2 · 主体 —

- 错误事件 25 · reasoning · 3 validation errors for ReasoningResult
- 错误事件 28 · reasoning · 3 validation errors for ReasoningResult
- 错误事件 29 · reasoning · reasoning_invalid

### Round 2 A2

Action 规格 · {"actor_scope": [], "node_id": "N2", "object_scope": [], "operator": "expand", "relation": "isBefore"} · 请求 —

- **N3** A 完成了二手车的过户登记手续。
- **N4** A 将二手车开回家中。
- **N5** A 为二手车购买了保险。
- **E3** N2 → isBefore → N3 · 主体 —
- **E4** N2 → isBefore → N4 · 主体 —
- **E5** N2 → isBefore → N5 · 主体 —

- 路径事件 42 · {"action": {"actor_scope": [], "node_id": "N3", "object_scope": [], "operator": "fgd", "relation": null}, "path_id": "P1", "path_version": 1}
- 路径事件 43 · {"action": {"actor_scope": [], "node_id": "N2", "object_scope": [], "operator": "fgd", "relation": null}, "path_id": "P2", "path_version": 1}

### Round 3 A3

Action 规格 · {"actor_scope": [], "node_id": "N2", "object_scope": [], "operator": "fgd", "relation": null} · 请求 P2@1

- **S1** The entity that provides payment for the transaction.
- **S2** The item or service for which payment is made.

- 路径事件 60 · {"condition_ids": [], "from_version": 1, "path_id": "P2", "reason": "invalid_or_missing_decision", "status": "suspended", "version": 2}
- 路径事件 61 · {"action": {"actor_scope": [], "node_id": "N2", "object_scope": [], "operator": "fgd", "relation": null}, "path_id": "P3", "path_version": 1}
- 路径事件 72 · {"condition_ids": [], "from_version": 1, "path_id": "P3", "reason": "invalid_or_missing_decision", "status": "suspended", "version": 2}
- 错误事件 56 · reasoning · 2 validation errors for ReasoningResult
- 错误事件 59 · reasoning · invalid bind/complete fields
- 错误事件 68 · reasoning · 2 validation errors for ReasoningResult
- 错误事件 71 · reasoning · terminal/no_match decision cannot add progress or conditions

### Round 4 A4

Action 规格 · {"actor_scope": [], "node_id": "N3", "object_scope": [], "operator": "fgd", "relation": null} · 请求 P1@1

- **S3** The individual who performed the action of completing the transfer registration.
- **S4** The specific vehicle for which the transfer registration was completed.

- 路径事件 89 · {"condition_ids": [], "from_version": 1, "path_id": "P1", "reason": "invalid_or_missing_decision", "status": "suspended", "version": 2}
- 错误事件 85 · reasoning · 1 validation error for ReasoningResult
- 错误事件 88 · reasoning · Bind/Complete needs concrete search_support grounded in matched delivery references

### Round 5 A5

Action 规格 · {"actor_scope": [], "node_id": "N4", "object_scope": [], "operator": "expand", "relation": "xEffect"} · 请求 —

- **N6** A 获得了该二手车的合法所有权。
- **N7** A 拥有了驾驶该二手车的权利。
- **N8** A 的出行方式发生了改变。
- **E6** N4 → xEffect → N6 · 主体 A
- **E7** N4 → xEffect → N7 · 主体 A
- **E8** N4 → xEffect → N8 · 主体 A

- 错误事件 103 · reasoning · path requests real-world truth rather than expandable structure

### Round 6 A6

Action 规格 · {"actor_scope": [], "node_id": "N0", "object_scope": [], "operator": "expand", "relation": "HasSubEvent"} · 请求 —

- **N9** A inspected the used car before purchase.
- **N10** A negotiated the price of the used car.
- **N11** A paid for the used car.
- **E9** N0 → HasSubEvent → N9 · 主体 —
- **E10** N0 → HasSubEvent → N10 · 主体 —
- **E11** N0 → HasSubEvent → N11 · 主体 —

- 错误事件 116 · reasoning · FGD does not accept relation or scope
- 错误事件 117 · reasoning · FGD does not accept relation or scope

### Round 7 A7

Action 规格 · {"actor_scope": [], "node_id": "N1", "object_scope": [], "operator": "expand", "relation": "Causes"} · 请求 —

- **N12** A's ownership of the used car caused A to be able to drive the used car.
- **N13** A's ownership of the used car caused A to be responsible for maintaining the used car.
- **N14** A's ownership of the used car caused A to be able to sell the used car.
- **E12** N1 → Causes → N12 · 主体 —
- **E13** N1 → Causes → N13 · 主体 —
- **E14** N1 → Causes → N14 · 主体 —

- 错误事件 131 · reasoning · 3 validation errors for ReasoningResult
- 错误事件 134 · reasoning · 12 validation errors for ReasoningResult
- 错误事件 135 · reasoning · reasoning_invalid

### Round 8 A8

Action 规格 · {"actor_scope": [], "node_id": "N11", "object_scope": [], "operator": "fgd", "relation": null} · 请求 —

- **S5** The entity that performed the payment action.
- **S6** The item for which payment was made.

- 错误事件 148 · reasoning · 4 validation errors for ReasoningResult
- 错误事件 151 · reasoning · 4 validation errors for ReasoningResult
- 错误事件 152 · reasoning · reasoning_invalid
