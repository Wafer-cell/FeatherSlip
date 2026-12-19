# -*- coding: utf-8 -*-
"""chatroom server —— 人 / agent 多方聊天的中转站。

这一版只做到"能跑通"：

  * 内存全量 + JSONL 落盘（按天），重启从盘重建，seq 接着往下走
  * client_msg_id 幂等：ws 断线重连重发的同一条不会写两遍
  * ws 长连接只负责推送；发消息统一走 POST /msg
  * to 显式：["id"] 点名 / "*" 广播 / [] 只留历史不叫人

不做：鉴权、加密、富媒体、持久化队列、动态注册。
"""
import io
import os
import json
import time
import asyncio
import threading

import yaml
from fastapi import FastAPI, WebSocket, WebSocketDisconnect, HTTPException
from pydantic import BaseModel, Field

HERE = os.path.dirname(os.path.abspath(__file__))
CFG_PATH = os.path.join(HERE, "config", "chatroom.yaml")
LOG_DIR = os.path.join(HERE, "logs")

# ---------------------------------------------------------------- 状态

CFG = {}
PART = {}                 # id -> {display_name, kind, adapter}
ROOMS = {}                # id -> {kind, members:[]}

MSG = []                  # 全量消息，按 seq 有序
SEQ = 0
IDEM = {}                 # client_msg_id -> seq（只留最近 IDEM_KEEP 条）
IDEM_KEEP = 2000

ONLINE = {}               # pid -> set(WebSocket)
_LOCK = threading.Lock()


# ---------------------------------------------------------------- 配置

def load_cfg():
    """读配置。没有 chatroom.yaml 就退回 .example —— 刚 clone 下来也能直接跑。

    chatroom.yaml 里是真实身份，不进仓库；.example 是模板。
    """
    global CFG, PART, ROOMS
    path = CFG_PATH if os.path.isfile(CFG_PATH) else CFG_PATH + ".example"
    if not os.path.isfile(path):
        raise SystemExit("!! 找不到 config/chatroom.yaml 或 .example")
    with io.open(path, encoding="utf-8") as f:
        CFG = yaml.safe_load(f) or {}
    PART = {p["id"]: p for p in CFG.get("participants", [])}
    ROOMS = {r["id"]: r for r in CFG.get("rooms", [])}
    if path != CFG_PATH:
        print("[chatroom] 没找到 chatroom.yaml，用模板 %s" % os.path.basename(path))


# ---------------------------------------------------------------- 落盘

def _day_path(ts):
    return os.path.join(LOG_DIR, time.strftime("%Y-%m-%d", time.localtime(ts)) + ".jsonl")


def _persist(msg):
    """持锁写盘。并发 POST 时 seq 已分配在锁内，写盘也必须同锁，
    否则文件行序会和 seq 错位——重启重建后 history 的返回顺序就是乱的。"""
    with _LOCK:
        _append(msg)


def _append(msg):
    """写一行并 fsync。同步函数，由端点丢进线程池调用。"""
    os.makedirs(LOG_DIR, exist_ok=True)
    line = json.dumps(msg, ensure_ascii=False) + "\n"
    with io.open(_day_path(msg["ts"]), "a", encoding="utf-8", newline="\n") as f:
        f.write(line)
        f.flush()
        os.fsync(f.fileno())


