import threading
import queue
import typing
import win32gui
import win32process
import psutil
import sys
import msvcrt

class data:
    def __init__(self):
        self.timeout = 0.0
        self.target_interrupt = ""

    def update_timeout(self,timeout:float):
        self.timeout = timeout

    def get_timeout(self):
        return self.timeout

    def set_int_type(self,types:typing.Literal["focus_change","timeout"]):
        self.target_interrupt = types

    def get_int_type(self):
        return self.target_interrupt

data_manager = data()
backend_run = threading.Event()
backend_ready = threading.Event()
output_pipe = queue.Queue()
command_pipe = queue.Queue()
command_out_pipe = queue.Queue()
high_command_pipe = queue.Queue()
high_command_out_pipe = queue.Queue()
pause = threading.Event()
active_send = threading.Event()
active_send_reason = queue.Queue()

def get_foreground_window_info():
    hwnd = win32gui.GetForegroundWindow()
    _, pid = win32process.GetWindowThreadProcessId(hwnd)
    process = psutil.Process(pid)
    process_name = process.name()
    process_exe = process.exe()
    window_title = win32gui.GetWindowText(hwnd)
    return {
        "process_name": process_name,
        "process_path": process_exe,
        "window_title": window_title,
        "pid": pid
    }

def customized_input(prompt:str = ""):
    if prompt:
        sys.stdout.write(prompt)
        sys.stdout.flush()
    while True:
        if msvcrt.kbhit():
            result = input()
            return result
        else:
            if active_send.wait(0.1):
                active_send.clear()
                sys.stdout.write("\r \r")
                sys.stdout.flush()
                return active_send_reason.get()
            else:
                pass
