import pathlib
import utils

FENCE_PATH = "./fence.txt"


class Fence:
    def __init__(self):
        self.path = utils.rel2abs_convertor(FENCE_PATH)
        self.fence = self._read()
        root = str(utils.global_path_root().resolve())
        if not self.fence or not self.in_fence(root):
            self.fence = [root]
            self._write()

    def _read(self) -> list[str]:
        if not self.path.is_file():
            self.path.touch()
        with open(self.path, "r", encoding="utf-8") as f:
            return [line.strip() for line in f if line.strip()]

    def _write(self):
        with open(self.path, "w", encoding="utf-8") as f:
            f.write("\n".join(self.fence) + "\n")

    def _abs(self, path: pathlib.Path | str) -> pathlib.Path:
        return utils.rel2abs_convertor(path).resolve()

    def in_fence(self, target_path: pathlib.Path | str) -> bool:
        tp = self._abs(target_path)
        for allowed in self.fence:
            ap = pathlib.Path(allowed)
            if tp == ap or ap in tp.parents:
                return True
        return False

    def add_fence(self, path: pathlib.Path | str) -> bool:
        np = str(self._abs(path))
        if any(pathlib.Path(x) == pathlib.Path(np) for x in self.fence):
            return False
        self.fence.append(np)
        self._write()
        return True

    def remove_fence(self, path: pathlib.Path | str) -> bool:
        np = self._abs(path)
        for allowed in self.fence:
            if pathlib.Path(allowed) == np:
                self.fence.remove(allowed)
                self._write()
                return True
        return False

    def list_fence(self) -> list[str]:
        return list(self.fence)
