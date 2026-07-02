# AI English Tutor — Multi-Agent 智能英语口语陪练系统

基于 Multi-Agent 架构的端到端英语口语陪练 PoC，支持语音输入、实时语法评估、场景化对话和量化学习报告。

## 架构

```
[录音] → Qwen ASR → DeepSeek Tutor Agent → Qwen TTS 播报
                    ↘ Evaluator Agent (异步旁听，实时纠错+打分)
                    ↘ Director Agent (场景阶段管理+终局报告)
```

### 三个 Agent

| Agent | 职责 |
|-------|------|
| **Tutor Agent** | 角色扮演（雅思考官/餐厅服务员/PM/朋友），输出极其口语化、自然的英文 |
| **Evaluator Agent** | 异步旁听，实时分析语法错误和更地道的表达，动态打分（±5/轮） |
| **Director Agent** | 场景阶段推进、回合计数、终局量化报告（词汇/语法/流畅/综合） |

### 四个预设场景

- 💼 雅思口语面试 (Part 1-3)
- 🍽️ 餐厅点餐 (带完整菜单)
- 📊 商务会议 (项目 kickoff)
- 💬 日常闲聊 (自由话题)

## 技术栈

| 层 | 技术 | 说明 |
|----|------|------|
| 后端 | FastAPI + async | 异步 Multi-Agent 编排 |
| 前端 | Streamlit | 音频录制 + 对话历史 + 评估侧栏 |
| LLM | DeepSeek (deepseek-chat) | OpenAI 兼容，成本 ~1/18 |
| STT | Qwen Audio (qwen-audio-turbo) | 语音转文字 |
| TTS | Qwen TTS (qwen3-tts-flash) | 文字转语音播报 |

## 快速开始

```bash
# 1. 安装依赖
pip install -r requirements.txt

# 2. 配置 API Key
cp .env.example .env
# 编辑 .env，填入你的 DeepSeek 和 Qwen API Key

# 3. 启动后端 (终端1)
uvicorn backend.main:app --host 0.0.0.0 --port 8000 --reload

# 4. 启动前端 (终端2)
streamlit run frontend/app.py --server.port 8501
```

打开 `http://localhost:8501`，选场景 → 开始对话 → 语音/文本输入。

## API 端点

| Method | Path | 说明 |
|--------|------|------|
| POST | `/api/session/create` | 创建会话，返回导师开场白 + TTS |
| POST | `/api/chat/voice` | 语音对话 (录音→ASR→Tutor→TTS→评估) |
| POST | `/api/chat/text` | 文本对话 |
| POST | `/api/session/{id}/end` | 结束会话，生成量化报告 |

## 项目结构

```
├── backend/
│   ├── main.py              # FastAPI 入口
│   ├── config.py            # 配置 (支持多后端切换)
│   ├── agents/
│   │   ├── tutor.py         # Tutor Agent (4套场景 System Prompt)
│   │   ├── evaluator.py     # Evaluator Agent (语法+表达+打分)
│   │   └── director.py      # Director Agent (阶段+报告)
│   ├── models/schemas.py    # Pydantic 数据模型
│   ├── routers/chat.py      # API 路由 (Multi-Agent 编排)
│   └── services/
│       ├── speech.py        # STT + TTS (千问/OpenAI 双后端)
│       └── session.py       # 会话内存管理
└── frontend/
    └── app.py               # Streamlit 界面 (录音/对话/评估/报告)
```
