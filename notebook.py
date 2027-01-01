"""FeatherSlip 的笔记本。

和 engram 的分工
----------------
engram   常驻 system prompt, 每条都会被读到 —— 只放"错了会出事"的东西。
notebook 不常驻, 只有 index 的目录会进上下文 —— 放"可能有用"的杂项。

结构
----
    notebook/
        index.json                    缓存, 可重建, 不是真相
        example/20261122-01.md
        example/20261122-02.md

    单个 md:
        ---
        title: 那天的接口返回了错值
        created: 2026-11-22 14:05
        tags: 示例, 标签
        ---

        正文

规则
----
- 文件名 YYYYMMDD-NN.md, NN 在同一个分类内当日自增。
- 分类目录名就是真相。大小写冲突时归到已存在的那个(写 ida 而 IDA 已存在 -> 用 IDA),
  这样不会长出 IDA / ida / Ida 三个目录。
- 单条笔记上限 16 KB(utf-8 字节, 含 front matter)。超了直接拒绝并让调用方拆分。
- index.json 每次读取时与磁盘比对, 有任何不一致就整份重建。删了也能自己长回来。
"""

import os
import re
import json
import logging
import datetime
import urllib.parse

import utils

log = logging.getLogger("notebook")

MAX_BYTES = 16 * 1024
DIRNAME = "notebook"
INDEX_NAME = "index.json"

# 文档库: notebook/library/<软件>/<slug>__<YYYYMMDD-HHMM>.md
# 不进 index.json, 也不出现在 notebook_index 的分类列表里 —— 外来文档跟手写笔记
# 混在一个倒序列表里, 会把后者整体挤到 limit 之外。
LIBRARY = "library"
LIBRARY_MAX_BYTES = 4 * 1024 * 1024

# 相册: notebook/album/<YYYY-MM-DD>/<图片>, 由 mem_camera 写入。不是笔记分类。
ALBUM = "album"
_SLUG_BAD = re.compile(r"[^0-9A-Za-z\u4e00-\u9fff\-]+")

# Windows 文件名非法字符 + 路径穿越
BAD_CATEGORY = re.compile(r'[\\/:*?"<>|\x00-\x1f]')
NAME_RE = re.compile(r"^(\d{8})-(\d+)\.md$")


def root():
    p = utils.data_root() / DIRNAME
    p.mkdir(parents=True, exist_ok=True)
    return p


def index_path():
    return root() / INDEX_NAME


# --------------------------------------------------------------------------- front matter

def _split_front_matter(text):
    """返回 (meta:dict, body:str)。没有合法 front matter 时 meta 为空字典。"""
    if not text.startswith("---\n") and not text.startswith("---\r\n"):
        return {}, text
    body_start = None
    pos = 0
    lines = text.splitlines(keepends=True)
    if not lines or lines[0].strip() != "---":
        return {}, text
    for i in range(1, len(lines)):
        if lines[i].strip() == "---":
            body_start = i + 1
            break
    if body_start is None:
        return {}, text
    meta = {}
    for line in lines[1:body_start - 1]:
        key, sep, value = line.partition(":")
        if not sep:
            continue
        meta[key.strip().lower()] = value.strip()
    return meta, "".join(lines[body_start:])


def _render_front_matter(title, tags, created):
    tag_text = ", ".join(tags) if tags else ""
    return f"---\ntitle: {title}\ncreated: {created}\ntags: {tag_text}\n---\n\n"


def _parse_tags(raw):
    if not raw:
        return []
    return [t.strip() for t in raw.replace("，", ",").split(",") if t.strip()]


# --------------------------------------------------------------------------- 扫描 / 索引

def _iter_notes():
    base = root()
    for cat_dir in sorted(base.iterdir()):
        if not cat_dir.is_dir():
            continue
        # 保留目录不参与扫描: 它们的子目录里可能混进 md
        if cat_dir.name.lower() in (LIBRARY, ALBUM):
            continue
        for md in sorted(cat_dir.glob("*.md")):
            yield cat_dir.name, md


