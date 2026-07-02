# AI English Tutor — Multi-Agent 协作体系参考实现

> 一个 Vibe Coding 驱动的 Multi-Agent 架构实验项目。  
> 核心目标不是做一个口语陪练 App，而是**探索 AI 应用中 Multi-Agent 协作体系的通用设计框架**。

---

![index|600](https://img.233146176.xyz/i/2026/07/02/12jc6gi-1.png)

![talking|600](https://img.233146176.xyz/i/2026/07/02/12n2r2f-1.png)

---

## 设计哲学：为什么不只是一个 Chatbot？

单 Agent + System Prompt 能做口语陪练。但加上**异步评估**和**会话治理**后，问题变成了**多 Agent 协作与信息流编排**——这正是 AI 应用从 Demo 走向系统的关键一步。

```
单 Agent 思维:   User → LLM → Response
Multi-Agent 思维: User → [Tutor ∥ Evaluator ∥ Director] → 多通道输出
```

这个项目试图回答一个问题：**当多个 Agent 同时观察同一对话，各自承担不同职责时，架构该怎么设计？**

---

## Agent 能力模型（Capability / Behavior / Collaboration / Governance）

### 能力-行为-协作-治理 四维拆解

| 维度 | Tutor Agent | Evaluator Agent | Director Agent |
|------|-------------|-----------------|----------------|
| **能力 (Capability)** | 角色扮演、口语生成 | 语法分析、表达优化 | 状态管理、报告聚合 |
| **行为 (Behavior)** | System Prompt 驱动的角色人格 | JSON 结构化输出的评估逻辑 | 回合计数 + 阶段机推进 |
| **协作 (Collaboration)** | 同步响应主线 | 异步旁听，不阻断主线 | 观察者 + 仲裁者 |
| **治理 (Governance)** | 受 Director 阶段约束 | 评分写入 Director 状态 | 生命周期控制、终局裁决 |

### Agent 链路五要素

```
┌──────────┬────────────┬──────────┬──────────────┬────────────┐
│  Model   │   Tools    │  Memory  │   Planning   │ Execution  │
├──────────┼────────────┼──────────┼──────────────┼────────────┤
│ DeepSeek │ 无(纯文本) │ 对话历史  │ System Prompt│ 同步生成   │  ← Tutor
│ DeepSeek │ JSON输出   │ 上下文窗口│ 评分策略     │ 异步非阻塞 │  ← Evaluator
│ DeepSeek │ 阶段状态机  │ Session  │ 生命周期管理 │ 终局报告   │  ← Director
└──────────┴────────────┴──────────┴──────────────┴────────────┘
```

---

## Multi-Agent 协作架构

```
                          ┌──────────────────────┐
                          │    Director Agent     │
                          │  ┌────────────────┐   │
                          │  │ Phase Machine   │   │  warm_up → part1 → part2 → ...
                          │  │ Turn Counter    │   │
                          │  │ Score Aggregator│   │
                          │  │ Report Generator│   │
                          │  └────────────────┘   │
                          └──────────┬────────────┘
                                     │ 阶段控制 + 评分查询
                                     ▼
User Voice                    ┌─────────────┐
    │                         │  Orchestrator │  ← chat.py 编排层
    ▼                         │  (FastAPI)    │
┌─────────┐   ASR    ┌───────┴───────┐       │
│  Qwen   │─────────▶│  Tutor Agent   │───────┼──▶ Qwen TTS ──▶ User Ear
│  Audio  │          │  (同步主线)     │       │
└─────────┘          └───────────────┘       │
                           │                  │
                           │ 对话上下文        │
                           ▼                  │
                     ┌─────────────┐          │
                     │  Evaluator  │◀─────────┘
                     │  (异步旁听)  │
                     │  ┌─────────┐ │
                     │  │ Grammar │ │──▶ 侧边栏实时推送
                     │  │ Express │ │
                     │  │ Score Δ │ │
                     │  └─────────┘ │
                     └─────────────┘
```

### 关键设计决策

| 决策 | 方案 | 理由 |
|------|------|------|
| 评估不阻断对话 | `asyncio.create_task` 并行执行 | 延迟敏感的主链路不能被评估拖慢 |
| 评分与对话解耦 | Director 持有累积评分，Evaluator 只输出增量 | 单一职责，评分状态不散落在多个 Agent |
| 阶段推进规则化 | 每 N 轮自动推进，而非 LLM 判断 | LLM 不适合做计数器，确定性逻辑用代码 |
| System Prompt 场景化 | 4 套独立 Prompt 模板，非动态拼接 | 场景人格差异大，独立模板更可控 |

---

## 设计方法论：AI 应用拆解框架

从这个项目实践中抽象出的通用拆解思路：

### 1. 能力拆解（Capability Decomposition）

```
用户需求: "英语口语陪练"
     │
     ├── 对话能力 ────────▶ Tutor Agent (生成)
     ├── 纠正能力 ────────▶ Evaluator Agent (评估)
     └── 管理能力 ────────▶ Director Agent (治理)
```

**原则**：沿着**信息流向**切分，而非功能清单。生成 → 评估 → 治理 是信息处理 pipeline 的自然阶段。

### 2. 协作模式选择（Collaboration Pattern）

| 模式 | 适用场景 | 本项目使用 |
|------|----------|-----------|
| Pipeline（串行） | 有明确前后依赖 | Tutor → Evaluator (上下文传递) |
| Observer（观察者） | 旁听不干预 | Evaluator 异步监听对话 |
| Orchestrator（编排） | 中心化调度 | Director 控制阶段 + 聚合报告 |
| Blackboard（黑板） | 多 Agent 共享状态 | Session 作为共享记忆 |

### 3. 状态归属规则（State Ownership）

```
✗ 反模式: Evaluator 自己维护评分历史
✓ 正确:   Director 是评分的唯一真实来源 (Single Source of Truth)
```

每个状态变量有且仅有一个 Owner Agent，其他 Agent 通过编排层读写。

---

## 技术栈选择逻辑

| 选择 | 为什么 |
|------|--------|
| **DeepSeek** 而非 GPT-4o | 成本 1/18，PoC 阶段够用，OpenAI SDK 兼容零迁移成本 |
| **Qwen TTS/ASR** 而非 Whisper | 单一 API Key 覆盖语音全链路，减少依赖 |
| **FastAPI + async** | 异步原语直接映射 Agent 并行模型 |
| **Streamlit** 而非 React | Vibe Coding 快速验证，Python 全栈零上下文切换 |
| **内存 Session** 而非 Redis | PoC 不引入基础设施复杂度，可随时升级 |

---

## 快速开始

```bash
pip install -r requirements.txt
cp .env.example .env   # 填入 DeepSeek + Qwen API Key
uvicorn backend.main:app --host 0.0.0.0 --port 8000 --reload  # 终端1
streamlit run frontend/app.py --server.port 8501                # 终端2
```

---

## 扩展方向

- **Memory**: 接入向量数据库，实现跨会话的学习者画像
- **Tools**: 给 Tutor Agent 接入词典 API、语法检查工具
- **RAG**: 知识库注入场景信息（如真实菜单、公司背景）
- **Workflow**: 从固定阶段机升级为 LLM 驱动的动态场景路由
- **Multi-User**: Session 管理从内存升级为 Redis + 多会话并发

---

## 项目结构

```
backend/
├── agents/
│   ├── tutor.py          # 能力: 角色扮演 + 口语生成
│   ├── evaluator.py      # 能力: 语法分析 + 表达优化
│   └── director.py       # 治理: 阶段机 + 评分聚合 + 报告
├── routers/chat.py       # 编排层: Agent 协同 + 异步调度
├── services/
│   ├── speech.py         # 工具: STT/TTS 多后端抽象
│   └── session.py        # Memory: 会话状态管理
├── models/schemas.py     # 数据契约
└── config.py             # 多后端配置切换
frontend/
└── app.py                # Streamlit 界面
```
