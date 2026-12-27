import io
import os
import json
import time
import asyncio
import threading
from fastapi import FastAPI, WebSocket, WebSocketDisconnect, HTTPException
from pydantic import BaseModel, Field
import logging

log = logging.getLogger("FeatherChat Server")
HERE = os.path.dirname(os.path.abspath(__file__))
LOG_DIR = os.path.join(HERE, "logs")
PART = {}                 # id -> {display_name}
MSG = []                  # 全量消息，按 seq 有序
SEQ = 0
IDEM = {}                 # client_msg_id -> seq（只留最近 IDEM_KEEP 条）
IDEM_KEEP = 2000
ONLINE = {}               # pid -> set(WebSocket)
_LOCK = threading.Lock()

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
        print("[FeatherChat] 跳过 %d 行坏数据（末尾写一半）" % bad)
    print("[FeatherChat] 从盘重建 %d 条，seq=%d，幂等表 %d 条"
          % (len(MSG), SEQ, len(IDEM)))


# ---------------------------------------------------------------- 模型

class MsgIn(BaseModel):
    sender: str
    body: str
    to: list[str] | str = "*"
    client_msg_id: str | None = None
    meta: dict = Field(default_factory=dict)

class User(BaseModel):
    identity:str
    visible_name:str

# ---------------------------------------------------------------- 推送

async def _push(msg):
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
    who = ",".join(msg["to"]) if msg["to"] else "-"
    body = (msg["body"] or "").replace("\r", " ").replace("\n", " ")
    if len(body) > 60:
        body = body[:60] + "…"
    log.info("[FeatherChat] %d %s -> %s: %s"
          % (msg["seq"], msg["sender"], who, body))

# ---------------------------------------------------------------- 应用

app = FastAPI()


@app.post("/msg")
async def post_msg(m: MsgIn):
    global SEQ
    if m.sender not in PART:
        raise HTTPException(400, "unknown sender: %s" % m.sender)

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
def history(after: int = 0, limit: int = 200):
    out = [m for m in MSG if m["seq"] > after ]
    return {"seq": SEQ, "messages": out[:limit]}


@app.get("/status")
def status():
    return {
        "seq": SEQ,
        "messages": len(MSG),
        "online": {pid: len(s) for pid, s in ONLINE.items()},
        "participants": list(PART),
    }

@app.post("/register")
def register(user: User):
    global PART
    if user.identity not in PART:
        PART[user.identity] = {"id":user.identity,"vname":user.visible_name}
        return {"result":"added"}
    else:
        return {"result":"already added"}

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

def server_upline():
    global _SERVER
    _load_all()
    import uvicorn
    log.info("[FeatherChat] 服务器启动")
    _SERVER = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=8000,log_level="warning", timeout_graceful_shutdown=3))
    threading.Thread(target=_SERVER.run,daemon=True).start()
    log.info("[FeatherChat] 服务器已上线")
    return _SERVER
    
    
