# CFQG v0.4 Phase 1 真实 LLM 失败诊断

2026-12-08 21:28（北京时间）。实验所用提交为 `721f2bb00efdd1a3613bdb55c8d0c86c45d8e29d`，分支为 `fix/v04-semantic-correctness`。本次诊断只读取已保存的证据，并在内存中对原始 JSON 复核校验。未修改代码、发起模型请求或重跑实验。

**唯一实际运行在 Claim Analysis 的 Schema 校验处失败。** 服务端交付了完整 JSON，根对象多出两个只属于情境对象的字段。批次按停机规则结束，二手车 Claim 和泛化样本均未发送。

## 运行目录与逐条结果

`runs/v04-repair-real-pair` 和 `runs/v04-repair-real-unseen` 均不存在。这两个路径出现在文档的示例命令中。遍历仓库内的 v0.4 `semantic_run.json` 后，只找到一份 `manifest.mode=real` 的快照。其余 v0.4 快照是脚本诊断或历史根回放，其中包括使用真实本地 FGD 的运行。实际目录为：

~~~text
experiments/v04_phase1_repair/real_pilot_evidence/co_explore_v04/CFQG_PILOT_001/seed_42/be2f8287aaa247a1b362273df5992c5d/
~~~

| Claim | 运行状态 | 失败阶段 | 实际请求模型 / 服务端返回模型 | HTTP 错误 | JSON 解析错误 | 请求 / 输入 / 输出 / 总 Token | finish_reason |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 我是你的小学同学。 | `analysis_failed` | Claim Analysis，`format_invalid`（Schema） | `Qwen3.8-27B-1` / `Qwen3.8-27B-1` | 无，`provider_error=null` | 无，模型内容成功解析 | 1 / 339 / 51 / 390 | `stop` |
| 我之前买过一辆二手车。 | 未运行 | 批次在此之前停机 | 无请求 | 未发生 | 未发生 | 0，服务端无记录 | 无 |

唯一 Call ID 为 `L00001`。服务端用量与调用日志和最后一条预算记录一致。日志未保留 HTTP 数字状态码。事件依次为 `run_started`、`model_call_started`、`model_call_finished`、`analysis_stopped`、`run_finished`。图快照中 `root_id=null`，节点、边和动作数组均为空。二手车样本没有原始响应或模型错误。文档所列的泛化样本也没有运行记录。

### 原始模型响应

~~~json
{"text": "A is B's elementary school classmate.", "kind": "state", "x": "B", "others": ["A"], "episodes": [], "grounding": "claim_conditioned", "condition": null}
~~~

### 调用日志错误原文

~~~text
grounding: Extra inputs are not permitted; condition: Extra inputs are not permitted
~~~

从原始内容成功解码出七个键。直接执行当前 `ClaimDraft.model_validate` 的只读检查，Pydantic 对顶层 `grounding` 和 `condition` 均返回 `extra_forbidden`。为隔离错误，在内存副本中仅去除这两个键后，根草稿和 `validate_root` 均通过，剩余 `episodes=[]`。原始文件及运行快照未被修补。

## 根因分类

| 类别 | 判断与证据 |
| --- | --- |
| API 与模型 ID | 本次没有 API 错误。预算示例、现有 `config.json` 的 `model.generation`、运行有效配置、实际请求和 Provider 响应均为 `Qwen3.8-27B-1`。共享 transport 的配置优先级允许语义配置覆盖旧模型，但此次取自现有配置且同值，未造成错发。 |
| 请求参数与输出截断 | 实际请求以 `max_tokens=512` 发送，温度为 `0.0`，`chat_template_kwargs.enable_thinking=false`。服务端只返回 51 个输出 token，`finish_reason=stop`，尾部 JSON 可正常解析，无 `length` 或 `content_filter`。本次没有观察到参数不兼容。 |
| 思考内容与 JSON | 消息内容仅有上述 JSON，无思考标记、围栏或前后解释。消息无独立的 `reasoning_content`、`reasoning` 或 `thinking` 字段，附带的 `refusal` 为 null。JSON 解码成功。 |
| **输出协议** | **唯一已确认的失败根因。** 根草稿采用严格 Schema。分析提示拼接了情境输出说明，实际响应把两个情境字段写到了根层。提示中字段层级的歧义是可检验的解释，单次响应无法证明模型为何作出该选择。 |
| 预算与停机 | 本次每 Claim 上限为 3 次请求、6,000 token。实际仅 1 次、390 token，`budget_overrun=false` 且轨迹无 `model_budget_blocked`。格式重试为 0。第二条停止是执行本轮失败停机要求的结果。 |
| 语义覆盖 | 根文本保留原同学关系，`kind=state` 合适。选择 B 为 ATOMIC 焦点未改变陈述者 A。模型没有提出具体活动情境，因此即使接纳根，原始 `episodes=[]` 也无法支撑固定的 `HasSubEvent`。这属于观测到的覆盖空缺。没有候选可评估活动真实性、关系方向或语义新增；二手车同样缺少语义证据。 |

