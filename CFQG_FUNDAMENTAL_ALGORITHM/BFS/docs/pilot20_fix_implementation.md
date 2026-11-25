# 20 条试运行问题修复实施记录

日期：2026-11-24。基于 `fix/random-objective-contracts` 的 `a4910aec508d41afeef4b49010a2d5dd21fca362`，按用户提供的《CFQG_20条真实试运行_问题与详细修改方案》第 10 节顺序实施。

## 任务口径

运行输入是离线整理的原子 Claim，每条选择一个中心核验事件，流程中不新增抽取调用。反事实挑战允许关联的虚构事件、原因和情境；B 必须能独立确认至少一个与候选有关的核心前提为假。一个主要核验方向不等于只能出现一个虚假细节。

因此，旧试运行报告中“初始化必须保留复合故事所有从句”和“Claim 没提到的新事件一律不允许”两类批评撤回。旧报告、标注、原始响应和实验结果保留原样，不据此重新计算历史语义准确率。说话人角色反转等其他问题仍需真实重跑核查。

## 按实施顺序验收

| 顺序 | 实施内容及位置 | 验收结果 |
|---|---|---|
| 1 | `data/claims_atomic_pilot20.jsonl`；`docs/claims_atomic_pilot20_provenance.md` | 原 20 个 ID 各对应一个新原子 Claim；审计表逐项列出原文、选择和理由。未修改旧数据。 |
| 2 | `prompts/initialization_system.txt` | 按方案完整替换；原 User Prompt 未动。篮球物主/接收者只占一个 B 绑定。 |
| 3 | `prompts/decomposition_system.txt` | 按方案完整替换；原 User Prompt 未动。强调文本锚定及不引入独立事件。 |
| 4 | `parsers.py::repair_terminal_entities_close`；`decompose.py::decompose_node`；`metrics.py::decomposition_metrics` | 仅补唯一缺失的最终闭合标签；随后运行完整严格 Parser。记录节点、call ID、repair_kind 和尝试/通过/拒绝计数；原始响应不改。 |
| 5 | `prompts/expansion_system.txt` | 按方案完整替换；Registry 和 hard admission 不改。 |
| 6 | `prompts/feasibility_system.txt` | 按方案完整替换；仍是三布尔 AND，不把假设来源本身当作不可用理由。 |
| 7 | `prompts/family_system.txt` | 按方案完整替换；按检验机制合并，增量聚类算法不改。 |
| 8 | `generation_user.txt`；`pipeline.py::postprocess`；`generate.py::generate_families` | 必填关键字参数 `normalized_main_claim` 来自唯一初始化根节点。无原始 Claim 回退或人称替换捷径；Recovery 沿用 postprocess。 |
| 9 | `prompts/generation_system.txt` | 按方案完整替换；明确 B→A、允许反事实情境、B 独立确认。严格模板/示例 Parser 保持。 |
| 10 | `logging.py`、`llm_client.py`、`report.py` 及六阶段调用点 | 请求失败和解析拒绝分别计数；所有阶段记录 parser_result。reasoning tokens 未提供时记录 null，控制台为 not_reported；提供数字时保留数字。 |
| 11 | `config/assets.json`；`docs/prompt_digest_changes.json` | 实算六阶段摘要全部更新；Registry digest 与原 source_zip_sha256 不变。旧 Prompt 的缓存、resume 和 recovery 不直接混用。 |
| 12 | `mock.py`；`tests/test_pipeline.py` | 在原有 18 个方法内扩展，数量上限仍为 20。已执行编译、全套测试和完整 Mock。 |

未新增研究模块、评分器、Judge、Frame Bank、关系、模型阶段或在线搜索；协议/Schema/软件版本未升级。Random 仍均匀抽合法动作，Expansion 预算 12、深度 2、Decomposition 预算 16、每节点一次；仅 Slot 建候选，每 Family 一次生成。

## 机械修复边界与历史只读回放

修复入口要求七个标签按顺序唯一出现：前三块完整闭合，最后只有一个未闭合的 `[ENTITIES]`。前三块结构先验证。额外标签、缺失中间闭合或重复标签不修复；不补 FE/Slot/Entity 内容，不删坏行。即使补尾成功，非法 span、裸 B 实体、Slot 引用错误仍被严格 Parser 拒绝。

实际读取旧 `results/pilot_20/diagnostics.jsonl`，对 69 个缺最终闭合的原始输出运行本修复函数及 `parse_decomposition`：

| 结果 | 数量 |
|---|---:|
| 尝试补闭合 | 69 |
| 补闭合后严格解析通过 | 60 |
| 补闭合后仍拒绝 | 9 |
| 仍有非法 evoking span | 4 |
| 仍有非法 entity mention | 3 |
| Slot origin 与锚值冲突 | 1 |
| 未知 Slot anchor | 1 |
| 新 API 请求 | 0 |

逐条结果和原响应摘要见 `results/pilot20_fix_validation/terminal_entities_replay.jsonl`；汇总与源文件 SHA256 见 `replay_summary.json`。这是真正执行后的解析统计，不是预估；未重跑历史搜索图，也不能推导新的 Family 数、挑战数或语义质量改善。

## 实际软件验证

