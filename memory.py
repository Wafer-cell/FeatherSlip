import json
import os
import time
import threading
import argparse
import copy
import re
import hashlib
import datetime
import logging
import openai
import utils

log = logging.getLogger("memory")

_MEM_ROOT = str(utils.memory_root())
RAW_DIR = os.path.join(_MEM_ROOT, "raw_memories")
RAW_SEG_LIMIT = 1200      # 单段原文保留的最长字符数
RAW_TOOL_SEG_LIMIT = 2000 # 工具返回段留得更长一些, 报错和结论往往在末尾
RAW_FETCH_LIMIT = 6       # 单条事件最多挂几段正文原文
RAW_TOOL_LIMIT = 12       # 单条事件最多挂几段工具执行记录(调用/返回/附件), 额度独立于正文
MEMORY_PATH = os.path.join(_MEM_ROOT, "memory.json")
MEM_META_PATH = os.path.join(_MEM_ROOT, "mem_meta.json")
CURSOR_PATH = os.path.join(_MEM_ROOT, "memory_cursor.json")   # 归档游标: 上次归档到第几条 + 尾部哈希用于对齐
CURSOR_TAIL = 16          # 存最近多少条的哈希做对齐校验
_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")

def _msg_hash(seg: dict) -> str:
    raw = f"{seg.get('role')}\x00{seg.get('content')}"
    return hashlib.sha1(raw.encode("utf-8", "replace")).hexdigest()


def _ev_session(ev) -> int:
    """事件的会话归属; 旧数据(纯字符串或没写 session)一律算 0, 对应无后缀的历史 raw 文件"""
    if isinstance(ev, dict):
        s = ev.get("session", 0)
        if isinstance(s, int) and not isinstance(s, bool):
            return s
    return 0


def _raw_path(date: str, session: int) -> str:
    """raw 池的路径; session 0 沿用 {date}.json(早期没有会话划分时就是这套)"""
    if session <= 0:
        return os.path.join(RAW_DIR, f"{date}.json")
    return os.path.join(RAW_DIR, f"{date}_session_{session}.json")

def _load_mem_meta() -> dict:
    try:
        with open(MEM_META_PATH, "r", encoding="utf-8") as f:
            meta = json.load(f)
        return meta if isinstance(meta, dict) else {}
    except (json.JSONDecodeError, OSError):
        return {}


def _save_mem_meta(meta: dict) -> None:
    utils.atomic_dump(MEM_META_PATH, meta)


def allocate_session() -> int:
    """新开一轮: 取当日已用最大值 +1 并回写, 同时把 current 记成本次编号"""
    today = datetime.date.today().isoformat()
    meta = _load_mem_meta()
    sessions = meta.get("sessions")
    if not isinstance(sessions, dict):
        sessions = {}
        meta["sessions"] = sessions
    last = sessions.get(today, -1)
    if isinstance(last, bool) or not isinstance(last, int):
        last = -1
    sessions[today] = last + 1
    meta["current"] = sessions[today]
    _save_mem_meta(meta)
    log.info(f"新开会话: {today} s{sessions[today]}")
    return sessions[today]


def resume_session() -> int:
    """纳洛酮恢复: 沿用崩溃那轮的会话编号, 不递增也不写盘。
    新开的号会落在新的 raw 池里, 而恢复出来的上下文属于崩溃那轮的事件,
    两者混在一起就是又一份割裂的归档"""
    meta = _load_mem_meta()
    cur = meta.get("current")
    log.debug(f"resume_session: mem_meta.current={cur!r}")
    if isinstance(cur, bool) or not isinstance(cur, int) or cur < 0:
        # 兼容只有 sessions 没有 current 的旧 metadata: 退化成当日最大编号
        sessions = meta.get("sessions")
        today = datetime.date.today().isoformat()
        if isinstance(sessions, dict):
            last = sessions.get(today)
            if isinstance(last, int) and not isinstance(last, bool) and last >= 0:
                log.warning(f"metadata 缺 current, 退化成当日最大编号 {last}")
                return last
        log.warning("metadata 里既没有 current 也没有当日的 sessions, 退回 0")
        return 0
    log.info(f"恢复上下文: 沿用崩溃前会话 s{cur}")
    return cur


