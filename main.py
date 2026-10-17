import yaml
import os
import openai
import tool_defs
import UIC_click
import ast
import zipfile
import pyautogui
import logging
import win32clipboard
import docx
import requests
import json
import utils
import threading
import console
import win32api
import subprocess
import argparse
import base64
from pyripgrep import Grep
from rglob import find_all
import memory
import datetime
import tiktoken
import ast
import msvcrt
import time
import winotify
import typing

root = logging.getLogger()
root.handlers.clear()
fh = logging.FileHandler('./log.log', encoding='utf-8', mode="w")
fh.setFormatter(logging.Formatter('%(asctime)s - %(name)s - %(levelname)s - %(message)s', datefmt='%H:%M:%S'))
root.setLevel(logging.DEBUG)
root.addHandler(fh)
renderer = console.Renderer()
root.info("正在加载分词器")
tokenizer = tiktoken.get_encoding("o200k_base")

root.info("分词器已加载")
if os.path.exists("./config.yaml"):
    with open("./config.yaml", "r", encoding="utf-8") as f:
        con = [x for x in yaml.safe_load_all(f)]
        con_core = con[0]["core"]
        con_optional = con[1]["optional"]
else:
    raise FileExistsError("配置文件丢失，请重新从模板构建")

client = openai.OpenAI(api_key=con_core["key"], base_url=con_core["url"])

memorizer = memory.MemoryManager(client,con_core)

system_prompt = "RP提示词(如空则请忽略):" + con_optional["rp_prompt"] + f"| 如果任务目标不明确请不要猜测, 允许再次询问用户任务细节, 以及思维链请使用中文输出 | 请注意, 不要进行坐标估测以及像素计算, 使用坐标数据点(例如A5, 其本身就是坐标点)即可 | 以及请暂时一次只使用一个function calling,否则会crash | 切记, 当前版本程序跑在一个Windows Terminal里, 如果有一个终端挡住了你的视野, 最小化即可. 若关闭将直接退出程序 | 能不用emoji尽量别用, 可能会导致Terminal渲染错误 {memorizer.system_prompt_hook()} | " 

if os.path.exists("./engram.json"):
    with open("./engram.json","r",encoding="utf-8") as f:
            file = json.load(f)
else:
    with open("./engram.json","w",encoding="utf-8") as f:
        json.dump({},f,ensure_ascii=False)
    with open("./engram.json","r",encoding="utf-8") as f:
            file = json.load(f)

engram = str(file)

messages = [{"role": "system", "content": system_prompt + f"特别的记忆: {engram}"}]
pos_data = ((0, 0), [])
pending = []

def toaster(template:typing.Literal["","finish","startup"] = "",msg:str = "", title:str = ""):
    if template != "":
        if template == "finish":
            toast = winotify.Notification("FeatherSlip","所有执行完毕","等待输入")
            toast.set_audio(winotify.audio.LoopingAlarm2,False)
        else:
            toast = winotify.Notification("FeatherSlip","欢迎回来","程序已就绪")
            toast.set_audio(winotify.audio.LoopingAlarm10,False)
    else:
        toast = winotify.Notification("FeatherSlip",title,msg)
    toast.show()

def user_decorator(msg:dict):
    time_data = datetime.datetime.now().strftime("%Y-%m-%d - %H:%M:%S")
    full_data = f" | 当前时间: {time_data} 供你参考(这不是时间戳, 你无需输出) | "
    msg["content"] += full_data
    return msg

def backend_powershell_worker():
    while True:
        command = utils.command_pipe.get()
        res = subprocess.run(["powershell","-Command",command])
        utils.command_out_pipe.put((res.returncode,res.stdout,res.stderr))

def backend_pause():
    while True:
        if msvcrt.kbhit():
            char = msvcrt.getch()
            if char == b"/" and not utils.pause.is_set():
                root.warning("强制终止tool循环已激活")
                utils.pause.set()
        time.sleep(1)

