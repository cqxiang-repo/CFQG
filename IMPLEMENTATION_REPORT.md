# CFQG C-design v0.3 实施报告

## 实际变更

- `src/cfqg/co_explore_v03` 提供 `run(claim, config)`、单条及批量 CLI、统一比较入口。Claim Analysis 使用严格 JSON 契约，分配 Run 内 ID 并校验 commitment 原文片段。ATOMIC 候选以 hypothetical 写入语义图，节点与多重边保留去重来源，FGD 槽位独立于递归节点。
- Reasoning Step 以一次逻辑模型调用处理当前交付和新发现。程序核对当前请求版本与实际交付引用，再按决策原子更新路径。条件自动继承，独立修订保留原路径审计信息与同一重定向额度。引导与开放动作由种子和 epsilon 调度，相同 SpecKey 请求合并，同一 BaseKey 的 scope 变体共用尝试预算。缓存区分精确交付、兼容候选子集和新执行。
- 所有方法共享预算账本、输出协议和最终批量生成器。程序记录实际模型请求、超限、格式与传输重试、FGD fallback、截断与废弃交付。快照用临时文件原子替换，JSONL 顺序记录完整状态提交，可离线恢复语义图、路径和结果池。
- 复用了 `src/cfqg/registry.py`、原 23 关系 Registry、`src/cfqg/llm_client.py` 和其配置读取接口。将历史 V2 的本地 FST/FrameNet 推理原语抽至 `CFQG_FUNDAMENTAL_ALGORITHM/frame_backend.py`，旧 FGD 仍从原入口调用原解析和主 Frame 策略。新适配器保留多个有可用槽位的 Frame。发布基线为 `cfqg-v2-pilot` 的 `d7c2e35f`，历史结果及比较脚本仍在分支上。
- 同预算比较提供单批 Direct、迭代推理增强 Direct、共享算子的随机语义搜索及带记忆、图观察、工具选择和缓存的 Strong Search Agent。新运行只使用 Claim、内部模型知识、原关系和可选本地语义资源。附带示例配置和可复现测试。

## 软件验收

| 验证 | 命令或运行方法 | 结果 |
| --- | --- | --- |
| 根目录 V1 与 v0.3 软件测试 | `python scripts/run_tests.py` | 64 项通过，其中 21 项是 v0.3 新增 |
| V2 历史回归 | `python -m unittest CFQG_FUNDAMENTAL_ALGORITHM.learned_search.tests.test_semantics CFQG_FUNDAMENTAL_ALGORITHM.learned_search.tests.test_projection CFQG_FUNDAMENTAL_ALGORITHM.learned_search.tests.test_learning -v` | 在现有 `cfqg-v2` Python 3.11 环境中 32 项通过 |
| 安装及命令查验 | `python -m pip install -e '.[co-explore]'`、`co_explore_v03 --help` | 通过 |
| 五方法确定性集成 | `python -m cfqg.co_explore_v03 --claim "我是你的小学同学。" --mock --compare --output-dir runs/v03-smoke` | 5 个入口完成，生成完整本地比较汇总 |
| 本地 FST / FrameNet 集成 | 使用原 FST 权重和 FrameNet 1.7，在禁止网络请求的测试进程中跑完整 v0.3 Mock 流程 | 识别 2 个 Frame，提交 16 个本地槽位，4 次脚本化模型调用，最终交付得到处理 |
| 轨迹回放与预算 | 根目录测试含绑定、共享请求、缓存重放、失败重试、最后一轮交付、无网络执行、最终语义图与推理状态回放 | 与快照一致 |

## 两条历史 Claim 的真实模型工程试跑

模型为仓库已有 DHU 端点上的 `Qwen3.8-27B-1`。从 `claims_28.jsonl` 取前两条，种子 42，所有方法共用每条 65,000 token、9 次模型请求、至多 1 次语义操作、2 次推理及 5 条 Challenge 的上限。试跑使用 API FGD fallback 模式，在实现迭代中完成。下面是实际输出条数和服务端报告的总 token。原始结果、失败和汇总留在本地 `runs/v03-real-pilot`。

| 方法 | MSC 样本输出 / token | ROCStories 样本输出 / token |
| --- | ---: | ---: |
| Co-Explore v0.3 | 2 / 13,897 | 0 / 4,527 |
| Direct LLM | 3 / 4,708 | 0 / 6,101 |
| Reasoning-enhanced Direct | 0 / 11,549 | 0 / 2,125 |
| Semantic Search | 0 / 3,194 | 3 / 8,342 |
| Strong Search Agent | 0 / 3,733 | 0 / 6,071 |

这次运行测得 39 次模型请求及 64,247 token。有些生成响应在格式重试后仍未通过校验，个别推理交付超过输入上限。实跑后压缩了发给模型的 schema 和外围语境，并将 A/B 注册为程序管理的协议身份，以覆盖模型省略听者或发话者实体的情况。输出条数用于接口和成本检查。领域前提真假、私域模板实际可用性和应答区分度尚待独立评价。

对 ROCStories 的单方法复查先复现了模型仅返回对象实体而遗漏 A/B 的情况。注册协议身份后，同预算复跑完成初始化和两次推理，末轮语义交付进入模型，4 次调用均通过 JSON 校验，服务端计费 6,232 token，最终状态为 `no_targets`。该复查的原始日志位于本地 `runs/v03-real-compact-check`。

## 实施选择与后续验证

- 新语义空间使用节点、边和槽位字典与方向索引实现多重有向图。初始化后创建稳定 ID，节点深度由最短已发现路径维护。原图以创建森林为前提，改用新存储可避免影响既有算法，且无需增加图依赖。实体专用关系和 `isFilledBy` 保留在 Registry，默认递归空间不启用。
- API 返回 usage 时使用服务端数值。初始化和未来交付预留，以及 usage 缺失时的记账，使用明确标记的 UTF-8 token 估算。估算与供应商 tokenizer 存在偏差，服务端回报超预算时终止后续请求并记录越界。逻辑提交以完整小状态快照记入 trace，用于离线重建，崩溃续跑待实现。
- 新比较中的 Semantic Search 复用语义操作和共同生成协议，以随机开放探索和同一 Target 契约作可比变体。历史 Feasibility、Family 和术语不同的原报告通过原入口运行。旧工作区的未发布 Direct 提交仍保存在原位置，本分支的 Direct 使用共同的 v0.3 协议。
- 结构验证可以检查来源引用、字段、预算与状态一致性。关系语义、模型提出的适用条件、修订依据独立性、模型假定的错误前提和最终话术质量仍需人工验证。完整 28 条的正式比较和下游应答实验待开展。

安装、批量输入和正式比较命令见 `README.md` 的 CFQG C-design v0.3 小节。
