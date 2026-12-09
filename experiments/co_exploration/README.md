# CFQG 双空间离线验收

本目录保存六条脚本应答、运行驱动和原始日志。FGD 资产可用时由实际本地 Frame Semantic Transformer 和 FrameNet 解析每个新节点。Claim Adapter、Reasoning、ATOMIC Expansion 的模型应答取自固定脚本，供验证运行顺序、角色、条件和状态。

## 本地复跑

从仓库根目录运行。使用有 Pydantic 2、FST 和 FrameNet 依赖的 Python 环境。以下资产路径适用于当前工作区。

```powershell
$repo = (Get-Location).Path
$env:PYTHONPATH = "$repo;$repo/src"
$env:HF_HUB_OFFLINE = '1'
$env:TRANSFORMERS_OFFLINE = '1'
$env:OMP_NUM_THREADS = '2'
$env:MKL_NUM_THREADS = '2'
$assets = '../CFQG_1201/CFQG_FUNDAMENTAL_ALGORITHM/learned_search/models'
python experiments/co_exploration/diagnose.py --fst-path "$assets/fst-base" --nltk-data "$assets/nltk_data" --output-dir runs/co-exploration-replay
python scripts/run_tests.py
```

验收脚本在运行期间阻断 socket 连接。省略本地资产参数可复现 `fgd_unavailable` 下的语义流程。`context_probe.json` 记录同一初始 Delta 在 1 节点和 120 节点图中的序列化大小。

## 独立 CLI

新入口为 `python -m cfqg.co_explore_v04.coexplore`。单条 Claim 支持 `--context` 输入用户已提供的背景，`--config` 指定预算，`--fst-path` 与 `--nltk-data` 指定本地 FGD。`--fixture` 接收按阶段排列的 JSON 应答数组。真实 Provider 入口用 `--provider-config config.json` 替换 `--fixture`，获得本次运行授权后再使用。每条默认最多 6 次模型请求、12,000 token、3 轮 Reasoning、2 次 ATOMIC Expansion，每次 Expansion 最多 5 个候选。

```powershell
$case = (Get-Content experiments/co_exploration/cases.json -Raw -Encoding utf8 | ConvertFrom-Json)[0]
$fixture = Join-Path $env:TEMP 'cfqg-co-explore-school-fixture.json'
$case.replies | ConvertTo-Json -Depth 20 | Set-Content -LiteralPath $fixture -Encoding utf8
python -m cfqg.co_explore_v04.coexplore --claim $case.claim --claim-id $case.id --config config.co_exploration.example.json --fixture $fixture --fst-path "$assets/fst-base" --nltk-data "$assets/nltk_data" --output-dir runs/co-exploration-single
```

[实施报告](../../CO_EXPLORATION_IMPLEMENTATION_REPORT.md) · [逐轮证据索引](EVIDENCE.md)
