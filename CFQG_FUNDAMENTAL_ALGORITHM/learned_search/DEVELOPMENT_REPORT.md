# CFQG V2.0 开发报告

2026-12-01，代码开发与离线验证。开发前核对 GitHub `main` 为 `5588fa9a891b083199d6540671f8b4d574fcce57`。在 `CFQG_1201` 从同一提交的本地克隆建立 `cfqg-v2-pilot` 分支。改动均位于 `CFQG_FUNDAMENTAL_ALGORITHM/learned_search/`。

## 文件清单、方案映射和代码审查索引

| 阶段 | 文件与入口 | 优先审查 |
|---|---|---|
| P0 审计 | [audit.py](audit.py) 的 `archive_traces`、`inspect_trace`、`validate_step` | 共享根哈希、实际 Expansion 调用、Admission、合法动作池、前后状态及 delta |
| P1 FGD | [fgd.py](fgd.py) 的 `FSTParser`、`FrameNetLookup`、`Decomposer`、`adapt_candidates` | 主 Frame、触发词定位、FE 类型与空值、一次 fallback、Slot 适配 |
| P2 IFM | [families.py](families.py) 的 `update_families`、`JointProvider`， [runtime.py](runtime.py) 的 `SemanticSession.observe` | 三门判定、全批校验后提交、同批去重、首代表冻结 |
| P2 Replay 和标签 | [replay.py](replay.py) 的 `replay_trace`、`base_sample`，[data.py](data.py) 的 `build_dataset`、`split_groups` | 先冻结前缀后接纳 delta、缺失屏蔽、Claim 分组、归档实体标记 |
| P3 AFIT | [afit.py](afit.py) 的 `AFIT.forward`、`pointwise_loss`、`ActionScorer.score`，[train.py](train.py) 的 `training_loop`、`evaluate_model` | 空集哨兵、Padding、双头 BCE、向量缓存、checkpoint 恢复 |
| P3 策略 | [policy.py](policy.py) 的 `select_action`，[contracts.py](contracts.py) 的 `canonical_path`、`action_features` | 近分距离、探索间隔、并列规则、路径因果性 |
| P4 运行及分析 | [runtime.py](runtime.py) 的 `run_claim`、`expansion`，[__main__.py](__main__.py)、[analysis.py](analysis.py) | 安全上限、真实模式门控、结果与成本、训练组 Random、独立评价 |

其余新文件为包入口 `__init__.py`、Mock 提供者 `mock.py`、输出工具 `outputs.py`、版本化配置 `configs/pilot.v2.json`、软件依赖 `requirements{,-real}.txt`、`examples/mock_claims.jsonl`、`tests/`、`.gitignore`、`README.md` 和 `RUNBOOK.md`。历史代码与原始轨迹没有文件改动。

## 复用与实现

- 直接使用基线 BFS 版 Registry、Claim Initialization、Expansion Prompt 和 Parser、结构化 Admission、GraphStore 和 Challenge Generation。新版适配对象带上已有 Candidate 和 Slot 类型，以及 Frame、FE、来源动作、作用域和 probe mode。
- FGD 优先匹配主谓词词面或采用唯一合法 Frame，其他歧义进入 fallback。FrameNet 查询补齐全部 Core 和 Peripheral，保留同角色多值。未抽取置 `null`，Extra-thematic 过滤。Core-Unexpressed、未知及未锚定的角色值可追踪。旧分解 Prompt 会提名 Open Slot 并记录实体，因此采用遵循新契约的窄 fallback Prompt。
- IFM 在一次结构化调用复用基线 `relevant`、`checkable`、`counterfactual_usable` 三门定义。程序执行合取，覆盖校验通过后创建 Family 或归入已有 ID。ID 按首次发现顺序稳定分配，代表与条件冻结，来源成员逐步追加。
- 在线和 Replay 共用 `SemanticSession.observe`。Replay 使用已有 Expansion 和 Admission 的图，逐步重分解共享根和新接纳节点。共享根的 FGD 及已验证 IFM 结果可复用，每条轨迹维护自己的 Family 状态。旧 Family 和旧局部增益仅用于诊断。
- Novel 标签是本步实际产出相对动作前 Family 集合的非空差集。Overlap 按动作前 Family 顺序对齐。正常 NONE 或结构拒绝形成观测零产出，未知技术步骤屏蔽并停止重放。训练按 Claim 分组，支持显式同源/近重复分组和冻结划分。
- 在线对合法池批量打分，近分时使用 Node/Relation 的历史方向距离，每第 5 步由 seeded RNG 探索。为完整日志保留探索轮次的分数。默认从最早出现的不同 Family 取至多 K 个，由基线生成器选择可行成员，并传递 IFM 检验依据和来源条件。独立盲评可导出匿名目标并导入人工或统一评审判定。

## 只读审计结果

| 策略 | 轨迹 | 历史完整 | 历史部分 | 历史失败 | 可靠前缀动作 |
|---|---:|---:|---:|---:|---:|
| BFS | 28 | 11 | 17 | 0 | 718 |
| DFS | 28 | 13 | 14 | 1 | 705 |
| Random | 28 | 9 | 16 | 3 | 659 |
| 合计 | 84 | 33 | 47 | 4 | 2,082 |

