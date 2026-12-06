"""
主动唤醒模块
现阶段三种可用主动唤醒:
计时器触发 | 前台窗口焦点改变 | 聊天室@触发
"""

import time
import io
import os
import queue
import sys
import threading

import utils

#可用环境变量也可使用参数控制实例ID
CHATROOM_ID = os.environ.get("FS_CHATROOM_ID", "") 
CHATROOM_BASE = os.environ.get("FS_CHATROOM_BASE", "http://127.0.0.1:8000")
POLL_INTERVAL = 0.1          
FOCUS_WAIT_TICKS = 3000      
REASON_BODY_MAX = 260        
PAUSE_MAX_AGE = 5.0 #消息时效


def window_key() -> str:
    """
    负责焦点唤醒下识别"窗口切换"的函数
    """
    try:
        info = utils.get_foreground_window_info()
    except Exception as e:
        return f"<err:{type(e).__name__}>"
    return "{}|{}|{}".format(info["pid"], info["process_name"], info["window_title"])


def _wait_focus() -> str:
    prev = window_key()
    for _ in range(FOCUS_WAIT_TICKS):
        if not utils.backend_ready.is_set():
            return "int: user input"
        if utils.data_manager.get_int_type() != "focus_change":
            return "int: config changed"
        if window_key() != prev:
            return "changed"
        time.sleep(POLL_INTERVAL)
    return "timeout"


def _wait_timer(seconds: float) -> bool:
    """判断是否触发"闹钟" """
    deadline = time.monotonic() + seconds
    while True:
        if not utils.backend_ready.is_set():
            return False
        int_type = utils.data_manager.get_int_type()
        if int_type not in ("timeout", ""):
            #若中断类型切换自动结束
            return False
        remain = deadline - time.monotonic()
        if remain <= 0:
            return True
        time.sleep(min(POLL_INTERVAL, remain))


def _timer_seconds(int_type: str):
    if int_type == "":
        return utils.data_manager.get_idle_timeout()
    if int_type != "timeout":
        return None
    try:
        return float(utils.data_manager.get_timeout())
    except (TypeError, ValueError):
        return 0.0


def _fallback():
    """
    非计时器中断触发后自动落回计时器
    """
    utils.data_manager.update_timeout(utils.data_manager.get_idle_timeout())
    utils.data_manager.set_int_type("timeout")


def _fire(reason: str):
    utils.active_send_reason.put(reason)
    utils.active_send.set()
    while utils.backend_ready.is_set():
        time.sleep(0.05)

#chatroom中断部分函数

def _chatroom_dir():
    d = os.path.dirname(os.path.abspath(__file__))
    for _ in range(4):
        cand = os.path.join(d, "cargo", "chatroom")
        if os.path.isfile(os.path.join(cand, "chatroom_client.py")):
            return cand
        up = os.path.dirname(d)
        if up == d:
            break
        d = up
    return None


_chatroom_adapter = None
#锁
_chatroom_lock = threading.Lock()
REASON_MERGE_CHARS = 780      # 合并后的信息字数上限


def _merge_reason(line):
    """
    合并压在一起的msg
    """
    merged = []
    while True:
        try:
            merged.insert(0, utils.active_send_reason.get_nowait())
        except queue.Empty:
            break
    merged.append(line)
    text = " | ".join(merged)
    if len(text) > REASON_MERGE_CHARS:
        text = text[:REASON_MERGE_CHARS] + " …（合并内容过长, 已截断，全文用 chat_history 取）"
    utils.active_send_reason.put(text)


def _on_chatroom_poke(msg):
    """
    被@的处理函数
    """
    who = msg.get("sender", "?")
    room = msg.get("room", "?")
    body = (msg.get("body") or "").replace("\r", " ").replace("\n", " ")
    if len(body) > REASON_BODY_MAX:
        body = body[:REASON_BODY_MAX] + " …（已截断，全文用 chat_history 取）"
        #标记来源
    line = ("[聊天室 {}] {} 说: {}  -- 要回应请调 chat_send(room=\"{}\"), 不要直接把回复打在终端"
            .format(room, who, body, room))
    _merge_reason(line)
    utils.active_send.set()


def _on_chatroom_control(msg):
    """
    处理TUI来的控制命令
    """
    if utils.backend_ready.is_set():
        return
    try:
        age = time.time() - float(msg.get("ts") or 0)
    except (TypeError, ValueError):
        age = 0.0
    if age > PAUSE_MAX_AGE:
        return
    utils.pause.set()


def configure(pid=None, base=None):
    global CHATROOM_ID, CHATROOM_BASE
    if pid:
        CHATROOM_ID = pid.strip()
    if base:
        CHATROOM_BASE = base.strip().rstrip("/")


def start_chatroom_watcher(pid=None):
    """
    启动websocket接口
    """
    global _chatroom_adapter
    if _chatroom_adapter is not None:
        return _chatroom_adapter
    with _chatroom_lock:
        if _chatroom_adapter is not None:
            return _chatroom_adapter
        pid = pid or CHATROOM_ID
        if not pid:
            return None
        d = _chatroom_dir()
        if d is None:
            return None
        if d not in sys.path:
            sys.path.insert(0, d)
        try:
            from chatroom_client import FsAdapter
            _chatroom_adapter = FsAdapter(pid, base=CHATROOM_BASE,
                                          on_poke=_on_chatroom_poke,
                                          on_control=_on_chatroom_control).start()
        except Exception:
            _chatroom_adapter = None
        return _chatroom_adapter


def main():
    start_chatroom_watcher()
    while True:
        utils.backend_ready.wait()
        int_type = utils.data_manager.get_int_type()
        if int_type == "focus_change":
            result = _wait_focus()
            if result != "changed":
                continue
            _fallback()
            _fire("主动唤醒激活: 发送中断: focus_change ; 中断执行器返回: changed")
            continue
        seconds = _timer_seconds(int_type)
        if not seconds or seconds <= 0:
            time.sleep(0.2)
            continue
        if _wait_timer(seconds):
            _fallback()
            _fire("主动唤醒激活: 发送中断: timer ; 已等待 {:g} 秒".format(seconds))
