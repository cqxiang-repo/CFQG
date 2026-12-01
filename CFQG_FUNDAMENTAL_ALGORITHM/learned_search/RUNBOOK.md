# CFQG V2.0 Pilot 手动运行指南

在 `CFQG_1201` 仓库根目录打开 PowerShell。各命令独立执行，每次使用新的输出目录。训练恢复使用原有训练目录。

```powershell
$entry = 'CFQG_FUNDAMENTAL_ALGORITHM.learned_search'
$v2 = 'CFQG_FUNDAMENTAL_ALGORITHM/learned_search'
$art = "$v2/artifacts"
```

## 1. 环境

先确认已安装 Conda，再创建使用 Python 3.11 和 pip 的 `cfqg-v2` 环境。审计只用标准库。Mock 和 AFIT 需要 PyTorch。

```powershell
conda create -n cfqg-v2 python=3.11 pip
conda activate cfqg-v2
python --version
python -m pip install -r "$v2/requirements.txt"
python -m unittest discover -s "$v2/tests" -t . -v
```

如果已安装 Conda，但 PowerShell 提示激活前需要初始化，在能运行 `conda` 的终端执行 `conda init powershell`，重新打开 PowerShell 后再激活环境。以后每次打开新终端执行本指南，先运行 `conda activate cfqg-v2`。 [Conda 环境管理文档](https://docs.conda.io/projects/conda/en/latest/user-guide/tasks/manage-environments.html)

真实模式单独安装依赖。GPU 按目标硬件选择 PyTorch wheel，设备默认 `cpu`，可切换到 `cuda:0`。环境安装需要下载依赖包，无 LLM API 费用。

```powershell
python -m pip install -r "$v2/requirements-real.txt"
python -m pip check
```

## 2. 下载资产

三个命令分别准备 FST-base、FrameNet 1.7 及 FST 的 WordNet/OMW 词法依赖、冻结 E5-small。需要网络和磁盘，无 LLM API 费用，无需 GPU。按需单独重试。

```powershell
python -m $entry download-assets --asset fst --confirm-download
python -m $entry download-assets --asset framenet --confirm-download
python -m $entry download-assets --asset encoder --confirm-download
```

核对 `models/fst-base`、`models/e5-small` 的权重、tokenizer 和 `cfqg_asset.json`。模型快照按配置中的提交 SHA 固定。语料位于 `models/nltk_data/corpora`，真实 FST 启动前检查三个语料。

`download-assets --asset framenet` 可使用现有 HTTPS 代理。它只请求三个固定的官方 ZIP，校验大小及 SHA-256 后，再用 NLTK 解包 FrameNet。若 Replay 曾因缺少语料而退出，下载成功后改用新的输出目录，例如 `"$art/replay_real_02"`。

## 3. 历史审计

```powershell
python -m $entry audit --output "$art/audit"
```

默认读取 `CFQG_FUNDAMENTAL_ALGORITHM/results/search28_20261126/raw`。可用 `--raw` 指向相同布局的目录，内含 `bfs_28`、`dfs_28`、`random_28` 和 `shared`。检查 `trace_audit.{json,csv,md}` 的可靠前缀长度、投影状态、节点/动作过滤原因、Relation 频数、版本和成本。`projected_actions` 大于零表示该轨迹有潜在监督动作，最终有效标签在语义重放后确定。为三组开发划分选择至少三个不同 Claim 的轨迹。审计的 `pilot_claim_split.json` 供参考，构建阶段基于选中且有可用标签的 Claim 冻结实际划分。无 API 费用，无需 GPU。

## 4. Mock 在线测试

```powershell
python -m $entry --config "$v2/configs/pilot.v2.json" run --mock --claims "$v2/examples/mock_claims.jsonl" --limit 3 --output "$art/mock_search"
python -m $entry --config "$v2/configs/pilot-e2e.v2.json" run --mock --claims "$v2/examples/mock_claims.jsonl" --limit 3 --output "$art/mock_e2e"
python -m $entry analyze --runs "$art/mock_e2e" --output "$art/mock_analysis"
```

检查 `batch.json` 的三条运行和 `claim_*` 内的 `steps.jsonl`、`graph.json` 和 `run_manifest.json`。默认每条预算 5，第 5 步为固定间隔随机探索。Mock 分数和输出仅用于软件验收。更完整的合成重放、训练、评价和生成测试通过 unittest 运行。无 API 费用，CPU 可运行。

## 5. 真实模式配置

选择搜索验证模板 `pilot.v2.json` 或完整端到端模板 `pilot-e2e.v2.json`。前者关闭生成，后者开启生成且 K=3。保持模板与本地配置同目录，使模型路径继续按配置目录解析。

```powershell
if (-not (Test-Path "$v2/configs/pilot.local.json")) {
  Copy-Item "$v2/configs/pilot.v2.json" "$v2/configs/pilot.local.json"
}
if (-not (Test-Path "$v2/configs/baseline.local.json")) {
  Copy-Item 'CFQG_FUNDAMENTAL_ALGORITHM/BFS/config.search.example.json' "$v2/configs/baseline.local.json"
}
$real = "$v2/configs/pilot.local.json"
```

将 `pilot.local.json` 的 `baseline_config` 设为 `baseline.local.json`，把 `allow_real_api` 设为 `true`。在 `api_models` 或基线配置的 `model` 中设置 `initialization`、`decomposition`（fallback）、`expansion`、`family`（联合 IFM）和 `generation` 的模型。API 密钥通过进程环境变量 `CFQG_API_KEY` 提供，端点按需使用 `CFQG_BASE_URL`。计价与每阶段生成 token 上限在基线配置中填写，各阶段输入长度及逻辑调用上限在新版配置中填写。

如需让 fallback 和联合 IFM 使用第二个服务，在 `pilot.local.json` 中设置 `fgd_ifm_provider` 为 `fallback-ifm.local.json`，并在该文件填写 `base_url`、`model`、`api_key` 和 `api_key_env`。可以将 `api_key` 留空，并在 `api_key_env` 指定的环境变量中提供密钥。两个服务的模型、地址和密钥按阶段独立使用。混合服务的日志仍统计 token，统一费用估算留空。

在线 Pilot 默认为 5 次 Expansion、深度 3、FGD 上限 6、总逻辑调用上限 30。`ifm_format_retry: true` 允许格式异常在剩余预算内重试一次。启用时，初始化和每次扩展各预留 4 次调用，完成 5 次扩展并尝试生成 K=3 合计最多需要 27 次。切换到 30 次时设 `max_expansions=30`、`max_fgd_nodes=31`，搜索和 K=3 端到端分别预留 124 和 127 次。更低的上限可能提前结束搜索，已发现的 Family 仍可使用预留的生成调用。Replay 使用独立的调用和 FGD 预算。

## 6. 真实前缀重放

审查通过后手动执行第 6–10 节。以下命令选择原 Pilot 的三条完整历史轨迹，按投影后的顺序生成 v3 标签。默认不截取前缀。若只需诊断某条轨迹的前几步，可指定 `--max-steps` 和独立输出目录。

```powershell
python -m $entry --config $real replay --real --output "$art/replay_ifm_v3" `
  --trajectory 'bfs:ROCStories-596ee812b65e40b52a88:attempt_001' `
  --trajectory 'bfs:TeleAntiFraud-28k-9678a459b015d40cb9eb:attempt_001' `
  --trajectory 'bfs:MSC-085307f1b05fc4da1644:attempt_001'
```

核对每条轨迹的标签数、技术未知及调用成本。Replay 有效前缀会写盘，`partial` 或 `failed` 需要阅读 `error`。未执行的后续动作不计入 `unknown_rows`。若某个 Claim 没有有效标签，三条 Claim 无法组成三个非空划分，先检查该轨迹的失败调用。

```powershell
$replay = Get-Content "$art/replay_ifm_v3/replay_summary.json" -Encoding UTF8 -Raw | ConvertFrom-Json
$replay | Select-Object status, valid_rows, unknown_rows
$replay.trajectories | Select-Object id, projected_actions, valid_samples, unknown_samples, error | Format-List
$replay.trajectories | ForEach-Object {
  $run = Get-Content "$art/replay_ifm_v3/$($_.directory)/run_manifest.json" -Encoding UTF8 -Raw | ConvertFrom-Json
  $run.totals | Select-Object api_requests, calls_by_stage, input_tokens, output_tokens, total_tokens, usage_missing_calls, estimated_cost | Format-List
}
```

技术中断时，在相应 `trace_*/events.jsonl` 检索 `parser_result` 和 `ifm_format_retry`，用调用 ID 对照本地 `calls/*.json` 中的请求、回复和 usage。需要诊断重跑时，用新目录指定单条轨迹。构建时只采用选定的 v3 有效记录。费用 `null` 表示缺少计算总额所需的用量或定价资料。

终端会显示轨迹和步骤进度、本地 FST、远程模型请求、已保存的训练标签及停止原因。耗时中的步骤每 15 秒输出一次等待提示。统计训练数据时看 `replay_summary.json` 的 `valid_rows`，`unknown_rows` 单独记录失败或中断。Ctrl+C 会汇总已写入的有效标签。IFM 输出的跨类型新分组会按检验类型和事件范围拆开，处理记录位于 `events.jsonl` 的 `ifm_new_groups_split` 事件。

IFM v3 在一次联合调用中给每个候选返回一个 `decision`。全通过时，正向对象必须包含明确的 `match`、`subject`、`attribute` 和 `condition`。没有额外限制时，模型使用 `"NONE"`。拒绝时明确列出三项门槛。`UNRESOLVED`、语义不兼容或重试后仍无法读取的回复会终止当前轨迹。构建训练数据时只读取与当前 v3 语义指纹相同的 Replay 数据。

## 7. 构建 AFIT 数据

```powershell
python -m $entry --config $real build --real --outcomes "$art/replay_ifm_v3/action_family_outcomes.jsonl" --output "$art/dataset_ifm_v3"
```

可用 `--group-manifest` 提供 JSONL，每行包含 `claim_id` 与 `group_id`，可加 `claim` 供核对。同源故事和已审核的近重复 Claim 应共享组 ID。规范化文本完全相同的 Claim 自动合组。检查 `dataset_manifest.json`、`claim_split.csv`、各 split 哈希、类别分布和 `excluded.jsonl`。Pilot 的 `test.jsonl` 是开发留出组。该步骤无 API 费用，无需 GPU。修复输入后用新目录重建。

## 8. 训练 AFIT

```powershell
python -m $entry --config $real train --real --dataset "$art/dataset_ifm_v3" --output "$art/train_ifm_v3"
```

检查 `training_manifest.json`、`training_log.jsonl`、`best.pt` 和 `last.pt`。训练使用本地冻结 E5 编码。GPU 可选，无 LLM API 费用。中断后保留原配置、数据和目录，有 `last.pt` 时可恢复。

本轮 v3 流程用当前配置严格匹配新数据。历史 `--saved-pilot` 参数仅用于归档 Pilot 的离线复核，复核时校验原划分、样本与哈希，且评价 checkpoint 须对应同一份数据清单。

```powershell
python -m $entry --config $real train --real --resume --dataset "$art/dataset_ifm_v3" --output "$art/train_ifm_v3"
```

## 9. 评价 AFIT

```powershell
python -m $entry --config $real evaluate --real --dataset "$art/dataset_ifm_v3" --checkpoint "$art/train_ifm_v3/best.pt" --split test --output "$art/eval_ifm_v3_test"
```

检查 `evaluation.json` 和逐样本 `predictions.{jsonl,csv}`。单类的 AUROC 为 `null`。该命令评价 Pilot 开发留出组，无 LLM API 费用，GPU 可选。失败时用新目录重跑。

## 10. 真实在线 Pilot

在同一份真实配置上设置运行选项和新 checkpoint。`check-checkpoint` 使用本地 E5 加载权重，校验当前真实指纹、数据划分哈希和 checkpoint 对应的数据清单。该命令无 API 调用，成功后再执行端到端搜索。

```powershell
$online = Join-Path (Resolve-Path "$v2/configs") 'pilot-e2e-ifm-v3.local.json'
$cfg = Get-Content $real -Encoding UTF8 -Raw | ConvertFrom-Json
$cfg.search.policy = 'afit'
$cfg.search.max_expansions = 5
$cfg.search.max_fgd_nodes = 6
$cfg.search.challenge_enabled = $true
$cfg.search.challenge_k = 3
$cfg.limits.max_calls = 30
$cfg.assets.checkpoint = '../artifacts/train_ifm_v3/best.pt'
[IO.File]::WriteAllText($online, ($cfg | ConvertTo-Json -Depth 30), [Text.UTF8Encoding]::new($false))
python -m $entry --config $online check-checkpoint --dataset "$art/dataset_ifm_v3"
```

从新版 Pilot 开发留出组取一条 Claim，只传原 Claim ID 和文本。人工验收时检查 5 次 Expansion、挑战个数、Family 缺额、主动拒绝和技术失败。该命令会产生真实 API 调用。

```powershell
$row = Get-Content "$art/dataset_ifm_v3/test.jsonl" -Encoding UTF8 -TotalCount 1 | ConvertFrom-Json
$claimPath = Join-Path (Resolve-Path $art) 'pilot_ifm_v3_dev_claim.jsonl'
$claim = @{ claim_id = $row.claim_id; claim = $row.claim } | ConvertTo-Json -Compress
[IO.File]::WriteAllText($claimPath, "$claim" + [Environment]::NewLine, [Text.UTF8Encoding]::new($false))
python -m $entry --config $online run --real --claims $claimPath --claim-id $row.claim_id --output "$art/run_ifm_v3_dev"
```

核对批次报告和单条 `run_manifest.json` 中的 `search_status`、`search_stop_reason`、`expansion_attempts`、`generation_status` 及实际成功数。`steps.jsonl` 包含合法池、分数和 Family 前后状态，`challenges.jsonl` 包含核验者确认规则及生成状态。

### 复核旧 checkpoint 的离线 Mock 测试

需要本机原始 `dataset_pilot_full`、原始 `best.pt` 和已安装的 E5。脚本读取原数据清单以校验 checkpoint，使用合成 Claim、Mock FGD 和 Mock LLM，结果写入新的目录。

```powershell
python -m "$entry.pilot_checkpoint_mock" --config $real `
  --dataset "$art/dataset_pilot_full" --checkpoint "$art/train_pilot_full/best.pt" `
  --output "$art/run_pilot_checkpoint_mock_review"
```

### 可选训练组 Random 采集

将独立本地配置 `configs/random.local.json` 的 `search.policy` 设为 `random`，沿用同一语义环境。用已冻结的训练 Claim 作为输入。Random 不加载 AFIT 权重。

```powershell
python -m $entry --config "$v2/configs/random.local.json" run --real --claims "$art/augmentation_claims.jsonl" --training-split "$art/dataset_ifm_v3/dataset_manifest.json" --limit 3 --output "$art/random_augmentation"
python -m $entry --config $real build --real --outcomes "$art/replay_ifm_v3/action_family_outcomes.jsonl" "$art/random_augmentation/action_family_outcomes.jsonl" --frozen-split "$art/dataset_ifm_v3/dataset_manifest.json" --output "$art/dataset_extended"
```

Random 采集可能产生 API 费用。采集守卫检查训练 Claim ID 和文本哈希。扩充包含新 Claim 时需先冻结包含它们的训练组清单。

## 11. 分析与独立评价

```powershell
python -m $entry analyze --runs "$art/run_ifm_v3_dev" --output "$art/pilot_analysis"
```

输出 `analysis.{json,md}`、`runs.csv`、`coverage_online.csv` 和不含策略标识的 `targets_for_blind_review.jsonl`。统一评审者可按 `blind_id` 返回 JSONL，每行提供 `valid` 布尔值和有效目标的 `family_id`，无效目标的 Family ID 置空。Group ID 在 Claim 内使用。

```powershell
python -m $entry analyze --runs "$art/run_ifm_v3_dev" --judgments "$art/blind_judgments.jsonl" --output "$art/pilot_independent_analysis"
```

检查 `coverage_independent.csv` 和独立 Family 计数。分析命令无 API 费用，无需 GPU。独立评审成本另计。未知 usage 或价格以 `null` 报告，本地推理与 API 成本分别记录。
