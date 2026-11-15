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

import utils

POLL_INTERVAL = 0.1          # 轮询间隔(秒)
FOCUS_WAIT_TICKS = 3000      # 焦点模式最长等待 300 秒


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


def main():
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
