# CFQG v0.4 Phase 1 语义与可靠性修复

在 `fix/v04-semantic-correctness` 分支修复。分支起点为审查指定的 `3d2da2ba1e5335cf78022f5ce22010cdec36f902`，实施前已核对本地和远端。下列诊断使用代码提交 `3fe507bb`。旧 v0.3 源码、冻结 Registry、既有实验和旧 v0.4 快照保留。

[实施前技术决策记录](experiments/v04_phase1_repair/DECISIONS.md) · [复现命令和人工检查模板](experiments/v04_phase1_repair/README.md)

## P0 验收

| 问题 | 修复和边界 |
| --- | --- |
| State 情境化 | 删去词尾、固定句型和改写模板。根 State 可在分析的同一请求内返回 0–2 个具体活动提议，未附带时可按需请求。后代 State 始终按需使用同一草稿。非 ATOMIC `contextual_episode` 边深度权重为 0，保留短依据和额外条件。后代 State 自身为假设时，将它成立作为程序添加的条件。明显否定、传闻和可能性不会放行直接肯定的活动推论。合法情境可按自己的 kind、角色和深度做 ATOMIC 扩展。 |
| 节点合并和环 | 保留规范化文本、kind、X/Other、认知来源和分支假设均兼容的节点及不同合法入边。重复边不重复提交，同文本冲突在不同节点保留，环拒绝。文本规范化只处理 Unicode、空白和末尾句点。图按最少 ATOMIC 代价、最少边数及边插入顺序选择确定性短路径。新增捷径会同步更新后代深度；新增边即使复用节点也可出现在增量中。 |
| 运行状态 | 有效语义响应包括合法空列表，完成后缓存。传输失败自动有界重试，逐次记账；无法解析的有效请求保留为技术失败，可再显式动作并受同一上限约束。预算拒绝和非法动作不会缓存为语义完成。最终区分 `completed`、`completed_with_invalid_actions`、`partial_error`、`budget_exhausted`、`analysis_failed` 和 `interrupted`。CLI 只对 `completed` 返回 0，捕获 Ctrl+C 后归档并返回 130。 |

每次有效状态进展都有独立的节点集合和边集合。轨迹可见 `node_created`、`node_reused_edge_added`、`duplicate_edge`、`conflicting_candidate` 和 `cycle_rejected`。一个 Action 的传输恢复会保留之前失败和调用号。运行终态根据尚未恢复的动作状态判定。提供服务用量时以服务端为准，否则用估算并标记，预算超过后停止后续调用。通过声明和前部文本识别明显语法线索只能约束部分错误，语义蕴含仍依赖对候选的审读。

## P1 验收

- **FGD** 把 FST 在原句捕获的词面值和 FrameNet FE 的定义分开。对能从原句定位、且对应触发词可核对的值保存 `filled`。在有锚点的检测中未返回某 FE 的文本时记 `unfilled`。触发无法定位、值不能回溯或冲突时为 `unknown`。检测实例、偏移和原始报告值保留，即使该 FE 因达到槽位上限未挂接。每级按检测实例轮转，已填 Core 最先、已填其他次之、随后未填或未知 Core 和 Peripheral。输出截断数，语义增量省略长 FE 定义。
- **解析策略** 默认 `root_only`，`on_demand` 等待显式 `ensure_fgd()`，`eager_all` 保留完整自动解析选项，`off` 禁用。重复请求同一节点不会再落同一批槽，跨节点缓存按版本、全文和上限共享。FST 装载延至首次需要解析，初始化与节点时间分别记账。缺资产、空结果、部分查找失败和运行错误均有可区分的状态。远程 fallback 关闭。
- **Expansion** Prompt 强调方向、相关性、具体活动、假设属性及可输出空列表。通用裸 Mock 安全返回空列表；诊断样本按独立的静态应答数据执行。候选通过形状、角色、数值及少量方向检查后仍标为 `semantic_review=unchecked`。例如在「我认识你」样本里，用 `Causes` 生成「A manufactured a solar panel by hand.」形式上合格，人工核对不符合关系、偏离 Claim。该反例已在结果中保留。

