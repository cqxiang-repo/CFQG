# 四个数据集各生成 250 条 Claim

默认 ROCStories、SHARE、MSC、TeleAntiFraud-28k 各 **250 条通过 Constructor 与 Auditor 的 Claim**，共 1000 条。这里的 250 是最终合格数量，不是抽取 250 条原始样本。被拒绝或重复时继续抽样；原始来源耗尽或到达上限时明确报告不足，不用低质量结果补齐。

独立目录，不覆盖旧实验。Python 3.10+，**主生成流程仅用标准库，无需 pip 安装依赖**。新增可选语义去重工具，Embedding 候选发现需要单独安装依赖；复核结果应用和最终导出仍只用标准库。

## 2026-11-25 协议修订

采用 **source-inspired claim construction**：原始语料提供场景素材，允许选取局部情节、切换 A/B 视角和合理改编行为方向。`claim`、参与者、`relation`、`verification_basis`、`minimal_anchor` 必须在构造记录内部自洽，并与来源场景有合理联系；不要求逐字忠实或严格语义蕴含，也不要求保留所有时间、地点或情节。若声明为真，A 应有合理的相关知情机会，B 应有合理的核验依据。

电话来源仍优先选取实际声称的职责、关系或行为，并保留说话者与动作方向。`evidence_quote` 是轻量溯源指针，不是 Claim 每个细节的证明；连续子串校验保持不变。所有构造结果都不能直接把未经调整的原故事/对话当作知情者真实记忆。完整元数据记录 `construction_protocol=source_inspired_v1` 和 `source_is_verified_claim_memory=false`。

同一 LLM 分别执行 Constructor 和 Auditor，是两个提示阶段，不是统计意义上的独立专家验证。人工语义抽查后置；本次修改不涉及下游 Initialization、Decomposition、Search、Value Sampling 或 Challenge Generation。

本次 Prompt、代码及来源规则已变化，**旧运行不能混合续跑**；开始新版请使用新的输出目录，例如 `--output-dir .\outputs_source_inspired_v1`。在同一版本下，仅提高 `--target` 可以继续 `--resume`。

## 快速运行（PowerShell）

```powershell
cd 'C:\Users\chen\Desktop\第二篇-陷阱题自动生成\CFQG260916\claim_extraction\multi_dataset_250'

# 只检查本地数据；不需要 API Key，也不会调用模型。
python .\run_claims.py --dry-run --output-dir .\outputs_source_inspired_v1

# 正式生成四套数据，各 250 条。
$env:DASHSCOPE_API_KEY = '你的百炼 API Key'
python .\run_claims.py --output-dir .\outputs_source_inspired_v1

# 中断或请求失败后恢复；已成功的 Constructor/Auditor 结果不会重新请求。
python .\run_claims.py --output-dir .\outputs_source_inspired_v1 --resume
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

## 四个数据源与构造规则

路径相对于 `config.json` 所在目录解析，与 PowerShell 当前目录无关。

| 来源 | 当前本地输入 | 原始单位与规则 |
|---|---|---|
| ROCStories | `../../datasets/ROCStories/train.txt` | 每篇故事最多一条，仅允许 `shared_history`；保留物理行号便于溯源 |
| SHARE | `../../datasets/SHARE/SHARE.json` | 按 movie + character pair 聚合整段 trajectory；优先共同记忆、共同事件，再用必要对话 |
| MSC | `../../datasets/msc/msc/msc_dialogue/session_*/train.txt` | 合并所有 train session 中相同 `initial_data_id`，去掉重复历史对话，每个 trajectory 最多一条 |
| TeleAntiFraud | `../../../TeleAntiFraud-28k/TeleAntiFraud-28k/merged_result/*/*/config.json` | 直接读取原始 `audio_segments` 发言；混合正常及诈骗通话，不读取分类标签、assistant 思考/答案，也不混用另一个生成工具仓库 |

MSC 历史对话无 speaker ID 时按交替发言还原 Speaker 1/2，并在元数据声明推断方式；不将推断后的跨会话角色当作已验证个人身份。优先构造既往谈话/互动声明。“谈过某次旅行”不证明“一起旅行”；若合理改编为新场景，必须作为构造情景理解，不能把原对话当作其真实记忆。SHARE 的电影人物可作为模拟对话角色，不意味着真实世界人物。

所有数据集沿用三类验证依据：`shared_history`、`relationship`、`responsibility`；ROCStories 限制为第一类。TeleAntiFraud 中“原文支持”仅说明某人确实说过该声称，不代表诈骗者的身份、职责或行为真实。元数据明确记录 `assertion_in_transcript_not_independently_verified`。泛泛职业/机构头衔本身不够，优先涉及 B 的具体职责、办理行为或既往互动。

每条候选带原文连续引用 `evidence_quote`，本地验证引用确实出现，Auditor 另以场景关联和构造自洽为标准筛选。超过来源字符预算时保留完整证据项，记录 `evidence_scope=excerpt` 及省略项数；不会把截取后的文本宣称为完整原文。完整原始文件保留在原位置，`source_files` 支持追溯。`REVERSED_FOCUS` 用于构造记录内部矛盾，不因选择另一方视角触发；普通素材的 `UNSUPPORTED_FACT` 指无关/无理改编，电话来源保留实际声称的较严格策略。

## 去重、恢复与输出

主流程每个来源组最多一条；相同规范化来源证据去重；同一数据集的 Claim 按 Unicode 规范化、大小写及标点清理后进行字面去重。主流程完成不代表已完成语义去重，额外步骤见下文。为保持自然表达，不强制把相同意义的常见句改写成不同句。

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
  all.partial.claims.jsonl      # 有任一来源不足时，仅写此名称
  all.summary.json
```

