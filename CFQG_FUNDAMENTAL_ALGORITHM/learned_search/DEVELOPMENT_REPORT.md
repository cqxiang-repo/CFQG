# CFQG V2.0 Pilot 开发与第一轮审查报告

2026-12-01。第一轮审查以 `cfqg-v2-pilot` 的 `4b648acff96d0693eca63a65f5d9f3bbb5143ebb` 为起点。改动集中在 `CFQG_FUNDAMENTAL_ALGORITHM/learned_search/`。审核范围沿用冻结的 AFIT、E5、双头 Pointwise BCE、策略、模型超参数及 ATOMIC Registry。

## 1. 历史图投影和前缀重放

[projection.py](projection.py) 的 `project_trace` 以已审计的共享 Initialization 和连续历史步为输入，逐步构建在线图契约允许的节点。保留初始化主节点及经允许的 ATOMIC Admission 得到的节点。旧 `entity_reference` 节点和依赖它们的 ATOMIC 子树在重放前移除。当历史动作的来源被移除时，记录历史步和原因。该动作不会进入可监督样本，图中的旧 Slot、Target 或 Family 也不会进入新版状态。

对保留动作在当前投影图中重算完整合法池、来源路径、深度和尝试次数，复查已存 Expansion 的结构 Admission，核对节点和边的因果关系。当前 Pilot 与归档的深度与尝试限制相同，测试也比对投影合法池与历史合法池中保留下来的部分。合法 ATOMIC Admission 直接接纳的 entity 类型仍可保留。使用归档节点 ID 追踪来源，`historical_step` 保留原始步号，`projected_step` 为过滤后的连续步号，兼容字段 `step` 等于历史步号。

[replay.py](replay.py) 的重放从投影初始图开始，只把保留节点交给共用的 `SemanticSession.observe`。Family 之前的快照、动作结果及 Family 之后的状态均由投影序列得到。历史 Expansion 只读。Replay 在 `projection.json` 记录节点与动作的过滤统计；`audit` 可单独生成相同结构统计，无需语义重放。合成测试用同一条干净前缀和含旧实体子树的前缀核对 FGD 调用、Family Before/After、Novelty 与 Overlap，并验证直接接纳的 entity 能保留。另测试来源路径、尝试次数异常时拒绝投影。

### 只读审计结果

| 策略 | 历史轨迹数 | 原可靠前缀动作 | 投影保留动作 | 过滤动作 |
|---|---:|---:|---:|---:|
| BFS | 28 | 718 | 421 | 297 |
| DFS | 28 | 705 | 426 | 279 |
| Random | 28 | 659 | 231 | 428 |
| 合计 | 84 | 2,082 | 1,078 | 1,004 |

原始档案中 33 条完整、47 条部分完成、4 条失败。结构投影通过 84 条轨迹，83 条轨迹和全部 28 条 Claim 仍有潜在可利用动作。84 条轨迹按各自连续前缀计，初始图节点合计从 201 降至 84，前缀终点节点合计从 3,306 降至 1,082。移除 1,451 个旧实体引用节点、773 个依赖实体引用的 ATOMIC 后代。过滤 784 个从旧实体引用节点执行的动作，以及 220 个从其后代执行的动作。

实际执行关系覆盖从 22 类降至 15 类。七种在这批归档中失去执行覆盖的关系为 `AtLocation`、`CapableOf`、`Desires`、`HasProperty`、`MadeUpOf`、`NotDesires`、`ObjectUse`。审计产物包含逐策略和逐轨迹的节点及动作数量、过滤原因、各关系的选中频数和合法池暴露量。投影后的暴露量在保留决策的合法池上计数。

**剩余风险。** 1,078 是允许进入新版语义重放的动作上限，最终标签数有待有效性判断。历史行为策略曾在更大的图上选择动作，结构投影无法还原反事实选路。关系覆盖收缩需在后续 Pilot 解读中说明。现有归档和 Registry 下合法 ATOMIC entity 的保留能力由合成图验证。

## 2. 独立 IFM Prompt

[System Prompt](prompts/ifm.v2.system.txt) 与 [User Prompt](prompts/ifm.v2.user.txt) 独立版本化。系统说明保留 relevant、checkable 与 counterfactual_usable 三项判断，以及 B 独立确认错误前提的要求。新增对已抽取 FE 的更细未知信息、Claim 已明确的信息、未抽取 FE 的适用性及 `checkable_aspect` 贴合候选的要求。Family 按相同的具体检验依据和兼容的作用域、条件及 probe mode 匹配。

