# 获奖后晋升：完整真实运行 Mermaid 图

本图根据 `run_20261106_135747_2d7fbf` 中 `ROCStories-train-story_000014` 的实际日志整理，不重新调用模型，不修改运行结果。

## 文件选择

- **推荐复制使用：`promotion_000014_portable.mmd`**。802 行，保留完整的 283 个图形节点和 434 条连线。重复的公共参数与文本通过已有来源框引用，所有原始 Node、Core FE、Aspect、判断理由、Family 定义、成员关系及最终前提/话语均保留。源码在 Mermaid 默认 50000 字符上限以内，已实测解析及渲染通过。
- **直接看完整图：`promotion_000014_portable.svg`**。矢量图，可用浏览器打开并放大查看。
- **逐字段重复展开：`promotion_000014_complete.mmd`**。同样 283 个图形节点、434 条连线，额外在候选和生成输入处重复展开其已有原文，便于逐框独立阅读。该版本约 8 万字符，部分编辑器需提高宿主渲染配置 `maxTextSize`（例如 200000）。配套 SVG 为 `promotion_000014_complete.svg`。
- 两个同名 `.md` 文件包含可复制的完整 Mermaid 代码块。
- `promotion_000014_graph_data.json` 是构图采用的语义数据快照；`promotion_000014_diagram_validation.json` 记录数量与渲染检查；`promotion_000014_portable_ids.json` 对照兼容版短内部ID与详细ID。
- `promotion_000014_walkthrough.md` 是对应的文字说明。

注意：部分宿主把 `maxTextSize` 视作受保护配置，图中 init 指令不能覆盖它；遇到文本长度限制时，使用推荐的 portable 版本或直接查看 SVG。参考 [Mermaid 官方配置说明](https://mermaid.js.org/config/schema-docs/config.html)。

## 图中完整展开的内容

1. 原始 Claim、A/B 身份、声称/假设/拟定错误前提的区别、模型与采样参数、预算、随机种子。
2. 初始化的两个核心节点及 before 明示关系。
3. 所有 13 次成功解析的动态 Frame，共 **52 项 Core FE**，含 role、status、value、meaning。
4. **18 个 Slot** 与来源 FE 的一一对应，包含 filled 不建 Slot、partial/unresolved 建 Slot 的规则。
5. **12 次扩展的实际动作池大小、选中源节点与关系、深度、接纳、实体提及处理、新节点和后续分解**。
6. 第 9 步 N11 分解失败的原始响应、错误，以及保留节点继续搜索的处理。
7. **checkpoint 0 / 3 / 6 / 9 / 12** 的真实节点数、Slot 数、调用数和 token 数。
8. 全部 **31 个 Candidate** 的来源及发现步数，排除主根 N1 的当前工程规则。
9. 四批 Feasibility 的 **31 组 Aspect、R/A/F yes/no 和完整英文理由**；24 个通过、7 个未通过。
10. 全部 **16 个 Family** 的检验关系、变量、错误前提模式和完整成员连线。
11. 固定随机状态下实际选中的 **F8/C10、F2/C2、F11/C13**，及 variant 和未触发的复用规则。
12. 三次最终生成的完整语义输入，原文保留的 **false_premise / question** 及其来源。
13. 全部 **35 次模型调用**的编号、阶段、采样参数、耗时、输入/输出 token，最终文件及累计开销。

283 是用于解释过程的图形框数；本次生成的语义 Node 仍是 14 个。

## 阅读方法

蓝色框为模型调用，灰色框为程序处理，青色为语义 Node，橙色为 Slot，绿色为模型判定可行，红色为未通过或解析失败，紫色为 Family。粗绿色路径连接本次选中的生成任务。

从职责这一题入手，可以沿 `N2 → 第3步 oEffect → N5 → consequence_dimension_2 → S9 → C13 → EVAL_C13 → F11 → 任务3 → 财务预算前提与话语` 阅读。

实线表示处理先后或包含关系，虚线表示语义来源/交叉引用。节点和 FE 的英文原文、模型判断理由保持原样；图中出现的判断与假设未被替换为人工修正结果。

两版均已使用 Mermaid 12.3.0 验证：283 个节点完整渲染、无节点矩形重叠；导出的 SVG 还经过 XML 格式检查。
