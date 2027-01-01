import re
import shutil
import sys
import threading
import time

from wcwidth import wcwidth


GRAY = "\033[38;2;130;130;130m"
GRAY_DIM = "\033[38;2;88;88;88m"
RED = "\033[38;2;210;70;70m"
RESET = "\033[0m"

#防干扰的转义序列
_ANSI_RE = re.compile(r"\033\[[0-9;]*m")
_COLS,_HEIGHT = shutil.get_terminal_size()
_WARNED = set()


def _warn_once(msg: str):
    if msg in _WARNED:
        return
    _WARNED.add(msg)
    sys.stderr.write(f"\n[console] {msg}\n")
    sys.stderr.flush()

RUNNING_MARK = "\u25b8"   # ▸
DONE_MARK = "\u2713"      # ✓
FAIL_MARK = "\u00d7"      # ×

_MUTED = False


def mute():
    global _MUTED
    _MUTED = True


def unmute():
    global _MUTED
    _MUTED = False


def muted() -> bool:
    return _MUTED


def simple_renderer(string:str):
    if _MUTED:
        sys.stdout.write(" · " + _ANSI_RE.sub("", string) + "\n")
        sys.stdout.flush()
        return
    available = _COLS - 2
    head = f"╔{"═"*available}╗\n"
    plain = _ANSI_RE.sub("", string)
    num = 0
    for x in plain:
        num += max(wcwidth(x), 0)
    if num > available:
        cut = []
        used = 0
        for x in plain:
            w = max(wcwidth(x), 0)
            if used + w > available - 1:
                break
            cut.append(x)
            used += w
        prefix = ""
        for m in _ANSI_RE.finditer(string):
            if m.start() != len(prefix):
                break
            prefix += m.group(0)
        body = f"║{prefix}{"".join(cut)}…{RESET}{" "*(available - used - 1)}║\n"
    else:
        body = f"║{string + " "*(available - num)}║\n"
    tail = f"╚{"═"*available}╝\n"
    result = head + body + tail
    print(result)

def simple_typer(text:str,delay:float = 0.02):
    for char in text:
        sys.stdout.write(char)
        time.sleep(delay)
        sys.stdout.flush()

class Renderer:
    THINKING = "thinking"
    CONTENT = "content"
    CLOSED = "closed"

    CHUNK_PIECE = 16
    CHUNK_DELAY = 0.02
    CHUNK_WAIT_MAX = 1.5

    def __init__(self):
        cols, self.height = shutil.get_terminal_size()
        self.CON_LINE_LEN = cols
        self.inner = cols - 2
        self.thinking_buf = []
        self.content_buf = []
        self._cur = ""
        self._cur_w = 0
        self._state = None
        self._lock = threading.RLock()

        self._tool_name = ""
        self._tool_t0 = 0.0
        self._tool_running = False
        self._ticker = None
        self._ticker_stop = threading.Event()

