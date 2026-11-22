"""FeatherSlip 插件加载器。

插件包约定
----------
plugins/<stem>.zip
    zip 内部必须包含:
        metadata.txt        每行 "key: value", 必填 sha256 / title / version
        plugin.py           插件本体
    可选:
        icon.png
        requirements.txt    pip 导出的格式, 只做检查, 不会自动安装
        payloads/           资源目录

    所有条目都落在同一个顶层目录下时(例如把 ida/ 整个文件夹压进 zip),
    这层目录会被剥掉; 混有根级条目时不做剥离。

metadata.txt 的 sha256 是 **plugin.py 的字节摘要**(64 位小写十六进制),
同时充当这个插件的 identity:

    缓存落盘        plugins/<stem>/plugin.py        (文件名不变, 目录名即插件名)
    模块名          plugin_<sha256 全 64 位>        (保证 sys.modules 里唯一)
    工具名前缀      默认 plugin_<sha 前 8 位>_, 可用 metadata 的 tool_prefix 覆盖;
                    tool_prefix 写成空值即为"不加前缀、工具名原样"

校验在解压之前完成: 直接从 zip 里读出 plugin.py 算哈希, 不符则整个包拒绝加载,
一个字节都不会落到磁盘上。

plugin.py 里必须定义:
    TOOLS     list[dict]   OpenAI function schema, name 写"不含前缀的原名"
    HANDLERS  dict[str, Callable[[dict, list], list]]   key 与 TOOLS 的 name 一一对应

可选:
    PLUGIN_INIT(API)       加载成功后调用一次
    EXPIRE_PREFIXES        dict[str, str], 该插件工具输出过期时用的替换文本,
                           加载时并进 registry.expire_prefixes, 由主程序查表

加载器会把 API 对象挂到模块的全局名 API 上:
    API.stem / API.ident / API.meta / API.log
    API.root        本插件的缓存目录 Path
    API.payloads    == API.root / "payloads"

缓存命中判断只看 plugins/<stem>/plugin.py 的字节哈希: 只改了 payloads/ 或
metadata.txt 而没有改动 plugin.py 的包, 缓存不会重建, 需要手删 plugins/<stem>/,
或者动一下 plugin.py 让哈希变化。
"""

import os
import re
import sys
import json
import shutil
import zipfile
import hashlib
import logging
import importlib.util
import importlib.metadata as md
from pathlib import Path

from packaging.requirements import Requirement

import utils

log = logging.getLogger("plugin")

HEX64 = re.compile(r"^[0-9a-f]{64}$")
SKIP_PREFIX = ("__MACOSX/", ".")

PLUGIN_DIRNAME = "plugins"


class PluginError(Exception):
    """插件包结构 / 校验失败。"""


class Plugin:
    __slots__ = ("stem", "ident", "meta", "root", "module", "schemas", "handlers")

    def __init__(self, stem: str, ident: str, meta: dict, root: Path):
        self.stem = stem
        self.ident = ident
        self.meta = meta
        self.root = root
        self.module = None
        self.schemas = []
        self.handlers = {}

    @property
    def prefix(self) -> str:
        """工具名前缀。metadata 里写了 tool_prefix 就用它(允许为空), 否则用 plugin_<sha8>_。"""
        if "tool_prefix" in self.meta:
            return self.meta["tool_prefix"]
        return f"plugin_{self.ident[:8]}_"

    def __repr__(self):
        return f"<Plugin {self.stem} {self.ident[:8]} tools={len(self.schemas)}>"


class API:
    """注入给 plugin.py 的运行时对象。"""

    __slots__ = ("stem", "ident", "root", "meta", "log")

    def __init__(self, plugin: Plugin):
        self.stem = plugin.stem
        self.ident = plugin.ident
        self.root = plugin.root
        self.meta = plugin.meta
        self.log = logging.getLogger(f"plugin.{plugin.stem}")

    @property
    def payloads(self) -> Path:
        return self.root / "payloads"


class Registry:
    def __init__(self):
        self.plugins = {}
        self.schemas = []
        self.handlers = {}
        self.expire_prefixes = {}

    def reset(self):
        self.plugins.clear()
        self.schemas.clear()
        self.handlers.clear()
        self.expire_prefixes.clear()

    def expire_replacement(self, content: str):
        """按插件声明的过期前缀找替换文本, 没命中返回 None。"""
        for prefix, replacement in self.expire_prefixes.items():
            if content.startswith(prefix):
                return replacement
        return None

    def has(self, name: str) -> bool:
        return name in self.handlers

    def call(self, collect: dict, messages: list) -> list:
        """按工具名分发到插件 handler。异常一律变成 tool 消息回给模型, 不外抛。"""
        name = collect.get("name", "")
        fn = self.handlers.get(name)
        if fn is None:
            messages.append({"role": "tool", "tool_call_id": collect.get("id"),
                             "content": f"未知工具: {name}"})
            return messages
        try:
            out = fn(collect, messages)
        except Exception as e:
            log.exception("插件工具 %s 执行失败", name)
            messages.append({"role": "tool", "tool_call_id": collect.get("id"),
                             "content": f"插件工具 {name} 执行失败: {type(e).__name__}: {e}"})
            return messages
        return out if isinstance(out, list) else messages


