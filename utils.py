import threading
import queue
import typing
import win32gui
import win32process
import psutil
import sys
import msvcrt
import pathlib

class data:
    def __init__(self):
        self.timeout = 0.0
        self.target_interrupt = ""
        # 常驻间隔: 由 config.yaml 的 optional/idle_timeout 注入, 单位秒。
        # 0 表示关闭常驻 —— 主动唤醒触发过一次之后就此停摆, 等下次显式设置。
        self.idle_timeout = 0.0

    def update_timeout(self,timeout:float):
        self.timeout = timeout

    def get_timeout(self):
        return self.timeout

    def set_int_type(self,types:typing.Literal["focus_change","timeout"]):
        self.target_interrupt = types

    def get_int_type(self):
        return self.target_interrupt

    def set_idle_timeout(self,value) -> float:
        """从 config 注入常驻间隔。

        非法值一律折成 0(等于关闭), 不抛异常 —— 这行在模块加载阶段执行,
        抛出去整个程序就起不来, 不值得为一个可选项冒这个险。
        """
        try:
            seconds = float(value)
        except (TypeError, ValueError):
            seconds = 0.0
        self.idle_timeout = seconds if seconds > 0 else 0.0
        return self.idle_timeout

    def get_idle_timeout(self) -> float:
        return self.idle_timeout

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
# customized_input 最后一次返回的来源: "user" 用户在终端敲的, "active_send" 主动唤醒塞进来的。
# main.py 靠它区分日志, 也不让唤醒内容被当成"用户说过的话"。
input_source = "user"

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
    global input_source
    if prompt:
        sys.stdout.write(prompt)
        sys.stdout.flush()
    while True:
        if msvcrt.kbhit():
            result = input()
            input_source = "user"
            return result
        else:
            if active_send.wait(0.1):
                active_send.clear()
                sys.stdout.write("\r \r")
                sys.stdout.flush()
                input_source = "active_send"
                return active_send_reason.get()
            else:
                pass

def global_path_root() -> pathlib.Path:
    # frozen 时 __file__ 落在 _MEIPASS 临时目录, 只有 sys.executable 稳定
    if getattr(sys, "frozen", False):
        return pathlib.Path(sys.executable).resolve().parent
    return pathlib.Path(__file__).resolve().parent

def global_runable() -> list:
    """重启 FeatherSlip 要用的命令行(不含 --Naloxone 与 dump 路径)。

    非 frozen 必须把解释器带上: 项目目录本身不是可执行文件,
    拿它当命令名只会得到 PowerShell 的"无法识别为 cmdlet"。
    """
    exe = str(pathlib.Path(sys.executable).resolve())
    if getattr(sys, "frozen", False):
        return [exe]
    return [exe, "main.py"]

def rel2abs_convertor(path:typing.Union[pathlib.Path,str]) -> pathlib.Path:
    return pathlib.Path.joinpath(global_path_root(),path)

def internal_file_pointer(path:typing.Union[pathlib.Path,str]) -> list:
    if getattr(sys, "frozen", False):
        pointer:str = getattr(sys,"_MEIPASS","")
        return [True,pathlib.Path.joinpath(pathlib.Path(pointer),path)]
    else:
        return [False,rel2abs_convertor(path)]

def persona_loader(mode:typing.Literal["distribute","source"],rp_prompt:str) -> str:
    if mode == "distribute" and rp_prompt == "":
        persona = internal_file_pointer("./persona.txt")[1].read_text(encoding="utf-8")
    else:
        persona = rp_prompt
    return persona
