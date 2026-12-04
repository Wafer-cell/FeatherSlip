# -*- coding: utf-8 -*-
"""server.py 的最小验证。起进程 -> 打 HTTP -> 挂 ws -> 杀掉重起 -> 查重建。

    python selftest.py
"""
import io
import os
import sys
import json
import time
import subprocess

HERE = os.path.dirname(os.path.abspath(__file__))
PY = sys.executable
BASE = "http://127.0.0.1:8000"
WS = "ws://127.0.0.1:8000/ws"

import requests
import websocket


def load_ids():
    """从 config/chatroom.yaml 读参与者和房间；没有就退回 example 模板。

    selftest 不写死任何 id —— 谁在这个实例上跑，就用谁的配置。
    返回值：(第一个人, 第一个 agent, 第二个 agent, 第一个房间)
    """
    import yaml
    for name in ("chatroom.yaml", "chatroom.yaml.example"):
        path = os.path.join(HERE, "config", name)
        if not os.path.isfile(path):
            continue
        with io.open(path, encoding="utf-8") as f:
            cfg = yaml.safe_load(f) or {}
        ps = [x["id"] for x in cfg.get("participants", [])]
        rooms = [x["id"] for x in cfg.get("rooms", [])]
        if len(ps) >= 3 and rooms:
            return ps[0], ps[1], ps[2], rooms[0]
    raise SystemExit("!! config/ 下既没有 chatroom.yaml 也没有 .example")


P0, A1, A2, ROOM = load_ids()


def start():
    p = subprocess.Popen([PY, "server.py"], cwd=HERE,
                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                         text=True, encoding="utf-8", errors="replace")
    for _ in range(120):
        try:
            r = requests.get(BASE + "/status", timeout=0.5)
            if r.ok:
                return p, r.json()
        except Exception:
            pass
        if p.poll() is not None:
            print("!! 进程提前退出:\n" + (p.stdout.read() or ""))
            raise SystemExit(1)
        time.sleep(0.25)
    raise SystemExit("!! 起不来")


def stop(p):
    p.terminate()
    try:
        p.wait(timeout=10)
    except subprocess.TimeoutExpired:
        p.kill()


def ok(cond, label, extra=""):
    print(("  OK   " if cond else "  FAIL ") + label + (("   " + extra) if extra else ""))
    return cond


def main():
    fails = 0
    p, st = start()
    try:
        print("== status", json.dumps(st, ensure_ascii=False))

        base_n = st["messages"]
        base_seq = st["seq"]

        print("== 发三条")
        seqs = []
        for i in range(3):
            r = requests.post(BASE + "/msg", json={
                "room": ROOM, "sender": P0, "body": "hi %d" % i, "to": "*",
                "client_msg_id": "t-%d" % i}, timeout=5).json()
            seqs.append(r["seq"])
        fails += not ok(seqs == [seqs[0], seqs[0] + 1, seqs[0] + 2], "seq 连续", str(seqs))

        print("== 幂等")
        r = requests.post(BASE + "/msg", json={
            "room": ROOM, "sender": P0, "body": "hi 0",
            "to": "*", "client_msg_id": "t-0"}, timeout=5).json()
        fails += not ok(r.get("dup") is True and r["seq"] == seqs[0], "重复 client_msg_id 不新增", str(r))

        print("== 校验")
        bad = [
            {"room": ROOM, "sender": "nobody", "body": "x"},
            {"room": "nope", "sender": P0, "body": "x"},
            {"room": ROOM, "sender": P0, "body": "x", "to": ["nobody"]},
        ]
        for b in bad:
            c = requests.post(BASE + "/msg", json=b, timeout=5).status_code
            fails += not ok(c == 400, "拒绝非法请求 %s" % b, str(c))

        print("== ws 推送")
        ws = websocket.create_connection(WS + "?as=" + A1, timeout=5)
        time.sleep(0.3)
        requests.post(BASE + "/msg", json={
            "room": ROOM, "sender": P0, "body": "点名", "to": [A1],
            "client_msg_id": "t-at"}, timeout=5)
        got = json.loads(ws.recv())
        fails += not ok(got["type"] == "msg" and got["msg"]["body"] == "点名", "点名消息到达", str(got)[:120])

        # 自己发的不该推给自己
        requests.post(BASE + "/msg", json={
            "room": ROOM, "sender": A1, "body": "我自己说的", "to": [A1],
            "client_msg_id": "t-self"}, timeout=5)
        ws.settimeout(1.0)
        try:
            extra = ws.recv()
            fails += not ok(False, "自己发的也收到了（server 不做过滤，靠客户端）", str(extra)[:80])
        except Exception:
            print("  OK   server 不推自己发的消息")
        ws.close()

        print("== ws 广播")
        ws2 = websocket.create_connection(WS + "?as=" + A2, timeout=5)
        time.sleep(0.3)
        requests.post(BASE + "/msg", json={
            "room": ROOM, "sender": P0, "body": "广播",
            "to": "*", "client_msg_id": "t-bc"}, timeout=5)
        try:
            got = json.loads(ws2.recv())
            fails += not ok(got["msg"]["body"] == "广播", "广播到达所有人", str(got)[:100])
        except Exception as e:
            fails += not ok(False, "广播到达所有人", repr(e))
        ws2.close()

        print("== history")
        h = requests.get(BASE + "/history", params={"room": ROOM, "after": seqs[0]}, timeout=5).json()
        fails += not ok(len(h["messages"]) >= 2, "增量拉取", "n=%d" % len(h["messages"]))

        print("== JSONL")
        day = time.strftime("%Y-%m-%d")
        path = os.path.join(HERE, "logs", day + ".jsonl")
        n = sum(1 for _ in io.open(path, encoding="utf-8"))
        fails += not ok(n == base_n + 6, "落盘条数", "%d 行 (基线 %d)" % (n, base_n))
        print("     ", path)

        last_seq = h["seq"]
    finally:
        stop(p)

    print("== 重启重建")
    p2, st2 = start()
    try:
        fails += not ok(st2["seq"] == last_seq, "seq 从盘续上", "%d vs %d" % (st2["seq"], last_seq))
        fails += not ok(st2["messages"] == base_n + 6, "消息条数",
                        "%d vs %d" % (st2["messages"], base_n + 6))
        r = requests.post(BASE + "/msg", json={
            "room": ROOM, "sender": P0, "body": "重启后"},
            timeout=5).json()
        fails += not ok(r["seq"] == last_seq + 1, "新消息接在旧 seq 后", str(r))
    finally:
        stop(p2)

    print("\n%s  失败 %d 项" % ("全部通过" if fails == 0 else "有问题", fails))
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