`claims.jsonl` 与当前 `CFQG-repair` 的严格双字段输入兼容；来源原文、审核标签等不会混入后续题目生成输入。完整信息查看 `claims.full.jsonl`。最后一个批次可能有少量额外合格候选，保存在调用记录中作为储备；最终导出严格截为配额数。

成功退出码 0；来源不足退出码 2，状态 `insufficient_sources`；接口/校验失败退出码 1；用户中断退出码 130。**只有四套 summary 都为 complete 且 accepted=250 才算完成 1000 条。** Auditor 通过是模型筛选，正式实验仍需人工抽查其语义质量。

合并 summary 现在是对象：`status`、`complete`、`active_claims_file`、`accepted`、`datasets`。消费者应读取 `active_claims_file` 并检查 `complete`，不要只查旧 `all.claims.jsonl` 是否存在。部分结果会写 `all.partial.claims.jsonl`（子集使用对应前缀）；旧完整文件保留，但最新 summary 不再将它标为有效输出。运行中/失败时 `active_claims_file=null`。各来源的 `claims.jsonl` 仍是可恢复的当前进度文件，必须配合各自 summary 判断配额是否完成。

## 可选语义去重：候选发现、等价性复核、确定性保留

语义去重是独立脚本，默认不会自动调用付费模型，也不会仅凭高相似度删除。跨数据集固定为 **report_only**：报告重复/跨语言同义，保留各来源配额；组内按原始抽样顺序保留最早非重复样本。只与已保留样本比较，不使用连通分量整簇删除，避免 A≈B、B≈C 造成 A、C 被错误合并。

### 1. 本地 Embedding 找候选

```powershell
python -m pip install -r .\requirements-semantic.txt
python .\semantic_dedup.py discover --run-dir .\outputs_source_inspired_v1 --model BAAI/bge-m3 --threshold 0.85
```

