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
            "name":"write_file",
            "description":"向指定路径的文件内写入内容, docx文件请使用'write_docx'工具, 本工具不支持写入docx文件",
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
                        "description":"对文件写入的模式, 支持(不包括单引号): 'append' (在原内容后追加)、'write' (直接覆盖)"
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
                "properties":{}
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
                        "pattern": "^[a-z][0-9]$",
                        "description":"点击位置圆点的大写字母-数字坐标"
                    }
                },
                "required":["position"]
            }
        }
    },
    {
        "type":"function",
        "function":{
            "name":"press_hot_keys",
            "description":"模拟按下对应组合键",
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
            "description":"模拟键盘进行打字",
            "parameters":{
                "type":"object",
                "properties":{
                    "characters":{
                        "type":"string",
                        "description":"欲输入的内容, 中英均可"
                    }
                },
                "required":["keys"]
            }
        }
    }
]