## 对应源码

| 环节 | 位置与作用 |
| --- | --- |
| 请求模型 | [共享 ProviderTransport](src/cfqg/co_explore_v03/model.py#L264) 先使用语义配置的模型，省略时回退到旧配置的 `model.generation`。[构造 HTTP 请求体](src/cfqg/llm_client.py#L35) 写入实际 `model`、温度和输出 cap。 |
| 服务端响应 | [Provider 响应解析和错误分支](src/cfqg/llm_client.py#L63) 解码响应，读取内容与用量，并将 `length`、`content_filter`、HTTP 错误分开处理。 |
| 输出字段层级 | [情境提示与 Claim Analysis 拼接](src/cfqg/co_explore_v04/prompts.py#L7) 描述 `episodes`，然后直接附带候选字段说明。[严格配置](src/cfqg/co_explore_v04/schema.py#L19) 禁止多余字段，[ClaimDraft 与 EpisodeDraft](src/cfqg/co_explore_v04/schema.py#L48) 分别定义顶层和嵌套对象。 |
| 触发拒绝 | [JSON 解码](src/cfqg/co_explore_v04/model.py#L33) 完成后调用校验器，[ValidationError 分支](src/cfqg/co_explore_v04/model.py#L61) 记录 `format_invalid)。[初始化校验](src/cfqg/co_explore_v04/runner.py#L45) 先验证根对象，再创建根并单独处理情境。 |
| 预算 | [请求前预算](src/cfqg/co_explore_v04/model.py#L46) 先检查调用数和输入估算加最大输出。[实际用量记账](src/cfqg/co_explore_v04/model.py#L86) 优先读取 Provider usage。 |

## 最小修复建议与复跑预算

1. 只调整 Claim Analysis 的输出契约表述。明确列出根层允许键，给出一个 `episodes: []` 的完整对象形状，并单独给出 `episodes[i]` 的字段形状。写明 `grounding`、`basis`、`condition` 禁止出现在根层。保留现有严格 Schema。
2. 用已捕获回复做离线回归，确认根层错置字段有精确错误，正确嵌套或空情境数组可正常解析，且空数组不触发 ATOMIC 扩展。离线验证需要 0 次远程请求。
3. 获得复跑授权后，可沿用已核对的模型与 cap。先对这两条各做 1 次 Analysis，只有小学样本存在合法情境节点或二手车根允许该关系时才各执行 1 次固定 `HasSubEvent`。这个复跑方案至多 **4 次远程请求**。保留现有每 Claim **3 次请求、6,000 token** 的硬上限、每次 **512 输出 token** 和 0 次格式重试。两条的 token 总配额仍以 **12,000** 为上限，已观察的 **390** 仅是原失败 Analysis 的实测成本。若学校样本仍无情境，记录覆盖空缺并结束该样本。

## 本地原始证据

以上目录的 `semantic_run.json`、`llm_calls.jsonl`、`trace.jsonl` 与 `provider_responses.jsonl` 均已核查。原始证据保存在本地，本次 Git 提交只包含本诊断文档。

| 文件 | SHA-256 |
| --- | --- |
| `semantic_run.json` | `bb929b2e6c3f35fe0358f77e623844baf2ebaa43afce4b23da5e205a32b4818c` |
| `llm_calls.jsonl` | `a668ff98e66629a5e8be45a461cc3cbd627d708c1e3762be5ef2e0a9084d5b50` |
| `trace.jsonl` | `6779a73c54a031e4e3deb5d948507eebba76478625ef8bf25657142edabd41a7` |
| `provider_responses.jsonl` | `c8363d01bf387869b1b6ae2b3ace64ac7f00793f486508efcf2d3ccb86a934af` |