#一堆原子操作
    def _write(self, text):
        if _MUTED:
            return
        with self._lock:
            sys.stdout.write(text)
            sys.stdout.flush()

    @staticmethod
    def _w(ch):
        w = wcwidth(ch)
        if w < 0:
            _warn_once(f"控制字符混进渲染流: {ch!r}")
            return 0
        return w

    def _text_w(self, text):
        return sum(self._w(c) for c in text)

    def _truncate(self, text, limit):
        w = 0
        out = []
        for ch in text:
            cw = self._w(ch)
            if w + cw > limit:
                break
            out.append(ch)
            w += cw
        return "".join(out)

    def _frame(self, left, right, text=""):
        text = self._truncate(text, self.inner)
        rest = self.inner - self._text_w(text)
        l = rest // 2
        return f"{left}{'═' * l}{text}{'═' * (rest - l)}{right}"

    def _head(self, text=""):
        return self._frame("╔", "╗", text)

    def _mid(self, text=""):
        return self._frame("╠", "╣", text)

    def _end(self, text=""):
        return self._frame("╚", "╝", text)

    def _pad(self, pad, text):
        if pad < 0:
            _warn_once(f"行宽溢出 {-pad} 列, 已贴边: {text[:24]!r}")
            return 0
        return pad

    def _boxed(self, text):
        pad = self._pad(self.inner - self._text_w(text), text)
        return f"║{text}{' ' * pad}║"

    def _boxed_colored(self, text, color):
        text = self._truncate(text, self.inner - 2)
        pad = self._pad(self.inner - self._text_w(text), text)
        return f"║{color}{text}{RESET}{' ' * pad}║"

    def _commit(self):
        """把当前行正式写出去并换行（之后不再修改）"""
        self._write("\r\033[K" + self._boxed(self._cur) + "\n")
        self._cur = ""
        self._cur_w = 0

    def _redraw(self):
        """当前行原地覆盖重画，不换行"""
        self._write("\r\033[K" + self._boxed(self._cur))

    def _feed(self, text):
        for ch in text:
            if ch == "\n":
                self._commit()
                continue
            w = self._w(ch)
            if self._cur_w + w > self.inner:
                self._commit()
            self._cur += ch
            self._cur_w += w

    def _status_text(self):
        el = time.monotonic() - self._tool_t0
        return f"{RUNNING_MARK} {self._tool_name}  运行中 {el:4.1f}s"

    def _status_line(self):
        return self._boxed_colored(self._status_text(), GRAY)

    def _redraw_status(self):
        if _MUTED:
            return
        with self._lock:
            if not self._tool_running:
                return
            sys.stdout.write("\r\033[K" + self._status_line())
            sys.stdout.flush()

    def _ticker_loop(self):
        while not self._ticker_stop.wait(0.4):
            self._redraw_status()

    def _stop_ticker(self):
        """停掉当前 ticker 并等它退干净。不持 self._lock 调用, 免得和 _redraw_status 抢锁死等"""
        self._ticker_stop.set()
        t = self._ticker
        self._ticker = None
        if t is not None:
            t.join(0.6)

    def tool_begin(self, name):
        """工具开始执行：借当前一行动态显示，不封底框"""
        if _MUTED:
            with self._lock:
                sys.stdout.write("\r\033[K" + GRAY_DIM + "▸ 执行 " + name + " 工具" + RESET + "\n")
                sys.stdout.flush()
            return
        self._stop_ticker()
        with self._lock:
            if self._state == self.CLOSED:
                self._state = None
            if self._cur:
                self._commit()
            if self._state is None:
                self._state = self.THINKING
                sys.stdout.write(self._head("Thinking") + "\n")
                sys.stdout.flush()
            self._tool_name = name
            self._tool_t0 = time.monotonic()
            self._tool_running = True
            sys.stdout.write(self._status_line())
            sys.stdout.flush()

        self._ticker_stop.clear()
        self._ticker = threading.Thread(target=self._ticker_loop, daemon=True)
        self._ticker.start()

    def tool_end(self, ok=True):
        """工具执行结束：把状态行改成定格的灰色结果行"""
        if _MUTED:
            return
        self._stop_ticker()
        with self._lock:
            if not self._tool_running:
                return
            el = time.monotonic() - self._tool_t0
            mark = DONE_MARK if ok else FAIL_MARK
            text = f"{mark} {self._tool_name}  {el:.1f}s"
            sys.stdout.write("\r\033[K" + self._boxed_colored(text, GRAY_DIM) + "\n")
            sys.stdout.flush()
            self._tool_running = False
            self._cur = ""
            self._cur_w = 0

    def _paced_feed(self, text):
        n = len(text)
        if n <= self.CHUNK_PIECE:
            self._feed(text)
            if self._cur:
                self._redraw()
            return
        pieces = min((n + self.CHUNK_PIECE - 1) // self.CHUNK_PIECE,
                     max(1, int(self.CHUNK_WAIT_MAX / self.CHUNK_DELAY)))
        size = (n + pieces - 1) // pieces
        for i in range(0, n, size):
            self._feed(text[i:i + size])
            if self._cur:
                self._redraw()
            time.sleep(self.CHUNK_DELAY)

    def buf(self, chunk):
        self.thinking_buf.append(chunk[0])
        self.content_buf.append(chunk[1])

    def reset(self, keep_state=False):
        """keep_state=True 时保留框的开启状态，只清空缓冲（用于同一轮工具调用后的续写）"""
        if keep_state and self._cur:
            self._commit()
        self.thinking_buf.clear()
        self.content_buf.clear()
        self._cur = ""
        self._cur_w = 0
        if not keep_state:
            self._state = None

    def print(self):
        if _MUTED:
            self.thinking_buf.clear()
            self.content_buf.clear()
            self._cur = ""
            self._cur_w = 0
            return
        if self._state == self.CLOSED:
            if not any(self.thinking_buf) and not any(self.content_buf):
                return
            self._state = None
        if self._state is None:
            self._write(self._head("Thinking") + "\n")
            self._state = self.THINKING

        if self._state == self.THINKING:
            new = "".join(self.thinking_buf)
            self.thinking_buf.clear()
            if new:
                self._paced_feed(new)
            if any(self.content_buf):
                if self._cur:
                    self._commit()
                self._write(self._mid("") + "\n")
                self._state = self.CONTENT

        if self._state == self.CONTENT:
            new = "".join(self.content_buf)
            self.content_buf.clear()
            if new:
                self._paced_feed(new)

    def flush(self, sealed=True):
        """流结束：收尾当前行；sealed=False 时保留底边，等下一轮接着写"""
        if _MUTED:
            self.reset()
            return
        self.print()
        if self._state in (self.THINKING, self.CONTENT):
            if self._cur:
                self._commit()
            if sealed:
                self._write(self._end("") + "\n")
                self._state = self.CLOSED


    def seal_if_open(self):
        """只收尾已经开过的框; 完全没输出过就什么都不做"""
        if self._state in (self.THINKING, self.CONTENT):
            self.flush(sealed=True)


