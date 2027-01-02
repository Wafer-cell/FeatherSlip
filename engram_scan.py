import datetime
import itertools
import json
import re
import sys

import utils

MIN_LEN = 4
MAX_LEN = 60
JACCARD = 0.6
MIN_SESSIONS = 2

_SKIP_PREFIX = ("[聊天室", "[tools_user_respond", "聊天室", "[FeatherChat", "主动唤醒激活", "[Content Restore]", "[Notification]", "[印迹复查]")


def _norm(text):
    text = re.sub(r"\s*\|\s*当前时间:.*$", "", text, flags=re.S)
    text = re.sub(r"\s+", "", text)
    return re.sub(r"[，。！？、,.!?~～…\-\"'（）()\[\]【】]", "", text)


def _grams(s):
    return {s[i:i + 3] for i in range(len(s) - 2)}


def _load():
    out = {}
    base = utils.memory_root() / "raw_memories"
    for path in sorted(base.glob("*.json")):
        try:
            msgs = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if not isinstance(msgs, list):
            continue
        for m in msgs:
            if not isinstance(m, dict) or m.get("role") != "user":
                continue
            content = m.get("content")
            if isinstance(content, list):
                content = " ".join(x.get("text", "") for x in content if isinstance(x, dict))
            if not isinstance(content, str) or content.lstrip().startswith(_SKIP_PREFIX):
                continue
            n = _norm(content)
            if not MIN_LEN <= len(n) <= MAX_LEN:
                continue
            out.setdefault(n, set()).add(path.stem)
    return out


def _cluster(items):
    keys = list(items)
    grams = {k: _grams(k) for k in keys}
    parent = {k: k for k in keys}

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for a, b in itertools.combinations(keys, 2):
        if abs(len(a) - len(b)) > min(len(a), len(b)) * 0.6:
            continue
        ga, gb = grams[a], grams[b]
        if not ga or not gb:
            continue
        if len(ga & gb) / len(ga | gb) >= JACCARD or ((a in b or b in a) and min(len(a), len(b)) >= 5):
            ra, rb = find(a), find(b)
            if ra != rb:
                parent[rb] = ra
    groups = {}
    for k in keys:
        groups.setdefault(find(k), []).append(k)
    out = []
    for members in groups.values():
        sessions = set()
        for m in members:
            sessions |= items[m]
        if len(sessions) >= MIN_SESSIONS:
            out.append({"text": min(members, key=len), "members": sorted(members), "sessions": sorted(sessions)})
    out.sort(key=lambda x: (-len(x["sessions"]), x["text"]))
    return out


def scan():
    return _cluster(_load())


def write_watch(cands):
    path = utils.memory_root() / "engram.json"
    try:
        d = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    today = datetime.date.today().isoformat()
    added = []
    for c in cands:
        key = "候选: " + c["text"][:20]
        if key in d:
            continue
        d[key] = {
            "text": "用户在不同场次重复说过「{}」（{} 场: {}）。尚未确认是不是长期偏好；问过他「以后每次都这样吗」再说。".format(
                c["text"], len(c["sessions"]), " ".join(c["sessions"])),
            "kind": "watch",
            "since": today,
            "last_confirmed": None,
            "src": "user",
        }
        added.append(key)
    if added:
        path.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
    return added


def main():
    cands = scan()
    for c in cands:
        variants = [m for m in c["members"] if m != c["text"]]
        line = "{} 场 | {} | {}".format(len(c["sessions"]), c["text"], " ".join(c["sessions"]))
        if variants:
            line += " | 变体: " + " / ".join(variants[:3])
        print(line)
    print("共 {} 条候选".format(len(cands)))
    if "--write" in sys.argv:
        added = write_watch(cands)
        for key in added:
            print("已写入 watch: " + key)
        print("新增 {} 条".format(len(added)))


if __name__ == "__main__":
    main()
