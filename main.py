import yaml
import os
import openai
import tool_defs
import UIC_click
import ast
import zipfile
import pyautogui
import logging
import win32clipboard
import docx
import requests
import json
import utils
import threading
import console
import win32api
import subprocess
import argparse
import base64
import urllib.parse
import urllib.request
from pyripgrep import Grep
from rglob import find_all
import memory
import datetime
import tiktoken
import win32con
import msvcrt
import time
import winotify
import typing
import sys
import signal
import shutil
import active_send
import plugin
import notebook
import mem_camera
import switcher
from FeatherChat import fs_client,server
import memgraph
import tqdm
import judge
import lidocaine
import ui_status

if "--fc-client" in sys.argv:
    from FeatherChat import client as _fc_client
    _fc_client.main()
    raise SystemExit(0)


LOG_DIR = str(utils.data_root() / "logs")
os.makedirs(LOG_DIR, exist_ok=True)
LOG_FILE = os.path.join(LOG_DIR, f"{datetime.date.today().isoformat()}.log")
root = logging.getLogger()
root.handlers.clear()
fh = logging.FileHandler(LOG_FILE, encoding='utf-8', mode="a")
fh.setFormatter(logging.Formatter('%(asctime)s - %(name)s - %(levelname)s - %(message)s', datefmt='%m-%d %H:%M:%S'))
root.addHandler(fh)
if utils.ablation_on():
    root.info(utils.ablation_banner())
renderer = console.Renderer()
alt_switch = switcher.POTRouter()
root.setLevel(logging.INFO)
for _noisy in ("openai", "httpx", "httpx2", "httpcore", "httpcore2", "urllib3", "asyncio", "PIL", "tiktoken"):
    logging.getLogger(_noisy).setLevel(logging.WARNING)
root.info("正在加载分词器")
tokenizer = tiktoken.get_encoding("o200k_base")
SHELL_WORKER_PORT = 10721
SHELL_WORKER_URL = f"http://127.0.0.1:{SHELL_WORKER_PORT}"
_RESTARTING = False
root.info("分词器已加载")

if getattr(sys,"frozen",False):
    root.info("单文件打包模式启动")
else:
    root.info("散装模式启动")

if os.path.exists(utils.rel2abs_convertor("./config.yaml")):
    with open(utils.rel2abs_convertor("./config.yaml"), "r", encoding="utf-8") as f:
        con = [x for x in yaml.safe_load_all(f)]
        con_core = con[0]["core"]
        con_optional = con[1]["optional"]
        utils.data_manager.set_idle_timeout(con_optional.get("idle_timeout", 0))
        if str(con_optional.get("interface", "cli")).strip().lower() in ("head", "maui"):
            utils.head_mode.set()
        global_header = {'Accept': 'application/json','Authorization': f'Bearer {con_core["key"]}'}
        json_header = dict(global_header)
        json_header['Content-Type'] = 'application/json'
else:
    with open(utils.internal_file_pointer("config.yaml.example")[1],"r",encoding="utf-8") as f:
        data = f.read()
    with open(utils.rel2abs_convertor("config.yaml.example"),"w",encoding="utf-8") as f:
        f.write(data)
    raise FileExistsError("配置文件丢失，请重新从模板构建")

if not os.path.exists(utils.rel2abs_convertor("LICENSE")):
    with open(utils.internal_file_pointer("LICENSE")[1], "r", encoding="utf-8") as f:
        data = f.read()
    with open(utils.rel2abs_convertor("LICENSE"),"w",encoding="utf-8") as f:
        f.write(data)

if not os.path.exists(utils.rel2abs_convertor("FeatherSlip_UI")):
    _UI_ZIP = utils.internal_file_pointer("FeatherSlip_UI.zip")[1]
    if os.path.isfile(_UI_ZIP):
        root.info("æ UI, å°èªå¨éæ¾")
        try:
            with zipfile.ZipFile(_UI_ZIP) as _z:
                _z.extractall(utils.rel2abs_convertor(""))
        except Exception as e:
            root.error(f"éæ¾ UI å¤±è´¥: {type(e).__name__}: {e}")
    else:
        root.warning(f"æ¾ä¸å° {_UI_ZIP}, è·³è¿ UI éæ¾")

c = openai.OpenAI(
    api_key=con_core["key"],
    base_url=con_core["url"],
    timeout=openai.Timeout(connect=10.0, read=90.0, write=30.0, pool=10.0),
)

memorizer = memory.MemoryManager(c,con_core,0) 

system_prompt = "RP提示词(如空则请忽略):" + (alt_switch.load(memorizer.metadata["default"] if "default" in memorizer.metadata and memorizer.metadata.get("default") != "" else "") if utils.ablation_enabled("alter") else "") + f"| 如果任务目标不明确请不要猜测, 允许再次询问用户任务细节, 以及思维链请使用中文输出 | 请注意, 不要进行坐标估测以及像素计算, 使用坐标数据点(例如A5, 其本身就是坐标点)即可 | Function Calling目前仅支持串行执行(若并行则只会执行第一个tool) | FS本身是一个终端程序, 如果有一个终端挡住了你的视野, 最小化即可. 若直接关闭将导致意外退出 | 图记忆(recall_graph)可在不明确具体事件日期时靠这个来回忆(建议优先使用这个, recall_memories建议在需要硬性事实时使用) {memorizer.system_prompt_hook()} | 笔记本已在 notebook/ 启用(notebook_index / notebook_read / notebook_write): 写新笔记前先 notebook_index 看一眼有没有同类的; 用户问起以前的事、某次调试、某个决定时, 先查索引再回答, 别凭印象。单条上限 16KB。文档库在 notebook/library/(library_list 查有哪些文档, library_fetch 抓网页存进去), 与主索引分开, 查某个库或框架的 API 用法时先看这里再联网 | " 

ENGRAM_PATH = str(utils.memory_root() / "engram.json")
if os.path.exists(ENGRAM_PATH):
    with open(ENGRAM_PATH,"r",encoding="utf-8") as f:
            file = json.load(f)
else:
    with open(ENGRAM_PATH,"w",encoding="utf-8") as f:
        json.dump({},f,ensure_ascii=False)
    with open(ENGRAM_PATH,"r",encoding="utf-8") as f:
            file = json.load(f)

_PORTABLE_PY = utils.rel2abs_convertor("FSEnv_portable/python.exe")
if not os.path.isfile(_PORTABLE_PY):
    _portable_zip = utils.internal_file_pointer("FSEnv_portable.zip")[1]
    if not os.path.isfile(_portable_zip):
        root.error(f"找不到预打包环境: {_portable_zip}")
    else:
        root.info("正在释放预打包Python执行环境")
        try:
            with zipfile.ZipFile(_portable_zip) as _z:
                _z.extractall(utils.rel2abs_convertor(""))
        except Exception as e:
            root.error(f"释放预打包环境失败: {type(e).__name__}: {e}")
        else:
            if os.path.isfile(_PORTABLE_PY):
                root.info("释放完成")
            else:
                root.error(f"释放后仍找不到 {_PORTABLE_PY}")

_ENGRAM_TODAY = datetime.date.today().isoformat()
ENGRAM_TTL_DAYS = 30
ENGRAM_ASK_RATIO = 0.5
ENGRAM_WATCH_TTL_DAYS = 14
ENGRAM_ASK_DELAY = 10.0
_ENGRAM_REVIEW = {"prompt": ""}


def _engram_age_days(v: dict):
    ref = v.get("last_confirmed") or v.get("since")
    try:
        return (datetime.date.today() - datetime.date.fromisoformat(str(ref))).days
    except (TypeError, ValueError):
        return None


def _engram_decay(d: dict) -> int:
    n = 0
    for k, v in d.items():
        if k.startswith("__") or not isinstance(v, dict):
            continue
        kind = v.get("kind")
        if kind not in ("prefer", "watch"):
            continue
        age = _engram_age_days(v)
        ttl = ENGRAM_WATCH_TTL_DAYS if kind == "watch" else ENGRAM_TTL_DAYS
        if age is None or age > ttl:
            v["suspect"] = True
            if age is not None and age > ttl * 2:
                v["stale"] = True
            n += 1
        else:
            v.pop("suspect", None)
            v.pop("stale", None)
    return n


def _engram_ask_hint(d: dict) -> str:
    pref = [v for k, v in d.items() if not k.startswith("__") and isinstance(v, dict) and v.get("kind") == "prefer"]
    susp = [v for v in pref if v.get("suspect")]
    if pref and len(susp) / len(pref) >= ENGRAM_ASK_RATIO:
        return (f" | 【印迹复查】{len(susp)}/{len(pref)} 条 prefer 超过 {ENGRAM_TTL_DAYS} 天未确认。"
                "找空问用户: 报原话和日期, 默认降级; 他说要留就调 recognize(mode=confirm)。")
    return ""


def _engram_render(d: dict) -> str:
    out = []
    watch = []
    for k, v in d.items():
        if k.startswith("__"):
            continue
        if isinstance(v, str):
            v = {"text": v, "kind": "remind", "since": _ENGRAM_TODAY}
        if v.get("kind") == "watch":
            watch.append((k, v))
            continue
        tag = "（我自己的）" if v.get("src") == "self" else ""
        if v.get("stale"):
            out.append(f"{k}{tag}（已淡出，仅留标题） | ")
            continue
        if v.get("suspect"):
            tag += "（久未引用，待确认）"
        out.append(f"{k}{tag} : {v.get('text', '')} | ")
    for k, v in watch:
        tag = "（待观察）"
        if v.get("stale"):
            out.append(f"{k}{tag}（已淡出，仅留标题） | ")
            continue
        if v.get("suspect"):
            tag = "（待观察，已过期）"
        out.append(f"{k}{tag} : {v.get('text', '')} | ")
    return "".join(out)


def _engram_dump(d: dict):
    with open(ENGRAM_PATH, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False)


def _engram_review_text(d: dict) -> str:
    lines = []
    for k, v in d.items():
        if k.startswith("__") or not isinstance(v, dict):
            continue
        if v.get("kind") not in ("prefer", "watch") or not v.get("suspect"):
            continue
        ref = v.get("last_confirmed") or v.get("since") or "无日期"
        text = v.get("text") or ""
        body = "（已淡出，正文省略）" if v.get("stale") else "「" + text[:120] + ("…" if len(text) > 120 else "") + "」"
        lines.append(f"[{len(lines) + 1}] {k}（{v.get('kind')}, 最后确认 {ref}）{body}")
    if not lines:
        return ""
    return ("[印迹复查] 以下印迹条目久未确认（超过 " + f"{ENGRAM_TTL_DAYS} 天）:\n" + "\n".join(lines) +
            "\n先自己看哪条还作数, 拿不准的报原话和日期问用户, 默认降级; 他说要留就调 recognize(key=…, mode=confirm)。")


def _engram_schedule_review():
    if not utils.ablation_enabled("engram"):
        return
    if utils.data_manager.get_int_type() not in ("", "timeout"):
        return
    try:
        with open(ENGRAM_PATH, "r", encoding="utf-8") as f:
            d = json.load(f)
    except (OSError, ValueError):
        return
    prompt = _engram_review_text(d)
    if not prompt:
        return
    meta = d.get("__meta__")
    if not isinstance(meta, dict):
        meta = {}
    month = datetime.date.today().strftime("%Y-%m")
    if meta.get("last_ask") == _ENGRAM_TODAY:
        return
    if not _engram_ask_hint(d) and meta.get("last_review") == month:
        return
    _ENGRAM_REVIEW["prompt"] = prompt
    utils.data_manager.update_timeout(ENGRAM_ASK_DELAY)
    utils.data_manager.set_int_type("timeout")


def _engram_mark_review():
    try:
        with open(ENGRAM_PATH, "r", encoding="utf-8") as f:
            d = json.load(f)
    except (OSError, ValueError):
        return
    meta = d.get("__meta__")
    if not isinstance(meta, dict):
        meta = {}
    meta["last_ask"] = _ENGRAM_TODAY
    meta["last_review"] = datetime.date.today().strftime("%Y-%m")
    d["__meta__"] = meta
    _engram_dump(d)

_engram_decay(file)
engram = _engram_render(file) + _engram_ask_hint(file)

messages = [{"role": "system", "content": system_prompt + (f"特别的记忆: {engram}" if utils.ablation_enabled("engram") else "")}]
pos_data = ((0, 0), [])
pending = []

