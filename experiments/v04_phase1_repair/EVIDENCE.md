# Phase 1 修复归档索引

图快照中包含原始 Claim、根、节点和边、情境条件、逐节点合法关系、动作、逐候选处置及用量。原始请求文件另包含输入/输出 Token 和逐次耗时。以下 Token 均为脚本模型估算，HTTP API 调用为 0。

## 11 条软件对照 · 脚本模型和模拟 Frame

| Claim | 根 | 情境 | 节点 | 终态 | 模拟请求/失败/重试 | 模拟 Token | 已填/未填/未知 FE | 截断 | 本地 FGD 秒 | 记录 |
| --- | --- | ---: | ---: | --- | --- | ---: | --- | ---: | ---: | --- |
| CFQG_PILOT_001 | state | 2 | 5 | completed_with_invalid_actions | 2 / 0 / 0 | 1627 | 1 / 1 / 0 | 0 | 0.0005 | [图](evidence/software/CFQG_PILOT_001/semantic_run.json) · [请求](evidence/software/CFQG_PILOT_001/llm_calls.jsonl) · [轨迹](evidence/software/CFQG_PILOT_001/trace.jsonl) |
| CFQG_PILOT_002 | situation | 0 | 3 | completed | 2 / 0 / 0 | 1370 | 1 / 1 / 0 | 0 | 0.0001 | [图](evidence/software/CFQG_PILOT_002/semantic_run.json) · [请求](evidence/software/CFQG_PILOT_002/llm_calls.jsonl) · [轨迹](evidence/software/CFQG_PILOT_002/trace.jsonl) |
| REPAIR_NEIGHBOR | state | 2 | 4 | completed | 2 / 0 / 0 | 1565 | 1 / 1 / 0 | 0 | 0.0001 | [图](evidence/software/REPAIR_NEIGHBOR/semantic_run.json) · [请求](evidence/software/REPAIR_NEIGHBOR/llm_calls.jsonl) · [轨迹](evidence/software/REPAIR_NEIGHBOR/trace.jsonl) |
| REPAIR_COLLEAGUE | state | 2 | 4 | completed | 2 / 0 / 0 | 1570 | 1 / 1 / 0 | 0 | 0.0001 | [图](evidence/software/REPAIR_COLLEAGUE/semantic_run.json) · [请求](evidence/software/REPAIR_COLLEAGUE/llm_calls.jsonl) · [轨迹](evidence/software/REPAIR_COLLEAGUE/trace.jsonl) |
| REPAIR_KNOW | state | 0 | 2 | completed | 2 / 0 / 0 | 1265 | 1 / 1 / 0 | 0 | 0.0001 | [图](evidence/software/REPAIR_KNOW/semantic_run.json) · [请求](evidence/software/REPAIR_KNOW/llm_calls.jsonl) · [轨迹](evidence/software/REPAIR_KNOW/trace.jsonl) |
| REPAIR_OWNER | state | 1 | 3 | completed | 3 / 0 / 0 | 1976 | 1 / 1 / 0 | 0 | 0.0002 | [图](evidence/software/REPAIR_OWNER/semantic_run.json) · [请求](evidence/software/REPAIR_OWNER/llm_calls.jsonl) · [轨迹](evidence/software/REPAIR_OWNER/trace.jsonl) |
| REPAIR_HEARSAY | situation | 0 | 2 | completed | 2 / 0 / 0 | 1359 | 1 / 1 / 0 | 0 | 0.0001 | [图](evidence/software/REPAIR_HEARSAY/semantic_run.json) · [请求](evidence/software/REPAIR_HEARSAY/llm_calls.jsonl) · [轨迹](evidence/software/REPAIR_HEARSAY/trace.jsonl) |
| REPAIR_MODAL | state | 1 | 2 | completed | 2 / 0 / 0 | 1554 | 1 / 1 / 0 | 0 | 0.0001 | [图](evidence/software/REPAIR_MODAL/semantic_run.json) · [请求](evidence/software/REPAIR_MODAL/llm_calls.jsonl) · [轨迹](evidence/software/REPAIR_MODAL/trace.jsonl) |
| REPAIR_NEGATION | state | 0 | 1 | completed | 2 / 0 / 0 | 1267 | 1 / 1 / 0 | 0 | 0.0001 | [图](evidence/software/REPAIR_NEGATION/semantic_run.json) · [请求](evidence/software/REPAIR_NEGATION/llm_calls.jsonl) · [轨迹](evidence/software/REPAIR_NEGATION/trace.jsonl) |
| REPAIR_TALL | state | 0 | 1 | completed | 1 / 0 / 0 | 666 | 1 / 1 / 0 | 0 | 0.0001 | [图](evidence/software/REPAIR_TALL/semantic_run.json) · [请求](evidence/software/REPAIR_TALL/llm_calls.jsonl) · [轨迹](evidence/software/REPAIR_TALL/trace.jsonl) |
| REPAIR_ASSIST | situation | 0 | 2 | completed | 2 / 0 / 0 | 1319 | 1 / 1 / 0 | 0 | 0.0001 | [图](evidence/software/REPAIR_ASSIST/semantic_run.json) · [请求](evidence/software/REPAIR_ASSIST/llm_calls.jsonl) · [轨迹](evidence/software/REPAIR_ASSIST/trace.jsonl) |

## 两条真实本地 FGD · 模型仍为脚本

| Claim | 根 | 情境 | 节点 | 终态 | 模拟请求/失败/重试 | 模拟 Token | 已填/未填/未知 FE | 截断 | 本地 FGD 秒 | 记录 |
| --- | --- | ---: | ---: | --- | --- | ---: | --- | ---: | ---: | --- |
| CFQG_PILOT_001 | state | 2 | 5 | completed_with_invalid_actions | 2 / 0 / 0 | 1627 | 3 / 9 / 0 | 9 | 24.6923 | [图](evidence/local/CFQG_PILOT_001/semantic_run.json) · [请求](evidence/local/CFQG_PILOT_001/llm_calls.jsonl) · [轨迹](evidence/local/CFQG_PILOT_001/trace.jsonl) |
| CFQG_PILOT_002 | situation | 0 | 3 | completed | 2 / 0 / 0 | 1370 | 3 / 9 / 0 | 4 | 2.6757 | [图](evidence/local/CFQG_PILOT_002/semantic_run.json) · [请求](evidence/local/CFQG_PILOT_002/llm_calls.jsonl) · [轨迹](evidence/local/CFQG_PILOT_002/trace.jsonl) |

两种诊断均使用 root_only。带一个故意非法的显式 Action 的学校样本应记录 completed_with_invalid_actions。该 Action 无模型调用。