def _entry_from_file(category, path):
    try:
        raw = path.read_bytes()
        text = raw.decode("utf-8", errors="replace")
    except OSError as e:
        log.warning("读不了 %s: %s", path, e)
        return None
    meta, body = _split_front_matter(text)
    title = meta.get("title") or path.stem
    return {
        "path": f"{category}/{path.name}",
        "category": category,
        "title": title,
        "created": meta.get("created") or "",
        "tags": _parse_tags(meta.get("tags")),
        "size": len(raw),
        "mtime": int(path.stat().st_mtime),
        "summary": _summarize(body),
    }


def _summarize(body, limit=120):
    """从正文首段薅一句摘要, 索引里只看标题经常分不出哪条相关。"""
    for block in re.split(r"\n\s*\n", body.strip()):
        s = " ".join(block.split())
        if not s or s.startswith("#") or s.startswith("```"):
            continue
        s = s.lstrip("#> -*\t")
        if s:
            return s[:limit] + ("…" if len(s) > limit else "")
    return ""


def scan():
    """扫磁盘, 返回 entries 列表。坏文件跳过, 不抛异常。"""
    entries = []
    for category, path in _iter_notes():
        e = _entry_from_file(category, path)
        if e:
            entries.append(e)
    return entries


def _rebuild(reason=""):
    entries = scan()
    payload = {
        "generated": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "count": len(entries),
        "entries": entries,
    }
    tmp = index_path().with_suffix(".json.tmp")
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False, indent=1)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, index_path())
    except OSError as e:
        log.warning("写 index.json 失败(不影响阅读): %s", e)
    if reason:
        log.info("笔记本索引已重建: %s, %d 条", reason, len(entries))
    return entries


def load_index(force_rebuild=False):
    """读 index.json; 与磁盘对不上就重建。index 只是缓存, 丢了无所谓。"""
    if force_rebuild:
        return _rebuild("手动")
    try:
        with open(index_path(), "r", encoding="utf-8") as f:
            data = json.load(f)
        entries = data.get("entries") or []
    except (OSError, ValueError):
        return _rebuild("首次/索引损坏")
    if not isinstance(entries, list):
        return _rebuild("结构不对")

    # 比对: 条数、路径集合、每条的 size+mtime —— 任何一样对不上就整份重建。
    on_disk = {}
    for category, path in _iter_notes():
        try:
            st = path.stat()
        except OSError:
            continue
        on_disk[f"{category}/{path.name}"] = (st.st_size, int(st.st_mtime))
    known = {e.get("path"): (e.get("size"), e.get("mtime")) for e in entries if isinstance(e, dict)}
    if known != on_disk:
        return _rebuild(f"磁盘有 {len(on_disk)} 条, 索引有 {len(known)} 条")
    return entries


def categories():
    """{小写: 实际目录名}。目录名本身就是真相, 不从 index 推。

    library 不算分类: 它是文档库, 有自己的 <软件>/ 一层子目录, 由 library_list 管。
    album 同理: 列进分类会让 notebook_index 多一个空分类, 还能被 notebook_write 塞进 .md。
    """
    out = {}
    for p in root().iterdir():
        if p.is_dir() and p.name.lower() not in (LIBRARY, ALBUM):
            out.setdefault(p.name.lower(), p.name)
    return out


def resolve_category(name):
    cmap = categories()
    low = name.strip().lower()
    if low in cmap:
        return cmap[low]
    return None


def _next_seq(cat_dir, stamp):
    mx = 0
    if cat_dir.is_dir():
        for p in cat_dir.glob(f"{stamp}-*.md"):
            m = NAME_RE.match(p.name)
            if m and m.group(1) == stamp:
                mx = max(mx, int(m.group(2)))
    return mx + 1


# --------------------------------------------------------------------------- 工具

def _ablation_off():
    return not utils.ablation_enabled("notebook")


