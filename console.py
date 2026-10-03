import shutil
import sys
from wcwidth import wcwidth


class Renderer:
    def __init__(self):
        cols, self.height = shutil.get_terminal_size()
        self.CON_LINE_LEN = cols
        self.inner = cols - 2
        self.thinking_buf = []
        self.content_buf = []
        self._cur = ""
        self._cur_w = 0
        self._state = None

    @staticmethod
    def _w(ch):
        return max(wcwidth(ch), 0)

    def _text_w(self, text):
        return sum(self._w(c) for c in text)

    def _head(self, text):
        rest = self.inner - self._text_w(text)
        l = rest // 2
        r = rest - l
        return f"╔{'═' * l}{text}{'═' * r}╗"

    def _mid(self, text):
        rest = self.inner - self._text_w(text)
        l = rest // 2
        r = rest - l
        return f"╠{'═' * l}{text}{'═' * r}╣"

    def _end(self, text):
        rest = self.inner - self._text_w(text)
        l = rest // 2
        r = rest - l
        return f"╚{'═' * l}{text}{'═' * r}╝"

    def _boxed(self, text):
        pad = self.inner - self._text_w(text)
        return f"║{text}{' ' * max(pad, 0)}║"

    def _commit(self):
        """把当前行正式写出去并换行（之后不再修改）"""
        sys.stdout.write("\r\033[K" + self._boxed(self._cur) + "\n")
        sys.stdout.flush()
        self._cur = ""
        self._cur_w = 0

    def _redraw(self):
        """当前行原地覆盖重画，不换行"""
        sys.stdout.write("\r\033[K" + self._boxed(self._cur))
        sys.stdout.flush()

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

    def buf(self, chunk):
        self.thinking_buf.append(chunk[0])
        self.content_buf.append(chunk[1])

    def reset(self):
        self.thinking_buf.clear()
        self.content_buf.clear()
        self._cur = ""
        self._cur_w = 0
        self._state = None

    def print(self):
        if self._state is None:
            sys.stdout.write(self._head("═══Thinking═══") + "\n")
            sys.stdout.flush()
            self._state = "thinking"

        if self._state == "thinking":
            new = "".join(self.thinking_buf)
            self.thinking_buf.clear()
            self._feed(new)
            self._redraw()
            if any(self.content_buf):
                if self._cur:
                    self._commit()
                sys.stdout.write(self._mid("") + "\n")
                sys.stdout.flush()
                self._state = "content"

        if self._state == "content":
            new = "".join(self.content_buf)
            self.content_buf.clear()
            self._feed(new)
            self._redraw()

    def flush(self):
        """流结束：收尾当前行 + 补底边"""
        self.print()
        if self._state in ("thinking", "content"):
            if self._cur:
                self._commit()
            sys.stdout.write(self._end("") + "\n")
            sys.stdout.flush()
            self._state = "closed"