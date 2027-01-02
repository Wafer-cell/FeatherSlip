import os
import threading
import time

from fastapi import FastAPI

HOST = "127.0.0.1"
PORT = int(os.environ.get("FS_UI_PORT", "8002"))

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
    return d


def server_upline():
    import uvicorn
    srv = uvicorn.Server(uvicorn.Config(
        app, host=HOST, port=PORT, log_level="warning", timeout_graceful_shutdown=1))
    threading.Thread(target=srv.run, daemon=True, name="ui-status").start()
    return srv