| 命令或检查 | 实际结果 |
|---|---|
| `python -m compileall -q src scripts tests` | 退出 0 |
| `python scripts/run_tests.py` | 18/18 通过，12.439 秒，退出 0 |
| 三条现有样例完整六阶段 Mock | 3 success、3 Family、3 格式通过模板；58 次模拟调用；0 请求失败、0 Parser 拒绝 |
| 20 条新原子输入的批量 Mock | 20 条全部处理，255 次模拟调用，均为 no_candidate_slots；0 请求失败、0 Parser 拒绝 |
| 真实 API 调用 | 本轮 0 |

20 条数据的 Mock 没有对应 Slot fixture，因此返回无候选是模拟器覆盖范围限制，不能作为模型候选发现能力的实验。完整六阶段使用三条已有 fixture 验证；角色、假设情境和跨路径 Family 等软件契约在现有测试内用固定响应核查，不能证明真实 LLM 会遵循新 Prompt。

运行原始日志保存在 `C:/Users/chen/AppData/Local/CFQG/verification/pilot20_fix_20261124_215550/` 的 compile.txt、tests.txt、mock_three.txt、mock_atomic20.txt；每个 Mock 的 calls/events/manifest 均在对应新子目录。可提交摘要为 `results/pilot20_fix_validation/software_checks.json`，当前完整 Mock JSON 为 `examples/mock_complete.json`。

测试保留旧预算和固定种子的 12 动作 Golden；新增场景涵盖原子输入不回填旧事件、篮球双角色、修复通过/仍失败/不触发、Expansion B experiencer 与 nurses 绑定、Feasibility 固定标签、跨批同机制合并、买卖/恐龙/转述游戏角色、露营虚构情境、旧摘要缓存/恢复隔离，以及 reasoning tokens 缺省与显式数字。测试临时目录改用操作系统临时区，避免项目同步程序锁定临时输出。桌面项目已同步 34 个文件；691 个配置、数据、缓存及旧运行文件的字节摘要前后一致。桌面 Python 编译及新原子 20 条 --check-config 均退出 0，没有发送 API 请求。

## 新旧资产和 Schema

新旧六阶段摘要逐项见 `docs/prompt_digest_changes.json`；七个替换文件与方案提供的完整文本一致，其余五个 User Prompt 与基线一致。

- Registry digest：`50e886630a8213c58a07f167d12c4edc0052be87855b015c0e9637549f0256a2`。
- 原 ZIP 溯源 SHA256：`69fad460694f399db21bd7ea1c33a04f1bd6fb6d2ef8f02fe8901ef42a39b705`。
- 输出领域 Schema 不变，仍见 `docs/schema.json`；本次是 Generation 输入契约扩展，以及日志/manifest 审计计数扩展。
- 新 manifest 有 `format_repair_attempted_count/accepted_count/rejected_count`；decompositions 保存 `format_repair` 元数据；totals 中 `failed_calls` 与 `parser_failed_calls` 分开。`reported_reasoning_tokens` 仅累加明确报告的值，须与 `reasoning_tokens_not_reported_calls` 一起解读，不代表完整推理用量。

## 后续真实验证（尚未完成）

本轮未改变本机 config.json、API 密钥、模型、非思考选项、预算或旧配置的数据路径。新数据用显式 `--input` 选择。先检查，不发送请求：

```powershell
python scripts/run_claims.py --input data/claims_atomic_pilot20.jsonl --all --check-config
```

需要真实重跑时由用户执行以下命令，会产生 API 费用；输出目录必须尚不存在或为空，每次改新名字：

```powershell
python scripts/run_claims.py --input data/claims_atomic_pilot20.jsonl --all --output "$env:LOCALAPPDATA/CFQG/runs/atomic_pilot20_fix_20261124"
```

随后人工核对：主事件及否定/转述/目的作用域；Frame/FE 文本依据；Expansion 参与者与方向；B 对 A 的措辞；虚构前提是否与候选有关且 B 能独立确认其假；Family 是否按核验机制合理合并。真实知情者/冒充者对照实验和独立人工评价尚未进行。没有工程阻塞项；真实模型修复效果与实际区分能力仍未验证。

## 完整修改文件清单

本节所列路径均相对仓库根目录。

- `data/claims_atomic_pilot20.jsonl`
- `docs/claims_atomic_pilot20_provenance.md`
- `prompts/initialization_system.txt`
- `prompts/decomposition_system.txt`
- `prompts/expansion_system.txt`
- `prompts/feasibility_system.txt`
- `prompts/family_system.txt`
- `prompts/generation_system.txt`
- `prompts/generation_user.txt`
- `src/cfqg/parsers.py`
- `src/cfqg/decompose.py`
- `src/cfqg/metrics.py`
- `src/cfqg/pipeline.py`
- `src/cfqg/generate.py`
- `src/cfqg/initialize.py`
- `src/cfqg/search.py`
- `src/cfqg/feasibility.py`
- `src/cfqg/families.py`
- `src/cfqg/logging.py`
- `src/cfqg/llm_client.py`
- `src/cfqg/report.py`
- `src/cfqg/mock.py`
- `tests/test_pipeline.py`
- `config/assets.json`
- `docs/prompt_digest_changes.json`
- `results/pilot20_fix_validation/terminal_entities_replay.jsonl`
- `results/pilot20_fix_validation/replay_summary.json`
- `results/pilot20_fix_validation/software_checks.json`
- `examples/mock_complete.json`
- `README.md`
- `docs/protocol.md`
- `docs/verification_report.md`
- `docs/pilot20_fix_implementation.md`
- `delivery_manifest.json`
