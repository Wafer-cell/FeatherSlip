TOOLS = [
    {
        "type":"function",
        "function":{
            "name":"read_file",
            "description":"读取位于该路径的文件内容(非dll/exe/dat类原始二进制)并返回",
            "parameters":{
                "type":"object",
                "properties":{
                    "file_path":{
                        "type":"string",
                        "description":"指向该文件的绝对路径",
                    }
                },
                "required": ["file_path"]
            }
        }
    },
    {
        "type":"function",
        "function":{
            "name":"read_image",
            "description":"读取任意图片文件(png/jpg/jpeg/webp/bmp/gif等), 自动缩放后作为图片送入上下文。用于看图、读截图里的文字、检查美术素材",
            "parameters":{
                "type":"object",
                "properties":{
                    "file_path":{
                        "type":"string",
                        "description":"指向该图片文件的绝对路径"
                    },
                    "note":{
                        "type":"string",
                        "description":"给这张图的一句提示, 例如: 这是报错截图, 重点看最后一行。"
                    },
                    "max_side":{
                        "type":"integer",
                        "description":"长边缩放上限, 默认1568, 范围256~4096。要读极小的文字可以调大"
                    }
                },
                "required":["file_path"]
            }
        }
    },
    {
        "type":"function",
        "function":{
            "name":"write_file",
            "description":"向指定路径的文件内写入纯文本内容, 不支持docx/xlsx等特殊格式文件",
            "parameters":{
                "type":"object",
                "properties":{
                    "file_path":{
                        "type":"string",
                        "description":"指向该文件的绝对路径"
                    },
                    "content":{
                        "type":"string",
                        "description":"要写入的内容",
                    },
                    "mode":{
                        "type":"string",
                        "enum": ["append", "write"],
                        "description":"对文件写入的模式, 支持(不包括单引号): 'append' (在原内容后追加)、'write' (直接覆盖, 可创建文件)"
                    }
                },
                "required": ["file_path","content","mode"]
            }
        }
    },
    {
        "type":"function",
        "function":{
            "name":"screen_uia_get_grid",
            "description":"捕获用户屏幕，划分网格并标记 自动化点击的第一步",
            "parameters":{
                "type":"object",
                "properties":{
                    "screenshot":{
                        "type":"boolean",
                        "description":"若为true则会仅捕获屏幕, 不进行网格划分"
                    }
                },
                "required":["screenshot"]
            }
        }
    },
    {
        "type":"function",
        "function":{
            "name":"screen_uia_in_chunk_pick",
            "description":"在给定了大网格的坐标数据后会返回一张对应区域的切块图(上面会标出很多带有坐标的红色圆点, 即最终的点击位置), 自动化点击的第三步",
            "parameters":{
                "type":"object",
                "properties":{
                    "position":{
                        "type":"string",
                        "pattern": "^[A-Z][0-9]$",
                        "description":"包含目标物(不完整也没关系)的区块编号(格式为大写字母+数字), 单次限单区块, 不可同时传入多个区块"
                    }
                },
                "required":["position"]
            }
        }
    },
    {
        "type":"function",
        "function":{
            "name":"inspect_chunk",
            "description":"检查当前选中区块是否为任务需要的区块, 自动化点击的第二步",
            "parameters":{
                "type":"object",
                "properties":{
                    "position":{
                        "type":"string",
                        "pattern": "^[A-Z][0-9]$",
                        "description":"需要检查区块的大写字母-数字坐标, 单次限单区块, 不可同时传入多个区块"
                    }
                },
                "required":["position"]
            }
        }
    },
    {
        "type":"function",
        "function":{
            "name":"screen_uia_click",
            "description":"在指定字母-数字坐标位置进行一次点击, 自动化点击的最后一步 (但请注意, click只能点击区块内的坐标, 若要跨区块点击请重新从第一步(获取屏幕网格)开始)",
            "parameters":{
                "type":"object",
                "properties":{
                    "position":{
                        "type":"string",
                        "pattern": r"^[a-z]\d{1,2}$",
                        "description":"点击位置圆点的小写字母-数字坐标"
                    },
                    "key_attr":{
                        "type":"string",
                        "enum": ["left_single", "left_double","right","middle"],
                        "description":"选择点击效果, 如双击等"
                    }
                },
                "required":["position","key_attr"]
            }
        }
    },
    {
        "type":"function",
        "function":{
            "name":"press_hot_keys",
            "description":"模拟按下对应组合键(单键亦可)",
            "parameters":{
                "type":"object",
                "properties":{
                    "keys":{
                        "type":"string",
                        "description":"欲按下的热键组合, 字母全部小写以及使用+进行连接(例: win+r)"
                    }
                },
                "required":["keys"]
            }
        }
    },
    {
        "type":"function",
        "function":{
            "name":"keyboard_typing",
            "description":"模拟键盘在光标所在处进行输入",
            "parameters":{
                "type":"object",
                "properties":{
                    "characters":{
                        "type":"string",
                        "description":"欲输入的内容, 中英均可"
                    }
                },
                "required":["characters"]
            }
        }
    },
    {
        "type":"function",
        "function":{
            "name":"scroll",
            "description":"向上或向下滚动若干单位(建议大于100, 否则可能不明显)",
            "parameters":{
                "type":"object",
                "properties":{
                    "tick":{
                        "type":"integer",
                        "description":"滚轮滚动刻度, 正数为上负数为下"
                    }
                },
                "required":["tick"]
            }
        }
    },
    {
        "type":"function",
        "function":{
            "name":"get_balance",
            "description":"获取用户当前API余额",
            "parameters":{
                "type":"object",
                "properties":{}
            }
        }
    },
    {
        "type":"function",
        "function":{
            "name":"creep_away",
            "description":"(让用户)滚出去(字面上的)",
            "parameters":{
                "type":"object",
                "properties":{
                    "mode":{
                        "type":"string",
                        "enum":["lock","hide","scream","scream_extreme"],
                        "description":"控制“怎么让用户滚出去” (lock是进入windows锁屏(在windows正式锁屏的同时你会收到tool反馈); hide是最小化所有窗口; scream是让电脑发出3s的频率为2000Hz的Beep; scream_extreme是让电脑发出6s的频率为3000Hz的Beep)) "
                    }
                },
                "required":["mode"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "search_content",
            "description": "在指定目录下的文件内容中搜索文本或正则表达式（类似 grep）。返回格式为 '文件路径:行号:匹配内容'。",
            "parameters": {
                "type": "object",
                "properties": {
                    "pattern": {
                        "type": "string",
                        "description": "要搜索的文本或正则表达式，例如 'self_exit' 或 'def\\\\s+process'"
                    },
                    "path": {
                        "type": "string",
                        "description": "搜索的根目录绝对路径"
                    },
                    "glob": {
                        "type": "string",
                        "description": "文件类型过滤，单个 glob 模式，ripgrep 语法如 '*.py'，或用大括号匹配多种 '{*.py,*.md}'。不传则搜索所有文件"
                    },
                    "head_limit": {
                        "type": "integer",
                        "description": "最多返回的匹配行数，默认 30，防止上下文爆炸"
                    },
                    "case_insensitive": {
                        "type": "boolean",
                        "description": "是否忽略大小写，默认 false"
                    }
                },
                "required": ["pattern", "path"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "find_files",
            "description": "在指定目录下递归查找文件名或路径匹配指定 glob 模式的文件（类似 find）。返回绝对路径列表。",
            "parameters": {
                "type": "object",
                "properties": {
                    "root": {
                        "type": "string",
                        "description": "搜索的根目录绝对路径"
                    },
                    "pattern": {
                        "type": "string",
                        "description": "glob 模式，例如 '*.py'、'**/*.md'"
                    },
                    "exclude": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "要排除的目录或文件名模式，例如 ['.venv', 'node_modules', '.git']"
                    },
                    "max_depth": {
                        "type": "integer",
                        "description": "最大递归深度，不传则不限制"
                    },
                    "max_results": {
                        "type": "integer",
                        "description": "最多返回的结果数，默认 50，防止上下文爆炸"
                    },
                    "case_insensitive": {
                        "type": "boolean",
                        "description": "是否忽略大小写，默认 false。注意本参数会被取反后传给底层的 case_sensitive"
                    }
                },
                "required": ["root", "pattern"]
            }
        }
    },
    {
        "type":"function",
        "function":{
            "name":"construct_memories",
            "description":"调用后会对当前完整上下文窗口进行归档并存储(仅读取当前上下文)",
            "parameters":{
                "type":"object",
                "properties":{
                    "exclude":{
                        "type":"array",
                        "items":{"type":"string"},
                        "description":"一些你不想记住的事情, 需要你给它们起一个相关联的名字, 否则无法进行剔除"
                    },
                    "important":{
                        "type":"array",
                        "items":{"type":"string"},
                        "description":"一些你觉得重要的事情, 同样需要你给它们起个相关联的名字"
                    }
                },
            }
        }
    },
    {
        "type":"function",
        "function":{
            "name":"recall_memories",
            "description":"从记忆库中调取对应记忆数据(如已归档)",
            "parameters":{
                "type":"object",
                "properties":{
                    "date":{
                        "type":"string",
                        "description":"要进行回忆的日期(格式如:yyyy-mm-dd)"
                    },
                    "session":{
                        "type":"number",
                        "description":"同一日内可能存在多轮会话, 在此处指定会话编号"
                    }
                },
            }
        }
    },
    {
        "type":"function",
        "function":{
            "name":"get_context_cost",
            "description":"获取当前上下文窗口总token计数与当前模型上下文窗口占用百分比",
            "parameters":{
                "type":"object",
                "properties":{}
            }
        }
    },
    {
        "type":"function",
        "function":{
            "name":"exit",
            "description":"通过raise定制异常的方式退出终端(会dump当前的上下文列表)",
            "parameters":{
                "type":"object",
                "properties":{}
            }
        }
    },
    {
        "type":"function",
        "function":{
            "name":"recognize",
            "description":"另一种比较特殊的记忆, 会在启动时直接注入prompt. 适合保存一些值得持续记忆的内容(仅会注入一次, 要更新需要重启)",
            "parameters":{
                "type":"object",
                "properties":{
                    "key":{
                        "type":"string",
                        "description":"要记住的项目名"
                    },
                    "value":{
                        "type":"string",
                        "description":"要记住项目的具体内容"
                    },
                    "mode":{
                        "type":"string",
                        "description":"操作模式(write一个已存在的数据条目会覆盖其内容)",
                        "enum":["write","delete"]
                    }
                },
                "required":["key","value","mode"]
            }
        }
    },
    {
        "type":"function",
        "function":{
            "name":"get_memory_index",
            "description":"按日期列出归档目录: 每天最近15条事件标题, 一天里有多场会话时按 session 分列(每场至少露一条), 更早的日期只给条数。用于判断哪一天值得 recall(标题比日期更有指向性, 别只靠 system prompt 里那句日期), 也可在 recall 落空后换一天再查。输出约 2-3k 字符, 不随天数增长",
            "parameters":{
                "type":"object",
                "properties":{}
            }
        }
    },
    {
        "type":"function",
        "function":{
            "name":"web_search",
            "description":"联网搜索",
            "parameters":{
                "type":"object",
                "properties":{
                    "query":{
                        "type":"string",
                        "description":"搜索词, 支持 site:、-site:、引号等搜索语法。必须为 1～128 个 Unicode 字符，且不能全为空白. 详细语法在web_search_help中"
                    },
                    "count":{
                        "type":"number",
                        "description":"需要的条目数(最大50条)"
                    },
                    "origin":{
                        "type":"string",
                        "description":"触发搜索的用户问题原文, 建议传入, 以提高搜索意图准确度"
                    }
                },
                "required":["query","count"]
            }
        }
    },
    {
        "type":"function",
        "function":{
            "name":"web_search_help",
            "description":"获取联网搜索的语法帮助",
            "parameters":{
                "type":"object",
                "properties":{}
            }
        }
    },
    {
        "type":"function",
        "function":{
            "name":"web_fetch",
            "description":"抓取指定网页的内容 (返回Markdown)",
            "parameters":{
                "type":"object",
                "properties":{
                    "url":{
                        "type":"string",
                        "description":"要抓取的URL, 不能处理携带用户名和密码的URL"
                    }
                },
                "required":["url"]
            }
        }
    },
    {
        "type":"function",
        "function":{
            "name":"ptc",
            "description":"设计并执行PTC",
            "parameters":{
                "type":"object",
                "properties":{
                    "code":{
                        "type":"string",
                        "description":"要写入的python程序(PTC引擎, 但只能执行python程序), 要求输出走print或stdout, 输入硬编码(本质开subprocess执行python脚本并将输出原样输出)"
                    },
                    "level":{
                        "type":"string",
                        "description":"选择ptc执行时的等级(normal为使用常规权限, 无需特别审核; high为使用管理员权限运行, 需要用户二次确认)",
                        "enum":["normal","high"]
                    },
                    "timeout":{
                        "type": "number",
                        "description":"执行超时(单位: 秒, 会被夹在 1 ~ 900 之间), 正常任务给 30~120 就够",
                    }
                },
                "required":["code","level","timeout"]
            }
        }
    },
    {
        "type":"function",
        "function":{
            "name":"set_active_invoke",
            "description":"配置自动唤醒",
            "parameters":{
                "type":"object",
                "properties":{
                    "interruption":{
                        "type":"string",
                        "description":"自动唤醒条件(focus_change为当前焦点窗口改变时唤醒; timer为在设定时间后唤醒)",
                        "enum":["timer","focus_change"]
                    },
                    "timeout":{
                        "type":"number",
                        "description":"(仅timer中断可用)设定x秒后唤醒你"
                    }
                },
                "required":["interruption"]
            }
        }
    },
    {
    "type": "function",
    "function": {
        "name": "ida_decompile",
        "description": "反编译 IDA 当前数据库里的一个函数, 返回 Hex-Rays 的 C 伪代码。address 支持 0x 十六进制或函数名, 留空则取 IDA 光标所在函数。分析二进制优先用这个, 不要先反汇编。",
        "parameters": {
            "type": "object",
            "properties": {
                "address": {
                    "type": "string",
                    "description": "函数地址(如 0x140001000)或函数名; 留空=当前光标所在函数"
                }
            }
        }
    }
},
    {
    "type": "function",
    "function": {
        "name": "ida_xrefs",
        "description": "查交叉引用: 谁调用了目标(callers)和它调用了谁(callees)。用于顺着调用链上下走。address 留空则取当前函数。",
        "parameters": {
            "type": "object",
            "properties": {
                "address": {
                    "type": "string",
                    "description": "函数地址或函数名; 留空=当前光标所在函数"
                }
            }
        }
    }
},
    {
    "type": "function",
    "function": {
        "name": "ida_functions",
        "description": "列出或搜索数据库里的函数。filter 为空时按 offset/count 分页列出全部; 非空时按函数名/地址做不区分大小写的子串匹配。返回 {address,name} 列表。函数多时先用 filter 缩小范围再分页。",
        "parameters": {
            "type": "object",
            "properties": {
                "filter": {
                    "type": "string",
                    "description": "函数名/地址子串; 空字符串=不过滤"
                },
                "offset": {
                    "type": "integer",
                    "description": "从第几条开始(默认0)"
                },
                "count": {
                    "type": "integer",
                    "description": "返回多少条(默认100, 0=剩余全部)"
                }
            }
        }
    }
},
    {
    "type": "function",
    "function": {
        "name": "ida_strings",
        "description": "搜索数据库里的字符串。filter 为不区分大小写的子串, 或 /正则/ 形式; 空字符串=不过滤。用来从报错文案、URL、注册表路径、格式串反查代码位置。",
        "parameters": {
            "type": "object",
            "properties": {
                "filter": {
                    "type": "string",
                    "description": "子串或 /正则/; 空字符串=不过滤"
                },
                "offset": {
                    "type": "integer",
                    "description": "从第几条开始(默认0)"
                },
                "count": {
                    "type": "integer",
                    "description": "返回多少条(默认100)"
                }
            }
        }
    }
},
    {
    "type": "function",
    "function": {
        "name": "ida",
        "description": "IDA 通用兜底入口, 直接调 IDA 插件的任意 JSON-RPC 方法。常用方法: disassemble_function(address) 反汇编 | rename_function(function_address,new_name) 改函数名 | set_comment(address,comment) 加注释 | set_function_prototype(function_address,prototype) 改原型 | get_metadata() 库信息 | get_function_by_name(name) | get_function_by_address(address) | get_entry_points() | list_imports/list_globals/list_local_types | get_stack_frame_variables(address) | read_memory_bytes(address) | data_read_string(address) | declare_c_type(decl) | get_defined_structures | list_strings(offset,count) | convert_number(text)。注意: rename/set_comment/set_function_prototype/declare_c_type/patch_address_assembles 会真实改写 IDB, 调用前先在回复里说清楚改什么。",
        "parameters": {
            "type": "object",
            "properties": {
                "tool": {
                    "type": "string",
                    "description": "方法名, 例如 disassemble_function"
                },
                "args": {
                    "type": "object",
                    "description": "该方法需要的参数对象, 例如 {\"address\":\"0x140001000\"}"
                }
            },
            "required": [
                "tool"
            ]
        }
    }
},
    {
    "type": "function",
    "function": {
        "name": "ida_raw",
        "description": "在 IDA 主线程里执行任意 IDAPython 代码, 拿回 print 的输出。给固定方法覆盖不到的一次性任务用: 批量遍历/批量改名、自写启发式搜索、结构体自动重建、统计导出。命名空间已注入 idaapi idc idautils ea here 以及 ida_bytes/ida_funcs/ida_name/ida_hexrays 等常用模块; ea 是执行那一刻的光标地址。用 print 输出结果, 或给 __result__ 赋一个可 JSON 序列化的值单独回传。注意: 代码改库(改名/改类型/打补丁)会真实落盘; 不要写死循环, 它卡住的是 IDA 主线程, 只能强杀进程。",
        "parameters": {
            "type": "object",
            "properties": {
                "code": {
                    "type": "string",
                    "description": "要执行的 IDAPython 代码。例: print(hex(ea)); print(ida_funcs.get_func_qty())"
                },
                "timeout": {
                    "type": "integer",
                    "description": "HTTP 等待秒数(默认120)。不是代码执行超时, 代码卡住时仍然只能强杀 IDA"
                }
            },
            "required": [
                "code"
            ]
        }
    }
},]
