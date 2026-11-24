# 当前验证报告

本次整理只保留当前实现，文件名不再混用多个版本号。内部协议仍为 `auto_objective_v4 / frame_guided_v4`，软件版本仍为 `4.0.0`。Prompt 原文、Registry 内容、算法、Random 搜索策略和预算未改变。

## 清理结果

- 当前 Prompt 统一放在 `prompts/`，共 12 个文件。
- 当前 Registry 和资产哈希统一为 `config/atomic_registry.json`、`config/assets.json`。
- 文档只保留协议、Schema、Schema 示例和本验证报告。
- 示例只保留 `examples/claims.jsonl`、`examples/mock_complete.json`。
- 删除旧 Prompt、旧配置模板、旧文档、旧交付清单、旧图示、旧评价模板、历史代码 ZIP 和旧配置迁移入口。
- 测试统一为 `tests/test_pipeline.py`。删除依赖历史代码 ZIP 的单个 Golden 测试，保留当前流程的 18 项测试及 20 项数量上限。
- 本机使用唯一当前配置 `config.json`，Mock 使用 `config.mock.local.json`；删除重复旧配置及修复备份，API 参数沿用最新配置。
- 原始 48 条数据保留为 `data/source_records.jsonl`，仅变更路径，内容不变。当前运行数据为私有 `data_local/claims.jsonl`，Claim 和 ID 保持一致。
- 按用户选择保留真实 API 实验目录；旧 Mock/测试输出和缓存清除。真实实验数据不作为当前协议的验证结果。

## 实际执行结果

| 检查 | 结果 |
|---|---|
| `python -m compileall -q src scripts tests` | 退出 0 |
| `python scripts/run_tests.py` | 18/18 通过，11.424 秒，未超过 20 项上限 |
| 当前 12 个 Prompt 与整理前内容比较 | 逐字节一致 |
| Registry、资产摘要、协议标识 | 未改变，验证通过 |
| 完整三 Claim Mock | 3 success，3 个 Family，3 个模板，58 次模拟调用 |
| 真实 API 请求 | 0 |

完整 Mock 路径：`runs/verification/mock_batch/`。测试原始输出：`runs/verification/tests.txt`。可提交的完整样例为 `examples/mock_complete.json`。

18 项测试覆盖单根初始化、Frame/Slot/实体契约、Random 预算和种子重现、Feasibility 重试/拆批、增量 Family、模板和示例一致性、Decomposition 失败状态、Recovery 成功结果复用及费用统计、跨协议保护和输出防覆盖。

本次未进行付费 API 实验或人工评价。Mock 与格式检查仅证明工程流程，不证明模型语义质量或实际区分能力。

桌面同步后核对：5 个真实实验目录、292 个数据文件的 SHA-256 均与清理前一致；48 条原始记录和 Claim 文本保留，当前 API/模型设置保留。桌面默认 `--check-config` 和 Python 编译均退出 0，未发送 API 请求。
