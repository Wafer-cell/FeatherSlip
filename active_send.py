"""主动唤醒: 在主循环等待输入期间, 按设定条件替用户"说一句话"。

两种中断类型(存在 utils.data_manager 里):
  focus_change  前台窗口(pid + 标题)一旦变化就唤醒
  timeout       等待指定秒数后唤醒, 期间用户自己输入则作废

实现要点:
  * 单线程轮询, 不用双线程队列。旧版让主线程往共享队列塞标题、再立刻自己
    取回来, 唤醒条件退化成"我塞了一句我读到了", 而且两个消费者抢同一个
    FIFO 会让真正的 watcher 永久卡在 get() 上。
  * 每一轮都必须阻塞或 sleep, 否则 backend_ready 一直是 set 的时候会空转
    烧满一个核。
  * 唤醒后先等主循环把 backend_ready 清掉, 再重新开始监测 —— 否则用户为了
    回到终端而切换窗口这个动作, 会立刻被算成下一次"变化"。
"""

import time

import io
import os
import queue
import sys
import threading

import utils

# ---------------------------------------------------------------- chatroom
# 独立线程监听聊天室，不占用 int_type。
# 入口是 main.py 的 --chatroom 参数，环境变量 FS_CHATROOM_ID 作后备；都没有就不启用。
CHATROOM_ID = os.environ.get("FS_CHATROOM_ID", "")
CHATROOM_BASE = os.environ.get("FS_CHATROOM_BASE", "http://127.0.0.1:8000")

POLL_INTERVAL = 0.1          # 轮询间隔(秒)
FOCUS_WAIT_TICKS = 3000      # 焦点模式最长等待 300 秒
REASON_BODY_MAX = 260        # 唤醒 reason 里保留的正文长度（字符）
PAUSE_MAX_AGE = 5.0          # 控制消息时效(秒): 迟到的不许打断正在跑的活儿


def window_key() -> str:
    """当前前台窗口的指纹。

    用 pid 而不是 process_name: 同一个程序开两个窗口时名字一模一样,
    只看标题会漏掉"切到另一个同类窗口但标题相同"的情况。
    """
    try:
        info = utils.get_foreground_window_info()
    except Exception as e:          # 进程恰好在比较的瞬间退出过
        return f"<err:{type(e).__name__}>"
    return "{}|{}|{}".format(info["pid"], info["process_name"], info["window_title"])


def _wait_focus() -> str:
    prev = window_key()
    for _ in range(FOCUS_WAIT_TICKS):
        if not utils.backend_ready.is_set():
            return "int: user input"
        if utils.data_manager.get_int_type() != "focus_change":
            # 等在途中被改成了别的模式: 立刻让位, 别抱着旧配置干等 300 秒
            return "int: config changed"
        if window_key() != prev:
            return "changed"
        time.sleep(POLL_INTERVAL)
    return "timeout"


def _wait_timer(seconds: float) -> bool:
    """True 表示到点该唤醒; False 表示这一轮被用户输入作废。"""
    deadline = time.monotonic() + seconds
    while True:
        if not utils.backend_ready.is_set():
            return False
        int_type = utils.data_manager.get_int_type()
        if int_type not in ("timeout", ""):
            # 被改成 focus_change 之类: 立刻让位, 别抱着旧配置干等
            return False
        remain = deadline - time.monotonic()
        if remain <= 0:
            return True
        # 最后一觉不睡满一拍, 否则短间隔的过冲能到一整个 POLL_INTERVAL
        time.sleep(min(POLL_INTERVAL, remain))


def _timer_seconds(int_type: str):
    """本轮 timer 该等多少秒。None 或 <=0 表示停摆。

    int_type 为空串 = 启动之后还没人显式设置过。这时如果 config 给了
    idle_timeout 就按它起算 —— 否则常驻永远起不来: timeout 的初值是 0,
    而唯一会写它的 _fallback 只有"触发之后"才会被调用, 是个死循环的蛋。
    """
    if int_type == "":
        return utils.data_manager.get_idle_timeout()
    if int_type != "timeout":
        return None
    try:
        return float(utils.data_manager.get_timeout())
    except (TypeError, ValueError):
        return 0.0


