# RANDOM 搜索版本

本文件夹默认使用 `random` 搜索，配置、数据、Prompt、运行入口均独立。完整算法约定见上级 `README.md`。

`results/pilot_20`、`examples/` 和原有验证文档是从原 Random 实现保留的历史结果/测试素材，不代表新算法的实测效果。

# CFQG

本目录只保留当前实现。处理流程为：Claim → 自动预测 Objective 和单个主命题 → Frame 引导的 Decomposition / Random ATOMIC Search → Open Slots → Feasibility → 增量 Family → 每 Family 一个由 B 填写的英文挑战模板。

## 目录

| 目录或文件 | 用途 |
|---|---|
| `src/cfqg/` | 当前 Python 实现 |
| `scripts/` | 运行、测试、回放和恢复入口 |
| `prompts/` | 当前六阶段的 12 个 Prompt |
| `config/atomic_registry.json` | 当前英文 ATOMIC Registry，23 个关系 |
| `config/assets.json` | 当前协议及资产哈希 |
| `config.example.json` | 可提交的配置模板 |
| `config.json` | 本机正在使用的 API/模型配置，不提交 Git |
| `config.mock.local.json` | 本机离线 Mock 配置，不提交 Git |
| `data/source_records.jsonl` | 原始数据，保留原文和元数据 |
| `data_local/claims.jsonl` | 本机仅含 Claim/ID 的运行数据，不提交 Git |
| `examples/` | 当前输入样例和完整 Mock 样例 |
| `tests/test_pipeline.py` | 当前回归测试 |
| `docs/` | 当前协议、Schema 和验证报告 |
| `runs/`、`cache/` | 本机运行输出和缓存，不提交 Git |

## 运行

正常输入是离线整理的一个原子 Claim，围绕一个中心核验事件。复合故事应先在流程外选择主事件。字段只允许 `claim_id` 和 `claim`；TXT 每行一个 Claim，自动生成 ID。额外的标签、上下文或注释字段会报错。

本轮 20 条新输入为 `data/claims_atomic_pilot20.jsonl`，来源选择见 `docs/claims_atomic_pilot20_provenance.md`。原始数据和本机配置保持不变。

```json
{"claim_id":"C001","claim":"I helped you revise your paper."}
```

离线运行，不调用真实 API：

```powershell
python scripts/run_claims.py --config config.example.json --mock --all
python scripts/run_tests.py
```

实际运行使用 `config.json`。新安装时复制 `config.example.json` 为 `config.json`，填写 API、六阶段模型及数据路径。本机已有配置时直接使用：

```powershell
python scripts/run_claims.py --check-config
python scripts/run_claims.py --input data/claims_atomic_pilot20.jsonl --all --output runs/pilot20_random
```

`--check-config` 只检查配置、资产、凭证和数据，不发送 API 请求。第二条命令会调用实际 API。Windows 也可通过 `run_windows.cmd` 传入相同参数。

## 当前行为

- Initialization 在一次调用中预测 `identity/veracity` 并输出一个根命题，保留否定、愿望、尝试和转述的文本作用域。
- Decomposition 每个命题最多一次调用，返回 FRAMES、FRAME_ELEMENTS、OPEN_SLOTS、ENTITIES。只有 OPEN_SLOTS 建立候选；实体节点可搜索但不再分解。
- 搜索由 `search.policy` 指定：Random 均匀抽取合法动作，BFS 使用节点 FIFO 队列，DFS 使用节点 LIFO 栈。默认 12 次 Expansion、深度 2、16 次 Decomposition；失败和 NONE 也占扩展预算。
- ATOMIC 后代始终是 hypothetical。候选保留语义锚点和完整发现路径。内部协议标识仍为 `auto_objective_v4 / frame_guided_v4`，软件版本仍为 `4.0.0`；整理文件名不升级协议。
- Feasibility 使用三项判断的 AND；默认批量 10，一次同批重试、一层拆批。成功结果继续处理，未完成候选单独记录。
- Family 默认每批 10，并读取全部已有 Family 描述。每个 Family 正常生成一次；Generation 读取所有成员并在同一次调用中选择 Candidate。
- Generation 同时读取原子 Claim 和唯一规范化根节点，以 B 对 A 说话。允许与候选有关的虚构事件或情境；B 须能独立确认至少一个核心前提为假。一次挑战围绕一个主要核验方向。
- 模板恰好含一个 `[B_FILL_FALSE_DETAIL]`。示例必须保留模板固定前后缀；B 必须自行填写已确认错误的细节，示例值未经真值验证。
- Decomposition 仅对唯一缺失的最终 `[/ENTITIES]` 尝试补闭合，再运行完整严格 Parser；原始响应保持不变，其他语义或格式错误继续失败。
- Decomposition 失败不会误报正常无候选：没有成功挑战时为 failed，有其他成功挑战时为 partial；预算跳过单独统计。
- 混合成功、放弃或失败为 partial；全放弃、全失败、无候选和全部不合格分别报告。

## 回放与恢复

```powershell
python scripts/replay_prefix.py --run ATTEMPT --steps 3 6 9 12 --mock
python scripts/recover_postprocess.py --run ATTEMPT --output NEW_DIRECTORY --mock
```

Mock 来源保留 `--mock`。真实来源不能使用该标记，后处理可能产生新的 API 费用。恢复输出必须是新目录，不覆盖源记录。恢复复用搜索图和成功评估；Family 和候选内容未变、且输出通过格式检查时，复用原成功挑战，只重新生成失败、放弃或输入变化的 Family。`generation_reuse.jsonl` 记录复用来源，新的调用和费用与历史调用分开统计。跨协议恢复会拒绝；旧协议仅允许只读状态导出。

## 文档和验证

- [六阶段协议](docs/protocol.md)
- [Schema](docs/schema.json) 与 [JSON 示例](docs/schema_examples.json)
- [当前验证报告](docs/verification_report.md)
- [本轮实施与验收清单](docs/pilot20_fix_implementation.md)
- [原子 Claim 来源审计](docs/claims_atomic_pilot20_provenance.md)
- [完整 Mock 样例](examples/mock_complete.json)

真实实验记录按用户要求保留；旧测试输出、缓存、修复备份和多版本文件已清理。已完成一批 20 条真实 API 试运行：14 条 partial、6 条 failed，生成 31 个格式通过模板，详见[试运行分析](results/pilot_20/analysis.md)。接口运行和格式通过不代表语义正确；正式人工语义评价和实际区分能力实验尚未进行。历史源码可通过 Git 提交记录查看，工作目录不再保留多套版本。

本轮任务定义已明确：输入是原子 Claim，反事实挑战允许编造可由 B 识别为假的关联情境。旧报告中“必须保留复合故事所有事件”和“出现 Claim 未提及事件即错误”的判断不再适用；旧报告与真实调用记录保留原样。新 Prompt 的真实 API 重跑及人工核对尚未执行。
