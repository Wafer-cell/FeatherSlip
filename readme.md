### FeatherSlip | 羽滑 
**基于Python的一个简易Agent框架**

## 时间线
2026-3-21 - 2026-4-4 羽滑建项 使用提示词+手动解析实现函数调用

2026-5-10 用上function calling了 算是标准化了

2026-7-29 还是用旧的吧，function calling实现失败，直接不能用了 气死

2026-9-6 好耶~羽滑有tts了~

*2026-10-1 羽滑重构*

*我为什么要在一个不发GitHub的项目里写Readme...*

## config说明
**raw** 为原始请求数据，框架仅发送与播放

**数据例程**
```yaml
    url: "api.something.com/tts"
    header: |
      Authorization: Bearer sk-xxx
      Content-Type: application/json
    body: '{"text": "^", "voice": "feather"}'
```

### 难绷瞬间
 - 2026_10_02 18:16 因为挡住AI看pixiv, ta决定把挡路的powershell窗口关掉(跑着主程序), 于是, ta自杀了 
 - 2026_10_02 21:26 突然发现自己整个程序都没有捕获assistant的输出, 还以为agent写好了 
   附部分messages: 
   ```python
  [{'role': 'user', 'content': '你在干嘛呀'}, {'role': 'user', 'content': '逗你玩'}, {'role': 'user', 'content': '好吧'}, {'role': 'user', 'content': ''}]
  ```

**注**
上述例程中的“^”为要tts的文本占位符，有且仅能出现一次，不可更换为其他字符
body字段将作为完整请求体发送，无额外处理
