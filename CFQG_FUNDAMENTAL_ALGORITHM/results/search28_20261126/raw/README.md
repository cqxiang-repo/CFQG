# 28 条 Claim 的搜索轨迹

此目录提供可在 GitHub 读取的原始运行文件。

- random_28/claims/、bfs_28/claims/、dfs_28/claims/ 中按 Claim ID 查找运行记录，每条运行位于 attempt_001/。
- 每个 attempt 的 run_manifest.json 包含原始 Claim 和状态，families.json 包含该次运行生成的 Family，candidates.jsonl 记录候选，events.jsonl、calls/ 和 checkpoints/ 记录搜索过程。
- shared/ 保存共享初始化记录，claims_28.jsonl 是三种算法共同使用的样本，initialization_coverage.json 记录原始 30 条中的初始化情况。
- 一些运行标为 partial 或 failed，其已有文件按实际状态保留。记录中的绝对路径反映原运行环境。

三种算法分别有 28 条运行记录。RANDOM 完整 9 条、部分完成 16 条、失败 3 条，BFS 完整 11 条、部分完成 17 条，DFS 完整 13 条、部分完成 14 条、失败 1 条。
