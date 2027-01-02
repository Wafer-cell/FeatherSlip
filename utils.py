import threading
import queue
import typing
import re
import yaml
import win32gui
import win32process
import psutil
import sys
import msvcrt
import pathlib
import json
import os
import shutil

class data:
    def __init__(self):
        self.timeout = 0.0
        self.target_interrupt = ""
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
ui_send = threading.Event()
ui_send_reason = queue.Queue()
in_chat_mode = threading.Event()
input_source = "user"
head_mode = threading.Event()
head_exit = threading.Event()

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
            elif ui_send.is_set():
                ui_send.clear()
                sys.stdout.write("\r \r")
                sys.stdout.flush()
                input_source = "ui"
                return ui_send_reason.get()
            else:
                pass

def headless_input(prompt:str = ""):
    global input_source
    while True:
        if head_exit.is_set():
            return ""
        if ui_send.is_set():
            ui_send.clear()
            input_source = "ui"
            return ui_send_reason.get()
        if active_send.wait(0.1):
            active_send.clear()
            reason = active_send_reason.get()
            input_source = "user" if reason.startswith("[FeatherChat]") else "active_send"
            return reason

def global_path_root() -> pathlib.Path:
    if getattr(sys, "frozen", False):
        return pathlib.Path(sys.executable).resolve().parent
    return pathlib.Path(__file__).resolve().parent

ABLATION_MARK = "FeatherSlip_Ablation.txt"
ABLATION_FLAGS = ("timeline", "graph", "notebook", "engram", "alter")
ABLATION_DATA = ("memory", "notebook", "alter_storage", "metadata.json")
_ABLATION_BOOL = {"on": True, "1": True, "true": True, "yes": True, "off": False, "0": False, "false": False, "no": False}


def _ablation_parse(path: pathlib.Path) -> dict:
    cfg = {}
    try:
        text = path.read_text(encoding="utf-8-sig")
    except OSError as e:
        print(f"[消融] 标记文件读不出来, 按正常模式运行: {e}", file=sys.stderr)
        return cfg
    for rawline in text.splitlines():
        line = rawline.split("#", 1)[0].strip()
        if not line or "=" not in line:
            continue
        key, _, val = line.partition("=")
        key = key.strip().lower()
        val = val.strip().lower()
        if key == "cutoff":
            if re.fullmatch(r"\d{4}-\d{2}-\d{2}", val):
                cfg[key] = val
            else:
                print(f"[消融] cutoff 认不出: {val!r}, 已忽略", file=sys.stderr)
        elif key in ABLATION_FLAGS:
            if val in _ABLATION_BOOL:
                cfg[key] = _ABLATION_BOOL[val]
            else:
                print(f"[消融] {key} 认不出: {val!r}, 已忽略", file=sys.stderr)
        else:
            print(f"[消融] 未知的项: {key}, 已忽略", file=sys.stderr)
    return cfg


ABLATION_PATH = global_path_root() / ABLATION_MARK
ABLATION_CONFIG = _ablation_parse(ABLATION_PATH) if ABLATION_PATH.is_file() else {}


def ablation_on() -> bool:
    return ABLATION_PATH.is_file()


def ablation_enabled(name: str) -> bool:
    if not ablation_on():
        return True
    return ABLATION_CONFIG.get(name, True)


def ablation_cutoff():
    if not ablation_on():
        return None
    return ABLATION_CONFIG.get("cutoff")


def ablation_banner() -> str:
    if not ablation_on():
        return ""
    st = " ".join(f"{k}={'on' if v else 'off'}" for k, v in ABLATION_CONFIG.items() if k != "cutoff")
    return f"[消融] 消融模式已启用 | {st or '全开'} cutoff={ABLATION_CONFIG.get('cutoff', '无')} | 工作目录 {global_path_root() / 'ablation_work'}"


def ablation_prepare() -> pathlib.Path:
    work = global_path_root() / "ablation_work"
    work.mkdir(parents=True, exist_ok=True)
    base = global_path_root()
    for name in ABLATION_DATA:
        dst = work / name
        if dst.exists():
            continue
        src = base / name
        if src.is_dir():
            shutil.copytree(src, dst)
        elif src.is_file():
            shutil.copy2(src, dst)
    return work


