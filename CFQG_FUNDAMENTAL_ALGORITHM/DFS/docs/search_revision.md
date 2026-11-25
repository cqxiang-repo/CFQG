# Search trace revision v1

当前 contract_revision: frame_guided_v4_search_trace_v1；protocol_version 仍为 auto_objective_v4。仅修改搜索/日志/共享状态/运行模式和离线分析；六阶段语义 Prompt 与 semantic_v4 Registry 未修改。

新配置含 generation.enabled 与 limits.max_logical_calls_per_claim；配置加载只为这两项提供明确缺省值，不把旧契约运行迁移到新契约。历史 schema_examples/mock_complete 仍为原软件的只读示例，新的 Mock 运行有独立来源记录。

新增输出的定义、成本 actual/logical、unknown 与零收益、两种深度、Family 的事后首次发现与恢复边界，见上级 README。共享状态只在根初始化和根分解完成、验证通过后原子发布，逐 Claim 重用；源运行可从 source_run 解析共享 call_id。

原 test suite 保留 20 个检查上限；新增修订 suite 独立限制 20 个检查，命令 scripts/run_search_revision_tests.py。实际执行结果与未运行项见顶层 verification.json；Mock 仅证明软件流程。
