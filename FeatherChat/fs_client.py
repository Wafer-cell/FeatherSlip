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
    def __init__(self, FC_ID:str, base=DEFAULT_BASE, visible_name=None, on_poke=None, on_log=None,on_control=None):
        self.ID = FC_ID
        self.name = visible_name or FC_ID
        self.base = base.rstrip("/")
        self.ws_url = (self.base.replace("http://", "ws://").replace("https://", "wss://")) + "/ws"
        self.on_poke = on_poke or (lambda m: None)
        self.on_log = on_log or (lambda t: None)
        self.on_control = on_control or (lambda m: None)
        self.q = queue.Queue()
        self.stop = threading.Event()
        self.connected = threading.Event()
        self._th = threading.Thread(target=self._ws_loop, daemon=True,name=f"chatroom-ws-{self.ID}")

    def start(self):
        self._th.start()
        return self

    def close(self):
        self.stop.set()

    def _ws_loop(self):
        backoff = BACKOFF_MIN
        while not self.stop.is_set():
            url = f"{self.ws_url}?as={self.ID}"
            self.register()
            try:
                ws = websocket.create_connection(url, timeout=60)
            except Exception as e:
                self.on_log(f"连接失败 {self.ID}: {type(e).__name__}, {"%.0fs" % (backoff)} 后重试" )
                self.stop.wait(backoff)
                backoff = min(backoff * 2, BACKOFF_MAX)
                continue
            backoff = BACKOFF_MIN
            self.connected.set()
            self.on_log(f"已连接 {self.ID}")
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
                    if msg.get("sender") == self.ID:
                        continue
                    if (msg.get("meta") or {}).get("kind") == "pause":
                        try:
                            self.on_control(msg)
                        except Exception as e:
                            self.on_log(f"全局终止触发异常: {e}")
                        continue
                    to = msg.get("to")
                    broadcast = (to == "*" or to == ["*"])
                    if not broadcast and self.ID not in (to or []):
                        continue
                    self.q.put(msg)
                    if broadcast:
                        continue
                    try:
                        self.on_poke(msg)
                    except Exception as e:
                        self.on_log(f"主动唤醒异常: {e}")
            except Exception as e:
                if not self.stop.is_set():
                    self.on_log(f"{self.ID} websocket连接异常: {type(e).__name__}")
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
        """累计消息收取"""
        out = []
        while len(out) < limit:
            try:
                out.append(self.q.get_nowait())
            except queue.Empty:
                break
        return out

    def send(self, body, to:list|str="*", meta=None, timeout=5):
        payload = {
            "sender": self.ID,
            "body": body,
            "to": to,
            "client_msg_id": uuid.uuid4().hex,
            "meta": meta or {},
        }
        try:
            r = requests.post(self.base + "/msg", json=payload, timeout=timeout)
            if not r.ok:
                self.on_log(f"发送失败 {r.status_code} : {r.text[:160]}")
                return None
            return r.json().get("seq")
        except Exception as e:
            self.on_log(f"发送异常: {e}")
            return None

    def register(self, timeout=5):
        try:
            r = requests.post(self.base + "/register",
                              json={"identity": self.ID, "visible_name": self.name},
                              timeout=timeout)
            return r.ok
        except Exception:
            return False

    def status(self, timeout=3):
        try:
            r = requests.get(self.base + "/status", timeout=timeout)
            return r.json() if r.ok else None
        except Exception:
            return None

    def history(self, after=0, limit=200, timeout=5):
        params = {"after": after, "limit": limit}
        try:
            r = requests.get(self.base + "/history", params=params, timeout=timeout)
            return r.json().get("messages", []) if r.ok else []
        except Exception:
            return []