def _fallback():
    """触发过之后落回 timeout 分支。

    时长取自 config 的 idle_timeout(常驻间隔):
      > 0  常驻。醒一次 -> 落回 timeout(间隔) -> 再醒, 一直转下去。仍然是 idle
           语义: 期间你输入过、或者我在跑工具, _wait_timer 会直接作废这一轮。
      0    关闭常驻。清成 0 时长, timeout 分支走 seconds <= 0 那条睡过去,
           等于停摆, 等下一次显式 set_active_invoke。

    保留 "timeout" 这个标记而不是清成空串, 是为了让状态可读 —— 日志或 pdb
    里一眼看得出"它跑过一轮并自落了"。
    """
    utils.data_manager.update_timeout(utils.data_manager.get_idle_timeout())
    utils.data_manager.set_int_type("timeout")


def _fire(reason: str):
    utils.active_send_reason.put(reason)
    utils.active_send.set()
    # 等主循环消费掉这一轮(它会 clear backend_ready), 再从干净状态重新计时
    while utils.backend_ready.is_set():
        time.sleep(0.05)


# ---------------------------------------------------------------- chatroom


def _chatroom_dir():
    """往上找 cargo/chatroom。主仓根命中一次，沙盒往上两级命中一次。"""
    d = os.path.dirname(os.path.abspath(__file__))
    for _ in range(4):
        cand = os.path.join(d, "cargo", "chatroom")
        if os.path.isfile(os.path.join(cand, "chatroom_client.py")):
            return cand
        up = os.path.dirname(d)
        if up == d:
            break
        d = up
    return None


_chatroom_adapter = None
# 两个线程都会调 start_chatroom_watcher: active_send.main() 的启动线程, 和
# chat_send 工具所在的 main 线程。不加锁会各建一个 ws 连接, 同一条消息收两遍。
_chatroom_lock = threading.Lock()


REASON_MERGE_CHARS = 780      # 合并后一条 reason 的字符上限（REASON_BODY_MAX * 3）


def _merge_reason(line):
    """把队列里已积压的 reason 和新的一条合并成一条再放回去。

    为什么需要它：customized_input 每次唤醒只 get 一条。对方连发三条、
    三条都在我醒来之前到达时，只有第一条会被取走，后两条留在队列里，
    直到下一次有消息才被翻出来 —— 中间那些话等于没说出口。2026-12-05
    可颂追着我问了一晚上，有一部分原因就是她的话被后面的挤掉了。

    只由 ws 那一条线程调用，while get_nowait 没有并发问题。主循环如果
    恰好在合并中途 get 走，也只是把这次合并拆成前后两半，不会丢。
    """
    merged = []
    while True:
        try:
            merged.insert(0, utils.active_send_reason.get_nowait())
        except queue.Empty:
            break
    merged.append(line)
    text = " | ".join(merged)
    if len(text) > REASON_MERGE_CHARS:
        text = text[:REASON_MERGE_CHARS] + " …（合并内容过长已截断，全文用 chat_history 取）"
    utils.active_send_reason.put(text)


def _on_chatroom_poke(msg):
    """被点名。只叫醒主循环，不许做耗时的事。

    reason 以 "[聊天室 xxx]" 开头而不是裸文本：它会被 customized_input
    原样返回、再当一条 user 消息塞进上下文，不加标记我醒来会以为那是他在
    终端里说的。广播不走这里（见 chatroom_client.FsAdapter._ws_loop）。
    """
    who = msg.get("sender", "?")
    room = msg.get("room", "?")
    body = (msg.get("body") or "").replace("\r", " ").replace("\n", " ")
    # 截断是为了不让长文整条灌进上下文（它会作为一条 user 消息常驻）。
    # 但截了必须说出来，并指个能取全文的地方 —— 2026-12-05 用 80 字截断，
    # 对方发来的前半句看着完整、后半句凭空消失，两边都以为对方在说谎。
    if len(body) > REASON_BODY_MAX:
        body = body[:REASON_BODY_MAX] + " …（已截断，全文用 chat_history 取）"
    # 这段会作为一条 user 消息进上下文, 所以要把"这不是用户说的"写清楚,
    # 否则我醒来会以为你在终端里跟我聊聊天室的事。
    line = ("[聊天室 {}] {} 说: {}  -- 要回应请调 chat_send(room=\"{}\"), 不要直接把回复打在终端"
            .format(room, who, body, room))
    # 先合并再 set：set 只是置位，只能叫醒一次；队列里有几条就得合并几条，
    # 否则多出来的只能等下一次唤醒，等于丢了。
    _merge_reason(line)
    utils.active_send.set()


