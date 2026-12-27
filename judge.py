import io
import os
import re
import json
import time
import threading

import memory as _memory


REVISION_NAME = "revisions.json"
COOLDOWN = 15.0

_CORRECT = re.compile(r"(不对|错了|不是这样|不是这|搞错|记错|有误|说错|不是啦|并不是|没这回事)")
_ADDR = re.compile(r"\d{4}-\d{2}-\d{2}\|\d+\|\d+")

STATE_TEXT = {"contested": "存疑", "falsified": "已证伪"}

_LOCK = threading.Lock()
_BUSY = [False]
_LAST = [0.0]
_PENDING = []

SYS1 = (
    "你是 FeatherSlip 的记忆判官。你会看到两部分：最近对话、若干条已归档的记忆（含原文片段）。"
    "请判断：用户最后一次发言，是不是在纠正或否认其中某一条记忆里「我」说过或记错的内容？"
    "注意：追问、闲聊、改主意都不算；必须是用户明确指出某个说法错了，或者给出了与之冲突的事实。"
    "只输出 true 或 false 这两个小写英文单词之一，不要输出任何其它内容。"
)

SYS2 = (
    "你是 FeatherSlip 的记忆判官。已确认用户这次是在纠正某条已归档记忆。"
    "请给出修订内容，输出一个 JSON 对象："
    "{\"addr\": 被纠正的那一条(必须是候选里给出的 addr), "
    "\"title\": 修正后的标题(不超过 40 字), "
    "\"sum\": 修正后的摘要(第一人称, 不超过 200 字), "
    "\"reason\": 一句话说明为什么改}。"
    "只输出 JSON，不要输出任何其它内容。"
)


def _load_memory():
    try:
        with io.open(_memory.MEMORY_PATH, encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def resolve(addr):
    parts = str(addr or "").split("|")
    if len(parts) != 3:
        return None
    date, s, i = parts[0], parts[1], parts[2]
    try:
        sess, idx = int(s), int(i)
    except ValueError:
        return None
    evs = _load_memory().get(date)
    if not isinstance(evs, list) or not (0 <= idx < len(evs)):
        return None
    ev = evs[idx]
    if not isinstance(ev, dict):
        return None
    raw = []
    try:
        path = _memory._raw_path(date, sess)
        with io.open(path, encoding="utf-8") as f:
            pool = json.load(f)
        if isinstance(pool, list):
            for r in ev.get("raw_ref") or []:
                if isinstance(r, int) and 0 <= r < len(pool):
                    seg = pool[r]
                    if isinstance(seg, dict):
                        raw.append((str(seg.get("role") or "?"), str(seg.get("content") or "")))
    except Exception:
        pass
    return {"addr": addr, "title": str(ev.get("title") or ""),
            "sum": str(ev.get("sum") or ""), "raw": raw}


def find_addrs(messages, n=24, limit=4):
    out = []
    for m in messages[-n:]:
        if m.get("role") == "system":
            continue
        cont = m.get("content")
        if not isinstance(cont, str):
            continue
        for a in _ADDR.findall(cont):
            if a not in out:
                out.append(a)
                if len(out) >= limit:
                    return out
    return out


def _context_text(messages, n=10, width=600):
    rows = []
    for m in messages[-n:]:
        role = m.get("role")
        if role == "system":
            continue
        cont = m.get("content")
        if isinstance(cont, list):
            cont = " ".join(str(p.get("text", "[image]")) if isinstance(p, dict) else str(p) for p in cont)
        cont = str(cont or "").replace("\r", " ").replace("\n", " ")
        rows.append("%s: %s" % (role, cont[:width]))
    return "\n".join(rows)


def _cand_text(cands, raw_chars=700):
    rows = []
    for c in cands:
        rows.append("== addr: %s" % c["addr"])
        rows.append("title: %s" % c["title"])
        rows.append("sum: %s" % c["sum"])
        for role, text in c["raw"][:10]:
            rows.append("  [%s] %s" % (role, text.replace("\r", " ").replace("\n", " ")[:raw_chars]))
    return "\n".join(rows)


def load_revisions(out):
    try:
        with io.open(os.path.join(out, REVISION_NAME), encoding="utf-8") as f:
            d = json.load(f)
    except Exception:
        return {}
    items = d.get("items") if isinstance(d, dict) else None
    return items if isinstance(items, dict) else {}


def _dump_revisions(out, items):
    p = os.path.join(out, REVISION_NAME)
    tmp = p + ".tmp"
    with io.open(tmp, "w", encoding="utf-8", newline="\n") as f:
        json.dump({"items": items}, f, ensure_ascii=False, indent=1)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, p)