def creep_process(collect,messages:list):
    mode = json.loads(collect["params"])["mode"]
    content = ""
    if mode == "lock":
        utils.command_pipe.put("Start-Sleep -Seconds 15; Start-Process rundll32.exe -ArgumentList 'user32.dll,LockWorkStation'")
        res = utils.command_out_pipe.get()
        res_code,res_out,res_err = res
        content = f"命令执行输出: 返回码: {res_code} 命令输出: {res_out} 错误返回: {res_err} | windows将在15s后锁屏"
    elif mode == "hide":
        for _ in range(10):
            pyautogui.hotkey("win","down")
        content = "已尽量隐藏所有窗口(不接受win+down的窗口无效)"
    elif mode == "scream":
        win32api.Beep(2000,3000)
        content = "已发出尖锐beep"
    else:
        win32api.Beep(3000,6000)
        content = "已发出非常吵闹的尖锐Beep"
    
    messages.append({"role": "tool", "tool_call_id": collect["id"], "content": content})
    return messages

def handle_exit(collect, messages: list):
    root.critical("Agent已主动退出")
    messages.append({"role": "tool", "tool_call_id": collect["id"], "content": "已主动退出"})
    dump_str = json.dumps(messages, ensure_ascii=False)
    root.info(f"*取件码*: {base64.b64encode(dump_str.encode('utf-8')).decode('utf-8')}")
    with open("./Naloxone.drug", "w", encoding="utf-8") as f:
        f.write(base64.b64encode(dump_str.encode("utf-8")).decode("utf-8"))
    raise InterruptedError("Agent愧对于江东父老")

def handle_important(collect,messages:list):
    param = json.loads(collect["params"])
    value = param["value"]
    key = param["key"]
    mode = param["mode"]
    content = ""
    with open("./engram.json","r",encoding="utf-8") as f:
        file = json.load(f)
    if mode == "write":
        file[key] = value
        content = f"键: {key} 已创建"
    else:
        if file.pop(key,default="nope") != "nope":
            content = f"键: {key} 已删除"
        else:
            content = f"键: {key} 删除失败, 字典内疑似该键已被删除"
    with open("./engram.json","w",encoding="utf-8") as f:
        json.dump(file,f,ensure_ascii=False)    
    messages.append({"role": "tool", "tool_call_id": collect["id"], "content": content})
    return messages

def memory_handler(collect,messages:list):
    params = json.loads(collect["params"])
    important = params["important"] if "important" in params else []
    exclude = params["exclude"] if "exclude" in params else []
    result = memorizer.generate(messages,important,exclude)
    if result:
        content = "记忆归档构建完成"
    else:
        content = "记忆归档构建可能失败"
    messages.append({"role": "tool", "tool_call_id": collect["id"], "content": content})
    return messages

def recall_process(collect,messages:list):
    date = json.loads(collect["params"])["date"]
    mem = memorizer.recall(date)
    if mem[0] is not None:
        content = f"查找到 {date} 的归档记忆: {str(mem)}"
    else:
        content = "未查找到当日已归档的记忆"
    messages.append({"role": "tool", "tool_call_id": collect["id"], "content": content})
    return messages

def search_content(collect,messages:list):
    params = json.loads(collect["params"])
    pattern = params["pattern"]
    path = params["path"]
    glob = params.get("glob") or None
    head_limit = params.get("head_limit", 30)
    case_insensitive = params.get("case_insensitive") or None

    if not os.path.exists(path):
        result = f"路径不存在: {path}"
    else:
        try:
            results = Grep().search(
                pattern,
                path=path,
                glob=glob,
                output_mode="content",
                n=True,
                i=case_insensitive,
                head_limit=head_limit,
            )
            if not results:
                result = f"未找到匹配: pattern='{pattern}' path='{path}'"
            else:
                result = "\n".join(str(r) for r in results)
                if len(result) > 8000:
                    result = result[:8000] + "\n... [结果已截断]"
        except Exception as e:
            result = f"搜索异常: {e}"

    messages.append({"role": "tool", "tool_call_id": collect["id"], "content": result})
    return messages

def handle_index(collect,messages:list):
    messages.append({"role": "tool", "tool_call_id": collect["id"], "content": memorizer.export_index()})
    return messages