class Toaster:
    def __init__(self):
        self.enabled = False
        self.full_mode = False
        control = con_optional.get("notification_level", "essential")
        if control != "disabled":
            self.enabled = True
        if control in ("essential", "essentical"):
            pass
        elif control == "full":
            self.full_mode = True
        else:
            root.warning(" config.yaml/optional/notification_level 为无效参数, 将以essential等级运行")

    def template(self,template_id:typing.Literal["finish","startup","tool_call","tool_call_finish","graph_incomplete"],tool_name:str = ""):
        ESSENTIAL = ["startup", "finish", "graph_incomplete"]
        toast = winotify.Notification("FeatherSlip","(＃°Д°)","这行字“理论上”不应该出现...对吧...?")
        if not self.enabled:
            return
        if template_id == "finish":
            toast = winotify.Notification("FeatherSlip","所有操作执行完毕","等待输入")
            toast.set_audio(winotify.audio.LoopingAlarm2,False)
        elif template_id == "startup":
            toast = winotify.Notification("FeatherSlip","欢迎回来","程序已就绪")
            toast.set_audio(winotify.audio.LoopingAlarm10,False)
        elif template_id == "tool_call":
            toast = winotify.Notification("FeatherSlip","正在执行工具",f"{tool_name} 正在运行")
            toast.set_audio(winotify.audio.LoopingAlarm9,False)
        elif template_id == "graph_incomplete":
            toast = winotify.Notification(
                "FeatherSlip", "图数据库存在不完整节点",
                "请使用 /refill 命令进行修补")
            toast.set_audio(winotify.audio.LoopingAlarm9, False)
        elif template_id == "tool_call_finish":
            toast = winotify.Notification("FeatherSlip","工具",f"{tool_name} 执行完成")
            toast.set_audio(winotify.audio.LoopingAlarm4,False)
        if self.full_mode or template_id in ESSENTIAL:
            toast.show()
        else:
            return

    def toast(self,msg:str = "", title:str = ""):
        if not self.enabled:
            return
        toast = winotify.Notification("FeatherSlip",title,msg)
        toast.show()

toaster = Toaster()

def user_decorator(msg:dict):
    time_data = datetime.datetime.now().strftime("%Y-%m-%d - %H:%M:%S")
    full_data = f" | 当前时间: {time_data} 供你参考(这不是时间戳, 你无需输出) | "
    msg["content"] += full_data
    return msg

def backend_powershell_worker():
    while True:
        command = utils.command_pipe.get()
        res = subprocess.run(["powershell","-Command",command])
        utils.command_out_pipe.put((res.returncode,res.stdout,res.stderr))
HIGH_SHELL_TIMEOUT = 120.0


def _decode_worker_output(data) -> str:
    if data is None:
        return ""
    if isinstance(data, bytes):
        for enc in ("utf-8", "gbk"):
            try:
                return data.decode(enc)
            except UnicodeDecodeError:
                continue
        return data.decode("utf-8", errors="replace")
    return str(data)


def _parse_legacy_shell_response(data: dict) -> tuple:
    raw = str(data.get("respond", ""))
    start = raw.find("(")
    if start < 0:
        return (-1, "", f"无法解析 worker 返回: {raw[:200]}")
    try:
        code, out, err = ast.literal_eval(raw[start:])
    except Exception:
        return (-1, "", f"无法解析 worker 返回: {raw[:200]}")
    return (int(code), _decode_worker_output(out), _decode_worker_output(err))


def high_shell_run(command: str, timeout: float = HIGH_SHELL_TIMEOUT) -> tuple:
    """把一条命令丢给高权限 shell_worker 执行, 返回 (returncode, stdout, stderr)。

    不抛异常: worker 没起来 / 权限不够 / 超时, 统一 returncode = -1, 原因写进 stderr。
    """
    payload = {"command": command, "timeout": timeout}
    try:
        res = requests.post(f"{SHELL_WORKER_URL}/run", json=payload, timeout=timeout + 15)
        if res.status_code == 405:
            res = requests.get(f"{SHELL_WORKER_URL}/run",
                               params={"commands": command}, timeout=timeout + 15)
    except requests.exceptions.Timeout:
        return (-1, "", f"高权限命令超过 {timeout}s 仍无响应, 已放弃等待"
                        f"(旧版 worker 不支持中止, 命令可能还在后台跑)")
    except Exception as e:
        return (-1, "", f"high shell worker 不可达: {e}")
    if res.status_code == 200 and not res.headers.get("Content-Type", "").startswith("application/json"):
        return (-1, "", f"high shell worker 返回非 JSON: {res.text[:200]}")
    if res.status_code != 200:
        return (-1, "", f"high shell worker 返回 HTTP {res.status_code}")
    try:
        data = res.json()
    except Exception:
        return (-1, "", f"high shell worker 返回非 JSON: {res.text[:200]}")
    if "returncode" in data:
        return (int(data["returncode"]), data.get("stdout") or "", data.get("stderr") or "")
    return _parse_legacy_shell_response(data)


def backend_high_shell_worker():
    """队列版接口, 用法和 backend_powershell_worker 一样:

    往 utils.high_command_pipe 丢 str, 或 (command, timeout) 元组,
    结果从 utils.high_command_out_pipe 取 (returncode, stdout, stderr)。
    """
    while True:
        item = utils.high_command_pipe.get()
        if isinstance(item, (tuple, list)):
            command = item[0]
            timeout = float(item[1]) if len(item) > 1 else HIGH_SHELL_TIMEOUT
        else:
            command = item
            timeout = HIGH_SHELL_TIMEOUT
        try:
            utils.high_command_out_pipe.put(high_shell_run(str(command), timeout))
        except Exception as e:
            root.exception(f"高权限命令执行异常: {e}")
            utils.high_command_out_pipe.put((-1, "", f"内部异常: {e}"))



def backend_pause():
    while True:
        if utils.backend_ready.is_set():
            time.sleep(0.5)
            continue
        if msvcrt.kbhit():
            char = msvcrt.getch()
            if char == b"/" and not utils.pause.is_set():
                root.warning("强制终止tool循环已激活")
                utils.pause.set()
        time.sleep(1)

def creep_process(collect,messages:list):
    mode = json.loads(collect["params"])["mode"]
    content = ""
    if mode == "lock":
        utils.command_pipe.put("Start-Sleep -Seconds 15; Start-Process rundll32.exe -ArgumentList 'user32.dll,LockWorkStation'")
        res = utils.command_out_pipe.get()
        res_code,res_out,res_err = res
        content = f"命令执行输出: 返回码: {res_code} 命令输出: {res_out} 错误返回: {res_err} | windows将在15s后锁屏"
    elif mode == "hide":
        for _ in range(10):
            pyautogui.hotkey("win","down")
        content = "已尽量隐藏所有窗口(不接受win+down的窗口无效)"
    elif mode == "scream":
        win32api.Beep(2000,3000)
        content = "已发出尖锐beep"
    else:
        win32api.Beep(3000,6000)
        content = "已发出非常吵闹的尖锐Beep"
    
    messages.append({"role": "tool", "tool_call_id": collect["id"], "content": content})
    return messages

BASE_DIR = str(utils.global_path_root())


def write_dump(messages: list, path: str) -> str:
    """原子写一份 Naloxone 存档。

    先落 .tmp 再 os.replace: 写到一半被 ^C 顶掉也只留个 .tmp, 不会把上一份
    还能用的存档截成半截。目标文件已存在时先滚动成 <path>.prev, 保底留一代。
    """
    payload = base64.b64encode(json.dumps(messages, ensure_ascii=False).encode("utf-8")).decode("utf-8")
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(payload)
        f.flush()
        os.fsync(f.fileno())
    if os.path.exists(path):
        try:
            os.replace(path, path + ".prev")
        except OSError:
            pass
    os.replace(tmp, path)
    return path


def dump_path(tag: str = "") -> str:
    """带时间戳的存档路径, 用于 /dump 与崩溃落盘(不覆盖既有文件)。"""
    stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    return os.path.join(BASE_DIR, f"Naloxone_{tag}{stamp}.drug")

def restart_dump():
    """放重启用的dump"""
    return os.path.join(BASE_DIR,"Naloxone_restart.drug")

_EMERGENCY_GUARD = threading.Lock()
_EMERGENCY_FIRED = False


def _detect_console_codec() -> str:
    """
    嗅探控制台真正用的代码页
    """
    if os.name != "nt":
        return "utf-8"
    try:
        import ctypes
        cp = ctypes.windll.kernel32.GetConsoleOutputCP()
        if cp:
            return f"cp{cp}"
    except BaseException:
        pass
    return "mbcs"

_CONSOLE_CODEC = _detect_console_codec()

def _signal_write(fd: int, text: str):
    """
    信号处理路径下的输出:
    非常底层
    """
    try:
        tty = os.isatty(fd)
    except BaseException:
        tty = False
    codec = _CONSOLE_CODEC if tty else "utf-8"
    body = text.replace("\r\n", "\n").replace("\n", "\r\n") if tty else text
    for enc in (codec, "utf-8"):
        try:
            os.write(fd, body.encode(enc, "replace"))
            return
        except BaseException:
            continue


def _signal_log(text: str):
    """
    信号路径往日志文件补一行。
    """
    try:
        line = (f"{datetime.datetime.now().strftime('%m-%d %H:%M:%S')} - root - CRITICAL - {text}\n")
        fd = os.open(LOG_FILE, os.O_WRONLY | os.O_CREAT | os.O_APPEND)
        try:
            os.write(fd, line.encode("utf-8", "replace"))
        finally:
            os.close(fd)
    except BaseException:
        pass


def _emergency_dump(signum, frame):
    """
    ^C / Ctrl+Break 兜底: 抢在解释器散架前落盘, 然后硬退。
    偷摸写
    """
    global _EMERGENCY_FIRED
    if not _EMERGENCY_GUARD.acquire(blocking=False):
        _signal_log(f"[^C] 信号 {signum} 二次到达, 等待落盘完成后强制退出")
        if _EMERGENCY_GUARD.acquire(timeout=2.0):
            _EMERGENCY_GUARD.release()
        os._exit(130)
    try:
        if not _EMERGENCY_FIRED:
            _EMERGENCY_FIRED = True
            snapshot = globals().get("messages") or []
            if snapshot:
                path = write_dump(snapshot, dump_path("crash_"))
                line = f"[^C] 信号 {signum} 中断, 已落盘 {os.path.basename(path)} (messages={len(snapshot)})"
                _signal_write(1, f"\n[^C] 已落盘: {os.path.basename(path)}\n")
            else:
                line = f"[^C] 信号 {signum} 中断, 上下文为空, 未落盘"
                _signal_write(1, "\n[^C] 上下文为空, 未落盘\n")
            _signal_log(line)
    except BaseException as e:
        _signal_write(2, "\n[^C] 落盘失败\n")
        _signal_log(f"[^C] 落盘失败: {type(e).__name__}: {e}")
    os._exit(130)


def install_sigint_hook():
    """在 main() 一开头挂上, 早于任何可能被 ^C 打断的地方。"""
    try:
        signal.signal(signal.SIGINT, _emergency_dump)
        if hasattr(signal, "SIGBREAK"):
            signal.signal(signal.SIGBREAK, _emergency_dump)
    except (ValueError, OSError) as e:
        root.error(f"信号钩子装不上, 这次 ^C 不会落盘: {e}")


def handle_exit(collect, messages: list):
    root.critical("Agent已主动退出")
    messages.append({"role": "tool", "tool_call_id": collect["id"], "content": "已主动退出"})
    path = write_dump(messages, os.path.join(BASE_DIR, "Naloxone.drug"))
    root.info(f"存档已写入 {os.path.basename(path)} (messages={len(messages)})")
    raise InterruptedError("Agent愧对于江东父老")

PTC_TIMEOUT_MAX = 900.0
PTC_OUTPUT_LIMIT = 15000


def _clip_ptc_output(data, limit: int = PTC_OUTPUT_LIMIT) -> str:
    text = _decode_worker_output(data)
    if len(text) > limit:
        return text[:limit] + f"\n... [输出已截断, 原长 {len(text)} 字符, 需要全文就让脚本自己写文件]"
    return text


PTC_INTERPRETER_PROBES = (
    ("FSEnv\\Scripts\\python.exe", "源码版虚拟环境"),
    ("FSEnv_portable\\python.exe", "打包附带的便携环境"),
    ("runtime\\python.exe", "runtime 包解出来的环境"),
)


