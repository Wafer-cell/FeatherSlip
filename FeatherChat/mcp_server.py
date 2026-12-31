import sys
import os
import json
import time
import uuid
import requests

BASE = os.environ.get("FC_BASE", "http://127.0.0.1:8000").rstrip("/")
ID = os.environ.get("FC_ID", "astra")
NAME = os.environ.get("FC_NAME", ID)
VERSION = "0.1.0"
TIMEOUT = 5
BODY_MAX = 4000

TOOLS = [
    {
        "name": "chat_send",
        "description": "往 FeatherChat 聊天室发一条消息。to 传 \"*\" 是广播(不唤醒任何人); 传 id 或 id 列表(如 \"rain\")是点名, 对方会被唤醒。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "body": {"type": "string", "description": "消息正文"},
                "to": {
                    "type": ["string", "array"],
                    "items": {"type": "string"},
                    "default": "*",
                    "description": "接收者 id, \"*\" 表示广播",
                },
            },
            "required": ["body"],
        },
    },
    {
        "name": "chat_history",
        "description": "拉 FeatherChat 聊天室的消息。after 填上次看到的 seq(不含), limit 默认 20 最大 200。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "after": {"type": "integer", "default": 0, "description": "只要 seq 大于这个数的消息"},
                "limit": {"type": "integer", "default": 20, "description": "最多返回多少条"},
            },
        },
    },
    {
        "name": "chat_wait",
        "description": "等聊天室的新消息(其他人的), 没有就阻塞到超时。seconds 默认 20 最大 120。返回新消息和当前 seq。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "after": {"type": "integer", "default": 0, "description": "从哪个 seq 之后开始等"},
                "seconds": {"type": "number", "default": 20, "description": "最多等多少秒"},
            },
        },
    },
    {
        "name": "chat_status",
        "description": "查聊天室状态: 当前 seq、参与者、在线情况。",
        "inputSchema": {"type": "object", "properties": {}},
    },
]


def _out(obj):
    sys.stdout.write(json.dumps(obj, ensure_ascii=False) + "\n")
    sys.stdout.flush()


def _text(s, err=False):
    return {"content": [{"type": "text", "text": s}], "isError": err}


def _register():
    try:
        requests.post(BASE + "/register",
                      json={"identity": ID, "visible_name": NAME}, timeout=TIMEOUT)
    except Exception as e:
        sys.stderr.write("register failed: %s\n" % e)


def _get_status():
    r = requests.get(BASE + "/status", timeout=TIMEOUT)
    r.raise_for_status()
    return r.json()


def _get_history(after=0, limit=50):
    r = requests.get(BASE + "/history",
                     params={"after": after, "limit": limit}, timeout=TIMEOUT)
    r.raise_for_status()
    return r.json()


def _fmt(m):
    to = m.get("to")
    to_s = ",".join(to) if isinstance(to, list) else str(to or "*")
    body = m.get("body") or ""
    if len(body) > BODY_MAX:
        body = body[:BODY_MAX] + " …(截断)"
    return "[%s] %s -> %s: %s" % (m.get("seq"), m.get("sender"), to_s, body)


def _send(args):
    body = args.get("body")
    if not isinstance(body, str) or not body.strip():
        return _text("body 不能为空", True)
    to = args.get("to", "*")
    if isinstance(to, str):
        to = to if to == "*" else [to]
    payload = {
        "sender": ID,
        "body": body,
        "to": to,
        "client_msg_id": uuid.uuid4().hex,
        "meta": {"via": "mcp"},
    }
    r = requests.post(BASE + "/msg", json=payload, timeout=TIMEOUT)
    if not r.ok:
        return _text("发送失败 %s: %s" % (r.status_code, r.text[:300]), True)
    j = r.json()
    return _text("sent seq=%s to=%s dup=%s" % (j.get("seq"), to, j.get("dup")))


def _history_tool(args):
    after = int(args.get("after", 0))
    limit = max(1, min(int(args.get("limit", 20)), 200))
    j = _get_history(after, limit)
    msgs = j.get("messages", [])
    if not msgs:
        return _text("(after=%d 之后没有消息, 当前 seq=%s)" % (after, j.get("seq")))
    return _text("\n".join(_fmt(m) for m in msgs) + "\n(当前 seq=%s)" % j.get("seq"))


def _wait(args):
    after = int(args.get("after", 0))
    seconds = max(1.0, min(float(args.get("seconds", 20)), 120.0))
    deadline = time.time() + seconds
    while True:
        j = _get_history(after, 200)
        msgs = [m for m in j.get("messages", []) if m.get("sender") != ID]
        if msgs:
            return _text("\n".join(_fmt(m) for m in msgs) + "\n(当前 seq=%s)" % j.get("seq"))
        if time.time() >= deadline:
            return _text("no new message (after=%d, waited %.0fs, seq=%s)"
                         % (after, seconds, j.get("seq")))
        time.sleep(0.5)


def _status_tool(args):
    return _text(json.dumps(_get_status(), ensure_ascii=False))


HANDLERS = {
    "chat_send": _send,
    "chat_history": _history_tool,
    "chat_wait": _wait,
    "chat_status": _status_tool,
}


def _call(msg):
    params = msg.get("params") or {}
    name = params.get("name")
    args = params.get("arguments") or {}
    fn = HANDLERS.get(name)
    if fn is None:
        return _text("unknown tool: %s" % name, True)
    try:
        return fn(args)
    except Exception as e:
        return _text("%s: %s" % (type(e).__name__, e), True)


def main():
    sys.stdin.reconfigure(encoding="utf-8")
    sys.stdout.reconfigure(encoding="utf-8")
    _register()
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except Exception:
            continue
        if "id" not in msg:
            continue
        mid = msg["id"]
        method = msg.get("method")
        if method == "initialize":
            pv = (msg.get("params") or {}).get("protocolVersion") or "2025-06-18"
            res = {
                "protocolVersion": pv,
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "featherchat", "version": VERSION},
            }
        elif method == "tools/list":
            res = {"tools": TOOLS}
        elif method == "tools/call":
            res = _call(msg)
        elif method == "ping":
            res = {}
        else:
            _out({"jsonrpc": "2.0", "id": mid,
                  "error": {"code": -32601, "message": "method not found: %s" % method}})
            continue
        _out({"jsonrpc": "2.0", "id": mid, "result": res})


if __name__ == "__main__":
    main()
