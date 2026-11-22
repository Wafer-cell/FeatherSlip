import flask
import werkzeug.serving as wserve
import ctypes
import ctypes.wintypes as wt
import subprocess
import logging
import os
import time 
import threading
import pathlib
import ast

log = logging.getLogger("high worker")

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
LOG_DIR = os.path.join(BASE_DIR, "logs")


def _setup_logging():
    """worker 是 RunAs + Hidden 起的, 自带控制台看不见, 日志只能落文件。"""
    os.makedirs(LOG_DIR, exist_ok=True)
    root = logging.getLogger()
    if not root.handlers:
        handler = logging.FileHandler(os.path.join(LOG_DIR, "shell_worker.log"),
                                      encoding="utf-8", mode="a")
        handler.setFormatter(logging.Formatter(
            "%(asctime)s - %(name)s - %(levelname)s - %(message)s",
            datefmt="%m-%d %H:%M:%S"))
        root.addHandler(handler)
    root.setLevel(logging.INFO)

worker = flask.Flask(__name__)
TOKEN_QUERY = 0x0008
TokenIntegrityLevel = 25
ERROR_INSUFFICIENT_BUFFER = 122
SECURITY_MANDATORY_LOW_RID = 0x1000
SECURITY_MANDATORY_MEDIUM_RID = 0x2000
SECURITY_MANDATORY_HIGH_RID = 0x3000
SECURITY_MANDATORY_SYSTEM_RID = 0x4000
restart_request = False
fs_path = []          # 已经拼好、校验过的新实例命令行
dump_file = None      # 传给新实例的 --Naloxone
work_dir = None       # 新实例的工作目录

class SID_AND_ATTRIBUTES(ctypes.Structure):
    _fields_ = [
        ("Sid", ctypes.c_void_p),
        ("Attributes", wt.DWORD),
    ]


class TOKEN_MANDATORY_LABEL(ctypes.Structure):
    _fields_ = [
        ("Label", SID_AND_ATTRIBUTES),
    ]


