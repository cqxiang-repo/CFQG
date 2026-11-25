# 四个数据集各生成 250 条 Claim

默认 ROCStories、SHARE、MSC、TeleAntiFraud-28k 各 **250 条通过 Constructor 与 Auditor 的 Claim**，共 1000 条。这里的 250 是最终合格数量，不是抽取 250 条原始样本。被拒绝或重复时继续抽样；原始来源耗尽或到达上限时明确报告不足，不用低质量结果补齐。

独立目录，不覆盖旧实验。Python 3.10+，**仅用标准库，无需 pip 安装依赖**。

## 快速运行（PowerShell）

```powershell
cd 'C:\Users\chen\Desktop\第二篇-陷阱题自动生成\CFQG260916\claim_extraction\multi_dataset_250'

# 只检查本地数据；不需要 API Key，也不会调用模型。
python .\run_claims.py --dry-run

# 正式生成四套数据，各 250 条。
$env:DASHSCOPE_API_KEY = '你的百炼 API Key'
python .\run_claims.py

# 中断或请求失败后恢复；已成功的 Constructor/Auditor 结果不会重新请求。
python .\run_claims.py --resume
```

也可用 `./run_250.ps1 -DryRun`、`./run_250.ps1`、`./run_250.ps1 -Resume`。

先运行小样本验证接口与质量：

```powershell
python .\run_claims.py --target 3 --output-dir .\smoke_outputs
# 同一来源、Prompt、代码、模型下，可把小批次继续补到正式配额。
python .\run_claims.py --target 250 --output-dir .\smoke_outputs --resume
```

只生成某个/某几个数据集：

```powershell
python .\run_claims.py --datasets share msc
python .\run_claims.py --datasets teleantifraud --resume
```

## 模型与参数

`config.json` 沿用旧 ROCStories pilot 的 **qwen3.7-flash**、同一个百炼工作区 endpoint、`temperature=0.2`、Constructor thinking 开、Auditor thinking 关。此次代码交付只做离线验证，没有调用付费模型；当前账号能否访问该模型/endpoint 需要实际小批次确认。

可直接修改配置，或用环境变量覆盖：

```powershell
$env:CFQG_MODEL = '你的模型名称'
$env:DASHSCOPE_BASE_URL = '你的 OpenAI-compatible base URL（截至 /v1）'
```

换成不接受 `enable_thinking` 参数的服务时，将配置的 `constructor_thinking`、`auditor_thinking` 改成 `null`。代码直接通过 HTTPS 调用流式 Chat Completions，不依赖 OpenAI SDK；只保存最终输出，不保存 thinking 内容。配置文件不存 API Key。

