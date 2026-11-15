import utils
import threading
import queue
import time

_run = threading.Event()
_finish = threading.Event()
_watcher_run = threading.Event()
_watcher_data = queue.Queue()
_finish_reason = queue.Queue()
_stop = threading.Event()

def _timer():
    while True:
        _run.wait()
        _run.clear()
        target = utils.data_manager.get_timeout()
        if isinstance(target,int):
            target = float(target)
        if isinstance(target,float):
            pass
        else:
            _finish.set()
            _finish_reason.put("not int or float")
            continue
        while target > 0:
            if utils.backend_ready.is_set():
                if _stop.is_set():
                    break
                target -= 0.1
                time.sleep(0.1)
            else:
                break
        if target > 0 and not _stop.is_set():
            reason = "int: user input"
        elif _stop.is_set():
            reason = "int: programmed"
        else:
            reason = "int: timeout"
        _finish.set()
        _finish_reason.put(reason)

def _backend_watcher():
    while True:
        _watcher_run.wait()
        _watcher_run.clear()
        prev = _watcher_data.get()
        counter = 0
        changed = False
        while counter <= 3000 or not changed:
            current = utils.get_foreground_window_info()["window_title"]
            if current == prev:
                time.sleep(0.1)
                counter += 1
            else:
                changed = True
        result = "changed" if changed else "timeout"
        _watcher_data.put(result)

def main():
    timer = threading.Thread(target=_timer,daemon=True)
    timer.start()
    watcher = threading.Thread(target=_backend_watcher,daemon=True)
    watcher.start()
    while True:
        utils.backend_ready.wait()
        timeout = utils.data_manager.get_timeout()
        int_type = utils.data_manager.get_int_type()
        if int_type == "focus_change":
            _watcher_data.put(utils.get_foreground_window_info()["window_title"])
            _watcher_run.set()
            result = _watcher_data.get()
            utils.active_send.set()
            utils.active_send_reason.put(f"主动唤醒激活: 发送中断: {int_type} ; 中断执行器返回: {result}")



