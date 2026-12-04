# -*- coding: utf-8 -*-
"""chatroom TUI 客户端 —— 独立跑，不碰 FS 的任何模块。

    python tui.py --as alice --color yellow
    python tui.py --as agent1 --color cyan
    python tui.py --as agent2 --color magenta

行为：
  * 后台 daemon 线程挂 ws，收到消息就 print 一行（带时间 + 发言人，自己发的不打）
  * 主线程 input() 读一行，直接 POST /msg
  * `/to agent1,agent2 你说的`  只点名这几个人
  * `/room agents`              切房间（房间列表从 /status 拿）
  * `/nick alice`               切身份（等于换个 client_id）
  * `/hist 20`                拉最近 20 条
  * `/pause`                  给所有在跑的 agent 发一条暂停（控制消息，不唤醒模型）
  * `/status`  `/quit`

只有文本，不接 LLM。断线会自己重连，退避 1s -> 5s。
"""
import io
import os
import sys
import json
import time
import uuid
import argparse
import threading

import requests
import websocket

DEFAULT_BASE = "http://127.0.0.1:8000"

C_RESET = "\033[0m"
C_DIM = "\033[2m"
C_YELLOW = "\033[33m"
C_GREEN = "\033[32m"
C_CYAN = "\033[36m"
C_MAGENTA = "\033[35m"
C_RED = "\033[31m"
C_GRAY = "\033[90m"

PALETTE = {
    "yellow": C_YELLOW, "green": C_GREEN, "cyan": C_CYAN,
    "magenta": C_MAGENTA, "red": C_RED, "gray": C_GRAY,
}


def colorize(name):
    """同一个名字永远同一个颜色。没有配置就按名字哈希挑一个。"""
    order = [C_YELLOW, C_GREEN, C_CYAN, C_MAGENTA, C_RED]
    return order[sum(ord(c) for c in name) % len(order)]


def hhmmss(ts):
    return time.strftime("%H:%M:%S", time.localtime(ts))


