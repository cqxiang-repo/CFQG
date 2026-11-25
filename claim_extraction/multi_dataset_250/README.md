# Claim Construction V3.1：四源构建、知识基础审核与软覆盖反馈

ROCStories、SHARE、MSC、TeleAntiFraud 各生成 250 条最终接受的 Claim，共 1,000 条。模型仍为 `qwen3.7-flash`，Constructor thinking=true、Auditor thinking=false；Embedding 保持 BAAI/bge-m3、threshold=0.85、fallback=0。语言仍为 `source`，因此各来源可能使用不同语言。

V3.1 仅修订 Constructor、Auditor Prompt 及本说明。B 的知识基础必须来自合理既有经历、历史交流、直接观察或合理可访问的个人/共享记录；仅能搜索公开信息、联系机构、背景调查或继续询问 A 不足以准入。只要求合理的潜在知情基础，不确定实际事实值，也不生成检验目标。

Claim 必须脱离原故事、对话及 metadata 仍可理解核心命题；`It needs gas!` 这类缺少语义对象的表达应由 Constructor 在来源政策允许时最小补明，否则拒绝。Auditor 不改写候选。两份 Prompt 统一按主张本身的主要命题标注 coverage，例如 `You told me that you are a doctor.` 是 event，而非嵌套职业信息对应的 relation。仍沿用 `WRONG_COVERAGE_TAG`。

四源、每源 250 条目标、适配策略、软覆盖算法/比例、数据结构、语义去重、补抽、缓存、恢复和错误处理均保持 V3。不增加 LLM 阶段，不引入 DialFact，不生成 Slot、事实值、攻击策略或挑战。

## 运行

在当前 `multi_dataset_250` 文件夹及已安装依赖的 `cfqg` 环境中运行：

```powershell
# 仅检查四源读取：每源最多选择 1 个来源组，无 LLM 或 Embedding 推理。
python .\run_claims.py --dry-run --pilot-source-limit 1 --output-dir .\outputs_v3_1_preflight

# 用已配置的 DASHSCOPE_API_KEY 开始新一轮 V3.1，必须显式指定新目录。
python .\run_claims.py --datasets rocstories share msc teleantifraud --target 20 --output-dir .\outputs_v3_1

# 同一配置下，直接续补至每源 250；优先消费已审核储备。
python .\run_claims.py --datasets rocstories share msc teleantifraud --target 250 --output-dir .\outputs_v3_1 --resume
```

`config.json` 和 `run_250.ps1` 默认仍为 `outputs_v3`，本次不修改它们。V3.1 使用 Python 时必须传 `--output-dir .\outputs_v3_1`，使用 PowerShell 入口时必须传 `-OutputDir .\outputs_v3_1`。入口仍支持 `-DryRun`、`-Resume`、`-Target`、`-Datasets`、`-PilotSourceLimit`、`-NoSemanticDedup`。Python 3.10+，Embedding 依赖仍使用 `requirements-semantic.txt`。HTTP 客户端为标准库。

**V3.1 禁止续接 V2 或旧 V3 日志。** 保留 `outputs_v2_five`、`outputs_v3` 及 GitHub 上的 V2/V3 历史结果，使用新的 `outputs_v3_1`。现有运行契约已绑定完整 Prompt，新 Prompt 会产生不同签名；不得编辑 manifest、日志或兼容映射来绕过检查。底层 `run_version=claim_construction_v3` 和协议名保持不变，V3.1 是 Prompt 修订标记，以 Prompt 内容、签名及新目录隔离。模型、Prompt、代码、来源、覆盖配置、语言或去重设置变化需要另开目录；在原配置下增加 target、来源上限、请求上限或重试上限可续跑，不能减少这些上限。覆盖参考比例不随 target 改变。

API 只读取 `api_key_env` 指定的环境变量（默认 `DASHSCOPE_API_KEY`）。`CFQG_MODEL` / `DASHSCOPE_BASE_URL` 可覆盖模型和接口。不要把凭证、原始语料、模型缓存或付费调用日志上传到仓库。

## 构造与审核

协议为 `source_inspired_v2_knowledge_coverage`，运行版本为 `claim_construction_v3`。每个来源组最多接受一条。普通故事/对话允许与来源有关、内部自洽的局部改编和视角变化；电话必须保留实际说过的主张、方向、模态和核心含义。`evidence_quote` 必须是一个来源证据项中的连续原文，但不是改编场景或电话声称为真的证明。`source_is_verified_claim_memory=false` 保留。

