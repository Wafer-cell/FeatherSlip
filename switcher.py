import pathlib
import utils
import os

STORAGE = "alter_storage"

def get_storage() -> pathlib.Path:
    p = utils.global_path_root() / STORAGE
    p.mkdir(parents=True, exist_ok=True)
    if pathlib.Path(utils.rel2abs_convertor("alter_storage/preload.md")).exists():
        pass
    else:
        with open(utils.internal_file_pointer("preload.md")[1], "r", encoding="utf-8") as f:
            data = f.read()
        with open(utils.rel2abs_convertor("alter_storage/preload.md"),"w",encoding="utf-8") as f:
            f.write(data)
    return p

class POTRouter:
    def __init__(self):
        self.storage = get_storage()
        self.readed_alters:dict[str,pathlib.Path] = {}
        self.mapper = {}
        for obj in os.listdir(get_storage()):
            if obj.lower().endswith(".md"):
                self.readed_alters[obj[:-3]] = get_storage() / obj

    def load(self,fname:str) -> str:
        if fname in self.readed_alters.keys() or fname[:-3] in self.readed_alters.keys():
            md_path = self.readed_alters[fname] if not fname.lower().endswith(".md") else self.readed_alters[fname[:-3]]
            raw = md_path.read_text(encoding="utf-8")
            meta,content = utils.split_front_matter(raw)
            ident = meta.get("id","")
            name = meta.get("name","")
            aliases = meta.get("aliases","")
            spec = meta.get("spec","")
            content_dict = utils.split_sections(content)
            result = f"姓名: {name} | FeatherChat ID: {ident} | 别名: {"、".join(aliases)} | 物种: {spec} | "
            for line in content_dict:
                if line != "备注":
                    result += f"{line} : {content_dict[line]} | "
            return result
        else:
            return ""

    def get_alters(self) -> list[str]:
        result = []
        for identity in self.readed_alters:
            md_path = self.readed_alters[identity]
            raw = md_path.read_text(encoding="utf-8")
            meta,content = utils.split_front_matter(raw)
            ident = meta.get("id","")
            name = meta.get("name","")
            self.mapper[ident] = identity
            result.append(f"|姓名: {name} | FeatherChat ID: {ident}")
        return result

    def id2name(self,ident):
        return self.mapper.get(ident,"")

if __name__ == "__main__":
    pot = POTRouter()
    print(pot.get_alters())
    print(pot.load(input(">")))


