# Claim Construction V2：自动增量语义去重

默认生成 ROCStories、SHARE、MSC、TeleAntiFraud-28k **各 250 条最终接受的 Claim**，共 1000 条。每条依次经过 Constructor、Auditor、字面去重、Embedding 候选检索和 LLM 等价判断；重复或不合格时自动继续抽样。无需人工填写 semantic_decisions.jsonl，也无需反复 finalize 或手动提高目标来补语义去重缺额。

DialFact-Personal 是显式选择的第五个候选来源，默认四源不变。先运行自动 Pilot，再自行决定是否将其纳入五源正式方案。

## 环境与开始运行

Python 3.10+。HTTP 客户端使用标准库；**默认开启的本地语义去重需要安装 Embedding 依赖**：

```powershell
cd 'C:\Users\chen\Desktop\第二篇-陷阱题自动生成\CFQG260916\claim_extraction\multi_dataset_250'
python -m pip install -r .\requirements-semantic.txt

# 仅检查真实来源读取，不加载 Embedding，也不调用 LLM。
python .\run_claims.py --dry-run --output-dir .\outputs_v2

$env:DASHSCOPE_API_KEY = '你的百炼 API Key'
# 先验证小批次。此命令会调用自己的付费 API，并首次下载本地模型。
python .\run_claims.py --target 20 --output-dir .\outputs_v2
# 自动接着补到四源各 250 条；先消费已有审核储备。
python .\run_claims.py --target 250 --output-dir .\outputs_v2 --resume
```

旧 V1/上一轮 source-inspired 输出不能与 V2 混合续跑，必须用新目录。模型、Prompt、代码、来源规范化内容、语言或去重契约变化也必须新开目录。仅增加 target、来源上限、总请求上限和重试上限允许续跑；不允许减少 target 或这些上限。API Key 可更换，程序只读取环境变量，不读取配置文件中的密钥值。

PowerShell 入口 `run_250.ps1` 也支持 `-DryRun`、`-Resume`、`-Target`、`-OutputDir`、`-Datasets`、`-PilotSourceLimit` 和 `-NoSemanticDedup`，默认输出目录为 outputs_v2。

缺依赖、模型不可用或模型 revision 无法确定时明确报错，不自动跳过去重。可用 `--no-semantic-dedup` 做诊断；这是不同契约，summary 明确注明未执行语义检查。不要将诊断结果称为完成了 V2 语义去重。

### 已修复：模型下载后提示 revision 无法解析

旧代码依赖 Transformers 的私有 `_commit_hash` 属性，在 `cfqg` 环境的新版库中该属性为空，导致权重虽已下载，程序仍在生成前退出。现在改为**加载前**从 Hugging Face 缓存快照或 Hub 元数据解析不可变提交号，并固定版本加载；完整缓存直接作为本地目录离线加载，避免重复下载权重或触发多余的格式转换。版本身份检查仍保留，不通过跳过去重绕过错误。未固定 revision 时优先复用当前分支/标签的缓存版本；需切换版本可显式设置 embedding_revision 并另开运行目录。

已在实际 `cfqg` 环境中离线加载 BGE-M3，并成功编码三条文本为 `3×1024` 归一化向量，记录见 [缓存加载验证](docs/embedding_cache_validation.json)。这仅验证 Embedding 加载和编码，尚未调用 Claim 生成 LLM。若失败目录只有锁文件、没有 manifest/calls，可直接重跑原命令，不加 --resume；存在正式旧契约的运行仍须新目录。

模型仍默认 `qwen3.7-flash`，Constructor thinking=true、Auditor thinking=false；等价判断默认同一模型、thinking=false。可通过 `CFQG_MODEL`、`DASHSCOPE_BASE_URL` 覆盖通用模型/地址，或在配置中指定独立 `dedup_model`。环境变量不进入 Prompt 或上传副本。

### 已修复：Auditor 单条结果返回 JSON 对象

当一个批次只有一个待审核候选时，模型可能返回单个对象而非数组。现在仅在实际输入恰为一条时，将该对象机械包装为单元素数组，随后仍完整校验 ID、字段、枚举和证据；多条输入不能使用此兼容处理。原始响应保持不变，包装操作写入 normalizations。请求也明确要求单条时仍返回数组。

本地这次失败已执行零 API 恢复：保留 4 次历史请求原文件及费用，复用 5 个来源的 Constructor 记录，并从已保存响应恢复 1 条有效审核。现在请在原命令末尾加 `--resume` 继续。通用旧运行不自动跨契约恢复；`recover_response_format.py` 仅支持精确登记的旧/新版本、尚无已提交接受或去重判断的这类启动失败，并备份旧 manifest、校验原请求摘要与完整响应 schema。不会通过改 ID、改决定或跳过语义审核凑结果。