28 条 Claim 均恢复至少一个动作，三策略的共享起点哈希一致。Claim 来源为 ROCStories 10、TeleAntiFraud 8、MSC 7、SHARE 3。归档清单记有 2,467 次 Expansion，事件有 2,463 个已提交步骤。26 条轨迹在首次 Expansion 技术失败处截断，另有缺失终态和未提交选择。四条历史失败轨迹也保留了可恢复前缀。按来源 ATOMIC 深度 0/1/2 分别有 802/485/795 个动作。新版监督标签数量要等真实重放后确定。

历史环境签名分成各 42 条的两组，核心指纹分别为 `908f01a3…` 与 `e8ff194a…`。归档的 Expansion 模型 ID、Registry 哈希和 30/3 预算一致。报告记录逐轨迹签名供审查。已核对本地项目和下载目录，未找到可验证归属的 120/880 冻结清单。

## AFIT 维度、训练与日志

- 冻结文本编码器产出 `d0` 维向量。动作输入为 `[B,N,4,d0]`，字段为 Claim、Node、Relation、Path。Meta 为 `[B,N,2]`，来自归一化深度和尝试次数。Family 输入为 `[B,M,d0]`，由布尔 mask 区分真实项和 padding。
- 四路投影和 ACT 构成长度 5 的序列。每个动作独立通过 1 层、4 heads 的 Fusion Transformer，隐藏维 128、FFN 256。Family 经共享投影和 LayerNorm，对空集合启用 EMPTY_F。Padding 和哨兵均排除出 Overlap 的有效统计和损失。
- Overlap logits 为 `[B,N,M]`，Novel logits 为 `[B,N]`。Novel Head 接收模型预测的 overlap max、mean、`log(1+M)` 与空集合标志。Novel BCE 对动作平均，辅助 BCE 先在各动作的有效 Family 对内平均再按动作平均，默认权重 0.5。
- 训练使用 AdamW、CosineAnnealing、验证集 loss early stopping。保存优化器、调度器、随机状态、数据哈希和 encoder revision。在线复用特征构造、冻结向量缓存和投影后 Family 缓存。
- 历史调用成本、新版 API usage 和本地推理分别计量。基线解析保留 reasoning token，避免重复计费。未知 usage 或未配置价格时完整费用保留为空。FST 内部 tokenizer token 暂无计量，本地时延和次数已记录。

## 离线验收

- Python 3.11 和本机 PyTorch CPU 环境。新版 16 项 unittest 通过，覆盖 FGD、事务更新、可靠前缀、数据泄漏、Claim 分组、AFIT mask/空集/变长、损失与反向传播、checkpoint、批量推理、动作策略、预算和 Mock 端到端挑战生成。
- 独立 Mock CLI 使用 3 条合成 Claim，执行 15 次模拟 Expansion，真实 API 请求数为 0。
- BFS 通用离线回归 20/20；Search Revision 回归 19/20。原有 T18 使用的旧版兼容表拒绝了仓库中 CRLF 版 `costs.py` 的原始字节哈希。原始本地克隆直接检查得到同样结果。该文件归一化 LF 后的哈希与旧兼容表一致。
- 本次执行静态编译、只读审计和 Mock/合成测试。真实 FST、FrameNet/WordNet、E5、模型服务、Replay、正式数据构建、真实 AFIT 训练及真实在线实验尚未运行。

## 需要确认的研究口径

1. **在线实体建图。** 旧分解器输出独立的 `ENTITIES`，在图中形成 `entity_reference` 边。V2.0 的 FST/FrameNet 接口仅返回 Frame 和 FE，FE 可能是时间或属性。当前在线以 Initialization 和 ATOMIC Admission 给出的节点建图，Replay 保留历史实体引用。在 2,082 个可靠动作中，1,004 个的来源路径经过旧实体引用边，其中 784 个直接从此类实体节点执行。数据记录 `uses_archived_entity_reference`。正式比较前需确认新版的实体抽取契约，以及开发训练应保留、分层报告还是过滤此类动作。
2. **存在性候选。** 基线由 Slot 构建 Candidate，实际归档常见 Slot 来源为 `anchored_refinement` 和 `unexpressed_element`，没有独立的事件存在性候选分支。依照 V2.0 对非主根存在性候选的要求，当前把非主根 situation/state 的事件存在性作为一个候选交由 IFM, 主根仍保留所有合格 FE。需确认这条默认范围。
3. **真实模型。** 已核对公开适配 API、发布包、模型版本和语料依赖。需手动验证 FST 在当前英文/中文 Claim 上的触发匹配与 fallback 比例、IFM 联合 Prompt 的有效性与归并、实际服务商 token/费用字段，及生成结果中核验者确认规则。真实 FGD 与 E5 的设备、最长输入和开发参数应在首轮小规模验证后冻结。
4. **后续范围。** Pilot 提供盲评数据交换、新环境训练组 Random 采集和 AFIT 离线评价。正式多策略/Direct 对照、下游模拟和真人试验属于 P5/P6。在线与 Replay 从独立 Attempt 恢复，训练从 checkpoint 恢复。正式 Claim 分组和评估协议需单独冻结。

适配参考 [FST 发布包](https://pypi.org/project/frame-semantic-transformer/1.0.0/)、[FST 接口文档](https://frame-semantic-transformer.readthedocs.io/en/latest/usage.html)、[NLTK FrameNet API](https://www.nltk.org/howto/framenet.html) 与 [E5-small 模型卡](https://huggingface.co/intfloat/multilingual-e5-small)。
