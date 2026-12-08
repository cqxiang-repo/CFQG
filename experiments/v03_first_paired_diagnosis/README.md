# CFQG v0.3 成对试跑证据包

分析基准 b6e336f5d800661ebe612a8db0194d0c7cadce89。运行快照中的代码为 bcf7af3b44ab634c89222352ab2ed90ff8fb7a5a，Prompt 为 c-design-v0.3.4，模型为 Qwen3.8-27B-1。从既有的十个运行目录整理，样本为 MSC 与 ROCStories，每条各五种方法。使用原始模型输出做离线复核。

## 阅读顺序

- [诊断、阶段账本与两张全量并列表](../../EXPERIMENT_ANALYSIS_V03.md)
- [MSC 目标与挑战原文](TARGETS_MSC.md) · [ROCStories 目标与挑战原文](TARGETS_ROCSTORIES.md)
- [六个 Generation 失败组合](GENERATION_FAILURES.md) · [Co-Explore 的逐步轨迹](CO_EXPLORE_TRACE.md)
- [全部 87 条 error 校验事件](VALIDATION_ERRORS.md) · [实验总账](experiment.json)

## 机器可复核的证据

| 保存文件 | 内容与口径 |
| --- | --- |
| model_outputs.jsonl | 151 条请求的原始模型 response、SHA-256、阶段、输入/输出用量和相关错误事件号。以 sample、method、call_id 唯一定位。response 为空时表示原始日志未捕获模型正文。 |
| runs/msc 与 runs/rocstories | 各五份运行快照。保存 Claim、初始化、计费、全部 Target/Condition/Challenge、实际 Generation 输入及其有序 Target ID、诊断、Action 和最后的语义图、路径。 |
| generation_raw | 六个失败组合的 11 份原响应文本。保留格式重试的两份原文，包括相同 SHA-256 的重复响应。 |
| traces | 两份 Co-Explore 全量事件流。其余方法保留事件流中除累计全量 state_committed 外的事件，配合运行快照核查。 |

模型声称的知识依据、拒绝解释、假设节点及期望回答保留为原始模型内容。报告中的语义审读来自对可见证据的离线检查。快照只导出复核需要的身份元数据，GitHub 提交范围使用字段白名单和凭据扫描。模型响应中匹配现有已知凭据或常用凭据模式的替换次数为 0。
