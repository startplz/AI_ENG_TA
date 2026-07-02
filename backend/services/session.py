"""会话服务 — 管理多个并发会话的状态"""
from __future__ import annotations

import uuid
from typing import Optional

from ..models.schemas import ChatMessage, SceneType, SessionStatus


class SessionManager:
    """内存中的会话管理器（PoC 阶段不用 Redis）"""

    def __init__(self):
        self._conversations: dict[str, list[dict]] = {}  # session_id -> chat history
        self._statuses: dict[str, SessionStatus] = {}

    def create(self, scene: SceneType) -> str:
        session_id = str(uuid.uuid4())[:8]
        self._conversations[session_id] = []
        self._statuses[session_id] = SessionStatus.IDLE
        return session_id

    def add_message(self, session_id: str, role: str, text: str):
        if session_id not in self._conversations:
            return
        # LLM API 只认 system/user/assistant，把 tutor 映射成 assistant
        llm_role = "assistant" if role == "tutor" else role
        self._conversations[session_id].append({"role": llm_role, "content": text})

    def get_history(self, session_id: str) -> list[dict]:
        return self._conversations.get(session_id, [])

    def set_status(self, session_id: str, status: SessionStatus):
        self._statuses[session_id] = status

    def get_status(self, session_id: str) -> SessionStatus:
        return self._statuses.get(session_id, SessionStatus.IDLE)

    def get_recent_context(self, session_id: str, turns: int = 5) -> str:
        """获取最近 N 轮对话的文本摘要，给 Evaluator 用"""
        history = self._conversations.get(session_id, [])
        recent = history[-(turns * 2):]  # 每轮 2 条消息（user + tutor）
        return " | ".join([m["content"][:100] for m in recent])

    def remove(self, session_id: str):
        self._conversations.pop(session_id, None)
        self._statuses.pop(session_id, None)