def tool_index(args):
    if _ablation_off():
        return "消融模式: notebook 已关闭"
    category = (args.get("category") or "").strip()
    keyword = (args.get("keyword") or "").strip().lower()
    limit = int(args.get("limit") or 40)

    entries = load_index()
    if category:
        real = resolve_category(category)
        if real is None:
            cats = sorted(categories().values())
            return f"分类 {category!r} 不存在。现有分类: {cats if cats else '(空)'}"
        entries = [e for e in entries if e["category"] == real]
    if keyword:
        def hit(e):
            blob = (e.get("title", "") + " " + " ".join(e.get("tags") or [])
                    + " " + e.get("summary", "") + " " + e["path"]).lower()
            return keyword in blob
        entries = [e for e in entries if hit(e)]

    if not entries:
        cats = sorted(categories().values())
        return (f"笔记本里没有匹配的条目(共 {len(categories())} 个分类: {cats if cats else '(空)'})。"
                f"要新建就用 notebook_write。")

    entries = sorted(entries, key=lambda e: (e.get("created") or "", e["path"]), reverse=True)
    shown = entries[:limit]
    lines = [f"笔记本索引: 命中 {len(entries)} 条" + (f", 显示最近 {len(shown)} 条" if len(entries) > len(shown) else "")]
    for e in shown:
        tags = ("  #" + " #".join(e["tags"])) if e.get("tags") else ""
        lines.append(f"- [{e['category']}] {e['title']} | {e.get('created') or '?'} | {e['size']}B | {e['path']}{tags}")
        if e.get("summary"):
            lines.append(f"    {e['summary']}")
    return "\n".join(lines)


def tool_read(args):
    if _ablation_off():
        return "消融模式: notebook 已关闭"
    rel = (args.get("path") or "").strip().replace("\\", "/")
    if not rel:
        return "notebook_read 需要 path, 例如 IDA/20261122-01.md"
    # 只允许读 notebook 目录内的 .md
    base = root().resolve()
    target = (base / rel).resolve()
    if base != target and base not in target.parents:
        return f"非法路径: {rel}"
    if target.suffix.lower() != ".md":
        return f"只读 .md: {rel}"
    if not target.is_file():
        return f"文件不存在: {rel}。先用 notebook_index 看看有哪些。"
    try:
        text = target.read_text(encoding="utf-8", errors="replace")
    except OSError as e:
        return f"读取失败: {e}"
    return text


def tool_write(args):
    if _ablation_off():
        return "消融模式: notebook 已关闭"
    title = (args.get("title") or "").strip()
    content = args.get("content") or ""
    category = (args.get("category") or "").strip() or "misc"
    tags = args.get("tags") or []
    if isinstance(tags, str):
        tags = _parse_tags(tags)

    if not title:
        return "notebook_write 需要 title"
    if not content.strip():
        return "notebook_write 需要 content"
    if BAD_CATEGORY.search(category) or category in (".", ".."):
        return f"分类名含非法字符: {category!r}"
    if category.lower() in (LIBRARY, ALBUM):
        return (f"{category} 是保留目录({ALBUM}=相册, 由 mem_camera 写入; {LIBRARY}=文档库, "
                f"由 library_fetch 写入)。手写笔记请换个分类。")
    if "\n" in title or "\r" in title:
        title = " ".join(title.split())

    real_cat = resolve_category(category) or category
    created = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
    stamp = datetime.datetime.now().strftime("%Y%m%d")

    cat_dir = root() / real_cat
    cat_dir.mkdir(parents=True, exist_ok=True)
    seq = _next_seq(cat_dir, stamp)
    fname = f"{stamp}-{seq:02d}.md"
    target = cat_dir / fname

    body = _render_front_matter(title, tags, created) + content.rstrip() + "\n"
    payload = body.encode("utf-8")
    if len(payload) > MAX_BYTES:
        return (f"笔记 {len(payload)} 字节, 超过上限 {MAX_BYTES}。\n"
                f"请拆成几条写(每条一个主题, title 各自独立), 或者把细节压到正文里最要紧的部分。")

    tmp = target.with_suffix(".md.tmp")
    try:
        with open(tmp, "wb") as f:
            f.write(payload)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, target)
    except OSError as e:
        return f"写入失败: {e}"

    load_index(force_rebuild=True)
    ren = f"(分类名已归到已有的 {real_cat})" if real_cat != category else ""
    return (f"已写入 notebook/{real_cat}/{fname} ({len(payload)} 字节){ren}\n"
            f"title: {title} | tags: {', '.join(tags) if tags else '(无)'}")


# --------------------------------------------------------------------------- 文档库

