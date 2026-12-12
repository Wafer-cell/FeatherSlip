import datetime
import pathlib
import time

import cv2
import cv2_enumerate_cameras

import notebook


ALLOWED_SUFFIX = {".png", ".jpg", ".jpeg", ".webp", ".bmp"}
_ENCODE_EXT = {".png": ".png", ".jpg": ".jpg", ".jpeg": ".jpg",
               ".webp": ".webp", ".bmp": ".bmp"}

_BAD_NAME_CHARS = '\\/:*?"<>|\x00'

# 摄像头预热: 打开后前几次 read 多半返回 False, 等一会儿再读。
_READ_TRIES = 20
_READ_INTERVAL = 0.05


def album_dir() -> pathlib.Path:
    """当天的相册目录, 不存在就建。日期现算: 进程会跨午夜跑。"""
    p = notebook.root() / notebook.ALBUM / datetime.date.today().isoformat()
    p.mkdir(parents=True, exist_ok=True)
    return p


def _target_path(name) -> pathlib.Path:
    """校验 name 并落到当天相册目录, 不合法抛 ValueError。

    不校验的话 name 会原样拼进路径: None 写出一个叫 "None" 的文件,
    "../../x.png" 写到 album 外面。
    """
    if not isinstance(name, str) or not name.strip():
        raise ValueError("name 不能为空")
    safe = name.strip()
    if ".." in safe:
        raise ValueError(f"name 不允许包含 '..': {name!r}")
    bad = [ch for ch in safe if ch in _BAD_NAME_CHARS]
    if bad:
        raise ValueError(f"name 含非法字符: {''.join(sorted(set(bad)))!r} ({name!r})")
    if safe in (".", ".."):
        raise ValueError(f"name 非法: {name!r}")
    suffix = pathlib.Path(safe).suffix.lower()
    if suffix not in ALLOWED_SUFFIX:
        raise ValueError(f"name 后缀必须是 {sorted(ALLOWED_SUFFIX)} 之一, 实际 {name!r}")

    day_dir = album_dir()
    target = day_dir / safe
    if day_dir.resolve() not in target.resolve().parents:
        raise ValueError(f"name 越界: {name!r}")
    return target


def _write_image(path: pathlib.Path, img) -> tuple[bool, str]:
    """不用 cv2.imwrite: 它走窄字符 fopen, 按 ANSI 代码页解释路径,
    中文名返回 False 且不抛异常。imencode + ndarray.tofile 走宽字符 API。
    """
    ext = _ENCODE_EXT.get(path.suffix.lower())
    if ext is None:
        return (False, f"不支持的图片格式: {path.suffix}")
    ok, buf = cv2.imencode(ext, img)
    if not ok:
        return (False, f"{path.name} 编码失败(图像矩阵异常?)")
    try:
        buf.tofile(str(path))
    except Exception as e:
        return (False, f"{path.name} 写入失败: {e}")
    if not path.is_file():
        return (False, f"{path.name} 写入后找不到文件(路径可能被解释成目录)")
    return (True, f"{path.name} 已存入相册 {path.parent.name}/")


def save_local(path: str | pathlib.Path, name: str) -> tuple[bool, str]:
    """把本地已有的图片复制进相册。"""
    src = pathlib.Path(path)
    if not src.exists():
        return (False, f"{path} 不存在")
    if not src.is_file():
        return (False, f"{path} 不是文件")
    try:
        target = _target_path(name)
    except ValueError as e:
        return (False, str(e))
    try:
        data = src.read_bytes()
    except Exception as e:
        return (False, f"读取 {path} 失败: {e}")
    try:
        target.write_bytes(data)
    except Exception as e:
        return (False, f"写入失败: {e}")
    if not target.is_file():
        return (False, f"{name} 写入后找不到文件")
    return (True, f"{name} 已存入相册 {target.parent.name}/ ({target.stat().st_size} 字节)")


def get_cameras() -> list:
    try:
        infos = list(cv2_enumerate_cameras.enumerate_cameras())
    except Exception as e:
        return [f"枚举摄像头失败({type(e).__name__}): {e}"]
    if not infos:
        return ["没有找到可用摄像头"]
    return [f"索引: {c.index}, 名称: {c.name}, 后端: {c.backend}" for c in infos]


def save_camera(index, backend, name: str) -> tuple[bool, str]:
    """先校验名称再开设备。cap 必须 release: DShow 设备在 Windows 上是独占的。"""
    try:
        idx = int(index)
        bkd = int(backend)
    except (TypeError, ValueError):
        return (False, f"index/backend 必须是整数, 收到 {index!r} / {backend!r}")
    try:
        target = _target_path(name)
    except ValueError as e:
        return (False, str(e))

    cap = cv2.VideoCapture(idx, bkd)
    try:
        if not cap.isOpened():
            return (False, f"无法打开摄像头(也许没连上?)索引: {idx} 后端: {bkd}")
        # 摄像头刚上电时前几次 read 往往拿不到帧(MSMF 报 OnReadSample 失败),
        # 这是设备还在预热, 不是坏了。等一会儿多读几次, 取第一次成功的。
        img = None
        for _ in range(_READ_TRIES):
            ret, frame = cap.read()
            if ret and frame is not None:
                img = frame
                break
            time.sleep(_READ_INTERVAL)
        if img is None:
            return (False, f"摄像头已打开但 {_READ_TRIES} 次都没读到帧, 索引: {idx}")
        return _write_image(target, img)
    finally:
        cap.release()
