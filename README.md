# Mirror（镜）

一个遵守《PRD.md》中设计原则与 Agent 宪法的 AI 反思陪伴工具。

Mirror 不是心理医生，也不替用户作人生决定。它以自然聊天为入口，帮助用户梳理情绪、观察可继续探索的线索；内部实现细节不会出现在用户界面。

## 已实现的 MVP

- 五个 Agent：Orchestrator、Listener、Emotion、Pattern、Safety；
- 事实与推测分离的结构化报告；
- 按需调用 Pattern Agent，高风险表达由 Safety 优先分流；
- Safety 对每次最终回复拥有否决权；
- 手机优先的自然聊天界面；本机匿名身份隔离、陪伴者命名、查看并清除本机资料；
- 用户主动“整理这段”后才生成可拒绝的暂时整理；确认后可保存、回看并单条删除；
- 图片与语音附件只显示在当前页面，不上传、不自动分析、不写入反思记录；支持浏览器本地转写为可编辑文字；
- 可选 DeepSeek / 本地 Qwen2.5-7B 模型理解层；未配置时使用本地安全回退；
- 标准库单元测试，覆盖高风险、不诊断、不替用户决定和模式触发。

## 运行

需要 Python 3.11 或更高版本。

```bash
cd "Mirror（镜）"
python3 app.py
```

然后打开 <http://127.0.0.1:8080>。

不配置任何密钥也可以体验和运行测试：

```bash
python3 -m unittest discover -s tests -v
```

## 开发验收门槛

每一项任务都必须先定义可执行的验收检查，再实际运行测试。发现问题后必须修复并复测；测试失败、未运行或证据不足时，不得标记任务完成。不得通过删减用例、放宽断言或降低验收标准来取得通过。

## 可选 DeepSeek Provider

默认使用本地安全回退。配置 DeepSeek 后，Mirror 每个新输入最多调用一次 `deepseek-v4-flash`，只带最近 4 条当前聊天上下文，输出上限 220 tokens；高风险输入不发送，网络失败自动回退。

```bash
export DEEPSEEK_API_KEY="..."
export MIRROR_PROVIDER="deepseek"
export DEEPSEEK_MODEL="deepseek-v4-flash"
python3 app.py
```

模型只能提供受约束的情绪镜像；Safety 仍可拒绝输出。聊天上下文仅保留在当前服务内存，点击“开始新一段”即清除，不写入反思卡或数据库。图片与音频不发送给模型；用户可在“资料与隐私”中清除本机名称和全部已保存反思。

## 可选本地 Qwen2.5-7B GGUF Provider

不用 API 密钥也可以在本机运行 Qwen。未安装依赖、模型路径失效或单次生成超过约 60 秒时，程序会自动退回内置安全回复，不会中断 App。

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install --extra-index-url https://abetlen.github.io/llama-cpp-python/whl/metal llama-cpp-python
```

上面的命令使用 Apple Silicon 的 Metal 预编译 wheel，不在本机编译。将 `MIRROR_MODEL_PATH` 指向第一个 GGUF 分片；同目录的第二个分片会由 llama.cpp 自动读取。

```bash
MIRROR_PROVIDER=llamacpp MIRROR_MODEL_PATH=/path/to/qwen2.5-7b-instruct-q4_k_m-00001-of-00002.gguf python3 app.py
```

也可以用 `pip install -r requirements.txt` 安装同一项可选依赖。模型只在第一次需要生成回复时加载；`n_ctx=2048`，Metal 会尝试使用全部 GPU layers。

## 项目结构

```text
mirror/
  agents/        五个 Agent
  workflow.py    调度、回复整合与安全闭环
  provider.py    可选 DeepSeek 对话理解 Provider
  storage.py     用户主动保存的洞察记录
  server.py      本地 HTTP API 与静态页面服务
static/          MVP Web 界面
tests/           宪法与流程回归测试
PRD.md           产品与安全基线
```

## 重要边界

这是一个本地 MVP，不提供医疗服务。公开部署前必须补充身份体系、传输与存储加密、地区化危机资源、隐私合规评审和人工安全测试。
