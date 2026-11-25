# CFQG Fundamental Algorithm

原桌面 `CQFG_code_1106V1` 的三种固定预算搜索版本。

| 文件夹 | 默认策略 | 动作选择 |
|---|---|---|
| RANDOM | `random` | 从排序后的全部合法 `(节点, 关系)` 动作中均匀随机抽样 |
| BFS | `bfs` | 节点发现顺序进入 FIFO 队列；完成队首节点的合法关系后处理下一个节点 |
| DFS | `dfs` | 使用 LIFO 栈；新增子节点优先探索，耗尽后回退到父节点的剩余关系 |

三份实现独立运行，使用相同的语义处理流程、输入、模型、Prompt 和预算。搜索实现见各自 `src/cfqg/policies.py`，共同预算循环见 `src/cfqg/search.py`。

## 算法约定

- 默认每条 Claim 最多 12 次 Expansion、ATOMIC 深度 2、16 次 Decomposition；每个动作默认最多尝试 1 次，每次调用只产生一个扩展结果。
- 失败、格式错误、被拒绝和 NONE 均消耗扩展预算；没有剩余合法动作时提前结束。
- BFS/DFS 同一节点内的关系按名称排序，不消耗搜索随机数。DFS 保留父节点的未完成关系，回退后继续；同批新增节点按创建顺序访问。
- 队列/栈包含分解得到的实体节点；实体引用不增加 ATOMIC 深度，只有 ATOMIC 扩展增加深度。BFS 的层次是包含实体引用的图发现层次，不是仅按 ATOMIC 深度重新排序。
- BFS 按节点完成扩展：若根节点有至少 12 个合法动作，默认预算可能全部花在根节点。这是当前单动作预算下的标准节点 FIFO 行为。
- Random 保留原有随机动作选择和随机数消耗，原固定种子动作序列作为回归检查。
- `run_manifest.json` 的 `search_policy` 和配置快照记录实际算法。三份配置默认的策略与文件夹一致；手动改策略时，`action_sampling` 须同步设为 `uniform_over_legal_actions` / `fifo_by_node` / `lifo_by_node`。

## 运行

先进入其中一个算法目录，例如：

```powershell
cd CFQG_FUNDAMENTAL_ALGORITHM/BFS
python scripts/run_tests.py
python scripts/run_claims.py --config config.example.json --mock --sample-size 1
```

真实运行使用该算法目录的本机配置：

```powershell
Copy-Item config.example.json config.json
# 编辑 config.json 中的 API、模型和输入路径
python scripts/run_claims.py --check-config
python scripts/run_claims.py --sample-size 5
```

改为 RANDOM 或 DFS 目录即可运行对应版本。也可在各自目录运行 `run_windows.cmd`。比较算法时使用同一个输入清单、抽样种子、模型和预算；模型响应本身仍可能存在随机性。

## 上传内容与验证

仓库包含三种算法的独立代码、无密钥配置模板、Prompt、关系表、文档和运行测试所需的 Claim 样例。原始语料、本机配置、私有数据、缓存和运行日志不上传。首次真实运行须复制 `config.example.json` 为 `config.json` 并填写 API/模型配置。

`data/claims_atomic_pilot20.jsonl` 和 `results/pilot_20/selected_claims.jsonl` 是回归测试素材；后者仅保留历史输入清单，不包含历史实验日志。原有示例和历史文档来自 Random 版本，不代表 BFS/DFS 的真实实验效果。

2026-11-25：三个版本各 20 项离线测试、配置检查和 CLI Mock 验证通过，真实 API 请求为 0。详细记录见 `verification.json`。
