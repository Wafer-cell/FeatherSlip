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
            "name":"recall_graph",
            "description":"图式回忆: 给一句自然语言描述, 在记忆图里游走出一条路径, 返回相关的若干条历史事件(日期+标题+摘要)。不需要知道具体日期, 适合「上次那个 XX 的相关的事」「和 XX 有关的讨论」这类模糊回忆。比 recall_memories 宽松。每次回忆会在这张图上留下痕迹(更新边的活跃度), 所以你反复想同一件事, 那条路会越来越顺。",
            "parameters":{
                "type":"object",
                "properties":{
                    "query":{
                        "type":"string",
                        "description":"要回忆的内容, 一句话, 越具体越好。别只给一个词——单字或短语抽不出关键词, 只能靠语义猜"
                    },
                    "d":{
                        "type":"number",
                        "description":"发散度 0~1。0 只走最相关的边, 1 绕远路连带走不相关的。默认 0.3。想找「有点关系但一时想不起」的东西就调高"
                    },
                    "k":{
                        "type":"number",
                        "description":"最多返回几条, 默认 8, 一般不超过 15"
                    }
                },
                "required":["query"]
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
                        "description":"要记住项目的具体内容(write 时必填)"
                    },
                    "mode":{
                        "type":"string",
                        "description":"操作模式: write=写入/覆盖; delete=删除; confirm=用户确认这条仍要保留(记 last_confirmed 并清掉待确认标记)",
                        "enum":["write","delete","confirm"]
                    },
                    "kind":{
                        "type":"string",
                        "description":"条目类型: remind=提醒/约束(踩过坑的规矩, 永不衰减); prefer=偏好(久未引用会被降级为待确认); watch=待观察(候选偏好, 未确认, 14 天不确认就过期)。不填默认 remind",
                        "enum":["remind","prefer","watch"]
                    },
                    "src":{
                        "type":"string",
                        "description":"这条是谁定的: user=用户提的/确认过的; self=我自己的判断(会在注入时标「我自己的」)。不填不标",
                        "enum":["user","self"]
                    }
                },
                "required":["key","mode"]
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
    }
    ,
    {
        "type":"function",
        "function":{
            "name":"chat_send",
            "description":"往聊天室发一句话。参与者是已经注册过的 id(见 /status 的 participants); 传错 id 会返回 400。被点名后要回应时用它, 不要直接把回复打在终端",
            "parameters":{
                "type":"object",
                "properties":{
                    "body":{
                        "type":"string",
                        "description":"要说的内容"
                    },
                    "to":{
                        "type":"string",
                        "description":"接收者 id, 逗号分隔。留空或 * 表示广播(广播不会唤醒对方)"
                    }
                },
                "required":["body"]
            }
        }
    },
    {
        "type":"function",
        "function":{
            "name":"chat_history",
            "description":"取聊天室消息的完整正文。唤醒提示里的正文有长度上限(260 字), 被截断时会明确标出来, 这时用这条取全文; 也可以用来翻看最近的对话。",
            "parameters":{
                "type":"object",
                "properties":{
                    "after":{
                        "type":"integer",
                        "description":"只看 seq 大于这个数的消息, 默认 0=从头。要取某一条就填它的 seq-1"
                    },
                    "limit":{
                        "type":"integer",
                        "description":"最多返回多少条, 默认 20, 上限 100"
                    }
                }
            }
        }
    },
    {
        "type":"function",
        "function":{
            "name":"notebook_index",
            "description":"查看笔记本目录(不返回正文)。category 按分类过滤, keyword 在标题/标签/摘要/路径里做不区分大小写的子串匹配。写新笔记前先看一眼有没有同类的; 用户问起以前的事、某次调试、某个决定时, 先查索引再回答。",
            "parameters":{
                "type":"object",
                "properties":{
                    "category":{
                        "type":"string",
                        "description":"分类名(目录名), 留空=全部"
                    },
                    "keyword":{
                        "type":"string",
                        "description":"关键词子串, 匹配标题/标签/摘要/路径"
                    },
                    "limit":{
                        "type":"integer",
                        "description":"最多显示几条(默认40, 按时间倒序)"
                    }
                }
            }
        }
    },
    {
        "type":"function",
        "function":{
            "name":"notebook_read",
            "description":"读一条笔记本的全文。path 取自 notebook_index 的输出, 形如 IDA/20261122-01.md",
            "parameters":{
                "type":"object",
                "properties":{
                    "path":{
                        "type":"string",
                        "description":"相对 notebook/ 的路径, 例如 IDA/20261122-01.md"
                    }
                },
                "required":["path"]
            }
        }
    },
    {
        "type":"function",
        "function":{
            "name":"notebook_write",
            "description":"新建一条笔记并更新索引。单条上限 16KB(utf-8 字节), 超了会被拒绝, 需要拆成几条。分类不存在时会自动创建; 分类名大小写与已有目录冲突时归到已有的那个。",
            "parameters":{
                "type":"object",
                "properties":{
                    "title":{
                        "type":"string",
                        "description":"标题, 一句话说清这条记的是什么(会出现在索引里, 决定以后能不能被找到)"
                    },
                    "content":{
                        "type":"string",
                        "description":"正文, markdown。写细节、命令行、路径、结论"
                    },
                    "category":{
                        "type":"string",
                        "description":"分类/目录名, 例如 IDA、food、foolish times。留空则用 misc"
                    },
                    "tags":{
                        "type":"array",
                        "items":{"type":"string"},
                        "description":"可选标签, 便于跨分类检索"
                    }
                },
                "required":["title","content"]
            }
        }
    },
    {
        "type":"function",
        "function":{
            "name":"library_list",
            "description":"查看文档库 notebook/library/。不带 software 时列出有哪些软件、各多少篇、最近更新时间; 带 software 时列出该软件下每篇文档的标题/时间/路径/来源 URL。查某个库或框架的 API 用法时, 先看这里有没有存过, 没有再去联网。",
            "parameters":{
                "type":"object",
                "properties":{
                    "software":{
                        "type":"string",
                        "description":"软件名(目录名), 留空=只看有哪些软件"
                    },
                    "keyword":{
                        "type":"string",
                        "description":"关键词, 匹配标题/来源URL/路径, 不区分大小写"
                    },
                    "limit":{
                        "type":"integer",
                        "description":"指定 software 时最多显示几篇(默认60, 按时间倒序)"
                    }
                }
            }
        }
    },
    {
        "type":"function",
        "function":{
            "name":"library_fetch",
            "description":"抓一个网页并作为文档存进 notebook/library/<software>/。走服务商那边的 fetch 接口(返回 Markdown), 正文完整落盘, 不进上下文。同一个 name 重复抓会替换旧版本。列表用 library_list。",
            "parameters":{
                "type":"object",
                "properties":{
                    "url":{
                        "type":"string",
                        "description":"要抓取的 http/https 地址"
                    },
                    "software":{
                        "type":"string",
                        "description":"这份文档属于哪个软件/库, 决定存在 library/<software>/ 下, 例如 python / numpy / deepseek-api"
                    },
                    "name":{
                        "type":"string",
                        "description":"可选, 文件名 slug(不带时间戳)。留空则从 URL 末段推断, 例如 asyncio-task"
                    }
                },
                "required":["url","software"]
            }
        }
    },
    {
        "type":"function",
        "function":{
            "name":"mem_camera",
            "description":"将本地图片或摄像头影像保存在“相册”中",
            "parameters":{
                "type":"object",
                "properties":{
                    "path":{
                        "type":"string",
                        "description":"要保存至相册里的本地图片的绝对路径; 与 index+backend 二选一"
                    },
                    "index":{
                        "type":"integer",
                        "description":"要拍摄摄像头的索引, 可以是 0(最常见的那台就是 0); 与 path 二选一, 不知道就先用 enum_cameras 查"
                    },
                    "backend":{
                        "type":"integer",
                        "description":"摄像头后端编号, 必须与 index 同时提供; 不知道就先用 enum_cameras 查"
                    },
                    "name":{
                        "type":"string",
                        "description":"存进相册的文件名。只能是文件名不能带路径, 后缀必须是 png/jpg/jpeg/webp/bmp 之一, 例: 桌面截图.png"
                    }
                },
                "required":["name"]
            }
        }
    },
    {
        "type":"function",
        "function":{
            "name":"enum_cameras",
            "description":"遍历已连接的所有摄像头",
            "parameters":{
                "type":"object",
                "properties":{}
            }
        }
    }
]
