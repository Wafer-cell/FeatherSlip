TOOLS = [
    {
        "type":"function",
        "function":{
            "name":"read_file",
            "description":"读取位于该路径的文件内容(非二进制)并返回",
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
            "name":"screen_uia_rough_pick",
            "description":"捕获当前用户屏幕, 并覆盖若干坐标格与对应坐标网格编号",
            "parameters":{
                "type":"object",
                "properties":{
                    "position":{
                        "type":"string",
                        "pattern": "^[A-Z][0-9]$",
                        "description":"目标所在格子编号，格式为大写字母+数字，如 A3"
                    }
                },
                "required":["position"]
            }
        }
    },
    {
        "type":"function",
        "function":{
            "name":"screen_uia_accurater_pick",
            "description":"在粗选中选中的格子上进行二次标记, 使用圆点进行位置标注(左上角圆点为[0,0]坐标点)",
            "parameters":{
                "type":"object",
                "properties":{
                    "position":{
                        "type":"array",
                        "description":"选中的坐标点"
                    }
                },
                "required":["position"]
            }
        }
    }
]