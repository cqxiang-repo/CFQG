# CFQG V2.0 Pilot 手动运行指南

在 `CFQG_1201` 仓库根目录打开 PowerShell。各命令独立执行，每次使用新的输出目录。训练恢复使用原有训练目录。

```powershell
$entry = 'CFQG_FUNDAMENTAL_ALGORITHM.learned_search'
$v2 = 'CFQG_FUNDAMENTAL_ALGORITHM/learned_search'
$art = "$v2/artifacts"
```

## 1. 环境

建议 Python 3.11。审计只用标准库。Mock 和 AFIT 需要 PyTorch。已有 PyTorch 的 Python 环境可以直接运行离线测试。

```powershell
python -m venv .venv-cfqg-v2
& .\.venv-cfqg-v2\Scripts\Activate.ps1
python -m pip install -r "$v2/requirements.txt"
python -m unittest discover -s "$v2/tests" -t . -v
```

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
Copy-Item "$v2/configs/pilot.v2.json" "$v2/configs/pilot.local.json"
Copy-Item 'CFQG_FUNDAMENTAL_ALGORITHM/BFS/config.search.example.json' "$v2/configs/baseline.local.json"
$real = "$v2/configs/pilot.local.json"
```

将 `pilot.local.json` 的 `baseline_config` 设为 `baseline.local.json`，把 `allow_real_api` 设为 `true`。在 `api_models` 或基线配置的 `model` 中设置 `initialization`、`decomposition`（fallback）、`expansion`、`family`（联合 IFM）和 `generation` 的模型。API 密钥通过进程环境变量 `CFQG_API_KEY` 提供，端点按需使用 `CFQG_BASE_URL`。计价与每阶段生成 token 上限在基线配置中填写，各阶段输入长度及逻辑调用上限在新版配置中填写。

在线 Pilot 默认为 5 次 Expansion、深度 3、FGD 上限 6、总调用上限 30。初始化及每次扩展最多各预留三次调用，端到端模式另保留 K 次生成调用。切换到 30 次时设置 `max_expansions=30`、`max_fgd_nodes=31`。按最坏情况覆盖到预算上限时，搜索配置至少预留 93 次，K=3 的端到端配置至少预留 96 次。更低的安全上限可能提前结束搜索。开启生成时，已发现的 Family 仍可使用预留调用。Replay 有独立调用和 FGD 预算。

## 6. 真实前缀重放

审查通过后手动执行。以下三个示例 ID 均通过只读审计，亦可按报告选择四到五条不同轨迹。`--max-steps 5` 限制读取的历史步数，然后在该前缀内投影。选中前缀至少需要一个保留动作。

```powershell
python -m $entry --config $real replay --real --output "$art/replay_real" --trajectory 'bfs:ROCStories-596ee812b65e40b52a88:attempt_001' --trajectory 'bfs:TeleAntiFraud-28k-9678a459b015d40cb9eb:attempt_001' --trajectory 'bfs:MSC-085307f1b05fc4da1644:attempt_001' --max-steps 5
```

检查 `action_family_outcomes.jsonl`、`replay_summary.{json,csv,md}` 和每条 `trace_*/projection.json`，核对 `historical_step`、`projected_step`、过滤原因及契约版本。旧实体引用分支及其后代在语义重放前移除，旧版 outcomes、split 与 checkpoint 需重建。该阶段可能产生 fallback 和 IFM API 费用。GPU 可选。技术中断后，用新目录按轨迹 ID 重跑，再将选择的不重叠产物传给构建步骤。

## 7. 构建 AFIT 数据

```powershell
python -m $entry --config $real build --real --outcomes "$art/replay_real/action_family_outcomes.jsonl" --output "$art/dataset_real"
```

可用 `--group-manifest` 提供 JSONL，每行包含 `claim_id` 与 `group_id`，可加 `claim` 供核对。同源故事和已审核的近重复 Claim 应共享组 ID。规范化文本完全相同的 Claim 自动合组。检查 `dataset_manifest.json`、`claim_split.csv`、各 split 哈希、类别分布和 `excluded.jsonl`。Pilot 的 `test.jsonl` 是开发留出组。该步骤无 API 费用，无需 GPU。修复输入后用新目录重建。

## 8. 训练 AFIT

```powershell
python -m $entry --config $real train --real --dataset "$art/dataset_real" --output "$art/train_real"
```

检查 `training_manifest.json`、`training_log.jsonl`、`best.pt` 和 `last.pt`。训练使用本地冻结 E5 编码。GPU 可选，无 LLM API 费用。中断后保留原配置、数据和目录，有 `last.pt` 时可恢复。

```powershell
python -m $entry --config $real train --real --resume --dataset "$art/dataset_real" --output "$art/train_real"
```

## 9. 评价 AFIT

```powershell
python -m $entry --config $real evaluate --real --dataset "$art/dataset_real" --checkpoint "$art/train_real/best.pt" --split validation --output "$art/eval_validation"
```

检查 `evaluation.json` 和逐样本 `predictions.{jsonl,csv}`。单类的 AUROC 为 `null`。参数冻结后可评价 Pilot 开发留出组 `--split test`。无 LLM API 费用，GPU 可选。失败时用新目录重跑。

## 10. 真实在线 Pilot

准备 UTF-8 Claim-only JSONL，每行含 `claim_id` 和 `claim`。可选 `--source-manifest` 单独传入 `claim_id`、`source_dataset`。将 `assets.checkpoint` 指向实际 `best.pt`。按预期设定挑战生成开关。

```powershell
python -m $entry --config $real run --real --claims "$art/pilot_claims.jsonl" --limit 3 --output "$art/pilot_run"
```

可重复 `--claim-id` 精确选择 3–5 条。核对 `run_manifest.json` 与批次报告的 `search_status`、`search_stop_reason`、`generation_status`、Family 缺额、主动拒绝和技术失败数。Family 不足时仍可有成功挑战，详见实际成功数和 `challenges.jsonl`。检查 `steps.jsonl` 的合法池、分数、前后 Family 和标签，以及挑战输出中的核验者确认规则。该阶段可能产生 API 费用，GPU 可选。中断后选取需要补跑的 Claim 并新建目录。

### 可选训练组 Random 采集

将独立本地配置 `configs/random.local.json` 的 `search.policy` 设为 `random`，沿用同一语义环境。用已冻结的训练 Claim 作为输入。Random 不加载 AFIT 权重。

```powershell
python -m $entry --config "$v2/configs/random.local.json" run --real --claims "$art/augmentation_claims.jsonl" --training-split "$art/dataset_real/dataset_manifest.json" --limit 3 --output "$art/random_augmentation"
python -m $entry --config $real build --real --outcomes "$art/replay_real/action_family_outcomes.jsonl" "$art/random_augmentation/action_family_outcomes.jsonl" --frozen-split "$art/dataset_real/dataset_manifest.json" --output "$art/dataset_extended"
```

Random 采集可能产生 API 费用。采集守卫检查训练 Claim ID 和文本哈希。扩充包含新 Claim 时需先冻结包含它们的训练组清单。

## 11. 分析与独立评价

```powershell
python -m $entry analyze --runs "$art/pilot_run" --output "$art/pilot_analysis"
```

输出 `analysis.{json,md}`、`runs.csv`、`coverage_online.csv` 和不含策略标识的 `targets_for_blind_review.jsonl`。统一评审者可按 `blind_id` 返回 JSONL，每行提供 `valid` 布尔值和有效目标的 `family_id`，无效目标的 Family ID 置空。Group ID 在 Claim 内使用。

```powershell
python -m $entry analyze --runs "$art/pilot_run" --judgments "$art/blind_judgments.jsonl" --output "$art/pilot_independent_analysis"
```

检查 `coverage_independent.csv` 和独立 Family 计数。分析命令无 API 费用，无需 GPU。独立评审成本另计。未知 usage 或价格以 `null` 报告，本地推理与 API 成本分别记录。
