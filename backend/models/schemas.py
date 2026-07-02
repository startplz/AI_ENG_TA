from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field


# ---------- 场景类型 ----------
class SceneType(str, Enum):
    INTERVIEW = "interview"       # 雅思口语面试
    RESTAURANT = "restaurant"     # 餐厅点餐
    MEETING = "meeting"           # 商务会议
    CASUAL = "casual"             # 日常闲聊


# ---------- 会话状态 ----------
class SessionStatus(str, Enum):
    IDLE = "idle"
    SPEAKING = "speaking"
    THINKING = "thinking"
    FINISHED = "finished"


# ---------- API 请求 ----------
class SessionCreateRequest(BaseModel):
    scene: SceneType = SceneType.CASUAL
    user_name: str = "Student"
    difficulty: str = "intermediate"  # beginner / intermediate / advanced


class AudioChunkRequest(BaseModel):
    session_id: str
    audio_base64: str  # base64 编码的音频数据


class TextMessageRequest(BaseModel):
    session_id: str
    text: str


# ---------- API 响应 ----------
class TutorResponse(BaseModel):
    session_id: str
    role: str = "tutor"
    text: str
    audio_base64: Optional[str] = None  # TTS 生成的音频


class EvaluationNote(BaseModel):
    session_id: str
    timestamp: datetime = Field(default_factory=datetime.now)
    type: str  # "grammar_mistake" | "better_expression" | "score_update"
    original: Optional[str] = None
    correction: Optional[str] = None
    explanation: Optional[str] = None
    score: Optional[float] = None  # 实时累计评分


class SessionReport(BaseModel):
    session_id: str
    scene: SceneType
    duration_seconds: float
    vocabulary_score: float       # 0-100
    grammar_accuracy: float       # 0-100
    fluency_score: float          # 0-100
    overall_score: float          # 0-100
    highlights: list[str] = []    # 亮点
    improvements: list[str] = []  # 改进点
    transcript: list[dict] = []   # 完整对话记录


class ChatMessage(BaseModel):
    role: str  # "user" | "tutor" | "system"
    text: str
    timestamp: datetime = Field(default_factory=datetime.now)