def find_files(collect,messages:list):
    params = json.loads(collect["params"])
    root = params["root"]
    pattern = params["pattern"]
    exclude = tuple(params.get("exclude") or ())
    max_depth = params.get("max_depth")
    max_results = params.get("max_results", 50)
    case_insensitive = params.get("case_insensitive")

    if not os.path.exists(root):
        result = f"路径不存在: {root}"
    else:
        try:
            kwargs = {
                "patterns": pattern,
                "exclude": exclude,
                "sort": True,
                "on_error": "ignore",
                "hidden": False,
            }
            if max_depth is not None:
                kwargs["max_depth"] = max_depth
            if case_insensitive is not None:
                kwargs["case_sensitive"] = not case_insensitive

            paths = [str(p) for p in find_all(root, **kwargs)][:max_results]
            if not paths:
                result = f"未找到匹配文件: pattern='{pattern}' root='{root}'"
            else:
                result = "\n".join(paths)
                if len(paths) >= max_results:
                    result += f"\n... [已达上限 {max_results} 条]"
        except Exception as e:
            result = f"查找异常: {e}"

    messages.append({"role": "tool", "tool_call_id": collect["id"], "content": result})
    return messages

def grid_process(collect,messages:list):
    mode = json.loads(collect["params"])["screenshot"]
    if mode:
        grid = UIC_click.screenshot()
    else:
        full = UIC_click.screenshot()
        grid = UIC_click.draw_grid(full)
    messages.append({"role": "tool", "tool_call_id": collect["id"], "content": "图像操作完成, 具体数据见下轮user input"})
    messages.append(UIC_click.generate_image_message(grid))
    return messages

def zoom_process(collect,pos_data:tuple,messages:list):
    pos_map, cell = UIC_click.crop_cell(UIC_click.screenshot(), json.loads(collect["params"])["position"])
    dotted, points = UIC_click.draw_dots(cell)
    messages.append({"role": "tool", "tool_call_id": collect["id"], "content": "图像操作完成, 具体数据见下轮user input"})
    messages.append(UIC_click.generate_image_message(dotted))
    pos_data = pos_map, points
    return pos_data,messages

def inspect_chunk(collect,messsages:list):
    pos_map, cell = UIC_click.crop_cell(UIC_click.screenshot(), json.loads(collect["params"])["position"])
    messages.append({"role": "tool", "tool_call_id": collect["id"], "content": "图像操作完成, 具体数据见下轮user input"})
    messages.append(UIC_click.generate_image_message(cell))
    return messages

def click_process(collect,pos_data:tuple,messages:list):
    key = None
    if pos_data != ((0, 0), []):
        pos = json.loads(collect["params"])["position"]
        key_attr = json.loads(collect["params"])["key_attr"]
        times = 2 if key_attr == "left_double" else 1
        key = "left" if key_attr == "left_double" or key_attr == "left_single" else "right"
        key = "middle" if key_attr == "middle" else key
        r = ord(pos[0]) - 97
        c = int(pos[1:]) - 1
        full_block, block_pos = pos_data
        local_pos = block_pos[r][c]
        fx, fy = full_block
        lx, ly = local_pos
        screen_x = fx + lx
        screen_y = fy + ly
        pos_data = ((0, 0), [])
        pyautogui.click(screen_x, screen_y,clicks=times,button=key)
    messages.append({"role": "tool", "tool_call_id": collect["id"], "content": f" {key if key is not None else "invaid"} 操作完成"})
    return pos_data,messages

def hotkey_process(collect,messages:list):
    raw = json.loads(collect["params"])["keys"]
    keys = raw.split("+")
    pyautogui.hotkey(keys)
    messages.append({"role": "tool", "tool_call_id": collect["id"], "content": f"热键: {str(keys)} 已发送"})
    return messages

def keyboard_input_process(collect,messages:list):
    chars = json.loads(collect["params"])["characters"]
    win32clipboard.OpenClipboard()
    try:
        win32clipboard.EmptyClipboard()
        win32clipboard.SetClipboardText(chars,win32clipboard.CF_UNICODETEXT)
    finally:
        win32clipboard.CloseClipboard()
    pyautogui.hotkey("ctrl","v")
    messages.append({"role": "tool", "tool_call_id": collect["id"], "content": f"文本: {chars} 已通过剪贴板输出至光标位置"})
    return messages