advapi32 = ctypes.WinDLL("advapi32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

kernel32.GetCurrentProcess.restype = wt.HANDLE
kernel32.GetCurrentProcess.argtypes = []

kernel32.CloseHandle.argtypes = [wt.HANDLE]
kernel32.CloseHandle.restype = wt.BOOL

advapi32.OpenProcessToken.argtypes = [
    wt.HANDLE,
    wt.DWORD,
    ctypes.POINTER(wt.HANDLE),
]
advapi32.OpenProcessToken.restype = wt.BOOL

advapi32.GetTokenInformation.argtypes = [
    wt.HANDLE,
    ctypes.c_int,
    ctypes.c_void_p,
    wt.DWORD,
    ctypes.POINTER(wt.DWORD),
]
advapi32.GetTokenInformation.restype = wt.BOOL

advapi32.GetSidSubAuthorityCount.argtypes = [ctypes.c_void_p]
advapi32.GetSidSubAuthorityCount.restype = ctypes.POINTER(ctypes.c_ubyte)

advapi32.GetSidSubAuthority.argtypes = [ctypes.c_void_p, wt.DWORD]
advapi32.GetSidSubAuthority.restype = ctypes.POINTER(wt.DWORD)


def get_integrity_level():
    h_process = kernel32.GetCurrentProcess()
    h_token = wt.HANDLE()
    if not advapi32.OpenProcessToken(h_process, TOKEN_QUERY, ctypes.byref(h_token)):
        raise ctypes.WinError(ctypes.get_last_error())

    try:
        needed = wt.DWORD()
        advapi32.GetTokenInformation(
            h_token, TokenIntegrityLevel, None, 0, ctypes.byref(needed)
        )
        err = ctypes.get_last_error()
        if err != ERROR_INSUFFICIENT_BUFFER:
            raise ctypes.WinError(err)

        buffer = ctypes.create_string_buffer(needed.value)
        if not advapi32.GetTokenInformation(
            h_token,
            TokenIntegrityLevel,
            buffer,
            needed.value,
            ctypes.byref(needed),
        ):
            raise ctypes.WinError(ctypes.get_last_error())

        til = ctypes.cast(buffer, ctypes.POINTER(TOKEN_MANDATORY_LABEL)).contents
        sid = til.Label.Sid

        sub_auth_count_ptr = advapi32.GetSidSubAuthorityCount(sid)
        count = sub_auth_count_ptr.contents.value
        last_index = count - 1
        rid_ptr = advapi32.GetSidSubAuthority(sid, last_index)
        rid = rid_ptr.contents.value

        if rid < SECURITY_MANDATORY_LOW_RID:
            return "Untrusted / 低于 Low"
        elif rid < SECURITY_MANDATORY_MEDIUM_RID:
            return "Low Integrity"
        elif rid < SECURITY_MANDATORY_HIGH_RID:
            return "Medium Integrity"
        elif rid < SECURITY_MANDATORY_SYSTEM_RID:
            return "High Integrity"
        else:
            return "System Integrity"
    finally:
        kernel32.CloseHandle(h_token)


@worker.route("/check", methods=["GET"])
def check_backend():
    return f"当前权限: {get_integrity_level()}"

def _decode(data) -> str:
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


def _reply(code: int, out: str, err: str):
    # respond 字段留给老客户端, 结构化字段给 main 里的 high_shell_run
    return flask.jsonify({
        "ok": code == 0,
        "returncode": code,
        "stdout": out,
        "stderr": err,
        "respond": f"({code}, {out!r}, {err!r})",
    })


@worker.route("/run", methods=["GET", "POST"])
def run():
    if flask.request.method == "POST":
        payload = flask.request.get_json(silent=True) or {}
        command = payload.get("command")
        timeout = payload.get("timeout", 120.0)
    else:
        command = flask.request.args.get("commands")
        timeout = flask.request.args.get("timeout", 120.0)

    try:
        timeout = float(timeout)
    except (TypeError, ValueError):
        timeout = 120.0

    level = get_integrity_level()
    if command is None or not str(command).strip():
        return _reply(-1, "", "illegal command")
    if level != "High Integrity":
        return _reply(-1, "", f"internal fault: IL error({level}), maybe need to restart")

    log.debug(f"高权限worker执行: {command}")
    try:
        result = subprocess.run(["powershell", "-Command", command],
                                capture_output=True, timeout=timeout, shell=True)
        code = result.returncode
        out = _decode(result.stdout)
        err = _decode(result.stderr)
    except subprocess.TimeoutExpired as e:
        code = -1
        out = _decode(e.stdout)
        err = f"命令超过 {timeout}s 未返回, 已被终止"
    except Exception as e:
        code = -1
        out = ""
        err = f"执行异常: {e}"

    log.debug(f"执行输出: ({code}, {out[:500]!r}, {err[:500]!r})")
    return _reply(code, out, err)

def _under(path, base):
    """path 必须在 base 之下。跨盘时 commonpath 会抛 ValueError, 这里统一成中文。"""
    try:
        ok = os.path.commonpath([path, base]) == base
    except ValueError:
        ok = False
    if not ok:
        raise ValueError(f"{path} 不在 {base} 下")

def _build_restart_cmd(raw, dump, cwd):
    """校验并拼出新实例的命令行, 任何不合法直接抛 ValueError。

    之前这里什么都没查就 Popen 一个来自 HTTP 的 list, 而 worker 是 High
    Integrity 的 —— 本机任何进程都能借它执行任意命令。
    """
    if not isinstance(raw, (list, tuple)) or not raw:
        raise ValueError("fs_path 必须是非空 list")
    exe = str(raw[0])
    if not exe.lower().endswith(".exe") or not os.path.isfile(exe):
        raise ValueError(f"fs_path[0] 必须是已存在的 exe, 实际 {exe!r}")
    _under(os.path.abspath(exe), BASE_DIR)

    # 只允许附加本地的脚本/数据文件名: 否则 python.exe -c "..." 就是任意代码执行
    extra = []
    for x in raw[1:]:
        s = str(x)
        if s.startswith("-") or not os.path.isfile(os.path.abspath(s)):
            raise ValueError(f"fs_path 里不允许出现 {s!r}(只接受已存在的本地文件名)")
        _under(os.path.abspath(s), BASE_DIR)
        extra.append(s)

    cmd = [exe] + extra

    if cwd:
        cwd = os.path.abspath(str(cwd))
        if not os.path.isdir(cwd):
            raise ValueError(f"cwd 不是目录: {cwd}")
        _under(cwd, BASE_DIR)
    else:
        cwd = BASE_DIR

    if dump:
        dump = os.path.abspath(str(dump))
        if not os.path.isfile(dump):
            raise ValueError(f"dump 不存在: {dump}")
        _under(dump, BASE_DIR)
        cmd.extend(["--Naloxone", dump])

    return cmd, dump, cwd


@worker.route("/restart_fs", methods=["POST"])
def restart_fs():
    """收下重启请求: 校验参数 -> 记下命令行 -> 起线程把自己关掉。

    关停必须真的调 shutdown(): 只置标志的话 serve_forever() 不会返回,
    __main__ 末尾那句 Popen 永远执行不到, 窗口自然也不会出来。
    """
    global restart_request, fs_path, dump_file, work_dir

    payload = flask.request.get_json(silent=True) or {}
    raw = payload.get("fs_path")
    if raw is None:                     # 兼容老的 ?fs_path=[...] 查询串写法
        raw = flask.request.args.get("fs_path")
        if raw is not None:
            try:
                raw = ast.literal_eval(raw)
            except Exception as e:
                return _reply(400, "", f"illegal arg: fs_path 无法解析({e})"), 400

    try:
        cmd, dump, cwd = _build_restart_cmd(raw, payload.get("dump"), payload.get("cwd"))
    except ValueError as e:
        return _reply(400, "", f"illegal arg: {e}"), 400

    fs_path, dump_file, work_dir = cmd, dump, cwd
    restart_request = True
    log.info("收到重启请求: %s (cwd=%s)", cmd, cwd)
    threading.Thread(target=_killer, args=(1.0,), daemon=True).start()
    return _reply(0, "request accept", ""), 200


def _killer(delay: float = 3.0):
    """延迟一点再关, 让手上这个响应先发出去。"""
    time.sleep(delay)
    try:
        ws.shutdown()
    except Exception:
        log.exception("shutdown 失败")


@worker.route("/kill")
def killer():
    threading.Thread(target=_killer, daemon=True).start()
    return "closed"


if __name__ == "__main__":
    _setup_logging()
    ws = wserve.make_server(host="127.0.0.1", port=10721, app=worker)
    log.info("shell worker 已建立 (pid %d), 权限 %s", os.getpid(), get_integrity_level())
    try:
        ws.serve_forever()
    finally:
        ws.server_close()      # 不关 socket 的话新实例绑不上 10721
    if restart_request:
        log.info("worker 退出, 拉起新实例: %s", fs_path)
        try:
            subprocess.Popen(
                fs_path,
                cwd=work_dir or BASE_DIR,
                shell=False,
                close_fds=True,
                # 父进程的控制台是 Hidden 的, 不新开一个就等于把新实例塞进黑洞
                creationflags=subprocess.CREATE_NEW_CONSOLE,
            )
        except Exception:
            log.exception("拉起新实例失败")
    else:
        log.info("shell worker 已退出")