_fetcher = [None]


def set_fetcher(fn):
    """由 main.py 注入抓取能力: fn(url) -> (data|None, err), data 含 title/content。

    注入而不是 import main: main 在模块级 import notebook, 反过来就成了环。
    """
    _fetcher[0] = fn


def library_root():
    p = root() / LIBRARY
    p.mkdir(parents=True, exist_ok=True)
    return p


def _slugify(text, fallback="doc"):
    """文件名用的 slug。保留中文和横线, 其余换成横线; __ 是 slug 与时间戳的分隔符,
    slug 里不可能出现连续下划线, 所以定位旧版本时不会误伤。"""
    s = _SLUG_BAD.sub("-", str(text).strip().lower()).strip("-")
    return s[:60].strip("-") or fallback


def _slug_from_url(url):
    parts = urllib.parse.urlsplit(url)
    path = urllib.parse.unquote(parts.path).rstrip("/")
    tail = path.rsplit("/", 1)[-1] if path else ""
    if "." in tail:
        tail = tail.rsplit(".", 1)[0]
    return _slugify(tail or parts.netloc)


def _clean_title(title, slug):
    """有些文档页的 <title> 就是 API 端点本身, 拿它当标题等于没标题。"""
    t = " ".join(str(title or "").split()).strip(" ¶\u00b6")
    if not t or t.lower().startswith(("http://", "https://")):
        return slug
    return t


def _resolve_software(name):
    """library 下已存在的目录优先(大小写不敏感), 否则用清过非法字符的原名。"""
    want = name.strip()
    if not want:
        raise ValueError("software 不能为空")
    if BAD_CATEGORY.search(want) or want in (".", ".."):
        raise ValueError(f"软件名含非法字符: {name!r}")
    for d in library_root().iterdir():
        if d.is_dir() and d.name.lower() == want.lower():
            return d.name
    return want


def _atomic_write(path, payload):
    tmp = path.with_name(path.name + ".tmp")
    with open(tmp, "wb") as f:
        f.write(payload)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


def library_save(software, slug, url, title, content):
    """落盘一篇文档。同一 slug 的旧版本被替换(文件名带时间戳, 不替换会越攒越多)。

    返回 (path, size, replaced)。先写新的再删旧的: 中途失败最多多留一份, 不会丢。
    """
    cat = _resolve_software(software)
    sw_dir = library_root() / cat
    sw_dir.mkdir(parents=True, exist_ok=True)

    now = datetime.datetime.now()
    head = (
        "---\n"
        f"title: {' '.join((title or slug).split())}\n"
        f"created: {now.strftime('%Y-%m-%d %H:%M')}\n"
        f"source: {url}\n"
        "---\n\n"
    )
    payload = (head + content.rstrip() + "\n").encode("utf-8")
    if len(payload) > LIBRARY_MAX_BYTES:
        raise ValueError(f"文档 {len(payload)} 字节, 超过单篇上限 {LIBRARY_MAX_BYTES}")

    old = [f for f in sw_dir.glob(f"{slug}__*.md")]
    target = sw_dir / f"{slug}__{now.strftime('%Y%m%d-%H%M')}.md"
    _atomic_write(target, payload)
    replaced = 0
    for f in old:
        if f == target:
            continue
        try:
            f.unlink()
            replaced += 1
        except OSError:
            pass
    return target, len(payload), replaced


def _library_notes(software=None):
    base = library_root()
    want = software.strip().lower() if software else None
    out = []
    for sw_dir in sorted(base.iterdir()):
        if not sw_dir.is_dir():
            continue
        if want and sw_dir.name.lower() != want:
            continue
        for md in sorted(sw_dir.glob("*.md")):
            try:
                raw = md.read_bytes()
                st = md.stat()
            except OSError:
                continue
            meta, _body = _split_front_matter(raw.decode("utf-8", errors="replace"))
            out.append({
                "software": sw_dir.name,
                "path": f"{LIBRARY}/{sw_dir.name}/{md.name}",
                "title": meta.get("title") or md.stem,
                "created": meta.get("created") or "",
                "source": meta.get("source") or "",
                "size": len(raw),
                "mtime": int(st.st_mtime),
            })
    return out