def data_root() -> pathlib.Path:
    if not ablation_on():
        return global_path_root()
    return ablation_prepare()


def alter_id() -> str:
    name = _load_meta_file().get("default")
    if not isinstance(name, str) or not name:
        return "_unset"
    path = data_root() / "alter_storage" / (name + ".md")
    try:
        lines = path.read_text(encoding="utf-8-sig").splitlines()
    except OSError:
        return name
    if lines and lines[0].strip() == "---":
        for line in lines[1:]:
            if line.strip() == "---":
                break
            key, _, val = line.partition(":")
            if key.strip() == "id" and val.strip():
                return val.strip()
    return name


def memory_root() -> pathlib.Path:
    p = data_root() / "memory" / alter_id()
    p.mkdir(parents=True, exist_ok=True)
    return p


def notebook_root() -> pathlib.Path:
    p = data_root() / "notebook" / alter_id()
    p.mkdir(parents=True, exist_ok=True)
    return p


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

_FM_RE = re.compile(r"\A---[ \t]*\r?\n(.*?)^---[ \t]*\r?\n?", re.S | re.M)
_H2_RE = re.compile(r"^##[ \t]+(.+?)[ \t]*$", re.M)


def split_front_matter(text:str) -> tuple[dict, str]:
    """把 Markdown 的 YAML front matter 与正文分开, 返回 (meta, body)
    """
    if text.startswith("\ufeff"):
        text = text[1:]
    m = _FM_RE.match(text)
    if not m:
        return {}, text
    try:
        meta = yaml.safe_load(m.group(1)) or {}
    except yaml.YAMLError:
        return {}, text
    if not isinstance(meta, dict):
        return {}, text
    return meta, text[m.end():]


def _mask_code_blocks(body:str) -> str:
    """把围栏代码块整段换成等长空白(保留换行符) | 以避免分割错误
    """
    buf = list(body)
    in_fence = False
    pos = 0
    for line in body.splitlines(keepends=True):
        stripped = line.lstrip()
        toggles = stripped.startswith("```") or stripped.startswith("~~~")
        if toggles:
            in_fence = not in_fence
        if toggles or in_fence:
            for i in range(pos, pos + len(line)):
                if buf[i] not in "\r\n":
                    buf[i] = " "
        pos += len(line)
    return "".join(buf)


def split_sections(body:str) -> dict:
    """二级标题切分器 | 返回{"title":data}"""
    masked = _mask_code_blocks(body)
    marks = list(_H2_RE.finditer(masked))
    out = {}
    for i, m in enumerate(marks):
        start = m.end()
        end = marks[i + 1].start() if i + 1 < len(marks) else len(body)
        out[m.group(1).strip()] = body[start:end].strip()
    return out

#extrenal things

metadata_path = str(data_root() / "metadata.json")

def atomic_dump(path: str, data):
    """对外的原子写。外部模块(如人格切换)需要落盘 metadata, 不要直接用 _atomic_dump。"""
    _atomic_dump(path, data)


def load_meta_file() -> dict:
    """对外的 metadata 读取。返回的是副本, 调用方改了不会影响磁盘。"""
    return _load_meta_file()


def set_default(alter_id: str) -> dict:
    """把当前人格写进 metadata.default, 返回写盘后的完整 metadata。

    alter_id 传空串等于清除选择, 下次启动会重新问一遍。
    """
    meta = _load_meta_file()
    if alter_id:
        meta["default"] = alter_id
    else:
        meta.pop("default", None)
    _atomic_dump(metadata_path, meta)
    return meta

def set_colormap(color_map:dict) -> dict:
    meta = _load_meta_file()
    meta["colormap"] = color_map
    _atomic_dump(metadata_path,meta)
    return meta

def _atomic_dump(path: str, data):
    """先写临时文件再替换, 避免中途失败留下半截 JSON"""
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


def _load_meta_file() -> dict:
    """读 metadata.json; 损坏或缺失一律当空字典"""
    try:
        with open(metadata_path, "r", encoding="utf-8") as f:
            meta = json.load(f)
        return meta if isinstance(meta, dict) else {}
    except (json.JSONDecodeError, OSError):
        return {}