## 软件测试

| 命令 | 通过 | 失败 | 跳过 |
| --- | ---: | ---: | ---: |
| `python -m unittest discover -s tests -p test_co_explore_v04_phase1.py -v` | 23 | 0 | 0 |
| `python -m unittest discover -s tests -p test_co_explore_v04_repairs.py -v` | 18 | 0 | 0 |
| `python scripts/run_tests.py` | 142 | 0 | 0 |
| `python -m unittest discover -s tests -p test_graph_registry.py -v` | 7 | 0 | 0 |
| V2 历史 `test_semantics`、`test_projection`、`test_learning` | 32 | 0 | 0 |

单独回归与总回归有重叠。V2 在 `cfqg-v2` Python 3.11 环境运行。真实 FST/FrameNet 使用已安装 Pydantic 2 和 FST 的 Python 3.11 环境。

## 接口与改动文件

- `analysis.py`、`schema.py`、`prompts.py` 处理新草稿和状态语义边界，`semantic.py` 负责来源、假设及兼容合并。
- `model.py` 和 `runner.py` 负责预算、重试、动作账本及快照。 `cli.py` 区分退出状态，`mock.py` 保留历史根回放和通用离线命令。
- `fgd.py` 接入本地值、状态与解析策略。示例配置、更新的 Phase 1 测试和新回归文件均随提交。
- 对下阶段保留 `get_root_and_claim`、`get_new_semantic_items`、`get_legal_relations`、`get_local_context`、`expand`，新增 `ground_state(node_id)`、`ensure_fgd(node_id)`。启动方式为构建 `SemanticRun` 后调用 `initialize()`。全部显式操作结束后调用 `finish()`。

## 对照样本与本地成本

11 条软件对照共 22 次脚本模型请求，15,538 模拟 token，另有 2 条真实本地 FGD 诊断，共 4 次脚本模型请求。两组均禁用网络。每条原 Claim、情境、依赖条件、合法关系、动作结果、错误与逐次用量均已归档。学校用例先故意对 N0 发出非法 HasSubEvent，再对情境节点执行合法扩展。纯初始化的身高用例为 completed，0 次扩展。

本地 FST/FrameNet 资源初始化 21.062 秒（两条共享），版本 4375b9238aee5e78fd6083c73d91c90fe97d52050ba5aa0534c6c4bdc4aaf0d6。默认 root_only，两次均仅解析根。解析耗时包含本地 FST 检测、FrameNet FE 查询及槽位整理。

| Claim | 解析秒 | Frame | 已填 | 未填 | 未知 | 达到上限截断 |
| --- | ---: | --- | ---: | ---: | ---: | ---: |
| CFQG_PILOT_001 | 24.692 | Aggregate、Education_teaching | 3 | 9 | 0 | 9 |
| CFQG_PILOT_002 | 2.676 | Commerce_buy、Vehicle | 3 | 9 | 0 | 4 |

购车根的 Commerce_buy 检测器实际返回 Goods = “a used car” 与 Time = “previously”。Buyer 和 Money 为 unfilled。原句有 A，Buyer 漏检说明 unfilled 只描述 FST 输出。学校样本的 Student = “classmates” 也只是 FST 的原始语义预测。它们均可在图快照中用原句及原始触发记录交叉核对。

[13 次运行的完整索引](experiments/v04_phase1_repair/EVIDENCE.md)

## 剩余风险

模型可能把只在额外假设下成立的活动错报为直接支持，或返回明显偏题但语法合法的节点。程序强制区分原 Claim、派生情境、条件假设和普通 ATOMIC 假设，没有通用自然语言蕴含能力。文本等价合并仅限可确定的兼容键。FST 只为英文节点做本地解析，LLM 输出的英语翻译质量和 FST 的字段置信度尚无真实模型对照。未授权的真实模型验证仍待进行，本轮 HTTP API 请求数 **0**。
