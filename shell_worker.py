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
worker = flask.Flask(__name__)
TOKEN_QUERY = 0x0008
TokenIntegrityLevel = 25
ERROR_INSUFFICIENT_BUFFER = 122
SECURITY_MANDATORY_LOW_RID = 0x1000
SECURITY_MANDATORY_MEDIUM_RID = 0x2000
SECURITY_MANDATORY_HIGH_RID = 0x3000
SECURITY_MANDATORY_SYSTEM_RID = 0x4000
restart_request = False
fs_path = []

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

@worker.route("/restart_fs", methods=["POST"])
def restart_fs():
    global restart_request,fs_path
    restart_request = True
    input_data = flask.request.args.get("fs_path")
    if input_data is None:
        return _reply(400,"","illegal arg")
    fs_path = ast.literal_eval(input_data)
    return _reply(200,"request accept","")

def _killer():
    time.sleep(3)
    ws.shutdown()

@worker.route("/kill")
def killer():
    thread = threading.Thread(target=_killer,daemon=True)
    thread.start()
    return "closed"

if __name__ == "__main__":
    ws = wserve.make_server(host="127.0.0.1",port=10721,app=worker)
    log.debug("shell worker实例建立")
    ws.serve_forever()
    if restart_request:
        log.info("shell worker已退出")
        cmd = ["powershell.exe"]
        cmd.extend(fs_path)
        cmd.extend(["--Naloxone",str(pathlib.Path(fs_path[0]).parent.joinpath("./Naloxone_restart.drug"))])
        subprocess.Popen(cmd,shell=True)
    