可用 `--model sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2` 作为资源受限的选择。首次加载会下载模型；缓存后可加 `--local-files-only`。用 `--revision <模型提交SHA>` 固定版本；元数据记录模型、请求/解析 revision、库版本、设备、维度和阈值。`--device` 默认 CPU。接口依据：[SentenceTransformer 官方文档](https://sbert.net/docs/package_reference/sentence_transformer/model.html)、[BGE-M3 模型卡](https://huggingface.co/BAAI/bge-m3)。

0.85 只是未经校准的候选召回默认值，不能当作跨模型通用的等价阈值。建议后续从高/中/低相似度及难负例中抽约 100 对，校准 0.80/0.85/0.90。工具使用归一化余弦相似度，也保留字面重复候选；不按同一事件类别或同一谓词直接合并。

工具优先从 `sources.jsonl` 和成功 `calls/` 恢复全部已审核 KEEP，包含最终 250 条之外的储备，并恢复原始抽样顺序；缺少日志时可使用 `claims.full.jsonl`。它不会向生成接口发送原文，也不改写来源输出。

### 2. 复核候选对

`discover` 打印快照目录，例如 `outputs_source_inspired_v1/semantic_dedup/<快照ID>/`，包含：

- `pool.jsonl`：该次全部已审核候选及溯源。
- `semantic_candidates.jsonl`：相似候选对、原句、相似度和来源。
- `semantic_review_queue.jsonl`：待复核副本，`decision=UNREVIEWED`。
- `review_prompt.txt`：可用于人工或自行选择模型复核的提示词。
- `semantic_decisions.jsonl`：初始为空，填写已复核决定。
- `snapshot.json`：模型/阈值、原文及候选指纹。

将真实复核结果逐行写进 `semantic_decisions.jsonl`，`pair_id` 从队列原样复制：

```json
{"pair_id":"队列中的pair_id","decision":"DUPLICATE","reason":"仅为同一承诺的近义改写"}
{"pair_id":"另一候选pair_id","decision":"DISTINCT","reason":"赠送方向不同"}
```

`DUPLICATE` 要求核心事件/关系、参与者方向、否定、模态、完成状态及实质限定一致；不确定填 `DISTINCT`，保留两条。不要直接把 `UNREVIEWED` 改成重复，也不要仅按相似度判断。`I gave you a book` / `You gave me a book`、购买 / 想购买、去年夏天 / 去年冬天均应保留差异。跨语言同义对在跨源报告中保留。旧文本的 pair_id 不能用于改过的 Claim，冲突决定会报错。

### 3. 应用决定并导出

```powershell
python .\semantic_dedup.py finalize --snapshot '快照目录的实际路径' --target 250
```

生成新的 `finalizations/<结果ID>/`，不覆盖原始 `claims.jsonl` 或先前去重结果。各来源输出严格双字段 `claims.dedup.jsonl`，附带 full 元数据；另有 `removed.jsonl`、`pending_review.jsonl`、`cross_dataset_report.jsonl`、复核决定副本及 `dedup_summary.json`。快照根目录的 summary 指向最新结果。

仅当每个来源达到 250 且最终入选样本间无未复核的组内候选对，才标记 `complete`。未复核返回退出码 3、状态 `review_required`；数量不足返回 2、`insufficient_sources`。两种情况只导出带 `.partial` 的文件。高相似但未复核的样本会保留在临时结果中，不能将其当作已完成语义去重的正式集。跨源报告未复核项不阻塞各源配额，summary 会记录其数量。

### 4. 配额不足时补抽

先使用调用日志中已有储备。仍不足时，提高生成目标并续跑，例如：

```powershell
python .\run_claims.py --output-dir .\outputs_source_inspired_v1 --target 270 --resume
python .\semantic_dedup.py discover --run-dir .\outputs_source_inspired_v1 --threshold 0.85
```

新的候选池会产生新快照。旧复核决定可通过 `--decisions` 指定，但只接受本快照仍存在且文本未变的 pair_id；包含已不适用的对会报错，应先筛选。重新复核必要候选并 `finalize --target 250`，按固定顺序截取；不降低 Constructor/Auditor 标准，也不修改原来的 250 配额定义。

构建/去重报告应按来源分别看接受率、核验依据分布、语言与去重率。当前按来源语言生成，电话中文与其他源英文存在语言/来源混杂；不要将差异直接归因于场景。Embedding 候选发现及模拟测试不代表 LLM 语义审核效果已实测，正式人工抽查仍后置。

## 离线测试

```powershell
python -m unittest discover -s tests -v
```

测试覆盖本地数据适配、目标配额、补抽/去重、断点恢复、失败记录、协议元数据、partial 合并、语义候选/显式复核、链式误合并防护、储备恢复、跨源报告、不可混用的快照及本地 HTTP SSE 接口。测试不请求外部模型；Embedding 测试使用可控向量和接口替身。