registry = Registry()


# --------------------------------------------------------------------------- 路径

def plugin_root() -> Path:
    root = utils.global_path_root() / PLUGIN_DIRNAME
    root.mkdir(parents=True, exist_ok=True)
    return root


def sniff() -> list:
    """只扫 plugins 顶层的 zip, 不进子目录(避免把解压出来的目录内容算进去)。"""
    return sorted(p for p in plugin_root().iterdir() if p.is_file() and p.suffix.lower() == ".zip")


# --------------------------------------------------------------------------- 包内读取

def _entries(pkg: zipfile.ZipFile) -> list:
    return [n for n in pkg.namelist()
            if not n.endswith("/") and not n.startswith(SKIP_PREFIX)]


def _top_prefix(names: list) -> str:
    """包内统一带一层外层目录时返回 'dir/', 否则返回空串。"""
    tops = {n.split("/", 1)[0] for n in names}
    if len(tops) == 1:
        top = tops.pop()
        if all("/" in n for n in names):
            return top + "/"
    return ""


def _read_entry(pkg: zipfile.ZipFile, names: list, prefix: str, filename: str) -> bytes:
    target = prefix + filename
    if target not in names:
        raise PluginError(f"包内缺少 {filename}")
    return pkg.read(target)


def _parse_meta(raw: bytes) -> dict:
    text = raw.decode("utf-8-sig", errors="replace")
    meta = {}
    for line in text.splitlines():
        s = line.strip()
        if not s or s.startswith("#"):
            continue
        key, sep, value = s.partition(":")
        if not sep:
            raise PluginError(f"metadata.txt 无法解析的行: {line!r}")
        meta[key.strip()] = value.strip()
    return meta


def _validate_meta(meta: dict) -> str:
    ident = meta.get("sha256", "").strip().lower()
    if not HEX64.match(ident):
        raise PluginError("metadata.txt 的 sha256 必须是 64 位小写十六进制")
    for key in ("title", "version"):
        if not meta.get(key):
            raise PluginError(f"metadata.txt 缺少 {key}")
    return ident


def _extract(pkg: zipfile.ZipFile, prefix: str, dest: Path):
    """手动解压: 逐条目做路径穿越检查, 不用 extractall。"""
    base = dest.resolve()
    for name in _entries(pkg):
        rel = name[len(prefix):] if prefix else name
        target = (base / rel).resolve()
        if target != base and base not in target.parents:
            raise PluginError(f"包内非法路径: {name}")
        target.parent.mkdir(parents=True, exist_ok=True)
        with pkg.open(name) as src, open(target, "wb") as dst:
            shutil.copyfileobj(src, dst)


# --------------------------------------------------------------------------- 依赖检查

def _check_requirements(root: Path) -> list:
    """只检查不安装。返回问题列表, 非空即拒绝加载。"""
    req_file = root / "requirements.txt"
    if not req_file.is_file():
        return []
    problems = []
    for line in req_file.read_text(encoding="utf-8", errors="replace").splitlines():
        s = line.strip()
        if not s or s.startswith("#") or s.startswith("-"):
            continue
        try:
            req = Requirement(s)
        except Exception:
            problems.append(f"无法解析依赖行 {s!r}")
            continue
        if req.marker is not None and not req.marker.evaluate():
            continue
        try:
            current = md.version(req.name)
        except md.PackageNotFoundError:
            problems.append(f"本机缺少 {req.name}{req.specifier}")
            continue
        if req.specifier and current not in req.specifier:
            problems.append(f"{req.name} 需要 {req.specifier}, 本机是 {current}")
    return problems


# --------------------------------------------------------------------------- 模块加载

def _load_module(py_file: Path, module_name: str, api: API):
    spec = importlib.util.spec_from_file_location(module_name, py_file)
    if spec is None or spec.loader is None:
        raise PluginError(f"无法为 {py_file.name} 创建模块对象")
    module = importlib.util.module_from_spec(spec)
    module.API = api
    sys.modules[module_name] = module
    try:
        spec.loader.exec_module(module)
    except Exception:
        sys.modules.pop(module_name, None)
        raise
    return module


