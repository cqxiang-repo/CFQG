# RANDOM 搜索版本

默认策略：`random`。实现、Prompt 和 Registry 与另外两份保持一致，配置独立。完整协议、共享初始化、成本解释和 120/880 命令见 [上级说明](../README.md)。

```powershell
python scripts/run_tests.py
python scripts/run_search_revision_tests.py
python scripts/run_claims.py --config config.search.example.json --mock --sample-size 1
```

`config.example.json` 为 12/2/16 完整生成；`config.search.example.json` 为待 pilot 校准的 30/3/31 仅搜索配置。BFS/DFS 在当前节点的关系中均匀随机选择。真实运行须复制配置并手动填写模型/API，三策略先共用准备完成的共享初始化目录。

历史 results、旧示例和历史验证文档源自原 Random 版本，不代表当前修订或 BFS/DFS 的真实实验结果。当前验证以 `../verification.json` 和 `delivery_manifest.json` 中的 revision_validation 为准。

本轮状态/局部观测修订：详见 [交付报告](../STATUS_LOCAL_GAIN_REVISION.md)。技术失败可新建 Attempt 重试，正常零收益不重跑；CSV 的 local_observed_gain 统计与严格全局收益分开。
