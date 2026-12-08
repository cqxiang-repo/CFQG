# v0.4 Phase 1 修复验证

本目录的 11 条中文 Claim 是手工编制的诊断数据。脚本应答仅用于验证协议、状态和图数据，学术质量仍需独立检查。原 Phase 1 证据保留在其原目录。

## 复现本轮记录

从仓库根目录使用已安装 Pydantic 2 的 Python 环境执行。

```powershell
python -m pip install -e '.[co-explore]'
python -m unittest discover -s tests -p test_co_explore_v04_phase1.py -v
python -m unittest discover -s tests -p test_co_explore_v04_repairs.py -v
python scripts/run_tests.py
python -m unittest discover -s tests -p test_graph_registry.py -v
python experiments/v04_phase1_repair/diagnose.py --output-dir runs/v04-repair-replay
```

本地 FST/FrameNet 的两条烟测用同一脚本。填写本机已有的模型路径和 NLTK 数据目录，运行环境安装已有 FST 依赖。脚本对两个本地诊断都阻断了 socket 连接。为 Hugging Face 设置离线模式。

```powershell
$env:HF_HUB_OFFLINE = '1'
$env:TRANSFORMERS_OFFLINE = '1'
python experiments/v04_phase1_repair/diagnose.py --local-fst '/local/fst-base' --nltk-data '/local/nltk_data' --output-dir runs/v04-repair-local
```

每个输出目录包含 `semantic_run.json`、`llm_calls.jsonl` 和 `trace.jsonl`。后文索引指向这三类记录。真实本地运行仍用脚本模型应答。

## 真实模型小预算命令，获得授权后执行

配置 `real_budget.example.json` 固定模型 Qwen3.8-27B-1、每条 3 次请求、总 6,000 token、单次输出最多 512 token。关闭格式重试，单动作 1 次传输尝试。下面是每条 1 次分析和至多 1 次开放扩展的入口。根 State 可随分析回传情境。本轮没有执行这些命令。

```powershell
$phaseConfig = 'experiments/v04_phase1_repair/real_budget.example.json'
python -m cfqg.co_explore_v04 --claims experiments/v04_phase1/claims.jsonl --config $phaseConfig --provider-config config.json --open-steps 1 --output-dir runs/v04-repair-real-pair
foreach ($unseen in '我们以前是邻居。', '我们曾是同事。', '我有一辆二手车。') {
    python -m cfqg.co_explore_v04 --claim $unseen --config $phaseConfig --provider-config config.json --open-steps 1 --output-dir runs/v04-repair-real-unseen
}
```

手动抽查根 State 的情境化时，`--actions-file` 支持 `[["N0","contextual_episode"],["@episode","HasSubEvent"]]`。如果分析已评估过根的情境化，第一项只返回完成缓存。如果没有可用情境，`@episode` 要求的动作会记录为无效，CLI 返回非零。可直接使用快照中节点 ID 选择目标。

## 人工语义审核表

逐条审读原 Claim、Head、关系方向、Tail 及声明条件。对每个维度独立填写通过、失败或不确定，并记录理由。

| 运行/动作/候选 | Schema | Relation correctness | Claim consistency | Event specificity | New semantic content | 审核依据 |
| --- | --- | --- | --- | --- | --- | --- |
| 待审记录 | | | | | | |
| REPAIR_KNOW / Causes / 0 | 通过 | 失败 | 失败 | 通过 | 有新增，但与本次任务无关 | 认识 B 本身不能支持手工制造太阳能板的因果关系。 |
| REPAIR_MODAL / contextual_episode / 0 | 通过 | 失败 | 失败 | 通过 | 有新增，但证据不足 | 模态状态不等于共同在同一条街居住，程序拒绝无条件推论。 |
| REPAIR_OWNER / contextual_episode / 0 | 通过 | 有条件 | 有条件 | 通过 | 有新增 | 车辆所有权只给出背景。安排维护依赖 A 负责维护这项分支条件。 |

[实施报告](../../SEMANTIC_REPAIR_V04_REPORT.md)
