# TODO

记录已知问题与待办。按优先级从高到低。

## 待办

### 1. `_flatten` 的工具调用段缺少唯一标识

**位置** `memory.py` → `MemoryManager._flatten`

**现状** assistant 消息带 `tool_calls` 时，只拼了工具名：

```
[调用工具: ptc]
```

**问题** 所有 ptc 调用在扁平化后都是同一串字符。2026-10-25 那次归档的 45 段原文池里，
`[调用工具: ptc]` 出现了 10 次，`[调用工具: recognize]` 出现 2 次。

两层影响：

- 模型看到十个逐字相同的 `[0] [调用工具: ptc]`，`raw_idx` 指向哪一条无从分辨，
  存档里已经存在片段指错的情况。
- `memory_cursor.json` 的 `tail` 会含有重复哈希。`_resolve_start` 的容错分支
  「从末尾反向搜 `tail[-1]`」一旦碰上重复值，会定位到较早那次，导致该段重复归档。
  此分支目前未触发（尾部窗口对齐一直成功），属于潜伏问题。

**修法** 拼成有区分度的形式，例如：

```python
content += f"\n[调用工具: {name}#{tc.get('id') or idx}]"
```

或带上参数摘要前若干字符。改完哈希全变，下一次归档会退化成全量一次，
此后自然重置，无需额外操作。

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

- ptc 输出编码 / 超时杀进程树 / 去掉 powershell 中转 —— `6feb9db`
- 记忆中枢输出结构改为 `{date, events[{title, sum, raw_idx}]}` —— `3b623dd`
- 同日归档覆盖问题改为追加 —— `3b623dd`
- `date` 的 Optional 收窄 —— `2495bf8`
- 全量归档导致重复 —— `862291b`（改为以磁盘为准）
- 哈希集合无界增长且去重缺失 —— `efa3bac`（改为游标）
