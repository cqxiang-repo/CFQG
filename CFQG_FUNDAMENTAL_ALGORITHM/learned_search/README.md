# CFQG V2.0 Pilot

本目录提供历史轨迹审计、FrameNet-grounded Decomposition（FGD）、增量 Family 状态、历史前缀重放、AFIT 训练和评分，以及在线搜索和挑战生成。

- [手动运行指南](RUNBOOK.md)
- [开发报告与代码审查索引](DEVELOPMENT_REPORT.md)
- [搜索验证配置](configs/pilot.v2.json) · [完整端到端验证配置](configs/pilot-e2e.v2.json)

从仓库根目录运行。

```powershell
$entry = 'CFQG_FUNDAMENTAL_ALGORITHM.learned_search'
$v2 = 'CFQG_FUNDAMENTAL_ALGORITHM/learned_search'
python -m $entry --help
python -m $entry audit --output "$v2/artifacts/audit"
python -m $entry run --mock --claims "$v2/examples/mock_claims.jsonl" --limit 3 --output "$v2/artifacts/mock_run"
python -m unittest discover -s "$v2/tests" -t . -v
```

真实 Replay 和在线运行要求本地配置中开启 `allow_real_api`，并显式传入 `--real`。资产下载、数据构建、训练和实验各有独立命令。历史前缀先投影到在线图契约，再进行语义重放。投影统计和剩余风险见开发报告。
