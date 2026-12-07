> **基础搜索实验修订（2026-11-25，v4.1.0）**：请使用 [CFQG_FUNDAMENTAL_ALGORITHM](CFQG_FUNDAMENTAL_ALGORITHM/)，包含 Random/BFS/DFS、共享初始化、仅搜索模式、逐动作收益与成本分析、120/880 清单工具。下文保留历史 V1 说明。

# CFQG V1 反事实挑战自动生成

按 `docs/implementation_baseline.md` 实现 M1–M10：Claim 解析 → Core FE 分解 → 随机图搜索 → 批量可行性判断 → 全局 Family 归类 → K 条任务分配 → 自然对话挑战。

已包含你提供的 `rocstories_silver_v2.jsonl`，共 **48 条 claim**。默认随机抽 **3 条**，不放回抽样，每条最多搜索 **12 步**、ATOMIC 深度 **2**，默认计划生成 **3 条挑战**。英文 claim 默认生成中文问题，可修改语言配置。

## 1. 最快运行

需要 **Python 3.10+**。仅使用标准库，**不需要安装第三方依赖**。

在 PowerShell 中进入项目：

```powershell
cd "C:\Users\chen\Desktop\第二篇-陷阱题自动生成\CQFG_code_1106V1"
```

编辑根目录 **`config.json`**，至少填这三项：

1. `api.base_url`：服务商提供的 **OpenAI Chat Completions 兼容** API 地址，通常以 `/v1` 结尾。不要填网页聊天地址。程序自动补 `/chat/completions`，已填完整接口地址也支持。
2. `api.api_key`：填真实 API Key；也可留空，通过 `CFQG_API_KEY` 环境变量提供。
3. `model` 六个阶段的模型 ID：把所有 `SET_MODEL_ID` 改为服务商支持的模型名，初期可六处填同一个模型。

随机抽取 **5 条 claim** 运行：

```powershell
python scripts\run_claims.py --sample-size 5
```

其中 **5 就是你说的 x**，当前可填 1–48。也可把 `config.json` 的 `dataset.sample_size` 改为 x，以后直接执行：

```powershell
python scripts\run_claims.py
```

Windows 简便入口也支持参数：` .\run_windows.cmd --sample-size 5 `。

正式运行会向你配置的服务商发送 claim 和派生语义信息，并产生 API 费用。它不会自动启动论文评价、答案模拟或事实真伪判定。

## 2. 先检查程序

```powershell
# 检查正式配置、输入和静态资产，不发 API 请求
python scripts\run_claims.py --check-config

# 无需填写 Key 的模拟测试，不发 API 请求
python scripts\run_claims.py --mock --sample-size 2

# 自动化测试，使用离线响应和传输替身
python scripts\run_tests.py
```

模拟模式使用固定借车样例和合成响应，**只检查软件流程**，不会根据输入内容生成真实语义结果，不能拿它评价生成效果。模拟/真实缓存隔离，模拟结果带有 `mock: true`。

## 3. 完整配置说明

**所有选项都集中在 `config.json`**，`config.example.json` 是不含真实密钥的备份模板。JSON 不支持注释，不要删掉未使用字段。配置中的相对路径相对于配置文件目录；命令行 `--input/--output` 相对于当前工作目录。