## 构造协议与下游边界

继续使用 **source_inspired_v1**。来源是场景素材，不是需要忠实还原的完整事实世界。普通故事/对话可选择局部场景、转换 A/B 视角和合理改编行为方向，但 Claim、参与者、关系、验证依据、minimal_anchor 必须内部自洽，并与素材有合理联系。B 应有合理核验依据；若 Claim 为真，A 应有相应知情机会。

电话数据优先实际声称，保留声称含义和说话者方向；声称出现不意味着诈骗者身份或行为真实。`evidence_quote` 仍只做原文连续子串校验，是轻量溯源指针，不是所有改编细节的证明。`source_is_verified_claim_memory=false` 明确禁止把未经调整的原故事直接作为改编 Claim 的知情者记忆。

Constructor、Auditor 仍是同一模型的不同提示阶段，不是统计意义上的独立专家验证。此目录不改下游 Initialization、Decomposition、ATOMIC Search、Family 或 Challenge Generation。

## 自动增量去重

输出 ID/JSON/字段等格式错误，在有限重试和拆批后若单条仍失败，会以 `INVALID_MODEL_RESPONSE` 记录在 skipped_sources.jsonl，继续下一来源，不改写错 ID 或伪造审核结果。MSC 的 initial_data_id、locations 仅保留在溯源输出，不送入模型以免与顶层响应 id 混淆；请求明确要求逐字复制顶层 id/pair_id。此兼容修复可直接续跑已有接受结果，网络/账号/请求预算问题仍独立处理。

服务商明确返回 `data_inspection_failed` 等素材内容拒绝时，程序会拆分当前批次，单条仍被拒就写入 `skipped_sources.jsonl`，继续下一条并自动补抽。Constructor、Auditor 和等价判断均适用。被拒来源保留请求/原因，不伪造合格响应或 DISTINCT，也不反复重试同一条拒绝。账号、参数、网络等全局故障仍明确报错，避免把整批合法数据误当坏素材。此次精确登记的错误处理修复保持原有 Prompt、成功响应及接受标准，允许既有运行直接 `--resume`，已完成数据不重跑。

1. 保留固定 seed 和来源顺序；Constructor/Auditor 按批处理。
2. Auditor KEEP 按该来源顺序逐条处理。空规范化文本直接拒绝；`text_key()` 字面重复不请求等价 LLM。
3. 每个进程只加载一个本地模型，新候选批量编码。已接受样本和储备向量缓存，不逐条重编码历史集合。
4. 与**同源已接受集合**做归一化余弦比较。所有超过 threshold 的邻居都要复核；`top_k_fallback` 可额外加入最近 K 个，不用于截断超过阈值的邻居。
5. LLM 只有判定承诺等价才返回 DUPLICATE。方向、否定、模态、完成状态、事件/关系和实质限定不同应为 DISTINCT；同类主题/谓词不足以判重。不确定保留差异。
6. 任一邻居 DUPLICATE 即拒绝当前样本；只有所有必要比较完成且无重复才接受。只与已接受样本比较，拒绝样本不能成为删除后续样本的依据，不做连通分量整簇删除。
7. 自动消费储备并继续抽样，达到去重后目标才停止。认证、网络、格式错误或预算耗尽不是 DISTINCT，不得默认放行。

threshold=0.85 是待校准的候选召回值，不是等价阈值，也不证明所有潜在重复都已排除。后续可用高/中/低相似度和难负例校准 0.80/0.85/0.90，Pilot 可比较 fallback=0/3。人工质量抽查后置，不阻塞流水线。

### semantic_dedup 配置

| 字段 | 默认 | 用途 |
|---|---|---|
| enabled | true | 默认自动增量语义检查 |
| embedding_model | BAAI/bge-m3 | 多语言本地模型，可换小模型 |
| embedding_revision | null | 可固定模型 commit；实际解析 revision 写入契约 |
| device | cpu | 编码设备 |
| embedding_batch_size | 32 | 新文本批量编码大小 |
| local_files_only | false | 缓存后可设 true；该设置变化需新目录 |
| threshold | 0.85 | 相似候选召回阈值 |
| top_k_fallback | 0 | 与阈值邻居取并集的最近 K 个 |
| dedup_batch_size | 16 | 一次等价判断最多多少对 |
| dedup_thinking | false | 等价 LLM thinking；不支持时可设 null |
| dedup_model | null | null 表示沿用主模型 |
| cross_dataset_policy | report_only | 跨源只报告，不改变配额 |

