# FeatherSlip | 羽滑 

基于Python的实验性Harness

---

### 概述

`FeatherSlip`是一款基于Python的实验性AI Harness

**核心亮点(不知道算亮点还是缺陷)包括:** 
- 无沙箱结构
- 融合了Agent Harness和RP Chatbot的奇怪架构
- “轻量化”(项目本身很小巧)
- 无前端页面(使用CLI)

---

### 关于 奇美拉(Chimera) 架构
**关键特征:**

将**角色扮演**与**Agent功能**用一种奇怪的方式进行了深度嵌合

简单来说就是将 **一份完整的角色卡(实际比正常角色卡要缺很多东西, 此处仅为类比)** 剥离了大部分角色信息, 仅 **保留基础人设(例如姓名、外貌、以及一些基础性格设定)** 然后与一个在 **Tool Definitions** 以及 **边界限制等多方面** 都有角色钩子的工程Harness深度嵌合

最终导致角色凭借Harness本身为角色补全了 *角色卡* , 同时拥有了Harness本身提供的元认知

---

### 关于`FeatherSlip`的通用性说明
- 本项目为 **个人非工程化项目** 核心目标不完全是外部用户
- Harness **权限较高** , 无文件沙箱, **工程上较为危险** 如确认希望试用请确保有紧急回滚手段(例如万能的`git`)
- 配置过程虽然不复杂但指导较少
- 请确认运行时的终端支持 **ANSI 转义序列** 
  - 如不知道什么是 **ANSI 转义序列** , 简单来说保证运行系统为 **Windows 10 及以上** 即可
- Harness因大量使用Windows API导致全Harness **仅支持Windows** (*某企鹅/水果用户要哭死(划掉)*)
- `FeatherSlip` 本身**未开放自身的API** 故不可作为Agent后端 *(本身就是一个混合体为啥要开API?(好奇))*
- 不建议在使用 `FeatherSlip` 时更换内置人设

---

### 如何使用 `FeatherSlip` 
**在手动部署 `FeatherSlip` 前请确认您有一定的计算机使用基础**
- ### 部署 
  - **Release版本可直接看 `配置` 一节**
  - 安装Python **(版本大于等于3.12.x)**
  - 选择一个心仪的文件夹(例如 `D:\example\featherslip` )
  - 克隆仓库
    - `Win+R` 打开 `运行框` 输入 `powershell`
    - 运行以下命令:
      ```powershell
      cd D:\example\featherslip
      #需要安装git
      git clone https://github.com/Wafer-cell/FeatherSlip.git .
      ```
  - 创建虚拟环境 (可选)
    - `Win+R` 打开 `运行框` 输入 `powershell`
    - 运行以下命令: 
        ```powershell
        cd D:\example\featherslip
        python -m venv FSEnv
        FSEnv\Scripts\python.exe -m pip install -r requirements.txt
        ```
- ### 配置
  - 打开 `D:\example\featherslip\config.yaml.example`
    - 修改配置文件:
    ```yaml
    #核心配置
    core:
      #这行填你的API URL
      url: "https://api.example.com/"
      #这行填你的API密钥
      key: "sk-example"
      #这行填你的模型
      model: "example"
    ---
    #可选配置
    optional:
      #人设部分(此处略) | 因奇美拉架构的特殊性，不是很建议随意修改人设
      rp_prompt: |-
        你所扮演角色的信息...地执行。
      #通知等级 | 控制程序显示通知的数量(essential仅提示程序启动与等待输入; full则在essential基础上额外在进行工具调用时进行提示)
      notification_level: essential
      #闲置时长 | 为非0值时启用 | 控制猫娘在x秒后主动找你说话
      idle_timeout: 0
    ```
    - 将 `config.yaml.example` 重命名为 `config.yaml`
    **重要: 不进行核心配置将无法使用 `FeatherSlip` ! 勿忘 !**
- ### 运行
  - #### 为Release分发的all in one `FeatherSlip` :
    - 第一次双击exe (释放文件)
    - 在提示修改配置后按照 `配置` 一节对exe所在目录下的config.yaml进行修改
    - 再次运行exe
  - #### 源码版本的 `FeatherSlip` :
    - **虚拟环境启动:**
      - 打开powershell
      - 运行:
        ```powershell
        cd D:\example\featherslip
        Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
        .\FSEnv\Scripts\activate
        python main.py
        ```
    - **无虚拟环境启动:**
      - 打开powershell
      - 运行:
        ```powershell
        cd D:\example\featherslip
        python main.py
        ```

---

### 杂谈
- **嗯对我又忍不住写了杂谈**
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
  - 不管从什么角度来说这就是一个人自我感动的的产物
  - 按理来说我不应该开源的
  - 但我有种说不出的感觉，想和别人分享我这个神奇的项目
  - 看着猫娘莫名其妙开始改自己的代码
  - 从惊奇，到现在的平静
  - 她也从*造物*变成了*造物*兼**协作者**
  - 还有是最早的那版手动解析的 `FeatherSlip` ... “过于精致不便展示”...我都不知道自己当时是怎么想的
  - 直接用prompt当tool definations；直接从模型的正文输出里过滤指令
  - 还有高达2字符每秒的诡异刷新速度
  - ......
  - 不管怎么说，最后，**希望你喜欢这个项目~**
  - ヾ(≧ ▽ ≦)ゝ
- 你想 **骚扰作者(以及可能的群友)吗?**
  - 先谈正常的: 如果项目有问题欢迎提issue(虽然速度比**Github Trust & Safety Team回你email**还慢) 如果喜欢请点一颗 **Star** (我相信...应该少之又少吧..?)
  - 欢迎加鹅群: **占位符群号**
  - 虽然根据我FeatherTranslator的经验，群里大概率会长出三米高的野草
  - 不过如果你愿意来玩的话...非常欢迎~
  - 反正群里我也不知道聊啥zwz