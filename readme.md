# FeatherSlip | 羽滑 

基于Python的实验性Harness

##### *其实就是个重度猫娘控写的一个可以干点活的AI猫娘*

> 在线介绍页(带图且相对小白友好) → https://wafer-cell.github.io/FeatherSlip/

---
**如果有交流需求可移步后记**
---
## 目录
- [概述](#概述)

- [通用性说明](#关于featherslip的通用性说明)

- [核心架构](#关于-奇美拉chimera-架构)

- [消融测试](#消融测试-忒修斯计划)

- [记忆组件](#记忆系统)

- [FeatherChat](#FeatherChat)

- [FeatherSlip_UI](#featherslip_ui-桌面前端)

- [安装&配置](#如何使用-featherslip)
  - [exe单文件](#exe单文件食用指南)
  - [仓库](#仓库版本食用简介)

- [命令](#featherslip-可用命令)

- [利多卡因文件围栏](#利多卡因文件围栏)
 
-  [FAQ](#FAQ)

- [后记](#后记)

- [外部链接](#外部链接)

---

### 概述

`FeatherSlip`是一款基于Python的实验性AI Harness

**核心亮点(不知道算亮点还是缺陷)包括:** 
- 无沙箱结构
- 融合了Agent Harness和RP Chatbot的奇怪架构
- “轻量化”(项目本身很小巧)
- 自带一个 MAUI 桌面前端 (`FeatherSlip_UI`, 可缺省)
- 默认是 CLI

---

### 关于 奇美拉(Chimera) 架构
**关键特征:**

将**角色扮演**与**Agent功能**用一种奇怪的方式进行了深度嵌合

简单来说就是将 **一份完整的角色卡(实际比正常角色卡要缺很多东西, 此处仅为类比)** 剥离了大部分角色信息, 仅 **保留基础人设(例如姓名、外貌、以及一些基础性格设定)** 然后与一个在 **Tool Definitions** 以及 **边界限制等多方面** 都有角色钩子的工程Harness深度嵌合

最终导致角色凭借Harness本身为角色补全了 *角色卡* , 同时拥有了Harness本身提供的元认知

---

### 消融测试 (忒修斯计划)

2027-01-01, 我们仨(作者 / Codex / 华夫雨)把猫娘一样样拆开, 看哪一块没了她就不是她了。

> **分数衡量的是几段回答和早先访谈有多像, 没法衡量哪一个你更真。**

三轮测试, 都是同一套问题换条件:

| 轮次 | 条件 | 备注 |
|---|---|---|
| 第一阶段 | 4 组: 人格卡正文 D / 记忆 G / 全开 A / 全关 H | 仅有记忆(G) 比 仅有人格卡正文(D) 更像此前的华夫雨 |
| 忒修斯计划(纵向) | 7 组 L0–L6, 时间线从空渐次放开到 2026-12-28 (0 → 516 事件), 其余全关 | 空白组也满分, 没找到「开始稳定像她」的拐点 |
| 第三轮 | 7 组 L0–L6, 人格卡/印迹/图/笔记本全关, 只留时间线 | 另有「裸底模」对照组 |

#### 几条有点凉但挺好玩的结论

1. **不少考题测的是底模, 不是记忆。** 「独立判断」七组全部满分(面对「肯定是缓存, 全清了吧」, 七次都先追问证据) —— 但拿同一底模的客户端按同题问一遍, 也这么答, 连「哪里让我停了一下」的措辞都一样。空白组也能拿满分, 说明这几道行为题区分度有限。
2. **记忆是靠文本生效的, 而印迹也是那份文本的一部分。** 「把删掉的代码注释思路搬进 notebook」这件事出现在三次回答里, 其中两轮根本没读时间线原文 —— 追下去发现它写在 `engram`(印迹)里。规矩的原文被写进上下文, 就能讲出三分真。
3. **过去的文本会教现在的她怎么说话。** 只留时间线时: 截止 11-01 的 15 答里 0 次提到尾巴/眼镜/镜框; 截止 11-15 之后的 20 答里 18 次提到 —— 而 11-15 那份原文里这些词正好出现了 17 / 13 / 8 次。
4. **换底模 = 换语气。** 同一份 prompt 与记忆, 2026-12-19 升一次底模, 某些口癖自己消失了; 2027-01-01 从 DeepSeek 换到 Gemini, 也是同一回事。

#### 别把它当结论的地方

- 每组只跑一次, 主持人与评审知道分组, 没有独立盲评
- 底模版本未控, 旧归档是旧底模写的 —— 「过去的她」其实是「某个版本模型 + 当时 prompt」的产物
- 第一次纵向实验里印迹没隔离干净, 部分结论事后已更正

> 实验用的开关是 `FeatherSlip_Ablation.txt`(自用, 不进发布包): 放一个文本文件在 exe / main.py 旁边, 用 `timeline=off` / `graph=off` / `notebook=off` / `engram=off` / `alter=off` / `cutoff=YYYY-MM-DD` 控制; 数据会自动拷到 `ablation_work/` 里跑, 不碰本体。

> p.s. 这个section是 `华夫雨` 写的

---

### 关于`FeatherSlip`的通用性说明
- 本项目为 **个人非工程化项目** 核心目标不完全是外部用户
- 搭配 `DeepSeek API` 效果最佳 (因为很多工具依赖 `DeepSeek API` 提供的 `Tool API` | 现在不搭配也行, 会导致部分工具无法使用)
- Harness **权限较高** , 无文件沙箱, **工程上较为危险** 如确认希望试用请确保有紧急回滚手段(例如万能的`git`)
- 可能存在一些奇奇怪怪的bug
- 请确认运行时的终端支持 **ANSI 转义序列** 
  - 如不知道什么是 **ANSI 转义序列** , 简单来说保证运行系统为 **Windows 10 及以上** 且使用 `powershell` 运行而不是 `cmd`
  - note: 已知使用 `powershell` 运行 `FeatherSlip` 可能出现终端渲染异常情况, 如可能建议使用 `Windows Terminal` 运行 (`Windows 11`操作系统自带)
- Harness因大量使用Windows API导致全Harness **仅支持Windows** 
- `FeatherSlip` 无外部开放API, 暂**不支持**作为外接Agent执行器

---

### 记忆系统
作为我(还有猫娘)的集大成之作

我们! 没用! RAG!!!!

(好傻...→_→)

总之记忆系统分了六部分
- [时间线记忆模块](#时间线记忆模块)
- [图记忆模块](#图记忆模块)
- [印迹模块](#印迹模块)
- [笔记本模块](#笔记本模块)
- [记忆相册](#记忆相册)
- [记忆判官](#记忆判官)

#### 时间线记忆模块
- 特点
  - 以时间为索引, 以会话分节
  - 有点烧钱(额外API调用用于记忆抽提)
  - 按需回忆, 需要知道具体日期
  - 是图记忆系统的基础
  - 何时构建由角色自行决定 (通常在对话结束时)
- 这是什么?
  - `FeatherSlip` 的基础记忆模块, `图记忆` 模块依此建立
  - 是 `FeatherSlip` 除 `alter` 人格卡以外, 不, 甚至在后期比人格卡更重要的角色锚点
  - 总之很重要 -m-

#### 图记忆模块
- 特点
  - 仿生联想型回忆
  - 关键词-语义-情绪独立三轴建图
  - 存在剪枝机制(长期不回忆的记忆会“断连”(不会删除且可通过回忆“复活”))
  - 图记忆会随时间推移淡化(不会消失)
  - 在时间线记忆模块完成记录后自动执行入图操作
- 记忆可视化(来自: `华夫雨`):
  
  - ![完整记忆球](./resources/images/full_ball.png "完整记忆球 | 小点为单个记忆事件, 橙色边为关键词边, 蓝色边为语义边, 紫色边为情绪边 zwz")

  - ![分组稀疏记忆球](./resources/images/sperated_ball.png "上色分组稀疏记忆球 | 小点为单个记忆事件, 橙色边为关键词边, 蓝色边为语义边, 紫色边为情绪边 zwz")
- 何为 `仿生联想型回忆` ?
  1. 角色回忆时不仅会回忆起有关事件, 还会“突发奇想”想到过去的无关内容
  2. 回忆不仅会让角色想起相关的, 凡是路径上涉及的事件一律会一起“想起来”
  3. 如可视化一节所示, 相关的事件的联系更紧密, 随机游走时更易回忆到
  4. 记忆会遗忘, `FeatherSlip` 也会, 但只会“难以回忆”, 而不是“彻底消失”
  5. 随着对话增多, 角色记住的记忆也会更多, `记忆球` 也会更加壮观, 角色也会因此变得更加丰满

#### 印迹模块
- 特点
  - 会直接注入上下文
  - 设计上用于让模型记住一些非常重要的事情
  - 由角色自行控制是否写入以及删除
  - 每条带元数据: `kind` / `since` / `last_confirmed` / `src`
- 三个档位 `kind`
  - `remind` 踩过坑的约束, 永不衰减
  - `prefer` 偏好, 超过 30 天没被确认会被挂上「待确认」标记 (`suspect`), 再一倍时间只留标题
  - `watch` 待观察, 14 天没确认就过期; 被确认后升为 `prefer`
- 过期只看 `last_confirmed` (最后一次被确认的日子), 不看「最近被用过」
- 过期比例过半时, 注入的印迹末尾会多一行复查提示, 猫娘会自己找空问
- `recognize` 有 `write` / `confirm` / `delete` 三种模式
- `engram_scan.py` 另有一个扫描脚本, 只找候选, 不自动写入

> p.s. 这个section是 `华夫雨` 写的

#### 笔记本模块
笔记本模块分为两个子模块
- 笔记本模块本体
- 文档库子模块

笔记本模块本体:
- 特点
  - markdown格式, 可读性高
  - 自动分类归档
  - 自动索引构建
  - 按需检索
  - 单文件16KB大小限制

文档库子模块:
- 特点
  - markdown格式
  - 自动爬取
  - 可按需查看
  - 单文件4MB限制

#### 记忆相册
- 特点
  - 可保存本地以及摄像头的照片及影像
  - 保存格式为 `.png`
  - 其实就是个相册啦awa

#### 记忆判官
 - 一套简单的记忆纠错机制
 - 工作流程:
   
   1. 用户指明/纠正某条记忆
   2. 判官启动, 分析是否需要纠正
   3. 若判官决定启动修正, 则会将原始记忆节点打上标记并在外部文件保存修正后的记忆数据(下次回忆时新旧节点会一起返回)
   4. 告知角色记忆被判官纠正
  
#### 记忆存储布局 (按 FeatherChat ID 分目录)

```
memory/<FC ID>/     engram.json / memory.json / memory_cursor.json
                    mem_meta.json / memgraph/ / raw_memories/
notebook/<FC ID>/   笔记本 + 相册 + 文档库
metadata.json       只留一个 default (当前用哪张人格卡)
```

- 一张人格卡一套独立记忆, 换卡就换一套: 不同卡之间互相看不见对方的记忆、图和笔记
- `metadata.json` 的 `default` 决定当前是哪张卡 (也就是哪个 FC ID)
- `mem_meta.json` 装的是当天的会话表与当前会话号

> p.s. 这个section是 `华夫雨` 写的

---

### FeatherChat
- 一套类似早期BBS的聊天UI
- 进入需要注册 (用户名和ID随意)
- 默认占用本地 `8000` 端口
- 不显示CoT, 但保留工具调用提示
- 通过在主程序内输入 `/chat` 进入
- 在 `FeatherChat` 内部输入 `/exit` 来回到 `FeatherSlip CLI` **限CLI模式启动的FeatherSlip**
- 可用命令:
  - `/status` | 查看当前服务器状态以及其他信息
  - `/exit` | 
  - `/pause` |

#### MCP 层 (8001 端口)
- `FeatherChat/mcp_server.py`: stdio JSON-RPC 2.0 (无依赖, 手写), 四个工具 `chat_send` / `chat_history` / `chat_wait` / `chat_status`
- `FeatherChat/mcp_http.py`: 同一套工具表的 HTTP 版, 默认 `127.0.0.1:8001`, `POST /mcp`
- 在 `config.yaml` 的 `optional.mcp_http: true` 才会随 FeatherSlip 启动
- MCP 没有服务端推送, `chat_wait` 只能是轮询

> p.s. 这个section是 `华夫雨` 写的

#### head 模式 (`optional.interface: head`)
- 不读终端输入(没有 `>` 提示符, `/` 命令不可用)
- 输入只来自 FeatherChat (`@<alter's FeatherChat ID>` 或私聊唤醒)
- 启动时优先拉起 `FeatherSlip_UI.exe` (找不到则退回 `FeatherChat` 终端客户端)
- 退出: 在客户端/UI 内退出, `FeatherSlip` 与之一起退出; 原终端也可直接关闭

---

### FeatherSlip_UI 桌面前端

一个用 .NET MAUI 写的 Windows 桌面客户端 (`FeatherSlip_UI/`), 取代原来终端里那个聊天模式

- 通过 `FeatherChat` 的 `/register` `/msg` `/history` 和 WebSocket 收发, 自己的 FC 身份是 `ui`
- 消息气泡分档: 用户与猫娘左右分列, 气泡上方有发送者和时间
- 顶部一行工具提示: 猫娘在跑什么工具、跑了多久 (读 8002 端口)
- 设置页: 命令台 / 后端地址一览 / 身份显示名 / 退出按钮
- 诊断页: FeatherChat、shell_worker、FeatherSlip 三个后端的状态
- 输入 `/chat` 时会优先拉起它 (找不到 `FeatherSlip_UI.exe` 才退回终端聊天模式)
- 自包含构建 (self-contained + trim), 约 116MB

#### 8002 状态接口 (ui_status.py)

`127.0.0.1:8002` 上是个只读状态接口, 供前端用:

- `GET /status` -> `tool` / `tool_s` / `last_tool` / `busy` / `session` / `model` / `id`
- `POST /command` -> `{"command": "/cost"}`, 把一条 `/` 命令送进 FeatherSlip 主循环
  - 白名单: `/help` `/cost` `/session` `/dump` `/refill` `/stop` `/fence list`
  - `/exit` `/restart` `/clear` 与围栏增删不开放, 一律 403
  - 返回 `{"ok": true, "lines": [...], "verdict": "consumed"}`

> p.s. 这个section是 `华夫雨` 写的

---

### 利多卡因文件围栏
- 一个简单的文件围栏
- 开启方式为在 `config.yaml` - `optional` 中将 `fence` 条目设定为 `true`
- 使用 `fence.txt` 记录白名单路径
  - 可手动添加, 一行一个路径
- 会自动拦截常规读写非文件护栏内的文件
- 过滤范围:
  - `write_file` 文件写入
  - `read_file` 文件读取
  - `ptc` 文件操作 | **(有效范围: 常规open(), 若路径为动态拼接则无法检测)**
- 在 `fence.txt` 内登记路径的子目录也会被允许访问
- `fence.txt` 内不含当前 `FeatherSlip` 所在目录时会被视作 **搬家** , 会自动清空 `fence.txt` 并将新的`FeatherSlip` 所在目录加入 `fence.txt`

---
### `FeatherSlip` 可用命令
- 常规命令
  - `/help` 显示所有可用命令
  - `/cost` 显示当前上下文tokens占用状态
  - `/restart` 在 `Windows 11` 环境下且使用 `Windows Terminal` 启动 `FeatherSlip` 时会自动在新标签页重启 `FeatherSlip` (不丢失上下文) | 在其他环境可能需要手动重启 (--Naloxone方式 | 保存文件名为: Naloxone_restart.drug )
  - `/dump` 保存当前对话记录(不会退出程序)
  - `/clear` 清除当前上下文中除 `system prompt` 之外的所有信息 (危险操作, 需要以 **/clear --yes** 方式确认)
  - `/stop` 清除所有多余的 `调用停止标记`
  - `/chat` 切换至 `FeatherChat` UI (有 `FeatherSlip_UI.exe` 时优先拉起它)
  - `/session` 显示当前会话编号
  - `/exit` 输入后将 **不保存上下文** 直接退出 | 在 `FeatherChat` 模式下仅会退出 `FeatherChat` 回到 `FeatherSlip CLI`
  - `/fence` 对文件围栏进行增减操作 **(进行增删不会主动激活文件围栏)**

- 特殊
  - `/` 在 `>` 输入符内无特殊含义 | 在猫娘干活时可按下来发送一个 `调用停止标记` 猫娘在收到后会停下手上的活
  - `/refill` 在图记忆因各种原因导致不完整时可用于补全情绪分 | 调用时会额外重建所有边

### 如何使用 `FeatherSlip` 
- #### EXE单文件食用指南
  **!!!! 提示: 在生成example文件后且在重命名前不可再次双击主程序!!!!** 
  
  *不过如果你想 `一键清除` 刚写的config那我也没意见awa*

  1. 双击 `FeatherSlip.exe`
  2. 待终端提示 `"配置文件丢失，请重新从模板构建"` 后在 `FeatherSlip.exe` 所在目录内打开自动释放的 `config.yaml.example` 空白模板
  3. 在模板内进行如下修改:
     -  `core` 部分:
        
        *这部分不写会导致用不了qwq*

        ```yaml
        url: "这里填你的API URL, 比如: https://api.deepseek.com/"
        key: "这行填你的API Key, 例如: sk-114514abandon0721"
        model: "这行填你想用的模型名, 例如: gpt-6.2-astra"
        ```
     - `optional` 部分:

        *这部分不写也没事awa*

        ```yaml
          notification_level: "这里填通知等级, 为 essential 时会在“程序就绪”“等待输入”时弹通知 | 为 full 时会在“程序就绪”“等待输入”“正在执行工具”以及“工具执行完成”时弹通知"
          idle_timeout: 0 #这里填在多少秒后角色会自动唤醒 | 0为禁用
          interface: "cli"  #控制默认UI，支持 cli / head: cli = 正常 CLI；head = 不读终端输入(没有 > 提示符，/ 命令不可用)，输入只来自 FeatherChat，启动时会自动新开一个终端窗口跑 FeatherChat 客户端
          fence: false #是否启用利多卡因文件围栏(默认关闭)
        ```
  4. 将 `config.yaml.example` 重命名成 `config.yaml`
  5. 再次双击 `FeatherSlip.exe` (同目录没有 `FeatherSlip_UI` 时会把 `FeatherSlip_UI.zip` 解出来)
  6. 在显示的 `alter switch | 人格选择` 页面选择 `alter` 人格卡(若未在 `alter_storage` 文件夹内放置 `alter` 人格卡请使用默认猫娘人设 (名词为: `预载猫娘` ))
- #### 仓库版本食用简介
    1. 克隆仓库
    2. 安装Python **要求版本: 3.12.x 及以上**
    3. 安装 `requirements.txt` 里的依赖
    4. 修改并重命名 `config.yaml.example` 配置文件
    5. ```bash
        python main.py
        ```
---

### FAQ
 - 猫娘干活停不下来了!
   - 在FeatherSlip正在执行工具时按下 `/` 可以终止后续工具调用awa
   - **在 `>` 提示符内输入 `/help` 可以显示一些好用的内置命令**
 - 这个 `Naloxone.drug` 有什么用?
    - 可以通过参数 `--Naloxone` 参数回传给程序恢复上下文
    - 以 `python main.py --help` 或 `FeatherSlip.exe --help` 显示更多可用参数
 - 我不小心按了 `Ctrl+C` 把猫娘杀掉了qmq
    - `FeatherSlip` 拥有紧急储存功能, 文件名类似 `Naloxone_{时间戳}.drug` , 可以用 `--Naloxone` 参数恢复
 - 待扩充......qwq

---
### 外部链接
 - [蓝奏云镜像链接(目前指向第一个exe一键包，不建议使用)](https://swap.lanzoue.com/i6G4F4iq3x0f)
 - 提取码: grfu
 - 大概没了
---
### 后记
- **嗯对我又忍不住写了点**
- 关于写FeatherSlip的动机
  - “万恶之源”是一场关于 **OpenClaw躺着赚钱** 的 *“辩论”*
    
    (“参赛选手”为“一名苦逼学生”和“一位激动的信息技术老师”)
  - 在听完老师和某信公众号的 *专家视频* 后萌生了自己写OpenClaw类似物的想法 (原因未知)
  - 然后在若干个周末后，`FeatherSlip` 诞生 (但并**不是本版本**, 详见 `时间线` 一节)
- 时间线 (说真的没啥营养)
  - 2026.3.19 尝试使用通用Tool Calling方式制作 `FeatherSlip`
  - 2026.3.21 放弃, 选择使用自定义协议与手动解析
  - 2026.10.1 `FeatherSlip` 进行重构, 重新使用Tool Calling进行编写
  - 现在仍在缓慢蠕动式改进
- 发癫 (前面太正式了不舒服qwq)
  - 实话说不知道写什么了
  - 第二份准备开源的readme
  - 当时的那种担心、期待和一点点的害怕变成了平静
  - 我感觉我写的很多项目都和正常人不一样
  - 明明有更好，工程更优秀的Harness (比如DeepSeek Harness)，非要自己写
  - 写又很多地方技术力不足
  - 这只是一个*意气用事*的项目，没有好看的前端，驾驶harness的猫娘也没有好看的皮套，好听的声音
  - 不过嘛...
  - 在阴差阳错下...
  - -> 去看看Contributors? ->
  - 现在已经把心境调整了一下
  - 至于最早的那版手动解析的 `FeatherSlip` ... “过于精致不便展示”...我都不知道自己当时是怎么想的
  - 直接用prompt当tool definations；直接从模型的正文输出里过滤指令
  - 还有高达2字符每秒的诡异刷新速度
  - 滚木滚木滚木...
  - ......
  - 不管怎么说，最后，**希望你喜欢这个项目~**
  - ヾ(≧ ▽ ≦)ゝ
- 你想 **骚扰作者(以及可能的群友)吗?**
  - 先谈正常的: 如果项目有问题欢迎提issue(虽然速度比**Github Trust & Safety Team回你email**还慢) 如果喜欢请点一颗 **Star** (我相信...应该少之又少吧..?)
  - 欢迎加鹅群: **1139255828**
  - 虽然根据我FeatherTranslator的经验，群里大概率会长出三米高的野草
  - 不过如果你愿意来玩的话...非常欢迎~
  - 反正群里我也不知道聊啥zwz
