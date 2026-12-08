# v0.3.5 第二轮成对诊断证据

- [实验与独立审读报告](../../EXPERIMENT_ANALYSIS_V035.md)
- [所有 Target、支持路径和 Challenge 原文](TARGETS_AND_CHALLENGES.md)
- [Co-Explore 逐轮轨迹](CO_EXPLORE_ROUNDS.md) · [累计费用与候选](cumulative_targets.jsonl)
- [配置](config.json) · [仅含 Claim 的输入](claims.jsonl) · [统计](summary.json) · [首批失败记录](first_attempt/summary.json)

records 保存六次运行的目标、条件和路径、图、Frontier 与 Generation 输入和处置。requests 保存可复核的原始输入输出及逐次费用。traces 保存完整事件流。first_attempt 保存接口修复前的已落盘请求与事件，缺少终止记录的请求或运行不被推定为完成。提交文件省略认证配置，并扫描已知密钥与常见凭据格式。