def _ptc_interpreter(base) -> str:
    """按优先级挑 ptc 要用的解释器, 一个都找不到就返回空串。

    frozen 下 sys.executable 是 exe 自己(不是 CPython), 不能当解释器用, 所以只能靠这条链。
    最后一步白嫖系统 Python, 但要躲开 WindowsApps 下那个 0 字节的商店占位 exe。
    """
    for rel, _ in PTC_INTERPRETER_PROBES:
        path = os.path.join(str(base), rel)
        if os.path.isfile(path):
            return path
    for name in ("python", "python3"):
        found = shutil.which(name)
        if not found:
            continue
        if "windowsapps" in found.lower():   # 微软商店的 App Execution Alias, 不是真解释器
            continue
        return found
    return ""


def _ptc_paths():
    base = utils.rel2abs_convertor("")
    script = utils.rel2abs_convertor("ptc.py")
    return base, script, _ptc_interpreter(base)


def ptc_handle(collect,messages:list):
    param = json.loads(collect["params"])
    level = param.get("level", "normal")
    code = param["code"]
    try:
        timeout = float(param.get("timeout") or 60.0)
    except (TypeError, ValueError):
        timeout = 60.0
    timeout = max(1.0, min(timeout, PTC_TIMEOUT_MAX))

    base, script, interpreter = _ptc_paths()
    if not interpreter:
        messages.append({"role": "tool", "tool_call_id": collect["id"], "content": (
            "[ptc] 找不到 Python 解释器, 无法执行。\n"
            "需要以下任意一个: \n"
            "  1. 源码版: FSEnv\\Scripts\\python.exe\n"
            "  2. 便携版: 把 runtime 包解压到 exe 同级, 得到 runtime\\python.exe\n"
            "  3. 系统 PATH 里的 python"
        )})
        return messages
    if _fence_on():
        _bad = _fence_check_ptc(code)
        if _bad:
            messages.append({"role": "tool", "tool_call_id": collect["id"], "content": _fence_deny(_bad)})
            return messages
    with open(script, "w", encoding="utf-8") as f:
        f.write(code)

    if level == "high":
        confirm = win32api.MessageBox(0,"是否允许Agent以管理员权限进行操作?","安全确认",win32con.MB_YESNO)
        if confirm != win32con.IDYES:
            result = (-1,"","用户拒绝以高权限进行操作")
        else:
            ps_cmd = f"$env:PYTHONIOENCODING='utf-8'; $env:PYTHONUTF8='1'; & '{interpreter}' -u '{script}'"
            result = high_shell_run(ps_cmd, timeout)
    else:
        child_env = dict(os.environ)
        child_env.update({"PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1", "PYTHONUNBUFFERED": "1"})
        proc = subprocess.Popen(
            [interpreter, "-u", script],
            cwd=base,
            env=child_env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            stdin=subprocess.DEVNULL,
            creationflags=subprocess.CREATE_NEW_PROCESS_GROUP,
        )
        try:
            out, err = proc.communicate(timeout=timeout)
        except subprocess.TimeoutExpired:
            subprocess.run(["taskkill","/PID",str(proc.pid),"/T","/F"], capture_output=True)
            try:
                out, err = proc.communicate(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()
                out, err = b"", b""
            err = (err or b"") + f"\n[超时] 超过 {timeout}s 未返回, 已 taskkill /T /F 杀掉整棵进程树".encode("utf-8")
            proc.returncode = -1
        result = (proc.returncode, out, err)

    content = f"[ptc] | returncode: {result[0]} | stdout: {_clip_ptc_output(result[1])} | stderr: {_clip_ptc_output(result[2])}"
    messages.append({"role": "tool", "tool_call_id": collect["id"], "content": content})
    return messages

def handle_important(collect,messages:list):
    if not utils.ablation_enabled("engram"):
        messages.append({"role": "tool", "tool_call_id": collect["id"], "content": "消融模式: 印迹已关闭"})
        return messages
    param = json.loads(collect["params"])
    key = param["key"]
    mode = param["mode"]
    content = ""
    with open(ENGRAM_PATH,"r",encoding="utf-8") as f:
        file = json.load(f)
    if mode == "write":
        value = param.get("value") or ""
        if not value:
            content = f"键: {key} 未写入: value 为空"
        else:
            old = file.get(key)
            kind = param.get("kind") or (old.get("kind", "remind") if isinstance(old, dict) else "remind")
            if kind not in ("remind", "prefer", "watch"):
                kind = "remind"
            since = old.get("since", _ENGRAM_TODAY) if isinstance(old, dict) else _ENGRAM_TODAY
            lc = old.get("last_confirmed") if isinstance(old, dict) else None
            src = param.get("src") or (old.get("src") if isinstance(old, dict) else None)
            if src not in ("user", "self"):
                src = None
            file[key] = {"text": value, "kind": kind, "since": since, "last_confirmed": lc}
            if src:
                file[key]["src"] = src
            content = f"键: {key} 已创建({kind})"
    elif mode == "confirm":
        old = file.get(key)
        if isinstance(old, dict):
            old["last_confirmed"] = _ENGRAM_TODAY
            old.pop("suspect", None)
            old.pop("stale", None)
            if old.get("kind") == "watch":
                old["kind"] = "prefer"
                content = f"键: {key} 已确认, 待观察升为 prefer({_ENGRAM_TODAY})"
            else:
                content = f"键: {key} 已确认({_ENGRAM_TODAY})"
        else:
            content = f"键: {key} 不存在, 无法确认"
    else:
        if file.pop(key,"nope") != "nope":
            content = f"键: {key} 已删除"
        else:
            content = f"键: {key} 删除失败, 字典内疑似该键已被删除"
    _engram_decay(file)
    with open(ENGRAM_PATH,"w",encoding="utf-8") as f:
        json.dump(file,f,ensure_ascii=False)    
    messages.append({"role": "tool", "tool_call_id": collect["id"], "content": content})
    return messages

def memory_handler(collect,messages:list):
    params = json.loads(collect["params"])
    important = params["important"] if "important" in params else []
    exclude = params["exclude"] if "exclude" in params else []
    result = memorizer.generate(messages,important,exclude)
    if result:
        content = "记忆归档构建完成"
    else:
        content = "记忆归档构建可能失败"
    messages.append({"role": "tool", "tool_call_id": collect["id"], "content": content})
    return messages

def recall_process(collect,messages:list):
    params = json.loads(collect["params"])
    date = params["date"]
    session = params.get("session", 0)
    try:
        session = int(session)
    except (TypeError, ValueError):
        session = 0
    mem = memorizer.recall(date, session)
    if mem[0] is not None:
        content = f"查找到 {date} 会话 {session} 的归档记忆: {str(mem)}"
    else:
        days = memorizer.sessions_on(date)
        hint = f"该日已有会话编号: {days}" if days else f"该日没有任何归档"
        content = (f"未查找到 {date} 会话 {session} 的已归档记忆, {hint}。"
                   f"以下是归档目录, 可从中挑别的日期再查:\n{memorizer.export_index()}")
    messages.append({"role": "tool", "tool_call_id": collect["id"], "content": content})
    return messages

class _EmptyGraph(Exception):
    pass


def recall_graph_process(collect,messages:list):
    if not utils.ablation_enabled("graph"):
        messages.append({"role": "tool", "tool_call_id": collect["id"], "content": "消融模式: 图记忆已关闭, 本次没有可回忆的东西"})
        return messages
    params = json.loads(collect["params"])
    query = (params.get("query") or "").strip()
    try:
        d = float(params.get("d", 0.3) or 0.3)
    except (TypeError, ValueError):
        d = 0.3
    try:
        k = int(params.get("k", 8) or 8)
    except (TypeError, ValueError):
        k = 8
    commit = os.environ.get("FS_V2_COMMIT", "1") not in ("0", "false", "False")
    if not query:
        content = "recall_graph: query 为空，没有查询内容"
    else:
        try:
            import DMN_DLPFC
            res = DMN_DLPFC.recall(query, d=d, k=k, commit=commit, out=_graph_dir())
            if res.get("empty"):
                raise _EmptyGraph()
            lines = ["图式回忆: 「%s」 路径 %d 节点, 返回 %d 条, 平均相关度 %.2f"
                     % (query, res["path_len"], len(res["items"]), res["mean_sem"])]
            if res.get("kw"):
                lines.append("关键词: " + " ".join(res["kw"]))
            else:
                lines.append("关键词: (空, 只走了语义通道)")
            if res.get("s4") == "silent":
                lines.append("(这次有个冷节点被勾了出来)")
            c = res.get("commit")
            if c:
                lines.append("(已写回: counter+1 的边 %d 条, clock %d -> %d)"
                             % (c["edges"], c["clock_before"], c["clock_after"]))
            for n, it in enumerate(res["items"], 1):
                _line = "[%d] %s | %s | %s" % (n, it.get("addr", it["date"]), it["title"], it["summary"])
                _rev = it.get("rev")
                if isinstance(_rev, dict):
                    _label = "存疑" if _rev.get("state") == "contested" else "已证伪"
                    _line += "  [%s → %s | %s]" % (_label, _rev.get("title", ""), _rev.get("sum", ""))
                lines.append(_line)
            content = "\n".join(lines)
        except _EmptyGraph:
            content = ("图式回忆: 这张图还是空的(还没有任何事件被吸进去), 这次没有可回忆的东西。"
                       "正常对话就好, 归档之后事件才会进入这张图。")
        except Exception as e:
            content = "图式回忆失败: %s: %s" % (type(e).__name__, e)
    messages.append({"role": "tool", "tool_call_id": collect["id"], "content": content})
    return messages

def search_content(collect,messages:list):
    params = json.loads(collect["params"])
    pattern = params["pattern"]
    path = params["path"]
    glob = params.get("glob") or None
    head_limit = params.get("head_limit", 30)
    case_insensitive = params.get("case_insensitive") or None

    if not os.path.exists(path):
        result = f"路径不存在: {path}"
    else:
        try:
            results = Grep().search(
                pattern,
                path=path,
                glob=glob,
                output_mode="content",
                n=True,
                i=case_insensitive,
                head_limit=head_limit,
            )
            if not results:
                result = f"未找到匹配: pattern='{pattern}' path='{path}'"
            else:
                result = "\n".join(str(r) for r in results)
                if len(result) > 8000:
                    result = result[:8000] + "\n... [结果已截断]"
        except Exception as e:
            result = f"搜索异常: {e}"

    messages.append({"role": "tool", "tool_call_id": collect["id"], "content": result})
    return messages

def handle_index(collect,messages:list):
    messages.append({"role": "tool", "tool_call_id": collect["id"], "content": memorizer.export_index()})
    return messages

def _tool_base() -> str:
    """web 工具(search / fetch)所在的服务端。
    """
    return (con_core.get("tool_url") or con_core["url"]).rstrip("/")

def _tool_header() -> dict:
    key = con_core.get("tool_key") or con_core["key"]
    return {
        "Accept": "application/json",
        "Authorization": f"Bearer {key}",
        "Content-Type": "application/json",
    }

def _tool_endpoint(name:str) -> str:
    base = _tool_base()
    if base.endswith("/v1"):
        return base + "/tools/" + name
    return base + "/v1/tools/" + name

def _post_tool(name:str, payload:dict):
    target = _tool_endpoint(name)
    try:
        res = requests.post(target, data=json.dumps(payload), headers=_tool_header(), timeout=30)
    except Exception as e:
        return None, f"请求 {target} 失败: {e}"
    if res.status_code != 200:
        return None, f"{target} 返回 {res.status_code}, 响应: {res.text[:300]}"
    try:
        return res.json(), ""
    except Exception:
        return None, f"{target} 返回非JSON内容: {res.text[:300]}"

def search_process(collect,messages:list):
    def structrue(score,summary,url,site,date,title,authority):
        return f"[综合分数(0-3, 越高越相关): {score} |可信度(-1 - 4, -1为未知可信度, 数字越大越权威): {authority} |标题: {title} | url: {url} | 网页: {site} | 日期: {date} | 摘要: {summary} ]"
    
    params = json.loads(collect["params"])
    dic = {
        "query": params.get("query"),
        "count": params.get("count"),
        "ori_question": params.get("origin"),
    }
    data, err = _post_tool("search", dic)
    if data is None:
        messages.append({"role": "tool", "tool_call_id": collect["id"], "content": f"[web_module] 搜索失败: {err}"})
        return messages
    items = data if isinstance(data, list) else data.get("data", data.get("results", []))
    result = []
    for site in items:
        result.append(structrue(
            site.get("rerank_score") if site.get("rerank_score") is not None else "",
            site.get("summary") if site.get("summary") is not None else "",
            site.get("url") if site.get("url") is not None else "",
            site.get("site_name") if site.get("site_name") is not None else "",
            site.get("date") if site.get("date") is not None else "",
            site.get("title") if site.get("title") is not None else "",
            site.get("authority") if site.get("authority") is not None else "",
        ))
    text = "\n".join(result)
    if len(text) > 12000:
        text = text[:12000] + "\n... [web结果已截断]"
    messages.append({"role": "tool", "tool_call_id": collect["id"], "content": f"[web_module] 搜索 {dic['query']} 共 {len(result)} 条:\n{text}"})
    return messages

def fetch_process(collect,messages:list):
    params = json.loads(collect["params"])
    target = params["url"]
    data, err = _post_tool("fetch", {"url": target})
    if data is None:
        messages.append({"role": "tool", "tool_call_id": collect["id"], "content": f"[web_module] 抓取失败: {err}"})
        return messages
    if not isinstance(data, dict):
        messages.append({"role": "tool", "tool_call_id": collect["id"], "content": f"[web_module] 抓取 {target} 返回了意外结构: {str(data)[:300]}"})
        return messages
    content = data.get("content") or ""
    title = data.get("title") or ""
    if len(content) > 15000:
        content = content[:15000] + "\n... [正文已截断]"
    messages.append({"role": "tool", "tool_call_id": collect["id"], "content": f"[web_module] | url: {target} | 页面标题: {title} | 页面正文(Markdown): {content}"})
    return messages

notebook.set_fetcher(lambda url: _post_tool("fetch", {"url": url}))

def web_help_process(collect,messages:list):
    internal_doc = \
    """
    操作符 | 示例 | 说明
    site: | DeepSeek site:github.com | 将结果限制在指定站点，指定多个时用空格分隔并通过 OR 连接，例如 DeepSeek site:github.com OR site:huggingface.co。
    -site: | DeepSeek -site:example.com | 排除指定站点，指定多个时用空格分隔。
    - | DeepSeek -广告 | 排除包含指定关键词的网页，指定多个时用空格分隔。
    -"..." | DeepSeek -"release notes" | 排除包含指定短语的网页，短语内可以包含空格，指定多个时用空格分隔。
    "..." | DeepSeek "精确短语" | 精确匹配指定短语，指定多个时用空格分隔。
    lang: | DeepSeek lang:zh,en	| 将结果限制在指定语言，多种语言用逗号分隔，例如 lang:zh,en。
    after: | DeepSeek after:2025 或 DeepSeek after:2025-01-01 | 将结果限制在指定日期之后发布的网页。
    before: | DeepSeek before:2026 或 DeepSeek before:2026-06-01 | 将结果限制在指定日期之前发布的网页。
    """
    messages.append({"role": "tool", "tool_call_id": collect["id"], "content": f"web_module帮助文档: {internal_doc}"})
    return messages

def find_files(collect,messages:list):
    params = json.loads(collect["params"])
    root = params["root"]
    pattern = params["pattern"]
    exclude = tuple(params.get("exclude") or ())
    max_depth = params.get("max_depth")
    max_results = params.get("max_results", 50)
    case_insensitive = params.get("case_insensitive")

    if not os.path.exists(root):
        result = f"路径不存在: {root}"
    else:
        try:
            kwargs = {
                "patterns": pattern,
                "exclude": exclude,
                "sort": True,
                "on_error": "ignore",
                "hidden": False,
            }
            if max_depth is not None:
                kwargs["max_depth"] = max_depth
            if case_insensitive is not None:
                kwargs["case_sensitive"] = not case_insensitive

            paths = [str(p) for p in find_all(root, **kwargs)][:max_results]
            if not paths:
                result = f"未找到匹配文件: pattern='{pattern}' root='{root}'"
            else:
                result = "\n".join(paths)
                if len(paths) >= max_results:
                    result += f"\n... [已达上限 {max_results} 条]"
        except Exception as e:
            result = f"查找异常: {e}"

    messages.append({"role": "tool", "tool_call_id": collect["id"], "content": result})
    return messages

def handle_active_invoke(collect,messages:list):
    params = json.loads(collect["params"])
    interruption = params["interruption"]
    if interruption == "focus_change":
        utils.data_manager.set_int_type("focus_change")
        result = "中断已设置为焦点切换"
    elif interruption == "timer":
        raw = params.get("timeout")
        if raw is None:
            result = "timer 模式必须提供 timeout(秒), 本次未变更中断设置"
        else:
            try:
                seconds = float(raw)
            except (TypeError, ValueError):
                seconds = -1.0
            if seconds <= 0:
                result = f"timeout 必须为正数, 收到 {raw!r}, 本次未变更中断设置"
            else:
                utils.data_manager.update_timeout(seconds)
                utils.data_manager.set_int_type("timeout")
                result = f"中断已设置为计时器超时, {seconds:g} 秒后唤醒"
    else:
        result = f"非法中断类型: {interruption}"
    messages.append({"role": "tool", "tool_call_id": collect["id"], "content": result})
    return messages

def handle_mem_camera(collect,messages:list):
    params = json.loads(collect["params"])
    name = params.get("name")
    path = params.get("path")
    index = params.get("index")
    backend = params.get("backend")
    if path:
        suc,detail = mem_camera.save_local(path,name)
    elif index is not None and backend is not None:
        suc,detail = mem_camera.save_camera(index,backend,name)
    elif index is None and backend is None:
        suc,detail = False,"非法参数集合: 需要 path, 或者 index + backend"
    else:
        suc,detail = False,"index 与 backend 必须同时提供"
    msg = f"成功: {suc} | {detail}"
    messages.append({"role": "tool", "tool_call_id": collect["id"], "content": msg})
    return messages

def handle_enum_cameras(collect,messages:list):
    found = mem_camera.get_cameras()
    messages.append({"role": "tool", "tool_call_id": collect["id"],
                     "content": "遍历到的摄像头: " + " | ".join(found)})
    return messages

def grid_process(collect,messages:list):
    mode = json.loads(collect["params"])["screenshot"]
    if mode:
        grid = UIC_click.screenshot()
    else:
        full = UIC_click.screenshot()
        grid = UIC_click.draw_grid(full)
    messages.append({"role": "tool", "tool_call_id": collect["id"], "content": "图像操作完成, 具体数据见下轮user input"})
    messages.append(UIC_click.generate_image_message(grid))
    return messages

def zoom_process(collect,pos_data:tuple,messages:list):
    pos_map, cell = UIC_click.crop_cell(UIC_click.screenshot(), json.loads(collect["params"])["position"])
    dotted, points = UIC_click.draw_dots(cell)
    messages.append({"role": "tool", "tool_call_id": collect["id"], "content": "图像操作完成, 具体数据见下轮user input"})
    messages.append(UIC_click.generate_image_message(dotted))
    pos_data = pos_map, points
    return pos_data,messages

def inspect_chunk(collect,messsages:list):
    pos_map, cell = UIC_click.crop_cell(UIC_click.screenshot(), json.loads(collect["params"])["position"])
    messages.append({"role": "tool", "tool_call_id": collect["id"], "content": "图像操作完成, 具体数据见下轮user input"})
    messages.append(UIC_click.generate_image_message(cell))
    return messages

def click_process(collect,pos_data:tuple,messages:list):
    key = None
    if pos_data != ((0, 0), []):
        pos = json.loads(collect["params"])["position"]
        key_attr = json.loads(collect["params"])["key_attr"]
        times = 2 if key_attr == "left_double" else 1
        key = "left" if key_attr == "left_double" or key_attr == "left_single" else "right"
        key = "middle" if key_attr == "middle" else key
        r = ord(pos[0]) - 97
        c = int(pos[1:]) - 1
        full_block, block_pos = pos_data
        local_pos = block_pos[r][c]
        fx, fy = full_block
        lx, ly = local_pos
        screen_x = fx + lx
        screen_y = fy + ly
        pos_data = ((0, 0), [])
        pyautogui.click(screen_x, screen_y,clicks=times,button=key)
    messages.append({"role": "tool", "tool_call_id": collect["id"], "content": f" {key if key is not None else "invaid"} 操作完成"})
    return pos_data,messages

def hotkey_process(collect,messages:list):
    raw = json.loads(collect["params"])["keys"]
    keys = raw.split("+")
    pyautogui.hotkey(keys)
    messages.append({"role": "tool", "tool_call_id": collect["id"], "content": f"热键: {str(keys)} 已发送"})
    return messages

def keyboard_input_process(collect,messages:list):
    chars = json.loads(collect["params"])["characters"]
    win32clipboard.OpenClipboard()
    try:
        win32clipboard.EmptyClipboard()
        win32clipboard.SetClipboardText(chars,win32clipboard.CF_UNICODETEXT)
    finally:
        win32clipboard.CloseClipboard()
    pyautogui.hotkey("ctrl","v")
    messages.append({"role": "tool", "tool_call_id": collect["id"], "content": f"文本: {chars} 已通过剪贴板输出至光标位置"})
    return messages

def read_file(collect,messages:list):
    path:str = json.loads(collect["params"])["file_path"]
    if _fence_on() and not _fence_obj().in_fence(path):
        messages.append({"role": "tool", "tool_call_id": collect["id"], "content": _fence_deny(path)})
        return messages
    content = ""
    if os.path.exists(path):
        if os.path.isdir(path):
            content = f" {path} 为一个目录, 无法读取"
        elif path.endswith(".zip"):
            with zipfile.ZipFile(path,"r") as f:
                items = f.namelist()
            content = f"zip压缩包文件: {path} 内部包含: {str(items)}"
        elif path.endswith(".docx"):
            doc = docx.Document(path)
            paras = []
            for para in doc.paragraphs:
                paras.append(para.text)
            content = f"docx文档: {path} 包含文本内容: {str(paras)}"
        else:
            try:
                with open(path,"r",encoding="utf-8") as f:
                    data = f.read()
                content = f"可读文件: {path} 内部含: {data}"
            except Exception as e:
                content = f"文件: {path} 读取异常: {e}"
    else:
        content = f"路径: {path} 不存在"
    messages.append({"role": "tool", "tool_call_id": collect["id"], "content":content})
    return messages

def read_image_process(collect,messages:list):
    params = json.loads(collect["params"])
    path = params["file_path"]
    note = params.get("note") or ""
    try:
        max_side = int(params.get("max_side") or 1568)
    except (TypeError, ValueError):
        max_side = 1568
    max_side = max(256, min(max_side, 4096))
    url, info, err = UIC_click.encode_image_file(path, max_side)
    if url is None:
        messages.append({"role": "tool", "tool_call_id": collect["id"], "content": f"图片读取失败: {err}"})
        return messages
    messages.append({"role": "tool", "tool_call_id": collect["id"], "content": f"图片已加载: {path} | {info}"})
    text = "[tools_user_respond]" + (note or "tool - 图片数据返回:")
    messages.append({"role": "user", "content": [{"type": "text", "text": text}, {"type": "image_url", "image_url": {"url": url}}]})
    return messages

def write_file(collect,messages:list):
    path = json.loads(collect["params"])["file_path"]
    content = json.loads(collect["params"])["content"]
    mode = json.loads(collect["params"])["mode"]
    if _fence_on() and not _fence_obj().in_fence(path):
        messages.append({"role": "tool", "tool_call_id": collect["id"], "content": _fence_deny(path)})
        return messages
    result = ""
    if os.path.exists(path):
        if os.path.isdir(path):
            result = f" {path} 为一个目录, 无法读取"
        else:
            mode_ = "a" if mode == "append" else "w"
            with open(path,mode_,encoding="utf-8") as f:
                f.write(content)
            result = f"文件: {path} 写入完成"
    else:
        if mode == "write":
            with open(path,"w",encoding="utf-8") as f:
                f.write("")
            with open(path,"w",encoding="utf-8") as f:
                f.write(content)
            result = f"文件: {path} 创建并写入完成"
        else:
            result = f"文件: {path} 不存在"
    messages.append({"role": "tool", "tool_call_id": collect["id"], "content":result})
    return messages

def scroll_process(collect,messages:list):
    ticks = int(json.loads(collect["params"])["tick"])
    pyautogui.scroll(ticks)
    messages.append({"role": "tool", "tool_call_id": collect["id"], "content":f"鼠标滚动: {ticks} 刻度已完成"})
    return messages

def balance_process(collect,messages:list):
    host = (urllib.parse.urlsplit(con_core["url"]).hostname or "").lower()
    if host.endswith("deepseek.com"):
        url = "https://api.deepseek.com/user/balance"
        try:
            res = requests.get(url, headers=global_header, timeout=15)
        except Exception as e:
            result = f"查询余额失败: {type(e).__name__}: {e}"
        else:
            if res.status_code != 200:
                result = f"{url} 返回 {res.status_code}: {res.text[:200]}"
            else:
                try:
                    info = json.loads(res.text)["balance_infos"][0]
                    result = f"用户API当前剩余余额: {info['total_balance']} {info['currency']}"
                except (KeyError, IndexError, TypeError, ValueError) as e:
                    result = f"余额接口返回了意外结构({type(e).__name__}): {res.text[:200]}"
    else:
        result = f"当前API端点: {con_core['url']} 没有余额查询接口(现只支持 DeepSeek 的 /user/balance)"
    messages.append({"role": "tool", "tool_call_id": collect["id"], "content":result})
    return messages

_context_window_cache = None

# /models 不带 context_window 字段的服务端(百炼就是这样)按模型名兜底。
# 只放确认过的值: 写错了 /cost 的占用比例会跟着骗人。
_CONTEXT_WINDOW_FALLBACK = (
    ("qwen3.8-omni-flash", 1000000),
)


def _fallback_context_window(model:str):
    for name, size in _CONTEXT_WINDOW_FALLBACK:
        if name in model:
            return size
    return None

def _models_endpoint() -> str:
    parts = urllib.parse.urlsplit(con_core["url"])
    path = parts.path.rstrip("/")
    return f"{parts.scheme}://{parts.netloc}{path}/models"

def _get_context_window():
    """窗口大小: config 里写死的 > /models 报的 > 内置表。
    """
    global _context_window_cache
    if isinstance(_context_window_cache, int):
        return _context_window_cache, ""
    model = con_core["model"]
    pinned = con_core.get("context_window")
    if isinstance(pinned, int) and pinned > 0:
        _context_window_cache = pinned
        return pinned, ""
    target = _models_endpoint()
    try:
        res = requests.get(target, headers=global_header, timeout=10)
    except Exception as e:
        fb = _fallback_context_window(model)
        if fb:
            _context_window_cache = fb
            return fb, f"{target} 请求失败({e}), 用的是内置值 {fb}"
        return None, f"{target} 请求失败: {e}"
    if res.status_code != 200:
        fb = _fallback_context_window(model)
        if fb:
            _context_window_cache = fb
            return fb, f"{target} 返回 {res.status_code}, 用的是内置值 {fb}"
        return None, f"{target} 返回 {res.status_code}"
    try:
        data = res.json()
    except Exception:
        return None, f"{target} 返回非JSON: {res.text[:200]}"
    for m in data.get("data", []):
        if m.get("id") != model:
            continue
        cw = m.get("context_window")
        if isinstance(cw, int):
            _context_window_cache = cw
            return cw, ""
        fb = _fallback_context_window(model)
        if fb:
            _context_window_cache = fb
            return fb, f"{model} 的 /models 条目没有 context_window, 用的是内置值 {fb}"
        return None, f"模型 {model} 条目里没有 context_window 字段, 实有字段: {list(m.keys())}"
    fb = _fallback_context_window(model)
    if fb:
        _context_window_cache = fb
        return fb, f"{target} 未列出模型 {model}, 用的是内置值 {fb}"
    return None, f"{target} 未列出模型 {model}"

def _count_tokens(messages:list) -> int:
    count = 0
    for dictionary in messages:
        content = dictionary.get("content")
        if isinstance(content, str):
            count += len(tokenizer.encode(content))
        elif isinstance(content, list):
            for part in content:
                if isinstance(part, dict) and isinstance(part.get("text"), str):
                    count += len(tokenizer.encode(part["text"]))
        for tc in (dictionary.get("tool_calls") or []):
            func = tc.get("function") or {}
            if func.get("name"):
                count += len(tokenizer.encode(func["name"]))
            if func.get("arguments"):
                count += len(tokenizer.encode(func["arguments"]))
    return count

def token_count_process(collect,messages:list):
    count = _count_tokens(messages)
    window, note = _get_context_window()
    if window:
        content = f"当前上下文窗口共计: {count} tokens(含文本与工具参数, 不含图片), 模型窗口: {window}, 占用: {count/window:.2%}"
    else:
        content = f"当前上下文窗口共计: {count} tokens(含文本与工具参数, 不含图片), 模型窗口未知({note}), 无法给出占用比例"
    messages.append({"role": "tool", "tool_call_id": collect["id"], "content": content})
    return messages

def _rounds_back(messages:list) -> list:
    """
    每条消息身后还隔着几次工具调用。
    """
    out = [0] * len(messages)
    rounds = 0
    for i in range(len(messages) - 1, -1, -1):
        out[i] = rounds
        msg = messages[i]
        if msg.get("role") == "assistant" and msg.get("tool_calls"):
            rounds += 1
    return out


PTC_CODE_EXPIRED = "# [已压缩] ptc 代码原文未保留, 需要重跑请重写"


def context_manage(messages:list, expire_rounds:int = 8):
    """
    把超期的图片 / web 结果 / ptc 代码换成占位符, 免得整段代码常驻上下文。
    """
    rounds_back = _rounds_back(messages)
    for i in range(len(messages)):
        if rounds_back[i] <= expire_rounds:
            continue
        msg = messages[i]
        role = msg.get("role")
        if role == "user":
            if isinstance(msg.get("content"), list):
                msg["content"] = "[ - 图片已过期 - ]"
        elif role == "tool":
            content = msg.get("content")
            if isinstance(content, str):
                if content.startswith("[web_module]"):
                    msg["content"] = "[ - 内容已过期 - ]"
                elif content.startswith("[ptc]"):
                    msg["content"] = "[ptc] 输出已过期, 原文未保留"
                else:
                    replacement = plugin.registry.expire_replacement(content)
                    if replacement is not None:
                        msg["content"] = replacement
        elif role == "assistant":
            for tc in (msg.get("tool_calls") or []):
                func = tc.get("function") or {}
                if func.get("name") != "ptc":
                    continue
                try:
                    args = json.loads(func.get("arguments") or "{}")
                except (TypeError, ValueError):
                    continue
                if not isinstance(args, dict):
                    continue
                args["code"] = PTC_CODE_EXPIRED
                func["arguments"] = json.dumps(args, ensure_ascii=False)




def send():
    res = c.chat.completions.create(
        messages=messages,# type: ignore
        model=con_core["model"],
        stream=True,
        temperature=0.7,
        tools=tool_defs.TOOLS + plugin.registry.schemas,# type: ignore
    )

    result = ["", "", None]
    for chunk in res:
        delta = chunk.choices[0].delta
        result[0] = getattr(delta, "reasoning_content", None) or ""
        result[1] = getattr(delta, "content", None) or ""
        result[2] = getattr(delta, "tool_calls", None) or None
        yield result

class _BackendFailed:
    """send() 抛异常时用的哨兵。

    __getitem__ 一律给空串, 是为了万一哪天有代码没先判断就 result[0] 了,
    也不会再炸第二次。正常情况下 process() 会在循环开头就认出它。
    """

    def __init__(self, detail: str = ""):
        self.detail = detail

    def __getitem__(self, index):
        return ""


def _safe_send():
    """把 send() 的异常挡在生成器里, 换成吐一个哨兵。

    否则 send() 一抛异常, process() 线程会静默死掉, 而主循环仍卡在
    utils.output_pipe.get() 上 —— 界面看着还有动静, 后端其实已经没了,
    日志里也留不下痕迹。这种"假死"比崩溃更难查, 所以在这里兜住。
    """
    try:
        yield from send()
    except Exception as exc:
        root.exception(f"后端异常: {type(exc).__name__}: {exc}")
        yield _BackendFailed(" ".join(f"{type(exc).__name__}: {exc}".split()))


def process():
    global messages
    while True:
        utils.backend_run.wait()
        utils.backend_run.clear()
        ui_status.update(busy=True)
        t_round = time.perf_counter()
        collectors = {}
        order = []
        temp = ""
        thinking = False
        renderer.reset(keep_state=True)
        failed = None
        for result in _safe_send():
            if isinstance(result, _BackendFailed):
                failed = result
                break
            renderer.buf(result)
            renderer.print() 
            if not thinking and result[0] != "":
                thinking = True
            if result[1] != "":
                temp += result[1]
            if result[2]:
                for tc in result[2]:
                    idx = tc.index if tc.index is not None else 0
                    if idx not in collectors:
                        collectors[idx] = {"name": "", "id": "", "params": "", "index": idx, "assist": "", "extra": None}
                        order.append(idx)
                    c = collectors[idx]
                    if tc.function and tc.function.name:
                        c["name"] = tc.function.name
                    if tc.id:
                        c["id"] = tc.id
                    extra = getattr(tc, "extra_content", None)
                    if extra:
                        c["extra"] = extra
                    if tc.function and tc.function.arguments:
                        c["params"] += tc.function.arguments
                    if c["assist"] == "":
                        c["assist"] = temp
                        temp = ""  
        if failed is not None:
            # 封掉渲染框, 把错误打红到 stdout(完整栈已经进日志), 再塞个空列表
            # 让主循环正常收尾回到等待输入 —— 这一轮的半截内容不进 messages,
            try:
                renderer.flush(sealed=True)
            except Exception:
                pass
            console.simple_renderer(f"{console.RED}后端异常 {failed.detail}{console.RESET}")
            ui_status.update(busy=False)
            utils.output_pipe.put([])
            continue
        result_list = [collectors[i] for i in order]
        renderer.flush(sealed=not result_list)
        if result_list:
            result_list[0]["assist"] = temp
        elif temp:
            messages.append({"role": "assistant", "content": temp})
        root.debug(result_list)
        if result_list:
            messages.append(generate_assistant_round(result_list))
        root.info(f"后端轮次: 工具 {len(result_list)} 个, 耗时 {time.perf_counter() - t_round:.1f}s, 上下文 {len(messages)} 条")
        ui_status.update(busy=False, messages=len(messages))
        utils.output_pipe.put(result_list)

def generate_assistant_round(collects:list):
    """
    把一轮里的所有 tool_call 合成一条 assistant 消息。
    """
    assistant_msg = {
        "role": "assistant",
        "content": collects[0]["assist"] or None,
    }
    calls = []
    for c in collects:
        if not c["name"]:
            continue
        call = {
            "id": c["id"],
            "type": "function",
            "function": {
                "name": c["name"],
                "arguments": c["params"]
            }
        }
        if c["extra"]:
            call["extra_content"] = c["extra"]
        calls.append(call)
    if calls:
        assistant_msg["tool_calls"] = calls
    return assistant_msg

def notebook_process(collect, messages:list):
    """笔记本工具。异常一律变成 tool 消息, 不让一条坏笔记把整轮打断。"""
    name = collect["name"]
    try:
        params = json.loads(collect["params"] or "{}")
        if not isinstance(params, dict):
            raise ValueError("参数必须是 JSON 对象")
        content = notebook.HANDLERS[name](params)
    except Exception as e:
        root.exception(f"笔记本工具 {name} 失败: {e}")
        content = f"笔记本工具 {name} 执行异常({type(e).__name__}): {e}"
    messages.append({"role": "tool", "tool_call_id": collect["id"], "content": content})
    return messages


def chat_send_process(collect, messages:list):
    """聊天室的出口。异常一律变成 tool 消息, 不让一条发不出去卡住整轮。

    为什么出口是工具而不是直接用 adapter 的 ws: 只有模型层能判断
    "这句话该不该说", ws 线程没有这个判断力。
    """
    try:
        params = json.loads(collect["params"] or "{}")
        if not isinstance(params, dict):
            raise ValueError("参数必须是 JSON 对象")
        body = (params.get("body") or "").strip()
        if not body:
            raise ValueError("body 不能为空")
        to = params.get("to") or "*"
        if isinstance(to, str):
            to = [x.strip() for x in to.split(",") if x.strip()] or "*"
        adapter = active_send.start_chatroom_watcher()
        if adapter is None:
            content = "聊天室未启用: 启动时没传 --chatroom, 或者 chatroom server 连不上"
        else:
            seq = adapter.send(body, to=to)
            if seq:
                content = "已发送 (seq={})".format(seq)
            else:
                st = adapter.status()
                if st:
                    content = "发送失败。当前房间: {} ; 参与者: {}".format(
                        "/".join(st.get("rooms", {}).keys()) or "(无)",
                        "/".join(st.get("participants", [])) or "(无)")
                else:
                    content = "发送失败, 服务端没响应, 详见当日 logs/*.log"
    except Exception as e:
        root.exception(f"chat_send 失败: {e}")
        content = f"chat_send 执行异常({type(e).__name__}): {e}"
    messages.append({"role": "tool", "tool_call_id": collect["id"], "content": content})
    return messages


def chat_history_process(collect, messages:list):
    """聊天室消息的全文出口。

    为什么不全塞进唤醒 reason: 那条会作为一条 user 消息常驻上下文, 每一轮请求
    都要重发一遍。260 字对短消息够用, 长的按需取, 比无条件灌进来省得多,
    也不用替对方决定哪部分是废话。
    """
    try:
        params = json.loads(collect["params"] or "{}")
        if not isinstance(params, dict):
            raise ValueError("参数必须是 JSON 对象")
        room = (params.get("room") or "").strip() or None
        after = int(params.get("after") or 0)
        limit = max(1, min(int(params.get("limit") or 20), 100))
        adapter = active_send.start_chatroom_watcher()
        if adapter is None:
            content = "chatroom server 连不上"
        elif not adapter.connected.is_set():
            content = "聊天室连不上: server 没起?"
        else:
            msgs = adapter.history(after=after, limit=limit)
            if not msgs:
                content = "没有消息(room={}, after={})".format(room or "*", after)
            else:
                lines = []
                for m in msgs:
                    to = m.get("to")
                    to_s = "*" if to == ["*"] else ",".join(to or [])
                    lines.append("#{} [{}] {} -> {}: {}".format(
                        m.get("seq"), m.get("room"), m.get("sender"), to_s, m.get("body")))
                content = "\n".join(lines)
    except Exception as e:
        root.exception("chat_history 失败: {}".format(e))
        content = "chat_history 执行异常({}): {}".format(type(e).__name__, e)
    messages.append({"role": "tool", "tool_call_id": collect["id"], "content": content})
    return messages


def dispatcher(collect:dict,messages:list,pos_data:tuple = ((0,0),[])):
    if collect["name"] == "screen_uia_get_grid":
        messages = grid_process(collect,messages)
    elif collect["name"] == "screen_uia_in_chunk_pick":
        pos_data,messages = zoom_process(collect,pos_data,messages)
    elif collect["name"] == "screen_uia_click":
        pos_data,messages = click_process(collect,pos_data,messages)
    elif collect["name"] == "inspect_chunk":
        messages = inspect_chunk(collect,messages)
    elif collect["name"] == "press_hot_keys":
        messages = hotkey_process(collect,messages)
    elif collect["name"] == "keyboard_typing":
        messages = keyboard_input_process(collect,messages)
    elif collect["name"] == "write_file":
        messages = write_file(collect,messages)
    elif collect["name"] == "read_image":
        messages = read_image_process(collect,messages)
    elif collect["name"] == "read_file":
        messages = read_file(collect,messages)
    elif collect["name"] == "scroll":
        messages = scroll_process(collect,messages)
    elif collect["name"] == "get_balance":
        messages = balance_process(collect,messages)
    elif collect["name"] == "creep_away":
        messages = creep_process(collect,messages)
    elif collect["name"] == "search_content":
        messages = search_content(collect,messages)
    elif collect["name"] == "find_files":
        messages = find_files(collect,messages)
    elif collect["name"] == "construct_memories":
        messages = memory_handler(collect,messages)
    elif collect["name"] == "recall_memories":
        messages = recall_process(collect,messages)
    elif collect["name"] == "recall_graph":
        messages = recall_graph_process(collect,messages)
    elif collect["name"] == "get_context_cost":
        messages = token_count_process(collect,messages)
    elif collect["name"] == "recognize":
        messages = handle_important(collect,messages)
    elif collect["name"] == "exit":
        handle_exit(collect,messages)
    elif collect["name"] == "get_memory_index":
        messages = handle_index(collect,messages)
    elif collect["name"] == "web_search":
        messages = search_process(collect,messages)
    elif collect["name"] == "web_fetch":
        messages = fetch_process(collect,messages)
    elif collect["name"] == "web_search_help":
        messages = web_help_process(collect,messages)
    elif collect["name"] == "ptc":
        messages = ptc_handle(collect,messages)
    elif collect["name"] in notebook.HANDLERS:
        messages = notebook_process(collect,messages)
    elif collect["name"] == "set_active_invoke":
        messages = handle_active_invoke(collect,messages)
    elif collect["name"] == "chat_send":
        messages = chat_send_process(collect,messages)
    elif collect["name"] == "chat_history":
        messages = chat_history_process(collect,messages)
    elif collect["name"] == "enum_cameras":
        messages = handle_enum_cameras(collect,messages)
    elif collect["name"] == "mem_camera":
        messages = handle_mem_camera(collect,messages)
    elif plugin.registry.has(collect["name"]):
        messages = plugin.registry.call(collect,messages)
    else:
        messages.append({"role": "tool", "tool_call_id": collect["id"], "content": f"未知工具: {collect['name']}"})
    if utils.pause.is_set():
        messages.append({"role":"user","content":"[Notification]: 用户已请求停止tool calling循环, 请立即终止当前工作"})
        utils.pause.clear()

    return messages,pos_data

def _defer_non_tool(messages:list, start:int, deferred:list):
    kept = []
    for m in messages[start:]:
        if m.get("role") == "tool":
            kept.append(m)
        else:
            deferred.append(m)
    del messages[start:]
    messages.extend(kept)


COMMAND_HELP = (
    ("/help", "列出所有命令"),
    ("/chat", "进入聊天模式: /chat [uid] [昵称], 首次会走注册UI; 输入行直接发到 FeatherChat"),
    ("/leave", "退出聊天模式"),
    ("/cost", "查看上下文 token 占用"),
    ("/session", "查看当前会话编号"),
    ("/dump", "把当前上下文写成 Naloxone 文件"),
    ("/clear", "清空除 system 外的历史, 加 --yes 生效"),
    ("/stop", "清除打断标志"),
    ("/exit", "退出, 本次不写 dump; 聊天模式下只退出聊天模式"),
    ("/restart", "重启FeatherSlip, 会自动恢复上下文"),
    ("/refill", "给记忆图补打情绪分并重建边"),
    ("/fence", "文件围栏: /fence list | add <path> | remove <path>"),
)


_CHAT_STOP = threading.Event()
_CHAT_PRINT_LOCK = threading.Lock()
_CHAT_USER_ADAPTER = None          # 聊天模式里"你"用的身份(和 agent 的 rain 分开)
_CHAT_DISPLAY_THREAD = None


def _clear_screen():
    os.system("cls" if os.name == "nt" else "clear")


def _mode_banner(text:str, hint:str = ""):
    sys.stdout.write("\n  " + text + "\n")
    if hint:
        sys.stdout.write("  " + hint + "\n")
    sys.stdout.write("\n")
    sys.stdout.flush()


def _chat_print_line(m:dict):
    """聊天模式里打一行消息。\r\033[K 先把当前输入行擦掉再打印。"""
    ts = time.strftime("%H:%M:%S", time.localtime(m.get("ts") or 0))
    who = m.get("sender") or "?"
    body = (m.get("body") or "").replace("\r", " ").replace("\n", " ")
    line = "\033[2m%s\033[0m %s  %s" % (ts, who, body)
    with _CHAT_PRINT_LOCK:
        sys.stdout.write("\r\033[K" + line + "\n")
        sys.stdout.flush()


def _chat_display_loop(adapter):
    while not _CHAT_STOP.is_set():
        try:
            msgs = adapter.drain(100)
        except Exception:
            root.exception("chat 显示线程 drain 失败")
            msgs = []
        for m in msgs:
            _chat_print_line(m)
        _CHAT_STOP.wait(0.15)


def _chat_login(arg:str) -> str:
    """聊天模式的身份, 沿用 client.main() 那套注册UI: 输 uid + 昵称, POST /register。

    不能拿 agent 自己的 adapter 发: server 推消息时会过滤掉 sender 本人
    (server.py _push 里 targets = [p for p in pool if p != msg["sender"]]),
    自己发的消息对方收不到, 自己也收不到。
    """
    global _CHAT_USER_ADAPTER
    if _CHAT_USER_ADAPTER is not None:
        return ""
    parts = arg.split()
    if parts:
        uid = parts[0].strip()
        name = " ".join(parts[1:]).strip() or uid
    else:
        console.simple_typer("FeatherChat - Integrated\n\n请注册or登录\n\n")
        try:
            uid = input("用户名(自定义ID): ").strip()
            name = input("\n昵称(会显示出来的名字): ").strip() or uid
        except (EOFError, KeyboardInterrupt):
            return "已取消"
    if not uid:
        return "用户名不能为空"
    if uid == active_send.CHATROOM_ID:
        return "%s 是 agent 自己的 ID, 换一个" % uid
    ua = fs_client.FsAdapter(uid, base=fs_client.DEFAULT_BASE, visible_name=name)
    if not ua.register():
        return "注册失败: chatroom server 连不上"
    ua.on_poke = lambda m: None
    ua.start()
    _CHAT_USER_ADAPTER = ua
    return ""


def _launch_ui() -> bool:
    cands = [
        os.path.join(BASE_DIR, "FeatherSlip_UI.exe"),
        os.path.join(BASE_DIR, "FeatherSlip_UI", "FeatherSlip_UI.exe"),
    ]
    if getattr(sys, "frozen", False):
        exe_dir = os.path.dirname(sys.executable)
        cands.insert(0, os.path.join(exe_dir, "FeatherSlip_UI.exe"))
        cands.insert(1, os.path.join(exe_dir, "FeatherSlip_UI", "FeatherSlip_UI.exe"))
    for path in cands:
        if not os.path.isfile(path):
            continue
        try:
            subprocess.Popen([path], cwd=os.path.dirname(path),
                             creationflags=getattr(subprocess, "DETACHED_PROCESS", 0))
            root.info(f"/chat: 已拉起 UI {path}")
            return True
        except Exception as e:
            root.exception(f"/chat: 拉起 UI 失败: {e}")
    return False


def chat_mode_enter(arg:str = "") -> str:
    """进入聊天模式, 参数是聊天身份: /chat 或 /chat <uid> [昵称]。

    以前这里是直接 client.main(): 一个 input() 死循环, 把主循环(= 唯一能读
    标准输入、能收 active_send 的那条线程)整个卡住, @ 了也醒不过来。
    现在主循环自己就是聊天模式的输入行 reader, 这里只起一条显示线程。
    """
    global _CHAT_DISPLAY_THREAD
    if _launch_ui():
        return ""
    adapter = active_send.start_chatroom_watcher()
    if adapter is None:
        return "聊天室不可用: 没有 chat id, 或者 chatroom server 连不上"
    if utils.in_chat_mode.is_set():
        return "已在聊天模式"
    err = _chat_login(arg)
    if err:
        return err
    ua = _CHAT_USER_ADAPTER
    if ua is None:
        return "聊天室身份未就绪"
    ua.drain(1000)               # 丢掉进聊天模式之前攒下的旧消息, 免得一进来刷屏
    _CHAT_STOP.clear()
    utils.in_chat_mode.set()
    console.mute()
    _clear_screen()
    _mode_banner("FeatherChat 模式 — 直接打字发送, @某人 指定对象, /leave 或 /exit 退出")
    _CHAT_DISPLAY_THREAD = threading.Thread(target=_chat_display_loop, args=(ua,), daemon=True,
                                            name="chat-display")
    _CHAT_DISPLAY_THREAD.start()
    try:
        st = ua.status() or {}
        seq = int(st.get("seq") or 0)
        for m in ua.history(after=max(0, seq - 15), limit=20):
            _chat_print_line(m)
    except Exception:
        root.exception("聊天模式: 拉历史失败")
    return ""


def chat_mode_exit() -> str:
    if not utils.in_chat_mode.is_set():
        return "当前不在聊天模式"
    utils.in_chat_mode.clear()
    _CHAT_STOP.set()
    t = _CHAT_DISPLAY_THREAD
    if t is not None:
        t.join(1.0)
    if _CHAT_USER_ADAPTER is not None:
        _CHAT_USER_ADAPTER.drain(1000)
    console.unmute()
    _clear_screen()
    _mode_banner("FeatherSlip 模式 — /chat 回到聊天模式")
    return ""


def _chat_send_line(text:str):
    """聊天模式里主循环收到的一行 -> 发到聊天室。跟在 client 里那一套 @ 解析一致。"""
    ua = _CHAT_USER_ADAPTER
    if ua is None:
        print("[chat] 还没有聊天身份, 先 /chat", flush=True)
        return
    to = "*"
    try:
        parts = (ua.status() or {}).get("participants") or []
    except Exception:
        parts = []
    atted = [p for p in parts if ("@" + p) in text]
    if atted:
        to = atted
    seq = ua.send(text, to=to)
    if seq:
        _chat_print_line({"ts": time.time(), "sender": ua.ID, "body": text})
    else:
        print("[chat] 发送失败", flush=True)


def _graph_dir() -> str:
    d = os.environ.get("FS_V2_GRAPH_DIR", "")
    if d:
        return d if os.path.isabs(d) else os.path.normpath(os.path.join(BASE_DIR, d))
    return str(utils.memory_root() / "memgraph" / "main")


_FENCE: list[lidocaine.Fence | None] = [None]


def _fence_obj():
    if _FENCE[0] is None:
        _FENCE[0] = lidocaine.Fence()
    return _FENCE[0]


def _opt_flag(name: str, default: bool = False) -> bool:
    v = con_optional.get(name, default)
    if isinstance(v, bool):
        return v
    return str(v).strip().lower() in ("1", "true", "yes", "on")


def _fence_on() -> bool:
    return _opt_flag("fence")


def _fence_deny(path: str) -> str:
    return f"[利多卡因]: 文件访问越界, 文件:{path} 不在安全围栏内"


def _ptc_open_paths(code: str) -> list:
    out = []
    try:
        tree = ast.parse(code)
    except SyntaxError:
        return out
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        fn = node.func
        name = fn.id if isinstance(fn, ast.Name) else (fn.attr if isinstance(fn, ast.Attribute) else "")
        if name != "open":
            continue
        arg = node.args[0] if node.args else None
        if arg is None:
            for kw in node.keywords:
                if kw.arg == "file":
                    arg = kw.value
                    break
        if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
            out.append(arg.value)
    return out


def _fence_check_ptc(code: str) -> str:
    f = _fence_obj()
    for p in _ptc_open_paths(code):
        if not p.strip():
            continue
        try:
            if not f.in_fence(p):
                return p
        except Exception:
            continue
    return ""


def _refill_worker():
    if not utils.ablation_enabled("graph"):
        root.info("[refill] 消融模式: 图记忆已关闭, 跳过")
        return
    out = _graph_dir()
    import emotion, memgraph
    memgraph.set_sink(lambda s: root.info("[refill] " + str(s)))
    try:
        if not os.path.exists(os.path.join(out, "graph.json")):
            toaster.toast("这张图还不存在, 先聊几句让它归档一次", "修补跳过")
            return
        done, failed = emotion.fill_store(out, log=lambda m: root.info("[refill] " + str(m)))
        ns = argparse.Namespace(corpus=os.environ.get("FS_V2_CORPUS", memory.MEMORY_PATH),
                                out=out, threads=4, steps_per_day=48)
        res = memgraph.cmd_append(ns)
        root.info(f"[refill] 补分 {done} 失败 {failed}  重建 {res}")
        if isinstance(res, dict) and res.get("incomplete"):
            toaster.toast(f"仍有 {res.get('emo_missing', '?')} 个节点没分, 可以再 /refill 一次",
                          "图数据库仍不完整")
        else:
            toaster.toast(f"补分 {done} 条, 图已重建", "图数据库修补完成")
    except Exception as e:
        root.exception(f"[refill] 失败: {e}")
        toaster.toast(f"{type(e).__name__}: {e}", "修补失败")
    finally:
        memgraph.set_sink(None)

def fetch_model():
    url = "https://hf-mirror.com/Xenova/bge-small-zh-v1.5/resolve/main/"
    FILES:list[tuple[str,str,int|None]] = [
    ("onnx/model.onnx", "onnx_model.onnx", 94851877),
    ("tokenizer.json", "tokenizer.json", 439125),
    ("config.json", "config.json", 716),
    ("tokenizer_config.json", "tokenizer_config.json", 367),
    ("special_tokens_map.json", "special_tokens_map.json", 125),
    ("vocab.txt", "vocab.txt", 109540),
    ]
    utils.rel2abs_convertor("./models/bge-small-zh-v1.5").mkdir(parents=True,exist_ok=True)
    base = utils.rel2abs_convertor("./models/bge-small-zh-v1.5")
    for index in tqdm.trange(len(FILES)):
        file = FILES[index]
        url_path,dest,size = file
        destination = base.joinpath(dest)
        temp = base.joinpath(f"{dest}.tmp")
        url_full = url + url_path
        got = 0
        last = 0
        req = urllib.request.Request(url_full, headers={"User-Agent": "FeatherSlip-fetch/1.0"})
        with open(temp,"wb") as f,urllib.request.urlopen(req, timeout=60) as r:
            total = int(r.headers.get("Content-Length") or 0)
            total_blocks = -(-total // 1024)
            for _ in tqdm.trange(total_blocks,desc=dest, unit="KiB", leave=False):
                block = r.read(1024)
                if not block:
                    break
                f.write(block)
                got += len(block)
            if total and got != total:
                os.remove(temp)
                print(f"下载不完整: {dest} ({got} / {total})")
                raise
        os.replace(temp,destination)

def command_dispatcher(command:str) -> str:
    """处理以 / 开头的行内命令, 不进 messages。

    返回 consumed -> 已处理, 回到输入符
         exit     -> 退出主循环(不写 dump)
         skip     -> 不算命令, 按普通输入交给模型
    """
    global _RESTARTING
    body = command[1:].strip()
    if not body:
        return "skip"
    parts = body.split(maxsplit=1)
    com = parts[0].lower()
    arg = parts[1].strip() if len(parts) > 1 else ""
    renderer.seal_if_open()

    def say(text:str):
        console.simple_renderer(f" · {text}")
        ui_status.say(text)

    if com in ("help", "h"):
        for name, desc in COMMAND_HELP:
            say(f"{name:<10}{desc}")
        return "consumed"

    if com in ("exit", "quit"):
        if utils.in_chat_mode.is_set():
            msg = chat_mode_exit()
            if msg:
                say(msg)
            return "consumed"
        say("/exit 已执行, 本次不写 dump")
        return "exit"

    if com == "cost":
        count = _count_tokens(messages)
        window, note = _get_context_window()
        if window:
            say(f"上下文 {count} tokens | 窗口 {window} | 占用 {count / window:.1%}")
        else:
            say(f"上下文 {count} tokens | 窗口未知: {note}")
        return "consumed"

    if com == "session":
        say(f"当前会话编号: {memorizer.session}")
        return "consumed"

    if com == "dump":
        path = dump_path()
        try:
            write_dump(messages, path)
            say(f"已写入 {os.path.basename(path)}")
        except Exception as e:
            say(f"写入失败: {e}")
        return "consumed"

    if com == "clear":
        if arg != "--yes":
            say(f"将清空 {len(messages) - 1} 条历史, 确认请用 /clear --yes")
            return "consumed"
        kept = [m for m in messages if m.get("role") == "system"]
        messages.clear()
        messages.extend(kept)
        say(f"已清空, 保留 {len(kept)} 条 system")
        return "consumed"

    if com == "restart":
        path = restart_dump()
        try:
            write_dump(messages, path)
        except Exception as e:
            say(f"写入失败, 取消重启: {e}")
            return "consumed"
        payload = {"fs_path": utils.global_runable(),
                   "dump": path,
                   "cwd": BASE_DIR}
        try:
            res = requests.post(f"{SHELL_WORKER_URL}/restart_fs",
                                json=payload, timeout=15)
        except Exception as e:
            say(f"重启请求失败: {e}")
            say(f"纳洛酮已留在 {os.path.basename(path)}, 可以手动起")
            return "consumed"
        try:
            accepted = res.status_code == 200 and bool(res.json().get("ok"))
        except Exception:
            accepted = False
        if not accepted:
            say(f"重启请求被拒: {res.status_code} {res.text.strip()[:200]}")
            say(f"纳洛酮已留在 {os.path.basename(path)}, 可以手动起")
            return "consumed"
        _RESTARTING = True
        say("备份已生成, FeatherSlip 即将重启")
        return "restart"

    if com == "refill":
        threading.Thread(target=_refill_worker, daemon=True,
                         name="memgraph-refill").start()
        say("开始补打分并重建边, 完成会弹通知(不影响你继续输入)")
        return "consumed"

    if com == "stop":
        was = utils.pause.is_set()
        utils.pause.clear()
        say("打断标志已清除" if was else "当前没有打断标志")
        return "consumed"

    if com == "chat":
        msg = chat_mode_enter(arg)
        if msg:
            say(msg)
        return "consumed"

    if com == "leave":
        msg = chat_mode_exit()
        if msg:
            say(msg)
        return "consumed"

    if com == "fence":
        f = _fence_obj()
        parts2 = arg.split(maxsplit=1)
        act = parts2[0].lower() if parts2 else ""
        if act == "list" or not act:
            for x in f.list_fence():
                say(x)
        elif act == "add" and len(parts2) > 1:
            say(f"已加入围栏: {parts2[1]}" if f.add_fence(parts2[1]) else f"已在围栏内: {parts2[1]}")
        elif act == "remove" and len(parts2) > 1:
            say(f"已移出围栏: {parts2[1]}" if f.remove_fence(parts2[1]) else f"不在围栏内: {parts2[1]}")
        else:
            say("用法: /fence list | /fence add <path> | /fence remove <path>")
        return "consumed"

    say(f"未知命令: /{com} , 试试 /help")
    return "consumed"


def _useless_but_nice_splash():
    _ = \
r'''
______               _    _                  _____  _  _                 _____  _      _____ 
|  ___|             | |  | |                /  ___|| |(_)               /  __ \| |    |_   _|
| |_     ___   __ _ | |_ | |__    ___  _ __ \ `--. | | _  _ __   ______ | /  \/| |      | |  
|  _|   / _ \ / _` || __|| '_ \  / _ \| '__| `--. \| || || '_ \ |______|| |    | |      | |  
| |    |  __/| (_| || |_ | | | ||  __/| |   /\__/ /| || || |_) |        | \__/\| |____ _| |_ 
\_|     \___| \__,_| \__||_| |_| \___||_|   \____/ |_||_|| .__/          \____/\_____/ \___/ 
                                                         | |                                 
                                                         |_|                                                                                                                                                                       
'''
    return _

def _shell_worker_probe(timeout: float = 0.5):
    try:
        res = requests.get(f"{SHELL_WORKER_URL}/check", timeout=timeout)
    except Exception:
        return False, ""
    if res.status_code == 200:
        return True, res.text.strip()
    return False, ""

def _ps_quote(text: str) -> str:
    return "'" + text.replace("'", "''") + "'"

def _wait_shell_worker(timeout: float = 20.0, interval: float = 0.5):
    deadline = time.time() + timeout
    while time.time() < deadline:
        up, level = _shell_worker_probe()
        if up:
            root.info(f"高权限 worker 就绪, 当前权限: {level}")
            return level
        time.sleep(interval)
    root.warning(f"高权限 worker 在 {timeout}s 内未就绪, 可能UAC被拒绝或进程秒退")
    return None

def shell_worker_handler() -> str:
    up, level = _shell_worker_probe()
    if up:
        root.info(f"shell_worker 已在运行({level}), 复用现有实例")
        return f"reuse: {level}"

    base = str(utils.rel2abs_convertor(""))
    script = str(utils.internal_file_pointer("shell_worker.py")[1])
    if not os.path.exists(script):
        root.error("shell_worker.py 不存在, 无法拉起高权限 worker")
        return "missing shell_worker.py"

    venv_python = os.path.join(base, "FSEnv", "Scripts", "python.exe")
    interpreter = venv_python if os.path.exists(venv_python) else str(utils.rel2abs_convertor("./FSEnv_portable/python.exe"))

    script_ps = (
        f"$exe = {_ps_quote(interpreter)}\n"
        f"$spt = {_ps_quote(script)}\n"
        f"$wd = {_ps_quote(base)}\n"
        "$arg = '-u \"' + $spt + '\"'\n"
        "Start-Process -FilePath $exe -ArgumentList $arg -WorkingDirectory $wd -Verb RunAs -WindowStyle Hidden\n"
    )
    encoded = base64.b64encode(script_ps.encode("utf-16-le")).decode("ascii")
    try:
        subprocess.Popen(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-EncodedCommand", encoded],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            stdin=subprocess.DEVNULL,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
    except Exception as e:
        root.exception(f"拉起 shell_worker 失败: {e}")
        return f"spawn failed: {e}"

    root.info("已通过 runas 请求高权限, 等待 shell_worker 就绪")
    threading.Thread(target=_wait_shell_worker, daemon=True).start()
    return "spawned"


def shell_worker_shutdown():
    up, level = _shell_worker_probe()
    if not up:
        root.info("shell_worker 未在运行, 无需关闭")
        return "not running"
    try:
        res = requests.get(f"{SHELL_WORKER_URL}/kill", timeout=2.0)
    except Exception as e:
        root.exception(f"请求 shell_worker 退出失败: {e}")
        return f"kill failed: {e}"
    root.info(f"已请求 shell_worker 退出({level}), 返回 {res.status_code}, 它将在3s后自行结束")
    return f"kill sent: {level}"

def alter_switch() -> str:
    """没有 default 时选一次 alter, 写进 metadata 后返回 id; 失败返回空串。
    """
    keys = list(alt_switch.readed_alters)
    if not keys:
        print("alter switch | alter_storage 里没有可用的角色卡")
        return ""

    print("alter switch | 人格选择")
    for i, line in enumerate(alt_switch.get_alters()):
        print(f"[{i}]{line}")

    try:
        num = int(input("请选择序号: \n>").strip())
        print("\n")
    except ValueError:
        print("非正常输入")
        return ""

    if not 0 <= num < len(keys):
        print(f"序号越界: {num}, 只有 0~{len(keys) - 1}")
        return ""

    name = keys[num]
    utils.set_default(name)
    print(f"已选择 {name}, 下次启动生效")
    return name


def _launch_fc_client():
    try:
        if getattr(sys, "frozen", False):
            cmd = [sys.executable, "--fc-client"]
        else:
            cmd = [sys.executable, os.path.join(BASE_DIR, "FeatherChat", "client.py")]
        subprocess.Popen(cmd, cwd=BASE_DIR,
                         creationflags=getattr(subprocess, "CREATE_NEW_CONSOLE", 0))
        root.info("head模式: 已拉起 FeatherChat 客户端 (新窗口)")
        return True
    except Exception as e:
        root.exception(f"head模式: 拉起 FeatherChat 客户端失败: {e}")
        return False


def main():
    global messages, pending, pos_data
    install_sigint_hook()
    praser = argparse.ArgumentParser(description="FeatherSlip CLI - Experimental RP Agent - v1.3.0")
    praser.add_argument("--Naloxone",action="store",help="要给这只Agent注射的纳洛酮路径")
    praser.add_argument("--Naloxone_legency",action="store",help="旧版本纳洛酮解析器, 适用于解析失败时使用")
    praser.add_argument("--session",type=int,default=None,help="指定本次会话编号(默认新开一轮时当日自增, 纳洛酮恢复时沿用上一轮)")
    praser.add_argument("--debug",action="store_true",help="启用调试模式")
    praser.add_argument("--alter_clean",action="store_true",default=None,help="传入后重置默认人格(需重新选择)")
    args = praser.parse_args()
    if args.alter_clean:
        memorizer.metadata = utils.set_default("")
        print("已清理")
        return
    root.info(_useless_but_nice_splash())
    root.info("FeatherSlip CLI - Log")
    if args.session is not None:
        memorizer.session = args.session
    elif args.Naloxone or args.Naloxone_legency:
        memorizer.session = memory.resume_session()
        root.info(f"===== session {memorizer.session} ===== 纳洛酮恢复, 沿用上一轮编号")
    else:
        memorizer.session = memory.allocate_session()
        root.info(f"===== session {memorizer.session} ===== 新会话, 当日分配")
    if args.debug:
        root.setLevel(logging.DEBUG)
    else:
        root.setLevel(logging.INFO)
    if args.Naloxone:
        messages = []
        if os.path.exists(args.Naloxone):
            with open(args.Naloxone,"r",encoding="utf-8") as f:
                data = f.read()
            for line in json.loads(base64.b64decode(data).decode("utf-8")):
                messages.append(line)
        messages.append({"role":"user","content":"[Content Restore]*上下文已从dump文件恢复*"})
    elif args.Naloxone_legency:
        messages = []
        if os.path.exists(args.Naloxone_legency):
            with open(args.Naloxone_legency,"r",encoding="utf-8") as f:
                data = f.read()
            for line in ast.literal_eval(base64.b64decode(data).decode("utf-8")):
                messages.append(line)
        messages.append({"role":"user","content":"[Content Restore]*上下文已从dump文件恢复*"})
    memory.set_graph_notifier(lambda: toaster.template("graph_incomplete"))
    plugin.load_all(notify=toaster.toast)
    root.debug(f"当前总tool数: {len(tool_defs.TOOLS) + len(plugin.registry.schemas)}")
    os.system("cls")
    if not memgraph._has_model(str(utils.global_path_root())):
        print(_useless_but_nice_splash())
        print(f"FeatherSlip CLI \n\nExperimental Harness \n\n{"═" * renderer.CON_LINE_LEN}\n")
        print("将开始下载图记忆模型...")
        root.info("图记忆用模型缺失, 正在下载...")
        fetch_model()
        root.info("图记忆模型下载完成")
        os.system("cls")
    print(_useless_but_nice_splash())
    print(f"FeatherSlip CLI \n\nExperimental Harness \n\n{"═" * renderer.CON_LINE_LEN}\n")
    default = memorizer.metadata.get("default")
    if not default:
        alter_switch()
        return
    active_send.configure(default)
    ui_status.update(session=memorizer.session, model=con_core["model"], id=default)
    server_instance = server.server_upline()
    _t1 = datetime.datetime.now().second
    while not server_instance.started or _t1 + 5 < datetime.datetime.now().second:
        time.sleep(0.1)
    if server_instance.started:
        root.info("FeatherChat服务器已确认上线") 
    else:
        root.error("FeatherChat服务器未上线, Chat模式将不可用")
    if _opt_flag("mcp_http"):
        try:
            from FeatherChat import mcp_http
            mcp_http.server_upline()
            root.info(f"MCP HTTP 服务器已上线 http://{mcp_http.HOST}:{mcp_http.PORT}/mcp")
        except Exception as e:
            root.exception(f"MCP HTTP 服务器启动失败: {type(e).__name__}: {e}")
    try:
        ui_status.server_upline()
        root.info(f"UI 状态接口已上线 http://{ui_status.HOST}:{ui_status.PORT}/status")
    except Exception as e:
        root.exception(f"UI 状态接口启动失败: {type(e).__name__}: {e}")
    if utils.head_mode.is_set():
        if active_send.start_chatroom_watcher() is None:
            root.error("head模式: FeatherChat watcher 未启动, 本次不会有任何输入")
        if not _launch_ui():
            _launch_fc_client()
    shell_worker_handler()
    proc_thread = threading.Thread(target=process,daemon=True)
    proc_thread.start()
    bpwp = threading.Thread(target=backend_powershell_worker,daemon=True)
    bpwp.start()
    bhsw = threading.Thread(target=backend_high_shell_worker,daemon=True)
    bhsw.start()
    bpp = threading.Thread(target=backend_pause,daemon=True)
    bpp.start()
    active_invoke = threading.Thread(target=active_send.main,daemon=True)
    active_invoke.start()
    _engram_schedule_review()
    utils.backend_ready.set()
    toaster.template("startup")
    try:
        while True:
            if utils.backend_ready.is_set():
                if utils.head_mode.is_set():
                    dat = utils.headless_input()
                else:
                    dat = utils.customized_input("[chat]> " if utils.in_chat_mode.is_set() else ">")
                utils.backend_ready.clear()
                if dat == "":
                    root.debug(f"full messages: {str(messages)}")
                    root.info("已退出")
                    break
                if utils.in_chat_mode.is_set() and utils.input_source == "user" and not dat.startswith("/"):
                    # 聊天模式: 用户敲的行是聊天消息, 不进模型上下文
                    _chat_send_line(dat)
                    utils.backend_ready.set()
                    continue
                if dat.startswith("/"):
                    verdict = command_dispatcher(dat)
                    if utils.input_source == "ui":
                        ui_status.finish_command(verdict)
                    if verdict == "exit":
                        root.debug(f"full messages: {str(messages)}")
                        root.info("已通过 /exit 退出")
                        break
                    if verdict == "restart":
                        root.debug(f"full messages: {str(messages)}")
                        root.info("已通过 /restart 重启, worker 会拉起新实例")
                        break
                    if verdict == "consumed":
                        utils.backend_ready.set()
                        continue
                _bmsgs = active_send.take_chatroom_broadcasts()
                if _bmsgs:
                    _blines = []
                    for _bm in _bmsgs:
                        _bbody = (_bm.get("body") or "").replace("\r", " ").replace("\n", " ")
                        if len(_bbody) > 260:
                            _bbody = _bbody[:260] + " …（已截断，全文用 chat_history 取）"
                        _blines.append("[FeatherChat 群发] {}: {}".format(_bm.get("sender", "?"), _bbody))
                    messages.append({"role": "user", "content": "\n".join(_blines)})
                messages.append(user_decorator({"role": "user", "content": dat}))
                if utils.input_source == "active_send" and _ENGRAM_REVIEW["prompt"]:
                    messages.append({"role": "user", "content": _ENGRAM_REVIEW["prompt"]})
                    _ENGRAM_REVIEW["prompt"] = ""
                    _engram_mark_review()
                    root.info("印迹复查提示已注入")
                if utils.input_source == "user" and utils.ablation_enabled("timeline") and utils.ablation_enabled("graph"):
                    try:
                        judge.maybe_spawn(c, con_core["model"], dat, messages, _graph_dir(), root)
                    except Exception:
                        root.exception("记忆判官启动失败")
                for _note in judge.take_notifications():
                    messages.append({"role": "user", "content": _note})
                    root.info(f"记忆修订通知注入: {_note[:120]}")
                if utils.input_source == "active_send":
                    root.info(f"主动唤醒输入 {len(dat)} 字符, 上下文 {len(messages)} 条")
                else:
                    root.info(f"用户输入 {len(dat)} 字符, 上下文 {len(messages)} 条")
                renderer.reset()
            try:
                utils.backend_run.set()
                pending = utils.output_pipe.get()
            except openai.APIConnectionError:
                print("\n--------\n 网络异常 \n--------\n")
                root.debug(f"full messages: {str(messages)}")
                continue
            except Exception as e:
                print(f"\n--------\n {e} \n--------\n")
                root.debug(f"full messages: {str(messages)}")

            result = False
            deferred = []
            for idx, collect in enumerate(pending):
                root.debug(f"collect: {collect}")
                if idx > 0:
                    messages.append({"role": "tool", "tool_call_id": collect["id"], "content": "因串行执行限制, 本次未执行(一轮只允许一个工具调用), 需要请在下一轮单独调用"})
                    continue
                if utils.pause.is_set():
                    for rest in pending[idx:]:
                        messages.append({"role": "tool", "tool_call_id": rest["id"], "content": "工具执行异常: 用户终止后端运行"})
                    deferred.append({"role": "user", "content": "[Notification]: 用户已请求停止tool calling循环, 请立即终止当前工作"})
                    utils.pause.clear()
                    break
                start = len(messages)
                try:
                    renderer.tool_begin(collect["name"] or "tool")
                    ui_status.tool_begin(collect["name"])
                    toaster.template("tool_call",collect["name"])
                    messages,pos_data = dispatcher(collect,messages,pos_data)
                    renderer.tool_end(True)
                    ui_status.tool_end(collect["name"])
                    toaster.template("tool_call_finish",collect["name"])
                    root.info(f"工具 {collect['name']} 完成, 上下文 {len(messages)} 条")
                except InterruptedError:
                    renderer.tool_end(True)
                    raise
                except Exception as e:
                    renderer.tool_end(True)
                    root.exception(f"调度 {collect['name']} 失败: {e}")
                    messages.append({"role": "tool", "tool_call_id": collect["id"], "content": f"工具执行异常: {e}"})
                finally:
                    _defer_non_tool(messages, start, deferred)
            if deferred:
                messages.extend(deferred)

            if result or not pending:
                utils.backend_ready.set()
                toaster.template("finish")
            if pending:
                renderer.print()
            else:
                renderer.flush()
            context_manage(messages)
    except InterruptedError:
        root.info("Agent主动退出")
    except BaseException as e:
        root.critical(f"主循环被 {type(e).__name__} 打断: {e}")
        try:
            if messages:
                path = write_dump(messages, dump_path("crash_"))
                root.info(f"崩溃落盘: {os.path.basename(path)}")
        except BaseException:
            root.exception("崩溃落盘失败")
        raise
    finally:
        if _RESTARTING:
            root.info("重启中, 不关闭 shell_worker(由它负责拉起新实例)")
        else:
            shell_worker_shutdown()
        root.info("FeatherSlip已退出")

if __name__ == "__main__":
    main()