一条 Claim 必须明确主张或预设一个可质疑的人际命题；如果命题成立，A 应有合理知情机会，B 应有独立核验部分相关事实的基础，同时有实质相关信息未给出。B 无需知道全部细节。不能仅用 metadata 中的历史交流替纯请求、偏好、邀请或新意愿补出主张。

- `Remember our camping trip?` 可以是有明确事件预设的 Claim。
- `You previously agreed to lend me your camera.` 可以表达已形成的承诺。
- `I like red.`、`Would you make me a coat?`、无既有约定的 `I will help you.` 不合格。
- `I am a bank employee.` 在缺少 B 独立核验基础时不合格；不能凭职业名编造个人业务历史。

Auditor 先看 Claim 本文，再检查参与者、知识依据、来源和标签；不接收覆盖偏好。两阶段模型审核不等同于人工真值。完整提示见 [constructor](prompts/constructor.txt) 和 [auditor](prompts/auditor.txt)。

## 标签与软覆盖

严格接口仍为两字段：

```json
{"claim_id":"...","claim":"I helped you repair your laptop."}
```

`claims.full.jsonl` 的 `construction` 增加以下主标签；拒绝记录必须为 null：

| 字段 | 枚举 |
|---|---|
| claim_form | event, relation, commitment, state, other |
| knowledge_basis | direct_participation, prior_communication, direct_observation, role_access, shared_record, other |
| scenario_tag | family, education, workplace, collaboration, professional_service, commerce, social_leisure, personal_assistance, general_conversation, other |

`verification_basis_type` 保留为 legacy 元数据，允许 shared_history/relationship/responsibility/other，不用于覆盖调度。标签由主张本身决定，不按关键词硬判。

`config.coverage` 必须完整且通过严格校验。默认参考计数：

| 来源 | event | relation | commitment | state + other |
|---|---:|---:|---:|---:|
| ROCStories | 170 | 55 | 20 | 5 |
| SHARE | 135 | 65 | 35 | 15 |
| MSC | 180 | 15 | 50 | 5 |
| TeleAntiFraud | 115 | 65 | 45 | 25 |

这些是归一化后的偏好参考，不是硬配额或已验证的数据分布。统计只读取原子接受日志恢复出的最终接受集合，不包含 Constructor 候选、审核储备或拒绝。

每批使用 `(n+1)*reference_proportion-count` 排序，并为后续来源做虚拟分配，避免整批首选相同。state/other 在参考中合计，但报告分别列出，other 不作为优先目标。每源独立，不依赖跨源运行顺序。某个 `(form, scenario)` 至少 5 条且占该 form 的 50% 时给出集中提示，最多提示 3 组；这不是重复判定，也不触发拒绝或额外补抽。

Hint 在付费请求前原子写入 `coverage_hints/<source-id-hash>.json`，包含 ID 和运行签名，拆批、重试、崩溃恢复时保持原值。文件损坏、签名不符或缓存候选缺少对应 hint 会明确报错。Hint 放在 Constructor JSON 记录内部，保留原两行 header 与顶层 ID 解析；Auditor 不接收 hint。`coverage.enabled=false` 仅关闭反馈，仍要求标签并输出统计。

## 来源与历史数据

| 来源 | 分组与政策 |
|---|---|
| ROCStories | 一篇故事一组；允许事件、关系、既有约定及有基础的状态，不再限 shared_history |
| SHARE | movie + character pair 全轨迹一组，不再固定优先共同回忆 |
| MSC | initial_data_id 跨 session 合并；历史对话发言者可能为交替推断，讨论旅行不等于共同旅行 |
| TeleAntiFraud | 一通电话一组；读取原始 audio_segments，优先有信任相关主张的一方，不用分类答案推断 A |

路径仍相对 config.json 解析。Loader、来源分组、固定 seed、完整证据项截取和来源溯源不变。

DialFact 从 V3 正式及 Pilot CLI 排除，`--datasets dialfact` 会明确报错。保留 `dialfact.py`、下载/调查工具、专属历史 Prompt 和 V2 归档用于历史分析；不删除数据。旧恢复工具仍受精确旧代码哈希约束，不能用它迁移 V2 到 V3。

## 去重、错误与续跑

