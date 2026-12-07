# CFQG C-design v0.3 实施计划

## 仓库审计

实施基线为 GitHub 的 `cqxiang-repo/CFQG`，从已发布的 `cfqg-v2-pilot` 分支提交 `d7c2e35` 派生。桌面旧工作目录 `CFQG_1201` 还有本地 Direct baseline 提交，其目标协议绑定历史 Feasibility/Family。新比较端点使用共同的 v0.3 契约；旧检出及未发布提交保留在原处。

| 资产 | 仓库入口 | 复用和兼容策略 |
| --- | --- | --- |
| ATOMIC/关系 | `src/cfqg/expand.py`、`src/cfqg/registry.py`、`config/atomic_registry_v1_1.json` | 复用原 Registry 的 23 条定义和 eligible/target_kinds。v0.3 以原定义渲染新 JSON Prompt，因原 expand_one 无 scope 且单候选，保留其旧入口。isAfter 保持头晚尾早，isFilledBy 槽值关系不递归，默认不递归实体。 |
| FGD | `src/cfqg/decompose.py`、`CFQG_FUNDAMENTAL_ALGORITHM/learned_search/fgd.py` | 提取复用既有 FST 推理和 FrameNet FE 查找。旧 `main_frame` 对歧义走 fallback，v0.3 保留多个有效 Frame 并独立记录来源。无可用本地槽位才调用带预算的 JSON fallback。 |
| 图与路径 | `src/cfqg/graph_store.py`、`CFQG_FUNDAMENTAL_ALGORITHM/BFS/src/cfqg/graph_store.py` | 原图的创建链是森林，关闭实体递归也无法直接表达带稳定边 ID 的多源去重。新包实现等价的有向多重边存储，保留旧图及调用者。 |
| 模型及日志 | `src/cfqg/llm_client.py`、`src/cfqg/config.py`、`src/cfqg/logging.py` | 复用无隐藏重试、拒绝重定向的 HTTP 客户端和凭据解析，适配记录接口，把输入/输出/重试/usage 接入新账本与 JSONL。旧接口保持兼容。 |
| Baseline 与实验 | 根目录历史 V1、`CFQG_FUNDAMENTAL_ALGORITHM/{BFS,DFS,RANDOM,learned_search}`、历史 Claim 与结果文件 | 保留原入口及实验。在新包提供 Direct、推理增强 Direct、共享语义操作的原方法风格基线、强 Search Agent，统一任务、生成、限制和计量。 |
| 测试 | 根目录 `tests/`、历史搜索策略测试、V2 `learned_search/tests/` | 保留已有测试；增加契约、状态、缓存、预算、生成、离线轨迹及 CLI 集成测试。 |

## 实施顺序

1. 在 `cfqg.co_explore_v03` 建立严格 schema、图存储、Registry/FST 适配器、带预算的模型接口和版本 Prompt。
2. 实现统一 Reasoning Step、原子路径决策、条件继承、目标去重、请求版本、两个 Frontier 和有限缓存重放。
3. 连接 Claim-only 主循环、共同生成器、比较入口、稳定快照和可恢复轨迹。
4. 先跑历史测试和确定性端到端测试，再验证同一小样本的完整比较命令。真实模型运行使用已配置的正式端点与凭据；真实研究结果单独记录。
