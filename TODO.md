# TODO

记录已知问题与待办。按优先级从高到低。

## 待办

### 1. `process()` 线程没有异常兜底

`main.py` 的 `process()`(约 843-918 行) 整段没有 `try/except`。`send()` 一旦抛异常
(超时 / 429 / 响应 JSON 解析失败 / 网络断开), 线程会静默死掉, 主循环永远卡在
`utils.output_pipe.get()` 上。

表现是「假死」: 屏幕上一直在转, 实际上后端已经没了。比崩掉更难查 —— 崩掉至少
`log.log` 里还有条尾巴, 假死连这个都没有, 只有最后一条 `用户输入`。

**修法**: 在 `send_exception()` 位置外面包一层, `except` 里把 traceback 塞进
`output_pipe`; 主循环那边识别到错误就打出提示、把错误原样记进 messages,
让用户能选重试还是放弃。不碰渲染逻辑。

### 2. 备份文件堆积

`memory.json.bak-*`、`raw_memories/*.bak-*`、`memory_marks.json.bak-*`
已在 `.gitignore` 里, 但目录下会一直堆积, 没有清理机制。可以考虑加个数上限或手动清。

### 3. 收尾杂项 (不急)

- 根目录的 `log.log` 已不再写入 (日志改到 `logs/<date>.log`), 留着容易骗到自己, 可删。
- `Naloxone_crash_*.drug` 目前 2 份共 390KB, 一天按两三次 ^C 也就几十 MB/月,
  暂无清理必要。等真上百个再谈保留份数上限。
- 未 push: `0d367ce` / `5835334` / `e8dc3d1` / `904e0c5`。
  另: `UIC_click.py` 有用户自己的未提交改动, 推送前需确认是否一并带上。

## 已确认不处理

### `memory.json` 里的旧格式条目

`2026-10-18` 与 `2026-10-22` 仍是纯字符串列表 (旧结构, 无 title/sum/raw_ref)。
`recall` 已兼容, 返回字符串, 功能无缺失。

**不做迁移的理由**: 这两条对应的 raw 原文池从未存在过。补跑归档等于让模型凭空
重写摘要, 产出的不是记忆而是编造。保持现状, 代价只是 10-18 那条无法回溯原文。

## 已解决

- **崩溃 / 中断落盘与日志体系** —— `0d367ce`、`5835334`、`e8dc3d1`、`904e0c5`。
  1. `write_dump` / `dump_path` 抽出, `handle_exit`、`/dump`、崩溃路径共用;
     写盘改为 `tmp -> fsync -> os.replace`, 目标已存在时先滚动成 `.prev`。
  2. `install_sigint_hook()` 挂在 `main()` 第一行, SIGINT 与 SIGBREAK 都走
     `_emergency_dump`: 抢锁 -> 落盘 -> `os._exit(130)`。里面只走 `os.write`,
     不碰 logging 和 renderer (^C 时可能正有别的线程持着 logging 的锁)。
  3. 主循环外层补 `except BaseException`, 落盘后 `raise`, 防不走信号机制的中断。
  4. 日志改为 `logs/<date>.log`, `mode="a"`, 绝对路径基于 `__file__`;
     `datefmt` 改成 `%m-%d %H:%M:%S`; `openai`/`httpx`/`httpx2`/`httpcore`/
     `httpcore2`/`urllib3`/`asyncio`/`PIL`/`tiktoken` 压到 WARNING。
     (`httpx2` 是 openai 包的新依赖, 写死 `httpx` 压不住它。)
  5. `root.setLevel` 保持 INFO, 但逐轮补了日志: 每轮工具数与耗时、每次输入字符数、
     每次工具完成; 原来四处 `debug` 级的 full messages 在默认 INFO 下从未落地过。
  6. `memory.py` 从全 `print` 改为 `logging.getLogger("memory")`, 补齐
     `allocate_session` / `_resolve_start` / `_validate` / `_store_raw` /
     `_commit` / `generate` / `recall` / `export_index` 的关键节点。
     `_store_raw` 池与引用不一致那条从 `print` 升为 WARNING。
  7. 信号处理里的中文提示乱码: `os.write` 直接写 fd 绕过 stdout 的编码层,
     而控制台实际是 cp936。改为模块加载时探测一次真实代码页存入 `_CONSOLE_CODEC`,
     按 `os.isatty()` 分流 —— tty 用代码页 + CRLF, 管道/文件仍用 UTF-8, 编码失败
     退回 UTF-8 不丢字。不在 handler 里现 import ctypes (import 锁可能把它卡死)。

  **实测**: 两次真实 ^C 均落盘成功 (messages=211 / 274), 屏幕提示正常无乱码,
  `logs/2026-11-14.log` 记下两条 CRITICAL, `.tmp` 无残留,
  重启后 `HTTP Request` 噪音归零。
- `_store_raw` 丢弃旧事件不生效、旧事件与新事件撞索引 —— `fccf69a`。
  `_commit` 曾自行调用 `_load_disk()` 覆写 `_store_raw` 的清理结果, 且新事件 `raw_ref`
  从 0 重排与旧事件重叠。现改为盘只读一次, `disk` 由 `generate` 贯穿到 `_commit`。
  **注意**: `_commit` 的第一个参数 `disk` 必须来自调用方持有的同一份对象, 不要改回
  在 `_commit` 内部重新读盘 —— 那会让 `_store_raw` 的 `existing.clear()` 落不到磁盘上。
  已补四种情况的测试: 池被删短 / 池被整个删掉 / 池完好不误触发 / 旧事件为纯字符串。
- `_flatten` 工具调用段唯一标识 —— `6e23c87`
- ptc 输出编码 / 超时杀进程树 / 去掉 powershell 中转 —— `6feb9db`
- 记忆中枢输出结构改为 `{date, events[{title, sum, raw_idx}]}` —— `3b623dd`
- 同日归档覆盖问题改为追加 —— `3b623dd`
- `date` 的 Optional 收窄 —— `2495bf8`
- 全量归档导致重复 —— `862291b` (改为以磁盘为准)
- 哈希集合无界增长且去重缺失 —— `efa3bac` (改为游标)