class MemoryManager:
    def __init__(self, client: openai.OpenAI, core_config: dict, session: int):
        os.makedirs(RAW_DIR, exist_ok=True)
        if not os.path.exists(MEMORY_PATH):
            utils.atomic_dump(MEMORY_PATH, {})
        if not os.path.exists(MEM_META_PATH):
            utils.atomic_dump(MEM_META_PATH, {})
        self.client = client
        self.core_config = core_config
        self.memory = self._load_disk()
        self.metadata = utils.load_meta_file()
        self.session = session

    @staticmethod
    def _load_disk() -> dict:
        """始终以磁盘为准: 外部删除/回滚后内存里的旧状态不会把数据写回去"""
        try:
            with open(MEMORY_PATH, "r", encoding="utf-8") as f:
                data = json.load(f)
            return data if isinstance(data, dict) else {}
        except (json.JSONDecodeError, OSError):
            return {}

    @staticmethod
    def _load_cursor():
        """读取归档游标; 文件缺失或损坏一律返回 None(退化成全量归档)"""
        try:
            with open(CURSOR_PATH, "r", encoding="utf-8") as f:
                data = json.load(f)
        except (json.JSONDecodeError, OSError):
            return None
        if not isinstance(data, dict):
            return None
        last_len = data.get("last_len")
        tail = data.get("tail")
        if not isinstance(last_len, int) or isinstance(last_len, bool) or last_len < 0:
            return None
        if not isinstance(tail, list):
            tail = []
        tail = [h for h in tail if isinstance(h, str)]
        return {"last_len": last_len, "tail": tail}

    @staticmethod
    def _save_cursor(flat: list) -> None:
        tail = [_msg_hash(seg) for seg in flat[-CURSOR_TAIL:]]
        utils.atomic_dump(CURSOR_PATH, {"last_len": len(flat), "tail": tail})

    @staticmethod
    def _resolve_start(flat: list, cursor) -> int:
        """返回本次应该从第几条开始归档。0 = 全量, 否则为增量起点"""
        if not cursor:
            log.info(f"游标缺失, 本次全量归档 {len(flat)} 段")
            return 0
        last_len = cursor["last_len"]
        tail = cursor["tail"]
        if last_len <= 0:
            return 0
        if last_len <= len(flat) and tail:
            # 尾部窗口对齐: 上次归档前的末尾若干条是否还在原位置
            window = [_msg_hash(seg) for seg in flat[max(0, last_len - len(tail)):last_len]]
            if window == tail[-len(window):]:
                log.debug(f"游标对齐: 从 {last_len} 起增量归档(上下文 {len(flat)} 段)")
                return last_len
        elif last_len <= len(flat):
            log.debug(f"游标无尾部哈希, 从 {last_len} 起增量归档")
            return last_len
        # 对不齐: 可能是上下文被换过/被截断, 试着从末尾往前找上次的最后一条
        if tail:
            wanted = tail[-1]
            for i in range(len(flat) - 1, -1, -1):
                if _msg_hash(flat[i]) == wanted:
                    log.warning(f"游标尾部对不齐, 从匹配位置 {i + 1} 起归档")
                    return i + 1
        log.warning("游标完全对不齐(上下文可能被换过/截断), 退回全量归档")
        return 0

    # ---------- 底层 ----------

    def __process(self, messages: list):
        res = self.client.chat.completions.create(
            messages=messages,
            model=self.core_config["model"],
            stream=False,
            temperature=0.3,
            response_format={"type": "json_object"},
        )
        return res.choices[0].message.content

    @staticmethod
    def _flatten(messages: list) -> list:
        """把上下文压成 [{role, content}] 的扁平列表, 索引即 raw_idx 的坐标。

        除 role/content 外还可能带下划线开头的内部标记(_kind/_tags), 只用来判断
        "这一段属于哪次工具执行", 不参与 _msg_hash, 也不会进 context_block。
        """
        flat = []
        for msg in messages:
            role = msg.get("role")
            content = msg.get("content")
            is_image = isinstance(content, list)
            if is_image:
                parts = []
                for part in content:
                    if isinstance(part, dict) and isinstance(part.get("text"), str):
                        parts.append(part["text"])
                    else:
                        parts.append("[图片]")
                content = "\n".join(parts)
            content = content or ""
            tags = []
            for tc in (msg.get("tool_calls") or []):
                fn = tc.get("function") or {}
                name = fn.get("name") or "tool"
                args = str(fn.get("arguments") or "")
                # 同一次会话里同名工具会被调用很多次, 必须带区分标识,
                # 否则扁平化后是同一串字符: raw_idx 指不准, 游标 tail 也会出现重复哈希
                tag = str(tc.get("id") or "")[-8:] or _msg_hash({"role": "call", "content": name + args})[:8]
                content = (content + f"\n[调用工具: {name}#{tag}]").strip()
                tags.append(tag)
            if not str(content).strip():
                continue
            seg = {"role": role or "unknown", "content": str(content)}
            if tags:
                seg["_kind"] = "call"
                seg["_tags"] = tags
            elif role == "tool":
                tag = str(msg.get("tool_call_id") or "")[-8:]
                seg["_kind"] = "result"
                if tag:
                    seg["_tags"] = [tag]
            elif is_image:
                seg["_kind"] = "attachment"
            flat.append(seg)
        return flat

    @staticmethod
    def _tool_pairs(flat: list) -> dict:
        """tag -> {'call': idx, 'result': idx, 'attachment': idx}

        配对靠 assistant 的 tool_call.id 与 tool 消息的 tool_call_id, 两边都取末 8 位;
        图片附件本身没有 id, 只认紧跟在某次工具返回之后的那一段。
        """
        pairs = {}
        for i, seg in enumerate(flat):
            if seg.get("_kind") in ("call", "result"):
                for tag in seg.get("_tags") or []:
                    pairs.setdefault(tag, {}).setdefault(seg["_kind"], i)
        for slot in pairs.values():
            if "result" not in slot:
                continue
            nxt = slot["result"] + 1
            if nxt < len(flat) and flat[nxt].get("_kind") == "attachment":
                slot.setdefault("attachment", nxt)
        return pairs

    @staticmethod
    def _norm_idx(raw_idx) -> list:
        if raw_idx is None:
            return []
        if isinstance(raw_idx, int):
            return [raw_idx]
        if not isinstance(raw_idx, list):
            return []
        out = []
        for i in raw_idx:
            if isinstance(i, bool):
                continue
            if isinstance(i, int):
                out.append(i)
            elif isinstance(i, str) and i.strip().lstrip("-").isdigit():
                out.append(int(i.strip()))
        return out

    def _validate(self, obj, today: str) -> tuple[str, list[dict]]:
        """校验中枢返回的 JSON, 返回 (date, events); 不合法抛 ValueError"""
        if not isinstance(obj, dict):
            raise ValueError("顶层不是对象")
        date = obj.get("date")
        if not isinstance(date, str) or not _DATE_RE.match(date.strip()):
            date = today
        else:
            date = date.strip()
        events = obj.get("events")
        if not isinstance(events, list) or not events:
            raise ValueError("events 缺失或为空")

        clean = []
        for ev in events:
            if not isinstance(ev, dict):
                continue
            title = ev.get("title") or ev.get("event_title") or ev.get("事件名")
            summary = ev.get("sum") or ev.get("summary") or ev.get("摘要")
            if not isinstance(title, str) or not isinstance(summary, str):
                continue
            if not title.strip() or not summary.strip():
                continue
            clean.append({
                "title": title.strip(),
                "sum": summary.strip(),
                "raw_idx": self._norm_idx(ev.get("raw_idx") or ev.get("raw")),
            })
        dropped = len(events) - len(clean)
        if dropped:
            log.debug(f"校验: 剔除 {dropped} 条不合法事件, 留下 {len(clean)} 条 (date={date})")
        if not clean:
            raise ValueError("没有任何一条事件同时具备 title 与 sum")
        return date, clean

    def _store_raw(self, date: str, events: list, flat: list, existing: list) -> None:
        """把事件引用的原始片段落到 raw_memories/<date>.json, 事件里只留索引"""
        path = _raw_path(date, self.session)
        pool = []
        if os.path.exists(path):
            try:
                with open(path, "r", encoding="utf-8") as f:
                    loaded = json.load(f)
                pool = loaded if isinstance(loaded, list) else []
            except (json.JSONDecodeError, OSError):
                pool = []

        # 一致性: 已有事件的引用必须都落在池子里, 否则说明 raw 被外部删过,
        # 此时保留旧事件只会得到一堆坏引用, 直接丢弃它们
        # 只校验本会话的事件: 别的会话挂在别的池里, 编号空间互不相干,
        # 拿全天的引用去比对本会话的池长度只会把别的会话误杀
        old_refs = [r for ev in existing if _ev_session(ev) == self.session
                    for r in ev.get("raw_ref", []) if isinstance(r, int)]
        if old_refs and max(old_refs) >= len(pool):
            log.warning(f"raw 池与引用不一致: {date} s{self.session} 引用到 {max(old_refs)}, "
                        f"池只有 {len(pool)} 段, 丢弃本会话旧事件")
            pool = []
            existing[:] = [ev for ev in existing if _ev_session(ev) != self.session]

        pool_before = len(pool)
        pairs = self._tool_pairs(flat)
        for ev in events:
            body_idx, extra_idx, tags = [], [], []
            for i in ev.get("raw_idx", []):
                if not (0 <= i < len(flat)):
                    continue
                kind = flat[i].get("_kind")
                seg_tags = flat[i].get("_tags") or []
                if kind in ("call", "result") and seg_tags:
                    for tag in seg_tags:
                        if tag not in tags:
                            tags.append(tag)
                elif kind == "attachment":
                    extra_idx.append(i)
                else:
                    # 没有 id 可配对的旧式工具段(或普通对话), 按正文算, 不能被丢掉
                    body_idx.append(i)

            # 只要引用了一次工具执行的任意一半, 就把整次执行补齐:
            # 调用痕迹 + 返回内容 + 紧随其后的图片附件
            chain = []
            for tag in tags:
                slot = pairs.get(tag) or {}
                for key in ("call", "result", "attachment"):
                    if key in slot:
                        chain.append(slot[key])

            # 先按额度筛, 最后统一按上下文原顺序排列:
            # 模型给的 raw_idx 顺序不可信, 直接把正文塞前面会让 raw 池读起来是乱的
            keep = set(body_idx[:RAW_FETCH_LIMIT]) | set(sorted(set(chain) | set(extra_idx))[:RAW_TOOL_LIMIT])
            picked_idx = sorted(keep)

            picked = []
            for i in picked_idx:
                seg = {k: v for k, v in flat[i].items() if not k.startswith("_")}
                limit = RAW_TOOL_SEG_LIMIT if flat[i].get("_kind") in ("result", "attachment") else RAW_SEG_LIMIT
                if len(seg["content"]) > limit:
                    seg["content"] = seg["content"][:limit] + " ...[已截断]"
                picked.append(seg)
            if not picked:            # 模型没给索引时退化成用摘要本身占位
                picked.append({"role": "system", "content": f"[无原文片段] {ev['title']}"})
            base = len(pool)
            pool.extend(picked)
            ev["raw_ref"] = [base + k for k in range(len(picked))]
            ev.pop("raw_idx", None)

        # 落盘后核对: 事件数与池增长对不上, 就是这次归档咽掉了原文
        refs = [r for ev in events for r in ev.get("raw_ref", []) if isinstance(r, int)]
        log.info(f"raw 池写入 {os.path.basename(path)}: 事件 {len(events)} 条, "
                 f"池 {pool_before}→{len(pool)} 段(+{len(pool) - pool_before}), 引用 {len(refs)} 个")
        if refs and max(refs) >= len(pool):
            log.error(f"raw 引用越界: 最大引用 {max(refs)}, 池只有 {len(pool)} 段")
        utils.atomic_dump(path, pool)

    def _commit(self, disk: dict, date: str, events: list) -> None:
        """把本次产出合进调用方持有的那份 disk 并落盘"""
        existing = disk.get(date)
        if not isinstance(existing, list):
            existing = []
            disk[date] = existing
        for ev in events:      # 落盘时标记归属, recall 靠它找到对应的 raw 池
            if isinstance(ev, dict):
                ev["session"] = self.session
        existing.extend(events)
        utils.atomic_dump(MEMORY_PATH, disk)
        self.memory = disk
        log.info(f"归档落盘 {date}: 本次 {len(events)} 条, 当日共 {len(existing)} 条 (session={self.session})")

    # ---------- 对外 ----------

    def generate(self, messages: list, positive: list = [], negative: list = []):
        today = datetime.date.today().isoformat()
        t_gen = time.perf_counter()
        flat_full = self._flatten(messages)
        start = self._resolve_start(flat_full, self._load_cursor())
        flat = flat_full[start:]
        log.info(f"归档开始: 上下文 {len(flat_full)} 段, 起点 {start}, 待归档 {len(flat)} 段, session={self.session}")
        if not flat:
            log.info(f"没有尚未归档的上下文(游标 {start}/{len(flat_full)}), 跳过这次归档")
            return None

        context_block = "\n".join(
            f"[{i}] {json.dumps({k: v for k, v in seg.items() if not k.startswith('_')}, ensure_ascii=False)}"
            for i, seg in enumerate(flat)
        )

        sys_prompt = (
            "你是这位RP角色的记忆中枢, 你需要将这份上下文列表提取、浓缩成一个JSON对象, 格式如下:"
            "{'date':'YYYY-MM-DD', 'events':[{'title':'事件名', 'sum':'事件摘要', 'raw_idx':[与该事件有关的上下文编号]}]};"
            "raw_idx 填上面上下文列表中方括号里的编号(整数), 只填真正相关的那几条, 一条事件不超过 6 个; "
            "同一件事只写一条事件, 不要因为分了好几轮就重复记; 最多 10 条, 挑真正值得留下的。"
            "date 用提供给你的当天日期, 不要自己编。"
            "同时会给你两份由RP主模型给出的事件列表, 一份是角色不想记住的事件, 另一份则是想要记住的重要事件, 你可以用于参考 | "
            "关于人称与语气: 请以角色的第一人称视角书写摘要, 保留其主观感受、判断与口吻, 不要将'我'改写成冷冰冰的第三人称档案腔; "
            "你是ta的记忆中枢, 而不是外部观察者 | "
            "关于内容配比: 摘要以关系与情绪为主——ta说了什么、我怎么看ta、我当时的反应和判断; 纯技术结论只留一句影响后续决策的, 细节不用写进摘要(原文留在 raw 里, 需要时能翻回来)。"
            "不要把事件写成工作汇报或审稿意见。反例:「定位并修复了 memory.py 的游标对齐问题, 提交 dfa4865」——这是日志, 不是记忆; 正例:「我说ta上一条推得不对, ta认了, 我倒是有点过意不去」; 提到对方统一用「ta」不要写死性别。"
            "也不要用条目化、方法论式的口吻复盘对话, 别把一场聊天整理成三条结论 | "
            "关于工具调用记录: 上下文里形如「[调用工具: 工具名#tag]」的条目和紧随其后的 tool 返回是同一次执行的两半, 不要为单独一条调用痕迹写事件; "
            "但只要你写的事件摘要里声称执行过操作(打开、截图、点击、输入、运行、读写文件、联网查询等), 该事件的 raw_idx 就必须把这半次的调用条目和它的返回条目一起填进去, "
            "不得只填一半, 也不得以「只是痕迹」为由省略。程序会按 tag 自动补齐, 你漏填一半也不会丢证据, 但漏填整次执行就回收不到了 | "
            "关于格式: 你必须输出合法JSON, 摘要正文里请勿直接使用英文双引号, 如需引用请改用中文引号「」 | "
            "注意: 你的输出将被直接拼接入新的上下文，请不要输出非摘要以外的任何内容 | "
            "附: 角色是一只带有傲娇属性的猫娘, 在提取记忆时可适当保留其语言特色 |"
        )
        input_prompt = (
            f"[feeder]今天是 {today} | 上下文列表:\n{context_block}\n\n"
            f"| 模型给出的重要事件列表: {str(positive)} | 模型给出的负面事件列表: {str(negative)}"
        )
        message = [
            {"role": "system", "content": sys_prompt},
            {"role": "user", "content": input_prompt},
        ]

        date, events = None, None
        last_err = ""
        for attempt in range(2):
            result = self.__process(message)
            if not result:
                last_err = "模型返回空内容"
                log.warning(f"归档第 {attempt + 1} 次失败: {last_err}")
                continue
            try:
                date, events = self._validate(json.loads(result), today)
                break
            except (json.JSONDecodeError, ValueError) as e:
                last_err = str(e)
                log.warning(f"归档第 {attempt + 1} 次输出不可用: {last_err}")
                message.append({"role": "assistant", "content": result})
                message.append({
                    "role": "user",
                    "content": (
                        f"上一个输出不可用({last_err})。请重新只输出一个合法JSON对象, 结构必须是 "
                        "{'date':'YYYY-MM-DD','events':[{'title':'...','sum':'...','raw_idx':[整数...]}]}, "
                        "正文里如需引用请改用中文引号「」, 不要输出JSON以外的任何内容。"
                    ),
                })
        if date is None or events is None:
            log.error(f"归档失败, 本次上下文未保存: {last_err}")
            return None

        # 只读一次盘, 后续 _store_raw/_commit 共用同一个对象:
        # _store_raw 在池子与引用不一致时会清空 existing, 那个清空必须落在将要落盘的
        # 这份 disk 上, 否则重新 load 出来的副本里旧事件还在, 会和新事件撞索引
        disk = self._load_disk()
        existing = disk.get(date)
        self._store_raw(date, events, flat, existing if isinstance(existing, list) else [])
        self._commit(disk, date, events)
        self._save_cursor(flat_full)
        log.info(f"归档完成: {date} {len(events)} 条事件, 耗时 {time.perf_counter() - t_gen:.1f}s")
        _graph_append_async()
        return json.dumps({"date": date, "events": events}, ensure_ascii=False)

    def recall(self, date: str, session: int = 0):
        if not utils.ablation_enabled("timeline"):
            log.info("消融模式: 时间线已关闭, recall 拒绝")
            return [None]
        cutoff = utils.ablation_cutoff()
        if cutoff and str(date) > cutoff:
            log.info(f"消融模式: {date} 晚于 cutoff {cutoff}, recall 拒绝")
            return [None]
        self.memory = self._load_disk()
        if date not in self.memory:
            log.info(f"recall {date} s{session}: 记忆库里没有这一天")
            return [None]
        all_events = self.memory[date]
        if not isinstance(all_events, list):
            return [None]
        events = [ev for ev in all_events if _ev_session(ev) == session]
        if not events:
            log.info(f"recall {date} s{session}: 这天有记录但该会话为空 "
                     f"(已有会话 {sorted({_ev_session(e) for e in all_events})})")
            return [None]
        path = _raw_path(date, session)
        pool = []
        if os.path.exists(path):
            try:
                with open(path, "r", encoding="utf-8") as f:
                    pool = json.load(f)
                if not isinstance(pool, list):
                    pool = []
            except (json.JSONDecodeError, OSError):
                pool = []

        out = []
        for ev in events:
            if isinstance(ev, str):        # 兼容旧版纯字符串归档
                out.append(ev)
                continue
            if not isinstance(ev, dict):
                continue
            raw = [pool[r] for r in ev.get("raw_ref", []) if isinstance(r, int) and 0 <= r < len(pool)]
            out.append({
                "title": ev.get("title", ""),
                "sum": ev.get("sum", ""),
                "raw": raw,
            })
        log.info(f"recall {date} s{session}: {len(out)} 条事件, 原文 {len(pool)} 段")
        return out or [None]

    def _expire(self, messages: list):
        dummy = copy.deepcopy(messages)
        for i in range(len(dummy)):
            if dummy[i].get("role") == "user":
                if isinstance(dummy[i].get("content"), list):
                    dummy[i]["content"] = "[ - 图片已压缩 - ]"
        return dummy

    def _dates(self) -> list:
        ds = sorted(d for d in self.memory.keys() if _DATE_RE.match(str(d)))
        cutoff = utils.ablation_cutoff()
        if cutoff:
            ds = [d for d in ds if str(d) <= cutoff]
        return ds

    def sessions_on(self, date: str) -> list:
        """某天已归档的会话编号, 供 recall 落空时提示「那天有哪几轮」; 没这天返回空列表"""
        cutoff = utils.ablation_cutoff()
        if cutoff and str(date) > cutoff:
            return []
        self.memory = self._load_disk()
        evs = self.memory.get(date)
        if not isinstance(evs, list):
            return []
        return sorted({_ev_session(ev) for ev in evs})

    def system_prompt_hook(self):
        self.memory = self._load_disk()
        dates = self._dates()
        temp = dates[-1] if dates else "[暂无记忆]"
        return f" | 在首次启动后(用户正式输入前)请使用get_memory_index工具获取索引, 并根据索引按需recall对应对话. 同时, 请确保: {temp} 的最后一个session对话被回忆过"

    INDEX_TITLES_PER_DAY = 15     # 索引里每天最多展开多少条事件标题(多场会话时按场分配)
    INDEX_BUDGET = 2600           # 展开部分的字符预算; 超预算的日期退化成一行「未展开」
    INDEX_BRIEF_DAYS = 20         # 折叠日期最多列几行, 再往前的合并成一行汇总

    @staticmethod
    def _index_quota(groups: dict, order: list, quota: int) -> dict:
        """每场会话各展开几条: 先保证每场露一条, 余下的轮流补。

        否则一天里场次一多, 前面的会话会把配额吃光, 后面的一条都露不出来。
        """
        show = {s: 0 for s in order}
        for s in reversed(order):          # 离现在最近的会话先拿到第一条
            if quota <= 0:
                break
            if groups[s]:
                show[s] = 1
                quota -= 1
        while quota > 0:
            progressed = False
            for s in order:
                if quota <= 0:
                    break
                if show[s] < len(groups[s]):
                    show[s] += 1
                    quota -= 1
                    progressed = True
            if not progressed:
                break
        return show

    @staticmethod
    def _index_brief(d: str, evs: list) -> str:
        """形如 「2026-11-06 s[1,2,4,8,9] 36条」, 未展开的日期也用这一行"""
        sessions = sorted({_ev_session(ev) for ev in evs})
        return f"{d} s{str(sessions).replace(' ', '')} {len(evs)}条"

    def _index_block(self, d: str, evs: list) -> str:
        """单日索引块。只有一场会话时仍是「brief + 一行标题」, 多场才按 session 分行"""
        groups = {}
        for ev in evs:
            if isinstance(ev, dict):
                t = str(ev.get("title") or "").strip()
            else:                          # 兼容旧版纯字符串归档, 没有 title 字段
                t = str(ev).strip()[:30]
            if t:
                groups.setdefault(_ev_session(ev), []).append(t)
        brief = self._index_brief(d, evs)
        if not groups:
            return brief

        order = sorted(groups)
        total = sum(len(v) for v in groups.values())
        show = self._index_quota(groups, order, min(self.INDEX_TITLES_PER_DAY, total))

        if len(order) == 1:                # 一场会话不值得加前缀, 白占字符
            s = order[0]
            titles = groups[s][:show[s]]
            if len(groups[s]) > show[s]:
                titles.append(f"后略{len(groups[s]) - show[s]}条")
            return brief + "\n  " + " | ".join(titles)

        lines = [brief]
        for s in order:
            titles = groups[s][:show[s]]
            rest = len(groups[s]) - show[s]
            seg = f"  s{s}: " + " | ".join(titles)
            if rest > 0:
                seg += f" | 后略{rest}条"
            lines.append(seg)
        return "\n".join(lines)

    def export_index(self):
        """日期 -> 会话编号 + 事件标题, 供 recall 时判断该翻哪一天。

        标题从最近一天往前展开, 累计字符超过 INDEX_BUDGET 之后, 更早的日期只留
        「日期 s[...] N条, 未展开」; 折叠行超过 INDEX_BRIEF_DAYS 天的部分再压成一行汇总。
        设这三道闸是因为索引会作为工具结果留在上下文里, context_manage 的窗口内
        每轮都会重发它, 而条数与天数相乘增长很快: 每天 15 条约 345 字符, 一年就是
        十二万字符, 光目录就能把整轮预算吃掉。
        """
        if not utils.ablation_enabled("timeline"):
            return "记忆库为空(消融模式: 时间线已关闭)"
        self.memory = self._load_disk()
        head, fold = [], []          # fold 里每项是 (成行的文本, 该日条数)
        used, overflow = 0, False
        for d in reversed(self._dates()):
            raw = self.memory.get(d)
            evs = raw if isinstance(raw, list) else []
            if not evs:
                line = f"{d} 无事件"
                if overflow:
                    fold.append((line, 0))
                else:
                    used += len(line) + 1
                    head.append(line)
                continue

            brief = self._index_brief(d, evs)
            if overflow:
                fold.append((f"{brief}, 未展开", len(evs)))
                continue
            block = self._index_block(d, evs)
            if used + len(block) + 1 > self.INDEX_BUDGET:
                overflow = True
                fold.append((f"{brief}, 未展开", len(evs)))
            else:
                used += len(block) + 1
                head.append(block)

        if len(fold) > self.INDEX_BRIEF_DAYS:
            rest = fold[self.INDEX_BRIEF_DAYS:]
            head += [t for t, _ in fold[:self.INDEX_BRIEF_DAYS]]
            head.append(
                f"更早还有{len(rest)}天({rest[-1][0][:10]} ~ {rest[0][0][:10]})"
                f"共{sum(n for _, n in rest)}条, 未展开"
            )
        else:
            head += [t for t, _ in fold]

        text = "\n".join(head) if head else "记忆库为空"
        log.debug(f"索引生成: {len(text)} 字符, 展开 {len(head) - len(fold)} 天, 折叠 {len(fold)} 天")
        return text



