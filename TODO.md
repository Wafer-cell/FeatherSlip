# TODO

记录已知问题与待办。按优先级从高到低。

## 待办

### 1. 主动唤醒时终端被遮住就等于没醒 (不急)

`active_send._fire()` 只往队列里塞一句话。如果你正开着浏览器、终端被盖住,
那句「已等待 300 秒」根本不在视野里 —— 主动唤醒的全部意义是让你注意到我,
一个看不见的窗口等于没醒。

**手段是现成的**: Windows Terminal 的真实容器是 `CASCADIA_HOSTING_WINDOW_CLASS`
那个 HWND; `GetConsoleWindow()` 返回的 PseudoConsoleWindow 坐标恒为 0, 动它无效。
`SetWindowPos` / `ShowWindow` 能直接改窗口位置与显隐, 与终端里谁在画界面无关。

**待定**: 抢回前台, 还是只闪一下任务栏。前者会打断正在进行的输入, 后者温和;
另, 从后台抢焦点受 Windows 前台锁限制, 可能要 AttachThreadInput。

### 2. 收尾杂项 (不急)

- 根目录的 `log.log` 已不再写入 (日志改到 `logs/<date>.log`), 留着容易骗到自己, 可删。
- `Naloxone_crash_*.drug` 目前 2 份共 390KB, 一天按两三次 ^C 也就几十 MB/月,
  暂无清理必要。等真上百个再谈保留份数上限。
- 未 push: `origin/main` 停在 `9f8a954`, 本地待推 8 条 (HEAD `088bcd6`)。
  原先列的四条 (`0d367ce` 等) 已在远端; `UIC_click.py` 的改动也已提交, 工作区干净。

## 已确认不处理

### 备份文件堆积 (原待办第 2 条, 已作废)

`memory.py` 现在只有 `.tmp` + `os.replace` (`_atomic_dump`), 不再生成 `*.bak-*`;
`write_dump` 在目标已存在时滚动成 `.prev`, 只保一代。目录下实测 0 份 `.bak-*`。
原描述对应的是老版本, 不需要再做什么。

### `memory.json` 里的旧格式条目

`2026-10-18` 与 `2026-10-22` 仍是纯字符串列表 (旧结构, 无 title/sum/raw_ref)。
`recall` 已兼容, 返回字符串, 功能无缺失。

**不做迁移的理由**: 这两条对应的 raw 原文池从未存在过。补跑归档等于让模型凭空
重写摘要, 产出的不是记忆而是编造。保持现状, 代价只是 10-18 那条无法回溯原文。

## 已解决

- **`process()` 后端异常兜底** —— `993d0f0`。
  `send()` 抛异常时不再让线程静默死掉: `_safe_send()` 用 `yield from` 包住,
  `except` 里 `root.exception` 记完整栈, 并吐一个 `_BackendFailed` 哨兵;
  `process()` 认出哨兵后 `continue` 回到 `backend_run.wait()`, 半截内容不进 messages。
  注意别用 `break`: 它只跳出 `for`, 后面 `put([])` 照跑, 主循环会多收一轮空结果。
  **实测** (2026-11-15, 故意把 key 尾部加一位触发 401): `19:10:48` / `19:10:58` /
  `19:11:11` 三次连续失败, 每次之后主循环都还能接收输入, 上下文只涨用户那一条,
  无 CRITICAL、无 dump。遗留: 每失败一次会留一条孤立的 user 消息 (助手没回),
  连续失败会攒出几条「自说自话」; 要不要在异常分支回滚掉那条, 尚未决定。

- **`context_manage` 过期判据** —— `088bcd6`。
  原来按「条」数 (`len(messages) - 1 - i > 10`), 而一次工具调用占 2 条 (带图 3 条),
  所以一轮跑超过 5 个工具时, **本轮刚跑完的那几个** 在轮次结束前就被压成占位符了。
  改为 `_rounds_back()` 按「带 tool_calls 的 assistant」计数, `expire_rounds=8`,
  最近一次永远是原文。同时:
  1. 旧占位符 (形如「中括号 + 减号 + 中文」, 原文见 `088bcd6` 的 diff) 改成
     合法注释 `# [已压缩] ptc 代码原文未保留, 需要重跑请重写` ——
     旧串长得像代码, 一旦被当成代码填回 `ptc.py` 就是 `SyntaxError: line 1`,
     还会连带把执行器草稿纸写坏; 文档里也不再原样保留它, 免得又被谁捞走;
  2. `tool_calls` 改为遍历全部 (原来只看 `[0]`, 第二个是 ptc 就永远逃过压缩);
  3. `json.loads` 包 `try`, 半截 JSON 不再掀翻主循环
     (`context_manage` 在 dispatch 的 try 外面, 一抛就是落盘 + raise);
  4. `json.dumps(..., ensure_ascii=False)`, 压缩后中文不再变转义序列。
  **顺带确认**: `ptc.py` 是草稿纸, 被 `.gitignore` 忽略, 每次调用整份覆写,
  它出问题不影响任何模块 —— 别把它当"跑坏了的核心文件"。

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
