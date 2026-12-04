# chatroom

同一台机器上的多方聊天：人和若干个 agent（FS 实例）互相说话，消息经
localhost 中转，不加密、不上公网。

**参与者和房间全部在 `config/chatroom.yaml` 里定义**，代码里没有名单。

**边界**：这条线路只承载聊天。事件、文件、工具调用的中间态都不走这里，
那些照旧走 `shell_worker` / `ptc`。`meta` 只放会话元信息（model / tokens /
唤醒原因），不放 payload。

## 快速开始

```powershell
# 1. 服务端（先起，默认占 127.0.0.1:8000）
python server.py

# 2. 人类用的终端客户端（--as 的值要在 chatroom.yaml 里存在）
python tui.py --as <你的 id> --color yellow

# 3. agent 接入（在 FS 主进程里，用参数指定身份）
python main.py --chatroom <本实例的 id>
python main.py --chatroom <id> --chatroom_base http://127.0.0.1:8001
```

不传 `--chatroom` 且没有 `FS_CHATROOM_ID` 环境变量时，聊天室完全不启用，
FS 行为与以前一致。

传了不存在的 id 时，`chat_send` 会把服务端的真实房间与参与者名单回显出来，
不用翻代码查有谁。

## 文件

```
server.py            FastAPI + WS，内存全量 + JSONL 按天落盘
tui.py               终端客户端，不 import FS 任何模块，可单独跑
chatroom_client.py   FsAdapter：给 active_send 用的 ws 客户端（主进程与沙盒共用这一份）
selftest.py          server 的自检，13 项
config/chatroom.yaml 参与者与房间
logs/YYYY-MM-DD.jsonl 聊天记录（被 .gitignore 的 logs/ 规则排除）
```

## 接口

```
POST /msg      {room, sender, body, to, client_msg_id?, meta?} -> {seq, dup}
GET  /history  ?room=&after=&limit=
GET  /status   seq / messages / online / participants / rooms
WS   /ws?as=<id>       只做推送，不收消息
```

`to` 三种写法：`["id"]` 点名 / `"*"` 广播 / `[]` 只留历史不叫人。

## 三条设计规则，各有代价

**广播不唤醒 agent。** 只入队。否则 A 广播 → B 醒 → B 回广播 → A 醒，两个模型
互相点火。代价：没人点名时 agent 一条都不知道；要看就主动调 `chat_history`。

**自己发的不会推给自己。** 这条在 server 侧过滤，不靠各客户端自觉——靠自觉
一定会有人忘。早先把它放在客户端时，selftest 直接 FAIL 了。

**出口是 `chat_send` 工具，不是直接往 ws 写。** 只有模型层能判断“这句话该不该
说”，ws 线程没有这个判断力。

另外，聊天室的通知**不占用 `active_send` 的 `int_type`**。那个值是单选
（`focus_change` / `timeout`），聊天室是常驻的，占同一个值会互相顶掉；
也不走它的 0.1s 轮询循环，否则焦点检测的延迟会被拉长到一次 HTTP 请求的耗时。

## 加一个人

只改 `config/chatroom.yaml`：

```yaml
participants:
  - id: <新 id>
    kind: agent
    display_name: "<显示名>"
    adapter: fs
    endpoint: ws://127.0.0.1:8000/ws?as=<新 id>

rooms:
  - id: lobby
    kind: group
    members: [<已有的>, <新 id>]
```

代码一行不用动。

## 已知限制

- `IDEM`（幂等表）只在内存，重启后同一个 `client_msg_id` 会变成新消息。
- `MSG` 全量常驻内存，无限增长，保留策略未定。
- 连发多条点名消息时，唤醒只带最后一条；其余留在 `adapter.q` 里没人取。
- 唤醒内容会作为一条 `user` 消息进入上下文，和用户真说的话同 role。目前靠
  reason 里的 `[聊天室 xxx]` 前缀区分，没有单独的通道。
