# 当前验证报告

2026-11-24 原子 Claim / 反事实任务修复已完成。详细逐项验收、文件清单、运行命令和未验证事项见 [实施记录](pilot20_fix_implementation.md)。

| 验证 | 实际结果 |
|---|---|
| Python 编译 | 退出 0 |
| 全部单元测试 | 18/18 通过，12.439 秒，上限 20 不变 |
| 三条完整六阶段 Mock | 3 success、3 Family、3 模板、58 次模拟调用 |
| 新 20 条原子 Claim 批量 Mock | 全部处理；20 no_candidate_slots，255 次模拟调用；fixture 不覆盖其 Slot，不代表真实模型表现 |
| 历史 69 条缺尾标签响应只读解析回放 | 60 通过，9 仍因其他错误拒绝 |
| 新真实 API 请求 | 0 |

六个 System Prompt 及 Generation User Prompt 按本轮方案全文替换；其余五个 User Prompt、Registry、Random 策略和预算不变。实际 Prompt 摘要更新，原 ZIP 溯源摘要保留。协议仍为 auto_objective_v4 / frame_guided_v4，领域 Schema 不变。缓存和恢复按 Prompt 摘要隔离。

原始 48 条数据、本机模型/API 配置和旧真实运行保留。原 20 条真实试运行仍为 14 partial、6 failed、31 个格式通过模板、515 次正式调用、412,784 Token；另有中断消耗，原 [历史分析](../results/pilot_20/analysis.md) 保持不变。历史批次不能视为新 Prompt 的验证。

当前输入应是离线整理的原子 Claim，挑战允许关联的虚构情境，只要 B 能独立确认其核心前提为假。原报告中“必须保留复合故事所有事件”和“引入任何 Claim 未提事件即错误”的判断撤回。

本轮只有软件测试和历史响应格式回放。真实模型角色方向、语义作用域、Frame/Slot 合理性、挑战可确认性，以及真实知情者/冒充者区分能力尚未验证。