def tool_library_list(args):
    if _ablation_off():
        return "消融模式: notebook 已关闭"
    software = (args.get("software") or "").strip()
    keyword = (args.get("keyword") or "").strip().lower()
    try:
        limit = int(args.get("limit") or 60)
    except (TypeError, ValueError):
        limit = 60

    notes = _library_notes(software or None)
    if keyword:
        notes = [e for e in notes
                 if keyword in (e["title"] + " " + e["source"] + " " + e["path"]).lower()]

    if not software:
        agg = {}
        for e in notes:
            a = agg.setdefault(e["software"], {"n": 0, "last": ""})
            a["n"] += 1
            a["last"] = max(a["last"], e["created"])
        if not agg:
            return "library 还是空的。用 library_fetch(url, software) 抓一份文档进来。"
        lines = [f"library: {len(agg)} 个软件, {len(notes)} 篇文档"]
        for name in sorted(agg):
            lines.append(f"- {name}  {agg[name]['n']} 篇, 最近 {agg[name]['last'] or '?'}")
        lines.append("要看某个软件下的文档, 再调一次并带上 software。")
        return "\n".join(lines)

    if not notes:
        dirs = sorted(d.name for d in library_root().iterdir() if d.is_dir())
        return f"{software!r} 下没有匹配的文档。library 里现有: {dirs if dirs else '(空)'}"

    notes.sort(key=lambda e: (e["created"], e["path"]), reverse=True)
    shown = notes[:limit]
    lines = [f"[{notes[0]['software']}] 命中 {len(notes)} 篇"
             + (f", 显示最近 {len(shown)} 篇" if len(notes) > len(shown) else "")]
    for e in shown:
        lines.append(f"- {e['title']} | {e['created'] or '?'} | {e['size']}B | {e['path']}")
        if e["source"]:
            lines.append(f"    {e['source']}")
    return "\n".join(lines)


def tool_library_fetch(args):
    if _ablation_off():
        return "消融模式: notebook 已关闭"
    url = (args.get("url") or "").strip()
    software = (args.get("software") or "").strip()
    name = (args.get("name") or "").strip()

    if not url:
        return "library_fetch 需要 url"
    if not software:
        return "library_fetch 需要 software(这份文档属于哪个软件, 例如 python / numpy)。留空会让文档散掉。"
    if len(url) > 8192:
        return f"url 太长({len(url)} 字符), 接口上限 8192"
    parts = urllib.parse.urlsplit(url)
    if parts.scheme.lower() not in ("http", "https") or not parts.netloc:
        return f"url 必须是带 host 的 http/https 地址: {url!r}"
    if _fetcher[0] is None:
        return "抓取能力未注入(set_fetcher 没被调用), 这是接线问题, 不是参数问题"
    try:
        _resolve_software(software)      # 先校验目录名, 免得抓完一整篇才发现软件名非法
    except ValueError as e:
        return str(e)

    try:
        data, err = _fetcher[0](url)
    except Exception as e:
        return f"抓取异常({type(e).__name__}): {e}"
    if data is None:
        return f"抓取失败: {err}"
    if not isinstance(data, dict):
        return f"抓取 {url} 返回了意外结构: {str(data)[:200]}"

    content = data.get("content") or ""
    if not content.strip():
        return f"抓取 {url} 成功, 但正文为空(可能是纯图页面或需要登录)"

    slug = _slugify(name, "") if name else _slug_from_url(url)
    title = _clean_title(data.get("title"), slug)
    try:
        path, size, replaced = library_save(software, slug, url, title, content)
    except ValueError as e:
        return str(e)
    except OSError as e:
        return f"写入失败: {e}"

    rel = path.relative_to(root()).as_posix()
    extra = f", 替换了 {replaced} 份旧版本" if replaced else ""
    return (f"已保存 notebook/{rel}\n"
            f"title: {title or '(无)'} | {size} 字节 | software: {path.parent.name}{extra}")


HANDLERS = {
    "notebook_index": tool_index,
    "notebook_read": tool_read,
    "notebook_write": tool_write,
    "library_list": tool_library_list,
    "library_fetch": tool_library_fetch,
}
