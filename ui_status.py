import os
import threading
import time

from fastapi import Body, FastAPI, HTTPException

HOST = "127.0.0.1"
PORT = int(os.environ.get("FS_UI_PORT", "8002"))
ALLOWED_COMMANDS = ("help", "cost", "session", "dump", "fence", "refill", "stop")

app = FastAPI()
_lock = threading.Lock()
_ST = {
    "tool": None,
    "tool_since": None,
    "last_tool": None,
    "busy": False,
    "session": None,
    "model": "",
    "id": "",
    "messages": 0,
    "started": time.time(),
    "pid": os.getpid(),
}


def update(**kw):
    with _lock:
        _ST.update(kw)


def tool_begin(name):
    with _lock:
        _ST["tool"] = name
        _ST["tool_since"] = time.time()
        _ST["busy"] = True


def tool_end(name):
    with _lock:
        now = time.time()
        since = _ST.get("tool_since") or now
        _ST["tool"] = None
        _ST["tool_since"] = None
        _ST["last_tool"] = {
            "name": name,
            "ts": now,
            "ms": int((now - since) * 1000),
        }


@app.get("/status")
def status():
    with _lock:
        d = dict(_ST)
    if d.get("tool_since"):
        d["tool_s"] = round(time.time() - d["tool_since"], 1)
    d["commands"] = list(ALLOWED_COMMANDS)
    return d


class _Pending:
    def __init__(self):
        self.lines = []
        self.verdict = None
        self.event = threading.Event()


_current = None


def say(text):
    cur = _current
    if cur is not None:
        try:
            cur.lines.append(text)
        except Exception:
            pass


def finish_command(verdict):
    cur = _current
    if cur is None:
        return
    cur.verdict = verdict
    cur.event.set()


@app.post("/command")
def command(payload: dict = Body(...), wait: float = 10.0):
    global _current
    text = str(payload.get("command") or "").strip()
    if not text.startswith("/"):
        raise HTTPException(400, "command 必须以 / 开头")
    body = text[1:].strip()
    name = body.split(maxsplit=1)[0].lower() if body else ""
    if name not in ALLOWED_COMMANDS:
        raise HTTPException(403, "这条命令不允许从 UI 发起: %s" % name)
    if name == "fence" and body.split(maxsplit=2)[1:2] not in (["list"], []):
        raise HTTPException(403, "从 UI 只能 /fence list, 加减围栏请在终端里做")
    with _lock:
        if _current is not None:
            raise HTTPException(409, "上一条命令还没回来")
        pending = _Pending()
        _current = pending
    try:
        import utils
        utils.ui_send_reason.put(text)
        utils.ui_send.set()
        got = pending.event.wait(wait)
    finally:
        _current = None
    if not got:
        return {"ok": False, "lines": [], "error": "FS 没有在 %gs 内处理这条命令" % wait}
    return {"ok": True, "lines": pending.lines, "verdict": pending.verdict}


def server_upline():
    import uvicorn
    srv = uvicorn.Server(uvicorn.Config(
        app, host=HOST, port=PORT, log_level="warning", timeout_graceful_shutdown=1))
    threading.Thread(target=srv.run, daemon=True, name="ui-status").start()
    return srv