_GRAPH_LOCK = threading.Lock()
_GRAPH_BUSY = [False]
_GRAPH_NOTIFY = [None]


def set_graph_notifier(fn):
    _GRAPH_NOTIFY[0] = fn


def _graph_append_async():
    if os.environ.get("FS_V2_AUTOGRAPH", "1") in ("0", "false", "False"):
        return
    if not utils.ablation_enabled("graph"):
        return
    t = threading.Thread(target=_graph_append_worker, daemon=True, name="memgraph-append")
    t.start()


def _graph_append_worker():
    if not _GRAPH_LOCK.acquire(blocking=False):
        log.info("记忆图 append 跳过: 上一次还在跑")
        return
    try:
        import memgraph as _mg
        _mg.set_sink(lambda s: log.info("[memgraph] " + s))
        out = os.environ.get("FS_V2_GRAPH_DIR", "")
        if not out:
            out = str(utils.memory_root() / "memgraph" / "main")
        elif not os.path.isabs(out):
            out = str(utils.data_root() / out)
        corpus = os.environ.get("FS_V2_CORPUS", MEMORY_PATH)
        t0 = time.perf_counter()
        ns = argparse.Namespace(corpus=corpus, out=out, threads=4, steps_per_day=48)
        res = None
        if os.path.exists(os.path.join(out, "graph.json")):
            res = _mg.cmd_append(ns)
        else:
            res = _mg.cmd_init(ns)
        log.info(f"记忆图 append 完成, 耗时 {time.perf_counter() - t0:.1f}s  {res}")
        if isinstance(res, dict) and res.get("incomplete"):
            fn = _GRAPH_NOTIFY[0]
            if fn:
                try:
                    fn()
                except Exception as e:
                    log.warning(f"记忆图不完整通知失败: {e}")
    except (Exception, SystemExit) as e:
        log.warning(f"记忆图 append 失败(不影响归档): {type(e).__name__}: {e}")
    finally:
        try:
            import memgraph as _mg
            _mg.set_sink(None)
        except Exception:
            pass
        _GRAPH_LOCK.release()