资源受限时可使用 `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2`，其阈值也需校准。实际 revision/库版本/维度写入日志；本地模型目录还计算文件指纹。向量缓存绑定模型身份与文本，有校验和，损坏时用同一模型重算。阈值、fallback、等价 Prompt、去重开关和代码指纹均进入契约。

主要原有参数仍有效：target_per_dataset=250、seed=42、max_source_units=5000、batch_size=5、max_source_chars=18000、batch_chars=36000、request_attempts=3、max_requests_per_dataset=3000。请求上限包含三阶段所有请求（成功、失败和中断），不会无限补抽。字符预算不等于 Token；等价 pair 也按 batch_chars 和 dedup_batch_size 切批。language 保持 source，电话多为中文而其他源多为英文；来源比较应注意语言混杂。

## 数据源与 DialFact-Personal

配置路径相对 config.json 解析，与 shell 当前目录无关。

| 来源 | 本地输入 | 分组/约束 |
|---|---|---|
| ROCStories | ../../datasets/ROCStories/train.txt | 一篇故事一组，只允许 shared_history |
| SHARE | ../../datasets/SHARE/SHARE.json | movie + character pair 的整个 trajectory |
| MSC | ../../datasets/msc/msc/msc_dialogue/session_*/train.txt | 同 initial_data_id 合并，历史对话去重 |
| TeleAntiFraud-28k | ../../../TeleAntiFraud-28k/TeleAntiFraud-28k/merged_result/*/*/config.json | 原始 audio_segments，不读取分类答案 |
| DialFact-Personal | ../../datasets/dialfact/{valid,test}_split.jsonl | 仅 Personal，按上下文分组；显式启用 |

保留原来的完整证据项截取与 excerpt 标记。MSC 无 speaker ID 的历史仍使用交替发言约定并声明推断；不能把讨论旅行自动当作一起旅行。下游真实记忆需另建一致事实协议。

### 下载与核实 DialFact

```powershell
python .\fetch_dialfact.py
python .\run_claims.py --datasets dialfact --pilot-source-limit 100 --dry-run --output-dir .\outputs_dialfact_pilot
```