| 字段 | 用途 |
|---|---|
| `project` | 实验名称，写入运行记录 |
| `target_language` | 前提和问题的语言，默认 `Simplified Chinese` |
| `api.base_url` | Chat Completions 兼容接口基础地址 |
| `api.api_key` | 可直接填写 Key；日志、配置快照和报错会脱敏 |
| `api.api_key_env` / `base_url_env` | 优先读取的环境变量名，默认 `CFQG_API_KEY` / `CFQG_BASE_URL` |
| `api.timeout_seconds` | 单请求超时，默认 120 秒 |
| `api.max_transport_retries` | V1 固定 0；失败也计预算，禁止隐式重试 |
| `api.send_temperature` | 不接受 temperature 的模型设为 false |
| `api.token_limit_field` | `max_tokens`、`max_completion_tokens` 或 `none`，按服务商要求选择 |
| `api.extra_body` | 附加请求字段，例如服务商自定义的推理开关；以服务商文档为准 |
| `api.extra_headers` | 附加请求头，值不写日志；不可覆盖 Authorization/Content-Type/Host |
| `api.allow_insecure_http` | 默认 false；本地 HTTP 服务才按需开启 |
| `model.initialization/decomposition/expansion/feasibility/family/generation` | 六个阶段各自的模型 ID，可全部相同 |
| `dataset.input_path` | 输入文件，默认你提供的 JSONL |
| `dataset.sample_size` | 随机抽取的 x，默认 3 |
| `dataset.sampling_seed` | **抽哪些 claim** 的种子，默认 42 |
| `dataset.claim_field` / `id_field` | 输入字段名，默认 `claim` / `claim_id` |
| `random_seed` | **搜索/分配** 种子，与抽样种子独立，按 claim ID 派生 |
| `output.root` | 自动新建运行批次的父目录，默认 `runs` |
| `registry_path` / `prompts_path` | 完整关系表和原方案 Prompt 的位置 |
| `search.max_expansion_calls` / `max_atomic_depth` | 默认 12 / 2，V1 可缩小，不可超过 12 / 2 |
| `search.checkpoints` | 默认 `[0,3,6,9,12]`；提前结束不生成未来检查点 |
| `search.targets_per_expansion` / `max_attempts_per_action` | V1 固定 1 / 1 |
| `search.action_sampling` | V1 固定 `uniform_over_legal_actions`，在全部合法动作中均匀抽样 |
| `search.semantic_node_merge` / `online_feasibility` | V1 固定 false / false |
| `decomposition.max_calls_per_claim` | 含初始节点最多 16 次，可缩小，0 表示不分解 |
| `decomposition.max_calls_per_node` / `process_on_admission` | V1 固定 1 / true |
| `feasibility.batch_size` | 判断批大小，默认 10 |
| `feasibility.checkable_aspect_required` / `compute_valid_in_program` | V1 固定 true / true，三项均 yes 才 valid |
| `feasibility.use_cache` / `cache_path` | 相同语义输入的判断缓存及位置，不缓存 Family |
| `family.clustering` / `require_exactly_one_group_per_valid_candidate` | V1 固定 `global_after_search` / true |
| `family.max_input_characters` | 默认 180000 字符，超出明确失败，不偷偷分块；字符数不是模型 token 数 |
| `generation.target_k` | 每条 claim 计划生成的题数，默认 3 |
| `generation.cover_distinct_families_first` / `reuse_family_if_needed` | V1 固定 true / true |
| `generation.previous_premises_context_if_reusing` | V1 固定 true，成员复用时传入已生成前提 |
| `generation.max_format_retries` | V1 固定 0，失败保留并报告实际成功数量 |
| `llm_sampling.<阶段>_temperature` | 六个阶段的温度；由 send_temperature 控制是否发送 |
| `llm_sampling.max_output_tokens.<阶段>` | 每阶段输出上限，截断响应保留并报错 |
| `candidates.exclude_primary_root` | 默认 true：主根只作背景 |
| `candidates.include_other_initial_roots` | 默认 true：非主根可作为候选 |
| `logging.record_full_prompts/record_raw_responses/record_usage` | 默认全部 true，控制保留的明细 |
| `logging.replayable_event_log` | V1 固定 true |
| `logging.console_progress` | 可选，默认 true；每次请求显示阶段、耗时和思考 token 数，便于识别耗时步骤 |
| `pricing.input_per_million/output_per_million/currency` | 每百万 token 的价格/币种，可选；默认价格 0 表示不估算金额 |

密钥只由 HTTP 请求头发送，不进入 Prompt。环境变量示例：

```powershell
$env:CFQG_API_KEY = "你的API密钥"
```

