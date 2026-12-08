# CFQG v0.4 第一阶段语义诊断

从仓库根目录运行。需使用支持 Pydantic 2 的 Python 环境。开发输入只有两条 Claim，`claim_id` 仅供本地归档。三种执行途径的模型部分分别为表面 Mock、历史初始化回放加通用扩展 Mock、显式配置的真实模型。

## 离线 CLI

```powershell
python -m pip install -e '.[co-explore]'
python -m cfqg.co_explore_v04 --claim "我之前买过一辆二手车。" --config config.co_explore_v04.example.json --mock
python -m cfqg.co_explore_v04 --claims experiments/v04_phase1/claims.jsonl --config config.co_explore_v04.example.json --mock --mock-replay experiments/v035_second_paired/records
```

裸 `--mock` 用于检查输入、输出和工具链。两条开发 Claim 的语义示例使用 `--mock-replay`，从已公开于仓库的历史快照读取旧根，按通用规则适配新契约。扩展使用与 Claim 无关的 Mock 响应。真实本地 FGD 结果单独归档，两种模式的模型请求均为 Mock。

## 显式 Action 与固定种子抽样

Action 文件是 JSON 数组，每项为 `["node_id", "relation"]`。可以从已有结果的 `graph.nodes` 中读取 ID。特殊选择器 `@view` 在当前运行里查找 `origin=contextual_view` 的实际 ID。缺少视图时记录 `unknown_node`。每次运行使用新目录，动作按文件顺序解析后执行。

```powershell
python -m cfqg.co_explore_v04 --claim "我是你的小学同学。" --claim-id CFQG_PILOT_001 --config config.co_explore_v04.example.json --mock --mock-replay experiments/v035_second_paired/records --actions-file experiments/v04_phase1/state_actions.json
python -m cfqg.co_explore_v04 --claim "我之前买过一辆二手车。" --claim-id CFQG_PILOT_002 --config config.co_explore_v04.example.json --mock --mock-replay experiments/v035_second_paired/records --actions-file experiments/v04_phase1/situation_actions.json
```

`--open-steps 1` 至 `--open-steps 3` 可替代显式动作，按配置 seed 从当前未尝试的合法动作中抽样。默认只做初始化。

## 本地 FGD 和 provider

把示例配置复制到本地，在 `fgd.fst_path` 和 `fgd.nltk_data` 填写完整 FST 权重/分词器目录，以及包含 FrameNet 1.7、WordNet 和 OMW 的 NLTK 数据目录。相对路径以配置文件所在目录解析。运行环境需同时安装现有 FST 依赖和 Pydantic 2。FST 适配器使用本地模型目录。FrameNet 字典只用于查询检测出的 Frame。默认资产路径为空，运行仍保存 `fgd_unavailable`。设置 `fgd.enabled=false` 可显式关闭。Phase 1 禁止远程 FGD fallback。节点规范化为英文供本地 FST，包含汉字的节点会记为 `fgd_unsupported_language`。

真实模型入口使用同一 CLI，指定 `--provider-config config.json` 取代 Mock 参数。凭据留在本地环境变量 `CFQG_API_KEY`，模型从语义配置的 `model` 或 provider 配置的 `model.generation` 读取。模型调用日志、语义快照和轨迹保存在 `runs/co_explore_v04/<claim_id>/seed_<seed>/<run_id>/`。调用和失败均纳入预算。真实模型没有在本轮验收中调用。

[实施报告](../../SEMANTIC_REFACTOR_V04_REPORT.md)

[Mock 记录索引](evidence/mock/CFQG_PILOT_001.json) · [真实本地 FGD 记录索引](evidence/real_local_fgd/CFQG_PILOT_001.json)
