# TODO

记录已知问题与待办。按优先级从高到低。

## 待办

### 2. `_store_raw` 的「池子与引用不一致」分支未测

**位置** `memory.py` → `MemoryManager._store_raw`

外部删掉 `raw_memories/<日期>.json` 但保留 `memory.json` 对应条目时，
会打印「丢弃旧事件」并清空 `existing`。逻辑写了，但没有针对性的测试用例。

### 3. `memory.json` 里的旧格式条目

`2026-10-18` 与 `2026-10-22` 仍是纯字符串列表（旧结构，无 title/sum/raw_ref）。
`recall` 已兼容，但 10-18 那条没有原文池可回溯。是否需要迁移或补跑，待定。

### 4. 备份文件堆积

`memory.json.bak-*`、`raw_memories/*.bak-*`、`memory_marks.json.bak-*`
已经在 `.gitignore` 里，但目录下会一直堆积，没有清理机制。可以考虑加个数上限或手动清。

## 已解决

- `_flatten` 工具调用段唯一标识 —— 见上方第 1 条，已修
- ptc 输出编码 / 超时杀进程树 / 去掉 powershell 中转 —— `6feb9db`
- 记忆中枢输出结构改为 `{date, events[{title, sum, raw_idx}]}` —— `3b623dd`
- 同日归档覆盖问题改为追加 —— `3b623dd`
- `date` 的 Optional 收窄 —— `2495bf8`
- 全量归档导致重复 —— `862291b`（改为以磁盘为准）
- 哈希集合无界增长且去重缺失 —— `efa3bac`（改为游标）