def apply(out, addr, title, sum_, reason):
    items = load_revisions(out)
    old = items.get(addr)
    old = old if isinstance(old, dict) else {}
    count = int(old.get("count") or 0) + 1
    rec = {"state": "falsified" if count >= 2 else "contested", "count": count,
           "title": title, "sum": sum_, "reason": reason,
           "ts": time.strftime("%Y-%m-%d %H:%M:%S")}
    items[addr] = rec
    _dump_revisions(out, items)
    return rec


def _ask1(client, model, ctx, block):
    msgs = [{"role": "system", "content": SYS1},
            {"role": "user", "content": "【最近对话】\n%s\n\n【候选已归档记忆】\n%s" % (ctx, block)}]
    res = client.chat.completions.create(messages=msgs, model=model, stream=False, temperature=0.0)
    return (res.choices[0].message.content or "").strip()


def _ask2(client, model, ctx, block):
    msgs = [{"role": "system", "content": SYS2},
            {"role": "user", "content": "【最近对话】\n%s\n\n【候选已归档记忆】\n%s" % (ctx, block)}]
    res = client.chat.completions.create(messages=msgs, model=model, stream=False, temperature=0.0,
                                         response_format={"type": "json_object"})
    try:
        obj = json.loads(res.choices[0].message.content or "{}")
    except Exception:
        return None
    return obj if isinstance(obj, dict) else None


def _run(client, model, ctx, addrs, out, log):
    try:
        cands = [c for c in (resolve(a) for a in addrs) if c]
        if not cands:
            if log is not None:
                log.info("记忆判官: 候选 addr 一条都没解析出来 %s" % addrs)
            return
        block = _cand_text(cands)
        verdict = _ask1(client, model, ctx, block)
        if log is not None:
            log.info("记忆判官 round1: %r  (addr %s)" % (verdict[:40], addrs))
        if verdict.strip().strip(".").lower() != "true":
            return
        rec = _ask2(client, model, ctx, block)
        if log is not None:
            log.info("记忆判官 round2: %r" % (str(rec)[:200],))
        if not rec:
            return
        addr = str(rec.get("addr") or "").strip()
        if addr not in [c["addr"] for c in cands]:
            if log is not None:
                log.info("记忆判官: 返回的 addr %r 不在候选里" % addr)
            return
        title = str(rec.get("title") or "").strip()[:80]
        sum_ = str(rec.get("sum") or "").strip()[:400]
        reason = str(rec.get("reason") or "").strip()[:200]
        if not title or not sum_:
            return
        r = apply(out, addr, title, sum_, reason)
        note = "[记忆修订] %s 这条记忆被用户纠正，已标为「%s」。修正后: %s | %s" % (
            addr, STATE_TEXT.get(r["state"], r["state"]), title, sum_)
        with _LOCK:
            _PENDING.append(note)
        if log is not None:
            log.info("记忆判官: %s -> %s" % (addr, r["state"]))
    except Exception as e:
        if log is not None:
            log.exception("记忆判官失败: %s" % e)
    finally:
        _BUSY[0] = False


def maybe_spawn(client, model, text, messages, out, log=None):
    if not _CORRECT.search(text or ""):
        return False
    addrs = find_addrs(messages)
    if not addrs:
        if log is not None:
            log.info("记忆判官: 命中纠正词但没有 addr 候选, 跳过")
        return False
    now = time.time()
    if _BUSY[0] or now - _LAST[0] < COOLDOWN:
        if log is not None:
            log.info("记忆判官: busy=%s 冷却=%.0fs, 跳过" % (_BUSY[0], now - _LAST[0]))
        return False
    _LAST[0] = now
    _BUSY[0] = True
    if log is not None:
        log.info("记忆判官: 启动 (addr %s)" % addrs)
    ctx = _context_text(messages)
    threading.Thread(target=_run, args=(client, model, ctx, addrs, out, log),
                     daemon=True, name="memory-judge").start()
    return True


def take_notifications():
    with _LOCK:
        got = list(_PENDING)
        _PENDING.clear()
    return got