接口依据：[百炼 OpenAI-compatible Chat](https://www.alibabacloud.com/help/en/model-studio/qwen-api-via-openai-chat-completions)、[流式调用](https://www.alibabacloud.com/help/en/model-studio/stream)。直接 HTTP 请求中 `enable_thinking` 位于请求体顶层。

常用配置：

| 参数 | 默认 | 含义 |
|---|---:|---|
| `target_per_dataset` | 250 | 每个数据集最终配额 |
| `language` | `source` | ROCStories/SHARE/MSC 通常英文，TeleAntiFraud 通常中文；可改 `English` 或 `Simplified Chinese` |
| `max_source_units` | 5000 | 每个数据集最多尝试的去重来源数量；修改后需新输出目录 |
| `seed` | 42 | 按来源 ID 和 seed 的 SHA-256 确定可复现抽样顺序 |
| `batch_size` | 5 | 每次最多输入数，长上下文自动缩小批次 |
| `max_source_chars` | 18000 | 每条来源证据字符预算，按完整证据项/发言保留，不切断句子 |
| `batch_chars` | 36000 | 批次字符预算；字符数不等于 Token 数，超限可调小 |
| `request_attempts` | 3 | 网络/限流/JSON 格式错误重试次数；多条失败再拆分批次 |
| `max_requests_per_dataset` | 3000 | 每套数据累计 API 请求上限（包括失败和中断请求）；提高后可续跑 |

平均费用和最终接收率取决于实际输出。每次 API 请求保存使用量；未报告使用量的失败请求会单独计数，不推测其费用。401/403/404/参数类错误会立即停止，避免反复请求错误接口。

## 四个数据源与抽取规则

路径相对于 `config.json` 所在目录解析，与 PowerShell 当前目录无关。

| 来源 | 当前本地输入 | 原始单位与规则 |
|---|---|---|
| ROCStories | `../../datasets/ROCStories/train.txt` | 每篇故事最多一条，仅允许 `shared_history`；保留物理行号便于溯源 |
| SHARE | `../../datasets/SHARE/SHARE.json` | 按 movie + character pair 聚合整段 trajectory；优先共同记忆、共同事件，再用必要对话 |
| MSC | `../../datasets/msc/msc/msc_dialogue/session_*/train.txt` | 合并所有 train session 中相同 `initial_data_id`，去掉重复历史对话，每个 trajectory 最多一条 |
| TeleAntiFraud | `../../../TeleAntiFraud-28k/TeleAntiFraud-28k/merged_result/*/*/config.json` | 直接读取原始 `audio_segments` 发言；混合正常及诈骗通话，不读取分类标签、assistant 思考/答案，也不混用另一个生成工具仓库 |

MSC 历史对话无 speaker ID 时按交替发言还原 Speaker 1/2，并在元数据声明推断方式。只提取双方真实谈过的内容，不能把“谈过某次旅行”变成“一起旅行”。SHARE 的电影人物可作为模拟对话角色，不意味着真实世界人物。

所有数据集沿用三类验证依据：`shared_history`、`relationship`、`responsibility`；ROCStories 限制为第一类。TeleAntiFraud 中“原文支持”仅说明某人确实说过该声称，不代表诈骗者的身份、职责或行为真实。元数据明确记录 `assertion_in_transcript_not_independently_verified`。泛泛职业/机构头衔本身不够，优先涉及 B 的具体职责、办理行为或既往互动。

每条候选带原文连续引用 `evidence_quote`，本地先验证引用确实出现，Auditor 再独立查看原始证据。超过来源字符预算时保留完整证据项，记录 `evidence_scope=excerpt` 及省略项数；不会把截取后的文本宣称为完整原文。完整原始文件保留在原位置，`source_files` 支持追溯。

## 去重、恢复与输出

每个来源组最多一条；相同规范化来源证据去重；同一数据集的 Claim 按 Unicode 规范化、大小写及标点清理后进行字面去重。**这不是语义去重，也不保证跨数据集语义不同。** 为保持自然表达，不强制把相同意义的常见句改写成不同句。

每个成功 API 批次写入独立 JSON 文件后才推进；中断后从这些已校验输出恢复。输出文件原子替换；同一数据集有进程锁，避免两个进程同时写。若来源、代码、模型、Prompt、语言或抽样配置变化，拒绝混合恢复，需使用新的 `--output-dir`。不会自动删除旧数据。

```text
outputs/
  rocstories/                    # share/、msc/、teleantifraud/ 同结构
    preflight.json              # 离线检查、可用数量和两个来源示例
    manifest.json               # 配置及来源/代码/Prompt 指纹
    sources.jsonl               # 本次选定的规范化来源证据，含出处
    calls/0000001.json           # 请求状态、最终输出、验证结果及已报告 Token 用量
    claims.jsonl                # 最终最多 250 条，只有 claim_id 和 claim
    claims.full.jsonl           # 同一批 Claim，另带构造、审核和完整溯源元数据
    rejected.jsonl              # 构造、审核或重复拒绝原因
    summary.json                # 接收数量、状态、拒绝原因、请求/Token 用量
  all.claims.jsonl              # 四个数据集都运行完成后合并，正常共 1000 条
  all.summary.json
```

`claims.jsonl` 与当前 `CFQG-repair` 的严格双字段输入兼容；来源原文、审核标签等不会混入后续题目生成输入。完整信息查看 `claims.full.jsonl`。最后一个批次可能有少量额外合格候选，保存在调用记录中作为储备；最终导出严格截为配额数。

成功退出码 0；来源不足退出码 2，状态 `insufficient_sources`；接口/校验失败退出码 1；用户中断退出码 130。**只有四套 summary 都为 complete 且 accepted=250 才算完成 1000 条。** Auditor 通过是模型筛选，正式实验仍需人工抽查其语义质量。

## 离线测试

```powershell
python -m unittest discover -s tests -v
```

测试覆盖本地数据适配、目标配额、补抽/去重、断点恢复、失败记录、模型返回 ID/字段校验及本地 HTTP SSE 接口，不请求外部模型。