def _collect_tools(module, plugin: Plugin):
    tools = getattr(module, "TOOLS", None)
    handlers = getattr(module, "HANDLERS", None)
    if tools is None or handlers is None:
        raise PluginError("plugin.py 必须同时定义 TOOLS 和 HANDLERS")
    if not isinstance(tools, list):
        raise PluginError(f"TOOLS 必须是 list, 实际是 {type(tools).__name__}")
    if not isinstance(handlers, dict):
        raise PluginError(f"HANDLERS 必须是 dict, 实际是 {type(handlers).__name__}")

    prefix = plugin.prefix
    declared = []
    for item in tools:
        try:
            name = item["function"]["name"]
        except Exception:
            raise PluginError(f"TOOLS 里有不符合 OpenAI schema 的项: {str(item)[:80]}")
        if not isinstance(name, str) or not name:
            raise PluginError("TOOLS 里存在空名字")
        if name in declared:
            raise PluginError(f"TOOLS 里重复声明了 {name}")
        declared.append(name)

    missing = [n for n in declared if n not in handlers]
    if missing:
        raise PluginError(f"这些工具只有 schema 没有 handler: {missing}")
    extra = [n for n in handlers if n not in declared]
    if extra:
        raise PluginError(f"这些 handler 没有对应 schema(永远不会被调用): {extra}")

    for item in tools:
        clone = json.loads(json.dumps(item))
        clone["function"]["name"] = prefix + item["function"]["name"]
        plugin.schemas.append(clone)
    for name in declared:
        plugin.handlers[prefix + name] = handlers[name]

    exp = getattr(module, "EXPIRE_PREFIXES", None)
    if exp:
        if not isinstance(exp, dict):
            raise PluginError("EXPIRE_PREFIXES 必须是 dict[str, str]")
        return dict(exp)
    return {}


# --------------------------------------------------------------------------- 单个包

def _load_one(zip_path: Path, notify):
    stem = zip_path.stem
    cache = plugin_root() / stem

    with zipfile.ZipFile(zip_path) as pkg:
        names = _entries(pkg)
        if not names:
            raise PluginError("空包")
        prefix = _top_prefix(names)

        meta = _parse_meta(_read_entry(pkg, names, prefix, "metadata.txt"))
        ident = _validate_meta(meta)

        body = _read_entry(pkg, names, prefix, "plugin.py")
        actual = hashlib.sha256(body).hexdigest()
        if actual != ident:
            raise PluginError(f"plugin.py 哈希不符 (清单 {ident[:12]}… / 实际 {actual[:12]}…)")

        target_py = cache / "plugin.py"
        if not (target_py.is_file() and hashlib.sha256(target_py.read_bytes()).hexdigest() == ident):
            if cache.exists():
                shutil.rmtree(cache, ignore_errors=True)
            cache.mkdir(parents=True, exist_ok=True)
            _extract(pkg, prefix, cache)

    # 缓存里 plugin.py 的字节必须与清单哈希一致, 否则当脏缓存重建之前就该发现
    target_py = cache / "plugin.py"
    if not target_py.is_file():
        raise PluginError("解压后缺少 plugin.py")
    if hashlib.sha256(target_py.read_bytes()).hexdigest() != ident:
        raise PluginError("缓存里的 plugin.py 与清单哈希不符")

    problems = _check_requirements(cache)
    if problems:
        raise PluginError("依赖不满足: " + "; ".join(problems))

    plugin = Plugin(stem, ident, meta, cache)
    module_name = f"plugin_{ident}"
    module = _load_module(target_py, module_name, API(plugin))
    plugin.module = module

    try:
        expire = _collect_tools(module, plugin)
    except PluginError:
        sys.modules.pop(module_name, None)
        raise

    hook = getattr(module, "PLUGIN_INIT", None)
    if callable(hook):
        hook(API(plugin))

    clashes = [name for name in plugin.handlers if name in registry.handlers]
    if clashes:
        sys.modules.pop(module_name, None)
        raise PluginError(f"工具名与已加载插件冲突: {clashes}")

    registry.plugins[stem] = plugin
    registry.schemas.extend(plugin.schemas)
    registry.handlers.update(plugin.handlers)
    registry.expire_prefixes.update(expire)
    return plugin


# --------------------------------------------------------------------------- 入口

def load_all(notify=None) -> dict:
    """扫描 plugins/*.zip 并全部加载。

    notify 是一个 (msg, title) 双参数的可调用对象, 用来弹 toast;
    传 None 时只写日志。
    """
    registry.reset()
    report = {"ok": [], "fail": []}
    for zip_path in sniff():
        try:
            plugin = _load_one(zip_path, notify)
        except PluginError as e:
            report["fail"].append((zip_path.name, str(e)))
            log.error("插件 %s 加载失败: %s", zip_path.name, e)
            _notify(notify, f"{zip_path.name}: {e}", "插件加载失败")
        except Exception as e:
            report["fail"].append((zip_path.name, repr(e)))
            log.exception("插件 %s 加载异常", zip_path.name)
            _notify(notify, f"{zip_path.name}: {type(e).__name__}: {e}", "插件加载失败")
            continue
        else:
            report["ok"].append(zip_path.name)
            # 成功不弹 toast(用户只要求失败时提示), 只留日志
            log.info("插件 %s 已加载: %d 个工具 (%s)", zip_path.name, len(plugin.schemas), plugin.ident[:8])
    return report


def _notify(notify, msg: str, title: str):
    if not notify:
        return
    try:
        notify(msg, title)
    except Exception:
        log.debug("toast 发送失败", exc_info=True)