def read_file(collect,messages:list):
    path:str = json.loads(collect["params"])["file_path"]
    content = ""
    if os.path.exists(path):
        if os.path.isdir(path):
            content = f" {path} 为一个目录, 无法读取"
        elif path.endswith(".zip"):
            with zipfile.ZipFile(path,"r") as f:
                items = f.namelist()
            content = f"zip压缩包文件: {path} 内部包含: {str(items)}"
        elif path.endswith(".docx"):
            doc = docx.Document(path)
            paras = []
            for para in doc.paragraphs:
                paras.append(para.text)
            content = f"docx文档: {path} 包含文本内容: {str(paras)}"
        else:
            try:
                with open(path,"r",encoding="utf-8") as f:
                    data = f.read()
                content = f"可读文件: {path} 内部含: {data}"
            except Exception as e:
                content = f"文件: {path} 读取异常: {e}"
    else:
        content = f"路径: {path} 不存在"
    messages.append({"role": "tool", "tool_call_id": collect["id"], "content":content})
    return messages

def write_file(collect,messages:list):
    path = json.loads(collect["params"])["file_path"]
    content = json.loads(collect["params"])["content"]
    mode = json.loads(collect["params"])["mode"]
    result = ""
    if os.path.exists(path):
        if os.path.isdir(path):
            result = f" {path} 为一个目录, 无法读取"
        else:
            mode_ = "a" if mode == "append" else "w"
            with open(path,mode_,encoding="utf-8") as f:
                f.write(content)
            result = f"文件: {path} 写入完成"
    else:
        if mode == "write":
            with open(path,"w",encoding="utf-8") as f:
                f.write("")
            with open(path,"w",encoding="utf-8") as f:
                f.write(content)
            result = f"文件: {path} 创建并写入完成"
        else:
            result = f"文件: {path} 不存在"
    messages.append({"role": "tool", "tool_call_id": collect["id"], "content":result})
    return messages

def scroll_process(collect,messages:list):
    ticks = int(json.loads(collect["params"])["tick"])
    pyautogui.scroll(ticks)
    messages.append({"role": "tool", "tool_call_id": collect["id"], "content":f"鼠标滚动: {ticks} 刻度已完成"})
    return messages

def balance_process(collect,messages:list):
    result = ""
    if "deepseek.com" in con_core["url"]:
        url = "https://api.deepseek.com/user/balance"
        headers = {
        'Accept': 'application/json',
        'Authorization': f'Bearer {con_core["key"]}'
        }
        payload = {}
        data = requests.request("GET",url,headers=headers,data=payload)
        _data = json.loads(data.text)["balance_infos"][0]
        currency = _data["currency"]
        total = _data["total_balance"]
        result = f"用户API当前剩余余额: {total} {currency}"
    else:
        result = f"当前API端点: {con_core["url"]} 暂时无法查询余额"
    messages.append({"role": "tool", "tool_call_id": collect["id"], "content":result})
    return messages

def _get_context_window():
    model = con_core["model"]
    if model == "deepseek-flash":
        return 1000000
    else:
        return 32768
    
def token_count_process(collect,messages:list):
    count = 0
    for dictionary in messages:
        if isinstance(dictionary["content"],str):
            count += len(tokenizer.encode(dictionary["content"]))
        else:
            pass
    messages.append({"role": "tool", "tool_call_id": collect["id"], "content":f"当前上下文窗口共计: {count} tokens(除去图片), 当前上下文窗口占用: {count/_get_context_window():.2%} "})
    return messages

def image_expire(messages:list, expire_window:int = 10):
    for i in range(len(messages)):
        if messages[i]["role"] == "user":
            if isinstance(messages[i]["content"],list):
                if len(messages) - 1 - i > expire_window:
                    messages[i]["content"] = "[ - 图片已过期 - ]"

