import io
import os
import sys
import json
import time
import uuid
import threading
import requests
import websocket
import pathlib

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

import utils 
import console

DEFAULT_BASE = "http://127.0.0.1:8000"

COLORMAP = {}
C_RESET = "\033[0m"
C_DIM = "\033[2m"
C_RED = "\033[38;2;192;0;0m"

def _虽然我知道不推荐用中文写函数名的但是我想玩抽象总之这是色彩图加载函数():
    global COLORMAP
    meta = utils.load_meta_file()
    COLORMAP = meta.get("colormap",{})

def colorize(name):
    if COLORMAP == {}:
        _虽然我知道不推荐用中文写函数名的但是我想玩抽象总之这是色彩图加载函数()
    if name in COLORMAP:
        header = COLORMAP[name]
    else:
        header = "\033[38;2;255;255;255m"
    return header

def hhmmss(ts):
    return time.strftime("%H:%M:%S", time.localtime(ts))

class Chat:
    def __init__(self, base, pid):
        self.base = base.rstrip("/")
        self.ws_url = self.base.replace("http://", "ws://").replace("https://", "wss://") + "/ws"
        self.pid = pid
        self.color = colorize(pid)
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
        self.say("%s%s%s %s%s%s  %s" % (
            C_DIM, hhmmss(msg["ts"]), C_RESET,
            c + who + C_RESET, "", msg["body"]))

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

    def post(self, body, to:list|str ="*", meta=None):
        payload = {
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
                             params={"limit": n}, timeout=5)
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

    def _status(self):
        try:
            r = requests.get(self.base + "/status", timeout=5)
            result = r.json()
            return result
        except Exception as e:
            return {}
    # ------------------------------------------------------------ 主循环

    def run(self):
        threading.Thread(target=self.ws_loop, daemon=True).start()
        self.say("%s[FeatherChat] %s  (/hist 20 | /pause | /status | /quit)%s"
                 % (C_DIM, self.pid, C_RESET))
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
                self.post("exit", to="*", meta={"kind": "exit"})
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
            if line.startswith("/nick"):
                parts = line.split(None, 1)
                if len(parts) == 2:
                    self.say("%s[nick] %s -> %s（ws 要重连才生效）%s"
                             % (C_DIM, self.pid, parts[1].strip(), C_RESET))
                    self.stop.set()
                continue
            if "@" in line:
                _status = self._status()
                if not (isinstance(_status,dict) and _status != {}):
                    continue
                participants = _status["participants"]
                atted = set()
                for n in range(len(line)):
                    if line[n] == "@":
                        sub = line[n+1:]
                        for p in participants:
                            if p in sub:
                                atted.add(p)
                            else:
                                pass
                to = [x for x in atted]
                self.post(line, to=to)
                continue
            if line.startswith("/"):
                self.say("%s[?] 不认识的命令%s" % (C_DIM, C_RESET))
                continue
            self.post(line)
        self.stop.set()
        print("%s[bye]%s" % (C_DIM, C_RESET))


def main(base:str = DEFAULT_BASE):
    os.system("cls")
    if os.name == "nt":
        os.system("")
    t = console.simple_typer
    t("FeatherChat - Integrated\n\n\n")
    t("请注册or登录\n\n")
    uid = input("用户名(自定义ID): ")
    username = input("\n昵称(会显示出来的名字): ")
    try:
        res = requests.post(base + "/register" ,json={"identity":uid,"visible_name":username})
        res.raise_for_status()
    except Exception as e:
        t(f"注册错误: {e}\n")
        raise InterruptedError("FeatherChat发生错误")
    os.system("cls")
    Chat(base, uid).run()
    os.system("cls")


if __name__ == "__main__":
    main()
