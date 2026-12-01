# 2026-12-01 Pilot 脱敏证据

这些记录从本地保存的实跑目录导出。`ROC`、`TAF`、`MSC` 分别是三条轨迹的 Claim 别名。相同 Claim 中相同自由文本复用同一个 `[来源-TEXT-编号]`。原 Claim、人物及物件、节点文字、触发词、候选取值、模型生成的依据与目标描述均用别名表示。通用 Frame 和 FE 名称保留，三个包含具体剧情的自命名 Frame 也使用别名。结构、顺序、真假值、JSON null、候选 ID、Family ID、标签、预测及用量保留。原始网关身份标识、原回复中的内部推理、机器路径与凭证未进入该目录。

| 文件 | 审查内容 |
|---|---|
| [ifm_failures.json](ifm_failures.json) | 完整三次失败批次的候选、当前 Family、结构化原回复各行、调用 usage、异常和终止时的 Family。三次均来自 `replay_real_pilot_full`。系统提示词以原文件内容哈希标识。 |
| [fgd_candidates.jsonl](fgd_candidates.jsonl) | 每个节点的 FGD 来源、Frame、FE、Slot、候选和已提交的三门判断。失败批次未提交的原始 Gate 见失败文件。 |
| [action_family_outcomes.jsonl](action_family_outcomes.jsonl) | 三条轨迹写入的全部 20 条动作结果，以及训练所用的额外 MSC 单步。每行含 Family Before/After、Novelty、Overlap 和有效性掩码。 |
| [usage_and_fgd.json](usage_and_fgd.json) | 每条轨迹的真实请求、分阶段 Token、推理 Token、校验结果、FST、fallback 和缓存次数。额外 MSC 单步单独列出。费用 `null` 表示不可估计。 |
| [data_split.json](data_split.json) | 冻结训练数据的划分、分布、源数据哈希和各脱敏文件哈希。附 [训练 5 条](train.jsonl)、[验证 1 条](validation.jsonl)、[留出 12 条](test.jsonl)。 |
| [training_manifest.json](training_manifest.json) | 源码和语义环境指纹、E5 身份、样本契约和训练配置。附 [6 轮实际训练日志](training_log.jsonl)。 |
| [evaluation.json](evaluation.json) | 实际留出指标和 checkpoint 标识。附 [12 条双头预测及标签](predictions.jsonl)。 |
| [checkpoint_mock.json](checkpoint_mock.json) | 先前的离线 Mock 结果及按步评分数。附 [本轮复测汇总](checkpoint_mock_v3_review.json)。 |

训练划分的三个文件是供查看标签和特征结构的脱敏副本。模型复核使用本地原始数据和权重，以清单 SHA-256 校验。`ROC-A6` 这样的 ID 可直接连接动作、划分及预测。`MSC-A1` 的两个观察共享历史 ID，用 `run` 区分中断与较早成功的单步。 [离线复现命令](../../../RUNBOOK.md)