class Chat:
    def __init__(self, base, pid, room, color):
        self.base = base.rstrip("/")
        self.ws_url = self.base.replace("http://", "ws://").replace("https://", "wss://") + "/ws"
        self.pid = pid
        self.room = room
        self.color = PALETTE.get(color) or colorize(pid)
        self.colors = {pid: self.color}
        self.print_lock = threading.Lock()
        self.stop = threading.Event()

    # ------------------------------------------------------------ 输出

    def say(self, text):
        with self.print_lock:
            sys.stdout.write("\r\033[K" + text + "\n")
            sys.stdout.write("\033[K")          # 把输入行还回去
            sys.stdout.flush()

    def render(self, msg):
        who = msg["sender"]
        if who == self.pid:
            return                               # server 已经过滤，这里再兜一层
        c = self.colors.get(who) or colorize(who)
        room_tag = "" if msg["room"] == self.room else "%s[%s]%s " % (C_GRAY, msg["room"], C_RESET)
        self.say("%s%s%s %s%s%s  %s" % (
            C_DIM, hhmmss(msg["ts"]), C_RESET,
            room_tag, c + who + C_RESET, "", msg["body"]))

    # ------------------------------------------------------------ ws

    def ws_loop(self):
        backoff = 1.0
        while not self.stop.is_set():
            url = "%s?as=%s" % (self.ws_url, self.pid)
            try:
                ws = websocket.create_connection(url, timeout=60)
                backoff = 1.0
                self.say("%s[ws] 已连接 %s%s" % (C_DIM, self.pid, C_RESET))
                while not self.stop.is_set():
                    raw = ws.recv()
                    if not raw:
                        break
                    try:
                        pkt = json.loads(raw)
                    except Exception:
                        continue
                    if pkt.get("type") != "msg":
                        continue
                    msg = pkt["msg"]
                    # server 不推自己发的；这里只再确认一次 to 有没有我
                    to = msg.get("to") or []
                    if isinstance(to, str):
                        to = ["*"]
                    if "*" not in to and self.pid not in to:
                        continue
                    self.render(msg)
            except Exception as e:
                if self.stop.is_set():
                    break
                self.say("%s[ws] 断开: %s，%.0fs 后重连%s" % (C_DIM, type(e).__name__, backoff, C_RESET))
                self.stop.wait(backoff)
                backoff = min(backoff * 2, 5.0)

    # ------------------------------------------------------------ HTTP

    def post(self, body, to="*", room=None, meta=None):
        payload = {
            "room": room or self.room,
            "sender": self.pid,
            "body": body,
            "to": to,
            "client_msg_id": uuid.uuid4().hex,
            "meta": meta or {},
        }
        try:
            r = requests.post(self.base + "/msg", json=payload, timeout=5)
            if not r.ok:
                self.say("%s[err] %s %s%s" % (C_RED, r.status_code, r.text[:200], C_RESET))
                return None
            return r.json()
        except Exception as e:
            self.say("%s[err] 发送失败: %s%s" % (C_RED, e, C_RESET))
            return None

    def history(self, n=20):
        try:
            r = requests.get(self.base + "/history",
                             params={"room": self.room, "limit": n}, timeout=5)
            msgs = r.json()["messages"][-n:]
        except Exception as e:
            self.say("%s[err] %s%s" % (C_RED, e, C_RESET))
            return
        if not msgs:
            self.say("%s[hist] 没有消息%s" % (C_DIM, C_RESET))
            return
        for m in msgs:
            c = self.colors.get(m["sender"]) or colorize(m["sender"])
            self.say("%s%s%s  %s%s%s  %s" % (
                C_DIM, hhmmss(m["ts"]), C_RESET, c, m["sender"], C_RESET, m["body"]))

    def status(self):
        try:
            r = requests.get(self.base + "/status", timeout=5)
            self.say(json.dumps(r.json(), ensure_ascii=False, indent=2))
        except Exception as e:
            self.say("%s[err] %s%s" % (C_RED, e, C_RESET))

    # ------------------------------------------------------------ 主循环

    def run(self):
        threading.Thread(target=self.ws_loop, daemon=True).start()
        self.say("%s[chatroom] %s @ %s   (/to id1,id2 文本 | /room xxx | /hist 20 | /pause | /status | /quit)%s"
                 % (C_DIM, self.pid, self.room, C_RESET))
        while True:
            try:
                line = input("> ")
            except (EOFError, KeyboardInterrupt):
                print()
                break
            line = line.strip()
            if not line:
                continue
            if line in ("/quit", "/exit", "/q"):
                break
            if line == "/pause":
                # meta.kind=pause 是控制消息：agent 侧在 ws 线程里就分流了，
                # 不进消息队列、不唤醒模型，只去 set utils.pause。
                # body 只是给人看的，agent 不读它。
                r = self.post("暂停", to="*", meta={"kind": "pause"})
                if r:
                    self.say("%s[pause] 已广播 (seq=%s)%s" % (C_DIM, r.get("seq"), C_RESET))
                continue
            if line.startswith("/hist"):
                parts = line.split()
                self.history(int(parts[1]) if len(parts) > 1 and parts[1].isdigit() else 20)
                continue
            if line == "/status":
                self.status()
                continue
            if line.startswith("/room"):
                parts = line.split(None, 1)
                if len(parts) < 2:
                    self.say("%s[room] 当前 %s%s" % (C_DIM, self.room, C_RESET))
                else:
                    self.room = parts[1].strip()
                    self.say("%s[room] -> %s%s" % (C_DIM, self.room, C_RESET))
                continue
            if line.startswith("/nick"):
                parts = line.split(None, 1)
                if len(parts) == 2:
                    self.say("%s[nick] %s -> %s（ws 要重连才生效）%s"
                             % (C_DIM, self.pid, parts[1].strip(), C_RESET))
                    self.stop.set()
                continue
            if line.startswith("/to "):
                parts = line.split(None, 2)
                if len(parts) < 3:
                    self.say("%s[to] 用法: /to id1,id2 内容%s" % (C_DIM, C_RESET))
                    continue
                to = [x.strip() for x in parts[1].split(",") if x.strip()]
                self.post(parts[2], to=to)
                continue
            if line.startswith("/"):
                self.say("%s[?] 不认识的命令%s" % (C_DIM, C_RESET))
                continue
            self.post(line)
        self.stop.set()
        print("%s[bye]%s" % (C_DIM, C_RESET))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--as", dest="pid", required=True, help="参与者 id，要在 chatroom.yaml 里")
    ap.add_argument("--room", default="lobby")
    ap.add_argument("--base", default=DEFAULT_BASE)
    ap.add_argument("--color", default="", help="yellow/green/cyan/magenta/red/gray")
    a = ap.parse_args()

    if os.name == "nt":
        os.system("")                      # 打开 Windows 终端的 ANSI 支持

    Chat(a.base, a.pid, a.room, a.color).run()


if __name__ == "__main__":
    main()