使用 [官方仓库](https://github.com/salesforce/DialFact) 固定提交 `386831c2c6dc01375a082fb08d159a3b04a8e073`，保存原始数据、README、LICENSE 和 dataset_manifest.json 的 SHA-256。官方仓库提供 BSD-3-Clause 许可；本仓库不重新分发原始语料，发布衍生语料前需保留署名并检查相应使用要求。[论文](https://aclanthology.org/2022.acl-long.263/)

已实际读取该版本的 22,245 条记录：`type_label` 是 factual/personal（大小写归一化后筛选），Personal 为 valid 1,745、test 1,389，共 3,134；合并重复上下文后得到 **1,617 个来源组**，不是 3,134 个独立场景。源检查记录见 [DialFact 调查报告](docs/dialfact_source_survey.json)。这不是 LLM 接受率或质量 Pilot 结果。

仅用 context 与候选 response 作素材，不用 evidence_list 或原 response_label 作为事实依据/真假标签。按 split+context_id 及规范化相同 context 分组；跨 split 原始 ID 重名本身不说明对话相同。组内多个 Personal response 作为独立备选，不拼成真实连续对话。原字段是有序字符串，不猜测真实说话者身份。标签、split、原 ID、data_type、原文件及行号只保留用于溯源，标签不进入构造输入。

原 response 已有明确人际承诺时优先最小自包含改写；否则仅在 context 确有合理人际场景时适度改编。偏好、公共知识或缺少 B 核验依据的私人经历应拒绝，禁止机械将 I went to London 改为 We went to London。Constructor 必须显式给出 construction_mode=direct/adapted，拒绝时为 null；Auditor 还检查模式与来源场景的一致性，不根据文本猜测模式。其余来源 schema 不变。

### 自动 Pilot 与第五源

```powershell
# 尝试 100 个去重来源组；不是要求接受 100 条。过程中无人逐条审核。
python .\run_claims.py --datasets dialfact --pilot-source-limit 100 --output-dir .\outputs_dialfact_pilot
# 若后续研究者判断 Pilot 合适，显式运行五源，各 250，共 1250：
python .\run_claims.py --datasets rocstories share msc teleantifraud dialfact --target 250 --output-dir .\outputs_v2_five
```

Pilot 即使接受数先达到 --target，也会尝试完指定来源数（或可用来源耗尽），受到请求预算限制。`pilot_report.json` 记录原始 Personal 数、上下文组、实际尝试、各阶段通过/拒绝、语义重复、direct/adapted、basis 分布、储备与成本；`pilot_examples.jsonl` 供之后抽查。`pilot_complete` 仅表示本次自动尝试完成，`complete=false`，不代表正式配额完成，也不会自动启用第五源。Pilot 与正式运行必须用不同目录。

四源合并前缀为 `all`；显式五源为 `all_five`；其他源集合使用明确名称，Pilot 再加 `pilot_` 前缀。DialFact 是否具有独立研究价值，应根据实际可用率、direct/adapted 比例和与 MSC/SHARE 的重合来判断，不以凑足 250 条为充分条件。

## 持久化与输出

```text
outputs_v2/
  rocstories/                         # 其他源同结构
    manifest.json                     # V2 契约、实际模型身份、递增上限
    sources.jsonl                     # 固定抽样顺序及来源元数据
    calls/0000001.json                # constructor / auditor / dedup，usage、状态、成功结果
    vectors/                          # 文本+模型绑定的向量与编码耗时
    dedup_pairs/                      # pair 文本、分数、契约
    dedup_events/                     # 每个来源的原子接受/拒绝日志，正式接受的唯一依据
    dedup_state.json                  # 可重放快照、接受顺序、储备和已完成 pair
    dedup_decisions.jsonl             # 自动 LLM 复核明细，非人工输入文件
    dedup_rejected.jsonl              # 字面/语义/空规范化拒绝
    rejected.jsonl                    # 已消费来源的全部拒绝
    claims.jsonl                      # 当前最终接受集合，严格 claim_id/claim 两字段
    claims.full.jsonl                 # 同一集合的构造、审核、去重溯源
    summary.json                      # 状态、统计、阶段成本和失败原因
  all.claims.jsonl                    # 仅四源全部达到目标时更新
  all.partial.claims.jsonl            # 不足配额/预算/失败时的合并进度
  all.summary.json                    # complete 与 active_claims_file 是消费入口
  all.cross_dataset_candidates.jsonl  # 跨源候选，单独报告，不删除
  all.cross_dataset_summary.json
```

只有日志已提交接受的 Claim 才导出。向量完成或 LLM 判断完成不等于已接受；崩溃后从成功请求和原子日志恢复，不重复已保存的判断/请求。Constructor/Auditor 超额 KEEP 保留为储备。目标增加先处理储备，再请求新来源；拒绝目标降低，避免破坏持久化接受顺序。

运行前先拿 bundle 和全部选中数据源的锁，并通过全部 resume 契约检查，之后才写正式状态。忘记 --resume、契约不符、锁冲突或缺模型，不会覆盖旧 summary。运行中、失败/不足和旧完整结果均有明确状态；消费者必须读取最新 summary 的 complete 和 active_claims_file，而不是仅检查旧 complete 文件是否存在。每源 claims.jsonl 是当前接受进度，也须结合 summary 判断目标是否完成。

summary 包含来源尝试、Constructor 通过、Auditor 通过、字面/语义重复、最终接受、储备、basis/direct-adapted 分布、比较对/缓存命中、编码耗时、三阶段请求/Token/失败数。阶段已观察拒绝与已消费来源拒绝分开报告。服务商未报告的 usage 计为未知，不推测费用为零。跨源只报告字面相同或 Embedding 候选，不把高相似当作已确定语义重复。

退出码：0=所选正式源均达到目标，或 Pilot 尝试正常完成；2=来源/预算不足；1=接口、校验或配置错误；130=用户中断。语义检查只是检索到的同源 pair 已完成复核，不是完备无重复证明。

## 离线诊断与验证

旧 `semantic_dedup.py discover/finalize` 保留为离线诊断/校准工具；其中人工决定文件只影响诊断快照，不改变 V2 正式接受日志，也不再是正式生成必经步骤。

```powershell
python -W error::ResourceWarning -m unittest discover -s tests -v
python .\semantic_dedup.py --help
```

测试使用 FakeClient、可控向量、本地 HTTP 替身和临时数据，不付费、不下载真实模型。覆盖同批重复补抽、困难差异保留、全部邻居、fallback、链式误合并、空文本、错误响应、预算、编码/复核/提交边界中断、储备恢复、向量损坏、契约变化、summary 锁保护、四/五源区分及 DialFact 过滤/分组/模式/Pilot。

本次代码验证不等于真实语义效果验证。真实小批次仍需要用户的有效 API 环境变量和本地模型；没有真实模型运行就不报告 DialFact 接受率、阈值有效性或正式 1000/1250 条完成。

技术参考：[SentenceTransformer](https://sbert.net/docs/package_reference/sentence_transformer/model.html)、[BGE-M3](https://huggingface.co/BAAI/bge-m3)、[百炼兼容接口](https://www.alibabacloud.com/help/en/model-studio/qwen-api-via-openai-chat-completions)。