def _load_all():
    """按天顺序读回，坏行（只可能是末尾写一半）跳过。"""
    global SEQ
    if not os.path.isdir(LOG_DIR):
        return
    files = sorted(x for x in os.listdir(LOG_DIR) if x.endswith(".jsonl"))
    bad = 0
    for fn in files:
        with io.open(os.path.join(LOG_DIR, fn), encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    m = json.loads(line)
                except Exception:
                    bad += 1
                    continue
                MSG.append(m)
                if m.get("seq", 0) > SEQ:
                    SEQ = m["seq"]
    MSG.sort(key=lambda m: m["seq"])
    # 幂等表跟着重建：只留最近 IDEM_KEEP 条，和运行时那条裁剪规则一致
    for mm in MSG:
        cid = mm.get("cid")
        if cid:
            IDEM[cid] = mm["seq"]
    if len(IDEM) > IDEM_KEEP:
        for k in list(IDEM)[: len(IDEM) - IDEM_KEEP]:
            IDEM.pop(k, None)
    if bad:
        print("[chatroom] 跳过 %d 行坏数据（末尾写一半）" % bad)
    print("[chatroom] 从盘重建 %d 条，seq=%d，幂等表 %d 条"
          % (len(MSG), SEQ, len(IDEM)))


# ---------------------------------------------------------------- 模型

class MsgIn(BaseModel):
    room: str
    sender: str
    body: str
    to: list[str] | str = "*"
    client_msg_id: str | None = None
    meta: dict = Field(default_factory=dict)


# ---------------------------------------------------------------- 推送

async def _push(msg):
    """推给 to 里的在线连接。坏连接就地摘掉，不中断其他人。"""
    # 发送者自己永远不推。唤醒风暴的第一道闸放 server 侧——
    # 靠每个 adapter 自觉"过滤自己发的不回"，一定会有人忘。
    # to 入库时已规范成列表；用成员判断，拿列表跟 "*" 比永远 False
    pool = list(PART.keys()) if "*" in msg["to"] else msg["to"]
    targets = [p for p in pool if p != msg["sender"]]
    payload = json.dumps({"type": "msg", "msg": msg}, ensure_ascii=False)
    dead = []
    for pid in targets:
        for ws in list(ONLINE.get(pid, ())):
            try:
                await ws.send_text(payload)
            except Exception:
                dead.append((pid, ws))
    for pid, ws in dead:
        ONLINE.get(pid, set()).discard(ws)


def _log_msg(msg):
    """服务端一眼看全：谁的 TUI 没跟上，这里也留着完整流水。

    只做打印，不进状态、不影响推送。body 压成单行并截断——一条多行长文
    会把终端卷乱，反而看不见后面的。
    """
    who = ",".join(msg["to"]) if msg["to"] else "-"
    body = (msg["body"] or "").replace("\r", " ").replace("\n", " ")
    if len(body) > 60:
        body = body[:60] + "…"
    print("[chatroom] %d %s %s -> %s: %s"
          % (msg["seq"], msg["room"], msg["sender"], who, body), flush=True)

# ---------------------------------------------------------------- 应用

app = FastAPI()


@app.post("/msg")
async def post_msg(m: MsgIn):
    global SEQ
    if m.sender not in PART:
        raise HTTPException(400, "unknown sender: %s" % m.sender)
    if m.room not in ROOMS:
        raise HTTPException(400, "unknown room: %s" % m.room)
    if m.sender not in ROOMS[m.room]["members"]:
        raise HTTPException(400, "%s 不在 %s 里" % (m.sender, m.room))

    to = m.to if isinstance(m.to, list) else ["*"]
    for pid in to:
        if pid != "*" and pid not in PART:
            raise HTTPException(400, "unknown recipient: %s" % pid)

    with _LOCK:
        if m.client_msg_id and m.client_msg_id in IDEM:
            return {"seq": IDEM[m.client_msg_id], "dup": True}

        SEQ += 1
        msg = {
            "seq": SEQ,
            "room": m.room,
            "sender": m.sender,
            "to": to,
            "body": m.body,
            "ts": time.time(),
            "meta": m.meta or {},
        }
        # cid 落盘才能让重启后的幂等表重建。不存的话，重启前发过的
        # client_msg_id 在重启后会认不出来，客户端补发就变成"新消息"。
        if m.client_msg_id:
            msg["cid"] = m.client_msg_id
        MSG.append(msg)
        if m.client_msg_id:
            IDEM[m.client_msg_id] = SEQ
            if len(IDEM) > IDEM_KEEP:
                for k in list(IDEM)[: len(IDEM) - IDEM_KEEP]:
                    IDEM.pop(k, None)

    await asyncio.to_thread(_persist, msg)
    _log_msg(msg)
    await _push(msg)
    return {"seq": msg["seq"], "dup": False}


@app.get("/history")
def history(room: str | None = None, after: int = 0, limit: int = 200):
    out = [m for m in MSG if m["seq"] > after and (room is None or m["room"] == room)]
    return {"seq": SEQ, "messages": out[:limit]}


@app.get("/status")
def status():
    return {
        "seq": SEQ,
        "messages": len(MSG),
        "online": {pid: len(s) for pid, s in ONLINE.items()},
        "participants": list(PART),
        "rooms": {rid: r["members"] for rid, r in ROOMS.items()},
    }


_SERVER = None


def _close_server(delay: float = 0.3):
    time.sleep(delay)
    if _SERVER is not None:
        _SERVER.should_exit = True


@app.post("/shutdown")
def shutdown():
    threading.Thread(target=_close_server, daemon=True).start()
    return {"ok": True}


@app.websocket("/ws")
async def ws_endpoint(ws: WebSocket):
    pid = ws.query_params.get("as", "")
    if pid not in PART:
        await ws.close(code=4001)
        return
    await ws.accept()
    ONLINE.setdefault(pid, set()).add(ws)
    try:
        while True:
            raw = await ws.receive_text()
            if raw == "ping":
                await ws.send_text('{"type":"pong"}')
    except WebSocketDisconnect:
        pass
    except Exception:
        pass
    finally:
        ONLINE.get(pid, set()).discard(ws)


# ---------------------------------------------------------------- 启动

load_cfg()
_load_all()


if __name__ == "__main__":
    import uvicorn
    print("[chatroom] %d 参与者 %s" % (len(PART), list(PART)))
    print("[chatroom] %d 房间 %s" % (len(ROOMS), list(ROOMS)))
    _SERVER = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=8000,
                                            log_level="warning", timeout_graceful_shutdown=3))
    _SERVER.run()