def _on_chatroom_control(msg):
    """收到控制消息(目前只有 pause)。只碰 utils.pause, 不叫醒模型。

    为什么不复用 _on_chatroom_poke 那条路: 那条会往 reason 队列里塞一条
    文本并 set active_send, 等于凭空让我多跑一轮 —— 暂停的语义恰恰是
    "别跑了"。

    两道门槛:
      1. 空闲时忽略。backend_ready 为真表示主循环正等输入, 本来没在干活。
         这时 set 下去它会一直挂着, 直到下一轮工具执行前才突然发作 ——
         你按的暂停会报应在十分钟后一件不相干的事上。
      2. 迟到的忽略。重连补推的消息可能晚到几十秒, 一条三分钟前的暂停
         不该打断现在正在跑的东西。
    """
    if utils.backend_ready.is_set():
        return
    try:
        age = time.time() - float(msg.get("ts") or 0)
    except (TypeError, ValueError):
        age = 0.0
    if age > PAUSE_MAX_AGE:
        return
    utils.pause.set()


def configure(pid=None, base=None):
    """命令行参数覆盖环境变量。必须在 active_send.main() 起线程之前调用。

    为什么不直接在 main.py 里改模块常量: 调用方只认一个入口, 以后要加校验
    (比如 id 里不许有逗号或空白)只改这一处。
    """
    global CHATROOM_ID, CHATROOM_BASE
    if pid:
        CHATROOM_ID = pid.strip()
    if base:
        CHATROOM_BASE = base.strip().rstrip("/")


def start_chatroom_watcher(pid=None):
    """起 ws 监听线程，返回 adapter；任何失败都返回 None，不抛。

    为什么不塞进 main() 的 while：
      1. int_type 是单选值，chatroom 的通知是常驻的，跟 focus_change /
         timeout 不是一类，占同一个值会互相顶掉。
      2. POLL_INTERVAL 是 0.1s，把 HTTP 轮询塞进去，焦点检测的延迟会被
         直接拉长到一次请求的耗时。
    见 plans/chatroom.md 第五节。
    """
    global _chatroom_adapter
    if _chatroom_adapter is not None:
        return _chatroom_adapter
    with _chatroom_lock:
        if _chatroom_adapter is not None:      # 拿到锁之后再确认一次
            return _chatroom_adapter
        pid = pid or CHATROOM_ID
        if not pid:
            return None                 # 没给 --chatroom 也没设环境变量 = 不启用
        d = _chatroom_dir()
        if d is None:
            return None
        if d not in sys.path:
            sys.path.insert(0, d)
        try:
            from chatroom_client import FsAdapter
            _chatroom_adapter = FsAdapter(pid, base=CHATROOM_BASE,
                                          on_poke=_on_chatroom_poke,
                                          on_control=_on_chatroom_control).start()
        except Exception:
            _chatroom_adapter = None
        return _chatroom_adapter


def main():
    start_chatroom_watcher()
    while True:
        utils.backend_ready.wait()
        int_type = utils.data_manager.get_int_type()
        if int_type == "focus_change":
            result = _wait_focus()
            if result != "changed":
                # 用户自己输入了, 或者等满 300 秒都没动 —— 都不该塞话进去
                continue
            _fallback()   # 一次性: 触发过就落回 timeout, 不然每切一次窗口都插话
            _fire("主动唤醒激活: 发送中断: focus_change ; 中断执行器返回: changed")
            continue
        seconds = _timer_seconds(int_type)
        if not seconds or seconds <= 0:
            # 没设时长就不激活。这里必须睡, 否则会空转烧一个核
            time.sleep(0.2)
            continue
        if _wait_timer(seconds):
            # 触发后落回 idle_timeout(常驻) 或 0(停摆), 由 _fallback 决定
            _fallback()
            _fire("主动唤醒激活: 发送中断: timer ; 已等待 {:g} 秒".format(seconds))
