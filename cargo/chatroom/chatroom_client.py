# -*- coding: utf-8 -*-
"""chatroom_client —— FS 侧接入聊天室的唯一一份代码。

主进程(雨)与沙盒(可颂)共用这一份，区别只在构造时传的 pid。

    from chatroom_client import FsAdapter
    a = FsAdapter("<本实例的 id>", on_poke=my_callback)
    a.send("lobby", "在吗", to="*")

设计约束（见 plans/chatroom.md §五、§六）：

  * 入站走 ws 常驻线程，出站走 HTTP POST。两条路不能混。
  * on_poke 必须立刻返回。在里面调 LLM 会把心跳憋断，全员掉线。
  * 自己发的消息不触发自己 —— server 侧已经过滤，这里再兜一层。
  * 断线必须退避，不能忙等。
"""
import io
import os
import json
import time
import uuid
import queue
import threading

import requests
import websocket

DEFAULT_BASE = "http://127.0.0.1:8000"
BACKOFF_MIN = 1.0
BACKOFF_MAX = 30.0


class FsAdapter:
    def __init__(self, pid, base=DEFAULT_BASE, on_poke=None, on_log=None,
                 on_control=None):
        """pid 要在 chatroom.yaml 的 participants 里，否则 server 直接关连接。

        on_poke(msg)  收到点名/广播时调用，必须立刻返回。
        on_log(text)  连接状态变化。默认什么都不做（主进程里 print 会污染 TUI）。
        on_control(msg)  收到 meta.kind 为控制类的消息（如 pause）。
                     和 on_poke 分开：控制消息不进队列、不唤醒模型。
        """
        self.pid = pid
        self.base = base.rstrip("/")
        self.ws_url = (self.base.replace("http://", "ws://")
                               .replace("https://", "wss://")) + "/ws"
        self.on_poke = on_poke or (lambda m: None)
        self.on_log = on_log or (lambda t: None)
        self.on_control = on_control or (lambda m: None)
        self.q = queue.Queue()
        self.stop = threading.Event()
        self.connected = threading.Event()
        self._th = threading.Thread(target=self._ws_loop, daemon=True,
                                    name="chatroom-ws-%s" % pid)

    # ------------------------------------------------------------ 生命周期

    def start(self):
        self._th.start()
        return self

    def close(self):
        self.stop.set()

    # ------------------------------------------------------------ 收

    def _ws_loop(self):
        backoff = BACKOFF_MIN
        while not self.stop.is_set():
            url = "%s?as=%s" % (self.ws_url, self.pid)
            try:
                ws = websocket.create_connection(url, timeout=60)
            except Exception as e:
                self.on_log("连接失败 %s: %s，%.0fs 后重试" % (self.pid, type(e).__name__, backoff))
                self.stop.wait(backoff)
                backoff = min(backoff * 2, BACKOFF_MAX)
                continue
            backoff = BACKOFF_MIN
            self.connected.set()
            self.on_log("已连接 %s" % self.pid)
            try:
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
                    msg = pkt.get("msg") or {}
                    if msg.get("sender") == self.pid:
                        continue
                    # 控制类消息（暂停之类）走单独的回调：不进 q、不叫醒模型、
                    # 也不受广播规则影响 —— 它必须在 agent 正忙的时候才生效，
                    # 而广播恰恰是不唤醒的。所以判断要放在广播分支之前。
                    if (msg.get("meta") or {}).get("kind") == "pause":
                        try:
                            self.on_control(msg)
                        except Exception as e:
                            self.on_log("on_control 抛异常: %r" % (e,))
                        continue
                    to = msg.get("to")
                    broadcast = (to == "*" or to == ["*"])
                    if not broadcast and self.pid not in (to or []):
                        continue
                    self.q.put(msg)
                    if broadcast:
                        # 广播只入队、不叫醒。两条理由：
                        #  1. 口径是"上下文只注入点名我的"，广播不进上下文，唤醒也就没意义；
                        #  2. 我被唤醒后一定会回一句。如果那也算广播，另一个 agent 会被我叫醒、
                        #     再回一句，两个 agent 就无限互相道早安。
                        continue
                    try:
                        self.on_poke(msg)       # 只负责叫醒，不许阻塞
                    except Exception as e:
                        self.on_log("on_poke 抛异常: %r" % (e,))
            except Exception as e:
                if not self.stop.is_set():
                    self.on_log("断开 %s: %s" % (self.pid, type(e).__name__))
            finally:
                self.connected.clear()
                try:
                    ws.close()
                except Exception:
                    pass
            if not self.stop.is_set():
                self.stop.wait(backoff)
                backoff = min(backoff * 2, BACKOFF_MAX)

    def drain(self, limit=50):
        """取走积压的消息。主循环醒来后调一次。"""
        out = []
        while len(out) < limit:
            try:
                out.append(self.q.get_nowait())
            except queue.Empty:
                break
        return out

    # ------------------------------------------------------------ 发

    def send(self, room, body, to="*", meta=None, timeout=5):
        """返回 seq（int）；失败返回 None。dup 时返回原有的 seq。"""
        payload = {
            "room": room,
            "sender": self.pid,
            "body": body,
            "to": to,
            "client_msg_id": uuid.uuid4().hex,
            "meta": meta or {},
        }
        try:
            r = requests.post(self.base + "/msg", json=payload, timeout=timeout)
            if not r.ok:
                self.on_log("发送失败 %s %s" % (r.status_code, r.text[:160]))
                return None
            return r.json().get("seq")
        except Exception as e:
            self.on_log("发送异常 %s" % (e,))
            return None

    def status(self, timeout=3):
        """服务端的参与者 / 房间 / 在线状态。查不到返回 None，不抛异常。

        用途是让报错信息带上真实名单——谁存在由服务端说了算，不在代码里写死。
        """
        try:
            r = requests.get(self.base + "/status", timeout=timeout)
            return r.json() if r.ok else None
        except Exception:
            return None

    def history(self, room=None, after=0, limit=200, timeout=5):
        params = {"after": after, "limit": limit}
        if room:
            params["room"] = room
        try:
            r = requests.get(self.base + "/history", params=params, timeout=timeout)
            return r.json().get("messages", []) if r.ok else []
        except Exception:
            return []


# ---------------------------------------------------------------- 自测

def _demo():
    """两个 adapter 互说一句，验证收发。不依赖 FS 任何模块。

    id 从 config/chatroom.yaml 取前两个 agent；没有配置就用 example 的模板名。
    """
    try:
        import yaml
        _p = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                          "config", "chatroom.yaml")
        if not os.path.isfile(_p):
            _p = _p + ".example"
        _cfg = yaml.safe_load(io.open(_p, encoding="utf-8")) or {}
        _ids = [x["id"] for x in _cfg.get("participants", []) if x.get("kind") == "agent"]
    except Exception:
        _ids = []
    if len(_ids) < 2:
        _ids = ["agent1", "agent2"]
    me, peer = _ids[0], _ids[1]

    got = []
    a = FsAdapter(me).start()
    b = FsAdapter(peer, on_poke=lambda m: got.append(m)).start()
    try:
        for _ in range(60):
            if a.connected.wait(0.1) and b.connected.wait(0.1):
                break
        else:
            print("!! 连不上 %s，server 起了吗" % DEFAULT_BASE)
            return
        time.sleep(0.3)
        a.send("lobby", "说话", to=[peer])
        time.sleep(0.8)
        print("收到:", [(m["sender"], m["body"]) for m in got])
        print("自己没被自己叫醒:", a.drain() == [])
    finally:
        a.close()
        b.close()


if __name__ == "__main__":
    _demo()
