# Windows 本地日志文件占用修复

标记：windows_atomic_io_retry_v1。处理真实共享初始化期间出现的 WinError 5/32/33 本地文件打开或原子替换冲突。未增加模型或 HTTP 传输重试，未修改搜索策略、语义 Prompt、Registry、预算或输入。

## 修复

- JSON/JSONL 采用同目录、每次写入独占的临时文件，完整写入、flush/fsync、关闭后原子替换。避免固定 .tmp 名字冲突。
- 仅对 Windows 错误码 5、32、33 进行有限本地重试，最多 10 次；等待合计最多 5.55 秒。持久拒绝仍报错，不退回覆盖式写入。
- 替换最终失败时保留完整待写临时文件和原目标文件。
- events.jsonl 仅重试打开文件；一旦开始追加，写入/flush 失败不盲目重放，避免重复事件。
- 706401c97295995dbc9e15788ee9e4375b89e1fbe7488c2b0ffa0516f6d1feec 与已有 6406ef6 基线获得显式兼容。除已审计的 utils/logging 本地 I/O 补丁外，其他搜索/语义模块哈希检查不放松，继续复用已完成共享状态。升级原因记录为本地 I/O 修复。

## 当前中断的离线恢复

共享初始化已有两条完成。第三条的两个模型响应均已完整落盘且通过原解析器校验，错误发生于随后日志写入。已使用原始响应和原分解流程生成一个独立、标明来源的离线恢复视图，并验证 canonical initial_state；原 Attempt、原响应和原有两个共享状态文件均保留不变。原两个请求的 usage/成本继续归属原调用，恢复新模型请求为 0，不把历史调用当新增支出。

当前已有 3/30 条有效共享初始化。尚未替用户发起其余初始化或搜索；重新执行原 prepare_initial_states 命令会校验并跳过这 3 条，继续其余 27 条。不要重新抽样、删除 shared 或重建本轮配置。

## 离线验证

在原有有界 Revision Tests 的 T16 中增加：瞬时替换拒绝后成功、永久拒绝时原文件不变且待写内容保留、事件打开重试后只追加一次，以及真实 Windows 不共享 DELETE 的文件句柄释放后原子替换成功。测试不调用模型。完整三版本测试结果和恢复收据位于本地 windows_io_fix_20261125 工作记录及顶层 verification.json。

## 续跑命令（由用户执行）

```powershell
cd "C:\Users\chen\Desktop\第二篇-陷阱题自动生成\CFQG_FUNDAMENTAL_ALGORITHM"
python BFS/scripts/prepare_initial_states.py --config BFS/config.search.json --input experiments/search30_20261125/claims_30.jsonl --output experiments/search30_20261125/shared
```

等共享初始化显示 complete 后，再执行之前的 RANDOM、BFS、DFS 搜索命令。

## 第二次错误：CRT 只给 errno=13

补丁 v2 同样对 Windows 上没有 winerror 字段的 EACCES/EPERM 进行有限本地重试。模型请求不重试。此轮文件访问失败对应的两个已保存成功响应已离线恢复，原失败记录在 offline_recoveries.previous_entry 中保留，成本只归属原调用一次。当前共享状态为 26/30，剩余 4 条是模型协议校验失败，需要用户重新执行 prepare_initial_states 命令补跑；成功的 26 条会跳过。三版本文件锁/兼容重试/一致性各 3 项针对检查通过，新增模型请求为 0。