[families.py](families.py) 的 `JointProvider` 按新文件构造一次请求，`update_families` 校验 JSON 顶层、一候选一决策、精确字段集、三门 yes/no，以及有效候选的四个目标字段必须非空、无效候选对应四字段必须为 null。全部通过后才修改状态，稳定 ID 和冻结首代表机制沿用原实现。Mock 测试覆盖请求内容、额外字段、无效字段与事务无部分提交。

**剩余风险。** 真实模型对严格 JSON 和 FE 适用性要求的遵循率、Family 误合并与漏合并仍待审查后的受控 Pilot 验证。

## 3. FGD fallback 类型和异常

[fgd.py](fgd.py) 的 `fallback_result` 保留 Core、Peripheral，将已知 Extra-thematic 与 Core-Unexpressed 过滤并写诊断。所有 FE 行先按结构、角色唯一性和抽取值锚定规则校验，未知类型与非法结构作为技术异常。FrameNet 查询侧也明确区分已知过滤类型与未知类型。合法空 Frame 仍可返回正常结果。合成验证覆盖过滤、合法空值、未知类型、非法字段、解析失败，以及 Replay 停在当前技术未知步并遮蔽 Novelty 标签。

**剩余风险。** 真实服务对类型命名和 span 的遵循率尚未验证，失败会在日志中暴露并减少可用样本。

## 4. 环境指纹与数据契约

[config.py](config.py) 将运行时节点处理、候选与 IFM 更新、Graph 投影和 Replay 源码纳入环境指纹；同时纳入 Registry、基线初始化/解析/Admission、Prompt 内容、API 约束与动作合法性限制。搜索与端到端配置共享同一语义指纹，生成开关、生成配额和每次运行的 Expansion 数量仍作为运行配置记录。

三个独立版本为 `online-graph-projection-v1`、`projected-prefix-replay-v2` 与 `action-family-outcome-v2`。它们分别记录在投影产物、Replay lineage、样本和兼容性清单中。[data.py](data.py) 与 [train.py](train.py) 核对样本、冻结划分、数据清单和模型 checkpoint 的相关版本。旧监督数据需要从归档重新生成。合成测试验证旧样本、旧 lineage 与旧数据清单被拒绝，关键运行代码变化会改变语义指纹。

**剩余风险。** 整文件哈希有意偏保守，相关模块的纯记录改动也可能令旧产物需要重新验证。

## 5. Pilot 配置、预算和运行状态

- [搜索验证配置](configs/pilot.v2.json) 关闭生成，[完整端到端验证配置](configs/pilot-e2e.v2.json) 开启生成，K=3。两个模板均保留 5 次 Expansion 与原有初始策略超参数。30 次仍可手动配置。
- [runtime.py](runtime.py) 对初始化预留 Initialization、FGD fallback 与 IFM 各一次。每次扩展前预留 Expansion、可能的 FGD fallback 和 IFM 各一次。生成模式同时保留 K 次生成调用。若搜索达到安全上限，已有的可生成 Family 仍可使用预留调用，并记录搜索预算限制。
- 运行清单、批次报告和分析分别记录搜索完成情况和生成结果。显式区分关停、未启动、成功、Family 不足、生成器主动拒绝以及技术失败。并列记录实际成功数、Family 缺额、主动拒绝数和失败数。合成测试覆盖这些状态及受限搜索先停、生成仍可执行的边界。

**剩余风险。** 调用上限按尝试次数保守预留。真实运行的 token、超时与实际费用仍受所选服务和定价影响。

## 离线验收与交付

- Python 3.11、PyTorch CPU。新版 24 项 unittest 通过，编译和 Git diff 静态检查通过。原基线代码和归档本轮未改动。上一轮报告的基线 T18 CRLF 哈希校验问题仍属于既有问题。
- 搜索和端到端 Mock CLI 各使用相同的 3 条合成 Claim，各执行 15 次模拟 Expansion。搜索模式全部搜索完成且生成关闭；端到端模式全部搜索完成，成功生成 5 个挑战，累计缺 4 个 Family 名额。两次运行都记录 0 次真实 API 请求。
- 本轮只执行了历史日志结构审计、静态检查及 Mock/合成测试。真实历史重放、正式数据构建、真实训练、真实在线搜索和大型模型下载停留在待审查后的手动阶段。 [手动运行指南](RUNBOOK.md)