环境变量优先于配置 Key/地址。程序**不会自动读 `.env`**。`config.json` 已加入 `.gitignore`，填写真实 Key 后请保留在本地。

请求格式参考 [Chat Completions 官方接口文档](https://developers.openai.com/api/reference/resources/chat)。仅支持兼容接口；只有网页会话、仅 Responses、Anthropic 原生等接口需另配兼容网关。程序不会自动换服务商/模型来掩盖错误。

## 4. 抽样及输入

```powershell
# 换一组样本
python scripts\run_claims.py --sample-size 10 --seed 2026

# 全部 48 条，处理顺序仍由抽样种子决定
python scripts\run_claims.py --all

# 替换输入
python scripts\run_claims.py --input "D:\data\claims.jsonl" --sample-size 5

# 六阶段统一模型，并指定新结果目录
python scripts\run_claims.py --model "你的模型ID" --sample-size 5 --output runs\pilot01
```

JSONL/NDJSON 每行一个记录：

```json
{"claim_id":"C001","claim":"I borrowed your car last week."}
```

也支持 JSON 列表、`{"claims":[...]}`，以及每行一条 claim 的 TXT。缺 ID 自动编号；重复 ID、空 claim、超量抽样会在发 API 请求前报错。

同样的数据顺序和抽样种子得到同样清单，存入 `selected_claims.jsonl`；相同图状态和搜索种子得到同样动作。**模型文本仍可能随机**，不保证真实重跑得到相同图。

## 5. 查看结果

每次新建批次，例如 `runs/run_20261106_153000_ab1234/`。

| 文件 | 内容 |
|---|---|
| `report.md` | 优先看它：Claim → Candidate → Aspect → 前提 → B 的话，含失败状态 |
| `results.csv` | 可在 Excel 打开的逐条汇总，UTF-8 BOM |
| `all_challenges.jsonl` | 带来源、路径、状态的挑战汇总 |
| `summary.json` | 数量、调用/token/耗时，区分最新尝试和全部历史尝试 |
| `selected_claims.jsonl` | 本批随机抽中的记录 |
| `batch_manifest.json` | 输入/配置/Prompt/Registry 指纹，抽样和运行历史 |
| `claims/.../attempt_001/` | 每条 claim 的完整运行记录 |

单条记录含 `graph_initial.json`、`graph_final.json`、`events.jsonl`、`checkpoints/step_00/03/06/09/12.json`、`candidates.jsonl`、`feasibility.jsonl`、`feasibility_errors.jsonl`、`families.json`、`allocations.json`、`challenges.jsonl`、`calls/Lxxxxx.json`、`run_manifest.json`。阶段提前失败时保留已完成文件和 `graph_at_failure.json`。

每次调用保留 Prompt、响应、usage 和耗时；格式失败/入图拒绝也有记录。服务商不返 usage 时统计 `usage_missing_calls`，不声称实际 token/费用为 0。配置价格仅供统一粗估；各模型价格不同需按逐请求记录计算。

`success` 表示 K 条格式有效输出；`partial` 表示部分生成失败；`no_feasible_family` 表示无可用 Family；`failed` 表示阶段失败。**success 不代表语义质量已获独立审核。**

## 6. 中断续跑

```powershell
# 保留既有终态结果，继续本批尚未处理的 claim
python scripts\run_claims.py --output runs\pilot01 --resume

# 对失败/部分成功/中断的 claim 另开 attempt_002 等重跑
python scripts\run_claims.py --output runs\pilot01 --resume --retry-failed
```

模拟批次需同样加 `--mock`。沿用保存样本；配置、输入、Prompt、Registry 和实际接口地址须一致（Key 可换）。改模型/Prompt/算法参数请另开批次。续跑以 claim 为单位，失败 claim 从初始化开始新尝试。旧结果和费用保留在历史中。

## 7. 前缀回放

```powershell
# 还原图、Slots 和 Candidates，不发 API 请求
python scripts\replay_prefix.py --run runs\pilot01 --steps 3 6 9 12

# 每个前缀重新判断/全局归类/分配/生成，产生新 API 请求
python scripts\replay_prefix.py --run runs\pilot01 --steps 3 6 9 12 --postprocess
```

`--run` 可指批次或单条 `attempt_001`；模拟后处理加 `--mock`。事件恢复与检查点逐一比较，不存在的步数明确报告。Family 每个前缀重新全局归类，完全相同的 Feasibility 可缓存；历史搜索与新增后处理开销分开。原配置/Prompt 不同时，不当成同一次前缀比较。

## 8. 已知边界和错误定位

- M1 的 user 输入只有 claim；不向模型提供故事正文、隐藏核验事实等元数据。
- 初始实体依靠有文本跨度依据的本地规则和 Core FE 显式值，借车例子能登记 `B's car`；开放域召回有限。
- 新角色只在有限的明确主动句模式恢复；不继承父角色。中文/被动句/复杂句不确定则保留 none。
- 实体子类型依赖保守词表，未知时跳过要求子类的关系。
- Admission 校验结构，不等于完整自然语言关系审核。Registry 缺 `allowed_target_kinds` 时用三种基本 kind 并记录 warning，不改写原表。
- Feasibility 任一批失败时整条后处理明确失败，不只挑成功子集归类。
- Family 不足 K 时先用不同成员，再复用同成员；可记录精确重复和 `possible_redundancy`，没有额外质量 Judge。
- 生成器不知道现实前提真伪。受控实验需另外设相反参考事实，真实使用需由 B 核对。

401/403 检查 Key/权限；404 检查地址/模型名；400 检查 temperature/token 字段/附加参数；429/超时可稍后显式重跑失败 claim。输出截断则查看 `calls`，增大对应输出上限后另开批次。

代码在 `src/cfqg/`，原方案 12 份 Prompt 在 `prompts/`，完整 23 条关系在 `config/atomic_registry_v1_1.json`，开发方案快照在 `docs/implementation_baseline.md`。

## 9. 2026-11-06 运行修复

实际百炼运行曾在 Feasibility 输出 `[/<C1>]` 时失败。现已将 Prompt 中的候选标签示例明确为 `[C1]...[/C1]`，解析器只对候选标签中的这类多余尖括号做确定性规范化，原始回复保留，修正写入事件日志。ID、顺序、完整性、yes/no 和字段校验仍然严格执行，不新增格式修复 API 调用。

百炼 Qwen3.7 Flash 默认会生成思考内容，多阶段顺序调用会明显累积耗时。对已配置的百炼模型，可用 `api.extra_body: {"enable_thinking": false}` 关闭思考；此选项会影响全部六个模块。它是模型运行设置，做实验比较时应在记录中保持一致，不能把两种模式视为相同实验条件。通用配置模板不自动加入这个服务商专用字段。

每次 API 请求现在显示开始/完成、阶段、耗时及思考 token 数。Ctrl+C 会结束当前调用的日志记录，并将未返回的 usage 标为未知。旧批次不会被覆盖；修改思考模式或 Prompt 后请启动新批次。

Family 的候选成员分区完整通过校验后，组顺序和 F 编号由程序按最早成员位置确定，不再只因模型的组排列不同而终止。不会改变组成员、增删分组或重做语义判断。若旧版运行仅因 `GROUP order must follow the earliest member` 失败，可执行 `python scripts\recover_family_order.py --run <批次目录>`：复用已有搜索、判断和原始分组回复，只新增原本尚未执行的题目生成请求。旧失败 manifest 会保存到该 claim 的 `recovery/`，调用/费用累计保留。


## CFQG C-design v0.3

新版入口为 `co_explore_v03`。完整配置见 `config.co_explore_v03.example.json`。环境与以下命令均从仓库根目录运行。

### 安装和确定性验证

```powershell
python -m pip install -e '.[co-explore]'
python scripts/run_tests.py
python -m cfqg.co_explore_v03 --mock --claim "我是你的小学同学。" --output-dir runs/v03-mock
```

### 真实模型和批量对比

从 `config.example.json` 复制生成本地 `config.json`，填写兼容 Chat Completions 的 `api.base_url`，在环境中设置 `CFQG_API_KEY`。共享模型取 `config.co_explore_v03.example.json` 的 `model`，为空时取 `config.json` 的 `model.generation`。复制新版配置后即可调整模型、温度、预算、随机种子、输出上限及 FGD。所有实际模型请求共用这一套设置。对于本地 FST/FrameNet，使用已有 CFQG V2 推理环境，安装 `.[co-explore]`，在新版配置的 `fgd` 中填入本地 FST 目录和含 FrameNet 1.7、WordNet、OMW 的 `nltk_data` 目录。本地 FGD 优先分解并提交 Core FE，在同一优先级按 Frame 轮转。默认允许带独立预算检查的模型 fallback，可在配置中设置 `fgd.fallback_enabled=false`。有效启用状态写入每次运行的 manifest。

```powershell
Copy-Item config.co_explore_v03.example.json config.co_explore_v03.local.json
python -m cfqg.co_explore_v03 --claim "我以前用 Git 管理过项目代码。" --config config.co_explore_v03.local.json --provider-config config.json --output-dir runs/v03
$claims = "CFQG_FUNDAMENTAL_ALGORITHM/results/search28_20261126/raw/claims_28.jsonl"
python -m cfqg.co_explore_v03 --claims $claims --limit 2 --compare --config config.co_explore_v03.local.json --provider-config config.json --seed 42 --output-dir runs/v03-compare
```

`--compare` 为每条 Claim 运行 `co_explore_v03`、`direct_llm`、`reasoning_direct`、`open_semantic_search`、`strong_search_agent`。`open_semantic_search` 在执行开放语义操作前有同样的初始 Target 发现机会。历史的先搜索版本仍可通过 `--method semantic_search` 单独运行。也可用 `--method` 选一个公平比较方法。JSONL 每行使用 `claim_id` 和 `claim`，支持同结构 JSON 数组，评测标签和其他元数据留在输入数据中。每个方法和样本单独记账，`comparison_seed_*.json` 汇总候选数、输出数、调用和 token 等工程指标。用完相同上限内的不同实际预算是正常结果。

单次运行产出 Challenge、Target、语义图、推理路径、Action 缓存、模型账本、事件轨迹及 manifest。将 `output.save_raw_model_io` 设为 `false` 可保存调用元数据和严格计量，同时省去模型 Prompt 与原始响应。对比汇总中的数量是候选及输出条数，质量评价和形式验收另行记录。详见 `IMPLEMENTATION_PLAN.md` 和 `IMPLEMENTATION_REPORT.md`。

### 严格开放搜索消融

`--no-guided-actions` 适用于单独运行 `co_explore_v03`。调度器只从不带 scope 的开放池执行动作。可通过 `--cache-feedback` 或 `--no-cache-feedback` 显式选择历史结果是否向新请求或重试请求反馈。关闭缓存反馈时，同一次新执行的超限批次仍可按预算完成交付，也可将 `search.max_replay_steps` 设为 0 以停用额外交付。两种设置均写入 manifest。

```powershell
python -m cfqg.co_explore_v03 --claims $claims --limit 2 --method co_explore_v03 --no-guided-actions --cache-feedback --config config.co_explore_v03.local.json --provider-config config.json --output-dir runs/v03-open-cache
python -m cfqg.co_explore_v03 --claims $claims --limit 2 --method co_explore_v03 --no-guided-actions --no-cache-feedback --config config.co_explore_v03.local.json --provider-config config.json --output-dir runs/v03-open-no-cache
```

结果中的 `stop_reason` 记录搜索停止原因，`failure_reason` 则区分空目标、推理或生成无效、输入过长和预算不足。Target 的 `provenance.delivered_refs` 是程序可验证的本轮引用，`provenance.search_support` 记录模型对具体支持的说明。
