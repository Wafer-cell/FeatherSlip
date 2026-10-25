import json
import os
import openai
import copy


class MemoryManager:
    def __init__(self,client:openai.OpenAI,core_config:dict):
        if os.path.exists("./memory.json"):
            pass
        else:
            with open("./memory.json","w",encoding="utf-8") as f:
                json.dump({},f,ensure_ascii=False)

        with open("./memory.json","r",encoding="utf-8") as f:
            self.memory = json.load(f)
        self.client = client
        self.core_config = core_config
        self.current_memory = ""
        self.current_raw_messages = []

    def __process(self,messages:list):
        res = self.client.chat.completions.create(
            messages=messages,
            model=self.core_config["model"],
            stream=False,
            temperature=0.3,
            response_format={"type":"json_object"}
        )
        result = res.choices[0].message.content
        return result

    def generate(self,messages:list,positive:list = [],negative:list = []):
        if self.current_raw_messages == []:
            self.current_raw_messages = messages
            dummy = []
        else:
            dummy = copy.deepcopy(messages)
            delta = []
            for i in dummy:
                if i not in self.current_raw_messages:
                    delta.append(i)
                else:
                    pass
        messages = self._expire(messages)
        res = str(dummy) if dummy != [] else ""
        res = ""
        sys_prompt = "你是这位RP角色的记忆中枢, 你需要将这份上下文列表提取、浓缩成一个JSON对象, 格式如下: {'date':[{'event_title(事件名)':'string','sum(事件摘要)':'string','raw(与该事件有关的原始上下文片段)':[{'role':'xxx','content':'xxx'}...(原始上下文片段)]}]}; 保留精确到天的时间。同时会给你两份由RP主模型给出的事件列表, 一份是角色不想记住的事件, 另一份则是想要记住的重要事件, 你可以用于参考 | 关于人称与语气: 请以角色的第一人称视角书写摘要, 保留其主观感受、判断与口吻, 不要将'我'改写成冷冰冰的第三人称档案腔; 你是ta的记忆中枢, 而不是外部观察者 | 关于格式: 你必须输出合法JSON, 摘要正文里请勿直接使用英文双引号, 如需引用请改用中文引号「」 | 注意: 你的输出将被直接拼接入新的上下文，请不要输出非摘要以外的任何内容 | 附: 角色是一只带有傲娇属性的猫娘, 在提取记忆时可适当保留其语言特色 | "
        input_prompt = f"[feeder]这是原始上下文列表: {str(messages)} | 模型给出的重要事件列表: {str(positive)} | 模型给出的负面事件列表: {str(negative)} | delta: {res}"
        message = []
        message.append({"role":"system","content":sys_prompt})
        message.append({"role":"user","content":input_prompt})
        result = self.__process(message)
        if not result:
            return None
        try:
            json.loads(result)
        except json.JSONDecodeError:
            message.append({"role":"assistant","content":result})
            message.append({"role":"user","content":"上一个输出不是合法JSON, 通常是摘要正文里混入了英文双引号导致。请重新只输出一个合法JSON对象, 正文里如需引用请改用中文引号「」, 不要输出JSON以外的任何内容。"})
            result = self.__process(message)
        self.current_memory = result
        self.save()
        self.current_memory = ""
        return result

    def save(self):
        if self.current_memory:
            data = json.loads(self.current_memory)
            self.memory[data["index"]] = data["sum"]

        with open("./memory.json","w",encoding="utf-8") as f:
            json.dump(self.memory,f,ensure_ascii=False)

    def recall(self,date:str):
        if date in self.memory:
            return self.memory[date]
        else:
            return [None]

    def _expire(self,messages:list):
        dummy = copy.deepcopy(messages)
        for i in range(len(dummy)):
            if dummy[i]["role"] == "user":
                if isinstance(dummy[i]["content"],list):
                    dummy[i]["content"] = "[ - 图片已压缩 - ]"
        return dummy

    def system_prompt_hook(self):
        if len(self.memory.keys()) != 0:
            temp = str(list(self.memory.keys())[-1])
        else:
            temp = "[暂无记忆]"
        return f" | 当前记忆中枢保留的最后一条记忆的日期索引: {temp} , 建议在用户第一轮对话开始后, 输出回复前先recall一下过去的事情"

    def export_index(self):
        return str(list(self.memory.keys()))