def send():
    res = client.chat.completions.create(
        messages=messages,# type: ignore
        model=con_core["model"],
        stream=True,
        temperature=0.7,
        tools=tool_defs.TOOLS,# type: ignore
    )

    result = ["", "", None]
    for chunk in res:
        delta = chunk.choices[0].delta
        result[0] = getattr(delta, "reasoning_content", None) or ""
        result[1] = getattr(delta, "content", None) or ""
        result[2] = getattr(delta, "tool_calls", None) or None
        yield result

def process():
    global messages
    while True:
        utils.backend_run.wait()
        utils.backend_run.clear()
        collectors = {}
        order = []
        temp = ""
        thinking = False
        renderer.reset()
        for result in send():
            renderer.buf(result)
            renderer.print() 
            if not thinking and result[0] != "":
                thinking = True
            if result[1] != "":
                temp += result[1]
            if result[2]:
                for tc in result[2]:
                    idx = tc.index if tc.index is not None else 0
                    if idx not in collectors:
                        collectors[idx] = {"name": "", "id": "", "params": "", "index": idx, "assist": ""}
                        order.append(idx)
                    c = collectors[idx]
                    if tc.function and tc.function.name:
                        c["name"] = tc.function.name
                    if tc.id:
                        c["id"] = tc.id
                    if tc.function and tc.function.arguments:
                        c["params"] += tc.function.arguments
                    if c["assist"] == "":
                        c["assist"] = temp
                        temp = ""
        renderer.flush()  
        result_list = [collectors[i] for i in order]
        if result_list:
            result_list[0]["assist"] = temp
        elif temp:
            messages.append({"role": "assistant", "content": temp})
        root.debug(result_list)
        for c in result_list:
            messages.append(generate_assistant(c))
        utils.output_pipe.put(result_list)

def generate_assistant(collect):
    assistant_msg = {
        "role": "assistant",
        "content": collect["assist"] or None,
    }
    if collect["name"]:
        assistant_msg["tool_calls"] = [{
            "id": collect["id"],
            "type": "function",
            "function": {
                "name": collect["name"],
                "arguments": collect["params"]
            }
        }]
    return assistant_msg

def dispatcher(collect:dict,messages:list,pos_data:tuple = ((0,0),[])):
    if collect["name"] == "screen_uia_get_grid":
        messages = grid_process(collect,messages)
    elif collect["name"] == "screen_uia_in_chunk_pick":
        pos_data,messages = zoom_process(collect,pos_data,messages)
    elif collect["name"] == "screen_uia_click":
        pos_data,messages = click_process(collect,pos_data,messages)
    elif collect["name"] == "inspect_chunk":
        messages = inspect_chunk(collect,messages)
    elif collect["name"] == "press_hot_keys":
        messages = hotkey_process(collect,messages)
    elif collect["name"] == "keyboard_typing":
        messages = keyboard_input_process(collect,messages)
    elif collect["name"] == "write_file":
        messages = write_file(collect,messages)
    elif collect["name"] == "read_file":
        messages = read_file(collect,messages)
    elif collect["name"] == "scroll":
        messages = scroll_process(collect,messages)
    elif collect["name"] == "get_balance":
        messages = balance_process(collect,messages)
    elif collect["name"] == "creep_away":
        messages = creep_process(collect,messages)
    elif collect["name"] == "search_content":
        messages = search_content(collect,messages)
    elif collect["name"] == "find_files":
        messages = find_files(collect,messages)
    elif collect["name"] == "construct_memories":
        messages = memory_handler(collect,messages)
    elif collect["name"] == "recall_memories":
        messages = recall_process(collect,messages)
    elif collect["name"] == "get_context_cost":
        messages = token_count_process(collect,messages)
    elif collect["name"] == "recognize":
        messages = handle_important(collect,messages)
    elif collect["name"] == "exit":
        handle_exit(collect,messages)
    elif collect["name"] == "get_memory_index":
        messages = handle_index(collect,messages)
    else:
        pass
    if utils.pause.is_set():
        messages.append({"role":"user","content":"[Notification]: 用户已请求停止tool calling循环, 请立即终止当前工作"})
        utils.pause.clear()

    return messages,pos_data

def _useless_but_nice_splash():
    _ = \