原有流程保留：Constructor → Auditor → 同源字面去重 → BGE-M3 检索 → 必要 pair 的 LLM 等价判断 → 原子接受。没有新增 LLM 阶段。跨源始终 report_only。关系称谓或活动不同不能仅因标签相同而判为重复，集中告警也不影响 `AcceptanceState`。

保留单例对象机械包装、精确 ID/字段/quote 校验、有限重试和拆批。单条持续返回无效响应，或服务商明确拒绝内容时，写入 `skipped_sources.jsonl` 并继续补抽；认证、账号和网络故障仍明确停止。预算不足输出 partial，不能当成完成。`attempted` 是已观察的来源尝试数，`requests` 包含阶段请求，二者不是接受数。

已经成功的模型结果和已提交的接受日志会复用；未完成的网络请求无法保证服务端未计费。续跑先做锁和全部来源契约检查，再写正式状态，不通过旧兼容映射复用 V2。不要改 manifest、hint 或接受日志来绕过检查。

Embedding revision/本地快照解析、向量缓存、所有阈值邻居复核及储备机制均保持。threshold=0.85 是候选召回阈值，空判断日志不是全局语义无重复证明。

## 输出与报告

```text
outputs_v3_1/
  rocstories/                 # share/msc/teleantifraud 同结构
    manifest.json
    sources.jsonl
    coverage_hints/
    calls/ vectors/ dedup_pairs/ dedup_events/
    claims.jsonl              # 仅 claim_id、claim
    claims.full.jsonl         # 标签在 construction 内
    summary.json              # 原统计 + coverage + constructor_claim_form_counts
    rejected.jsonl
    skipped_sources.jsonl
  all.claims.jsonl
  all.partial.claims.jsonl
  all.coverage.json
  all.summary.json
  all.cross_dataset_candidates.jsonl
  all.cross_dataset_summary.json
```

全部四源 bundle 为 `all`；子集按来源命名，Pilot 加 `pilot_` 前缀。合并先核对 strict/full 的 ID、文本和数量与本次源 summary 一致，不读取旧 all_five。

覆盖报告包含 form/basis/scenario 边际分布、交叉计数、实际所选来源的参考比例、偏离项、集中告警和按 form 的典型样本。部分运行明确列出 missing_datasets 和 accepted_by_dataset；未运行源记为 null。软件 complete 仅表示配额及流程完成，不能解读为研究质量已通过人工验收。

消费结果请读取最新 `summary.active_claims_file`，不要仅检查旧完整文件是否存在。partial 不覆盖之前的完整 Claim 文件。可选跨源报告失败记录 `report_status=error` 和原因，仍发布成功 Claim；覆盖统计失败同样保留 Claim、令 `coverage_report=null` 并明确返回错误状态，不能声称报告已生成。旧报告文件可能保留，应以最新 summary 的引用和状态为准。

## 本次验证与后续检查

V3.1 复用 `tests/test_v3.py` 的五项针对性离线检查，每个工作流最多五个合成来源；另外离线核对两份 Prompt 的主标签定义一致，并检查当前 Prompt 会拒绝旧 V3 运行契约且不会改写其日志。未调用付费 API、真实 Embedding 或正式生成，不运行全套回归。Mock 和文本检查不能证明真实 LLM 的语义质量已达标，正式生成由研究者手动执行。

此前四源读取检查及 V3 实施验证保留在 [V3 历史验证记录](docs/v3_implementation_validation.json)，不是 V3.1 新的真实模型实验。

```powershell
python -W error::ResourceWarning -m unittest discover -s tests -p test_v3.py -v
python .\run_claims.py --dry-run --pilot-source-limit 1 --output-dir .\outputs_v3_1_preflight
```

真实生成后检查：是否仍误收纯请求或偏好；A/B 知识基础是否合理；电话是否保持实际声称；关系是否过度集中于家庭称谓；不同 form 和知识依据是否实际可达。覆盖不足先报告来源支持情况和筛选原因，不为了比例降质或编造事实。若修改 Prompt 或覆盖参数，使用新目录；否则可将 target 从 20 提高到 250 续跑。

已更新旧工程测试的 V3 fixtures，并保留坏 ID、内容拒绝、语义去重、缓存加载与历史 loader 等测试。未运行的测试不计为通过；FakeClient 通过也不证明真实 LLM 已掌握新的语义标准。
