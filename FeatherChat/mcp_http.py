import os
import sys
import json
from fastapi import Body, FastAPI, Request, Response
from fastapi.responses import JSONResponse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mcp_server as core

HOST = os.environ.get("FC_MCP_HOST", "127.0.0.1")
PORT = int(os.environ.get("FC_MCP_PORT", "8001"))
SESSION = "featherchat"
HEADERS = {"Mcp-Session-Id": SESSION}

app = FastAPI()


def _call(msg):
    res = core._call(msg)
    try:
        txt = res["content"][0]["text"]
    except Exception:
        txt = ""
    if res.get("isError") and "unknown sender" in txt:
        core._register()
        res = core._call(msg)
    return res


def _one(msg):
    mid = msg.get("id")
    method = msg.get("method")
    if method == "initialize":
        pv = (msg.get("params") or {}).get("protocolVersion") or "2025-06-18"
        return {"jsonrpc": "2.0", "id": mid, "result": {
            "protocolVersion": pv,
            "capabilities": {"tools": {}},
            "serverInfo": {"name": "featherchat", "version": core.VERSION},
        }}
    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": mid, "result": {"tools": core.TOOLS}}
    if method == "tools/call":
        return {"jsonrpc": "2.0", "id": mid, "result": _call(msg)}
    if method == "ping":
        return {"jsonrpc": "2.0", "id": mid, "result": {}}
    if mid is None:
        return None
    return {"jsonrpc": "2.0", "id": mid,
            "error": {"code": -32601, "message": "method not found: %s" % method}}


@app.post("/mcp")
@app.post("/")
def rpc(payload: dict | list = Body(...)):
    if isinstance(payload, list):
        out = [r for r in (_one(m) for m in payload) if r is not None]
        if not out:
            return Response(status_code=202, headers=HEADERS)
        return JSONResponse(out, headers=HEADERS)
    r = _one(payload)
    if r is None:
        return Response(status_code=202, headers=HEADERS)
    return JSONResponse(r, headers=HEADERS)


@app.get("/mcp")
@app.get("/")
def no_sse():
    return JSONResponse({"error": "this server does not stream SSE; POST to /mcp"},
                        status_code=405, headers={"Allow": "POST, DELETE"})


@app.delete("/mcp")
@app.delete("/")
def bye():
    return Response(status_code=200)


def server_upline():
    import threading
    import uvicorn
    core._register()
    srv = uvicorn.Server(uvicorn.Config(app, host=HOST, port=PORT,
                                        log_level="warning", timeout_graceful_shutdown=3))
    threading.Thread(target=srv.run, daemon=True, name="mcp-http").start()
    return srv


def main():
    core._register()
    import uvicorn
    uvicorn.run(app, host=HOST, port=PORT, log_level="warning")


if __name__ == "__main__":
    main()