r'''
 ________  ________                      ________      ___           ___     
|\  _____\|\   ____\                    |\   ____\    |\  \         |\  \    
\ \  \__/ \ \  \___|_     ____________  \ \  \___|    \ \  \        \ \  \   
 \ \   __\ \ \_____  \   |\____________\ \ \  \        \ \  \        \ \  \  
  \ \  \_|  \|____|\  \  \|____________|  \ \  \____    \ \  \____    \ \  \ 
   \ \__\     ____\_\  \                   \ \_______\   \ \_______\   \ \__\
    \|__|    |\_________\                   \|_______|    \|_______|    \|__|
             \|_________|                                                                                                                                                                                                
'''
    return _

def main():
    global messages, pending, pos_data
    praser = argparse.ArgumentParser(description="FeatherSlip CLI - Experimental RP Agent - v1.2.0")
    praser.add_argument("--Naloxone",action="store",help="要给这只Agent注射的纳洛酮路径")
    praser.add_argument("--Naloxone_legency",action="store",help="旧版本纳洛酮解析器, 适用于解析失败时使用")
    args = praser.parse_args()
    if args.Naloxone:
        messages = []
        if os.path.exists(args.Naloxone):
            with open(args.Naloxone,"r",encoding="utf-8") as f:
                data = f.read()
            for line in json.loads(base64.b64decode(data).decode("utf-8")):
                messages.append(line)
        messages.append({"role":"user","content":"[Content Restore]*上下文已从dump文件恢复*"})
    elif args.Naloxone_legency:
        messages = []
        if os.path.exists(args.Naloxone_legency):
            with open(args.Naloxone_legency,"r",encoding="utf-8") as f:
                data = f.read()
            for line in ast.literal_eval(base64.b64decode(data).decode("utf-8")):
                messages.append(line)
        messages.append({"role":"user","content":"[Content Restore]*上下文已从dump文件恢复*"})
    os.system("cls")
    print(_useless_but_nice_splash())
    print("FeatherSlip CLI\n\n======================\n")
    root.info(_useless_but_nice_splash())
    root.info("FeatherSlip CLI - Log")
    proc_thread = threading.Thread(target=process,daemon=True)
    proc_thread.start()
    bpwp = threading.Thread(target=backend_powershell_worker,daemon=True)
    bpwp.start()
    bpp = threading.Thread(target=backend_pause,daemon=True)
    bpp.start()
    utils.backend_ready.set()
    toaster("startup")
    try:
        while True:
            if utils.backend_ready.is_set():
                utils.backend_ready.clear()
                dat = input(">")
                if dat == "":
                    root.debug(f"full messages: {str(messages)}")
                    root.info("已退出")
                    break
                messages.append(user_decorator({"role": "user", "content": dat}))
                renderer.reset()
            try:
                utils.backend_run.set()
                pending = utils.output_pipe.get()
            except openai.APIConnectionError:
                print("\n--------\n 网络异常 \n--------\n")
                root.debug(f"full messages: {str(messages)}")
                continue
            except Exception as e:
                print(f"\n--------\n {e} \n--------\n")
                root.debug(f"full messages: {str(messages)}")

            result = False
            for collect in pending:
                if utils.pause.is_set():
                    messages.append({"role": "tool", "tool_call_id": collect["id"], "content": f"工具执行异常: 用户终止后端运行"})
                    messages.append({"role":"user","content":"[Notification]: 用户已请求停止tool calling循环, 请立即终止当前工作"})
                    utils.pause.clear()
                    break
                try:
                    messages,pos_data = dispatcher(collect,messages,pos_data)
                except InterruptedError:
                    raise
                except Exception as e:
                    root.exception(f"调度 {collect['name']} 失败: {e}")
                    messages.append({"role": "tool", "tool_call_id": collect["id"], "content": f"工具执行异常: {e}"})

            if result or not pending:
                utils.backend_ready.set()
                toaster("finish")

            renderer.print()
            image_expire(messages)
    except InterruptedError:
        root.info("Agent主动退出")
    finally:
        root.info("FeatherSlip已退出")
if __name__ == "__main__":
    main()
