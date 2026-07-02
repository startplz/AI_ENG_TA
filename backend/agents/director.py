"""Director Agent — 场景状态管理 + 对话阶段控制 + 终局报告生成"""
from __future__ import annotations

import json
import time
from typing import Optional

from openai import AsyncOpenAI

from ..config import settings
from ..models.schemas import SceneType


# 每个场景的阶段定义
SCENE_PHASES = {
    SceneType.INTERVIEW: [
        {"name": "warm_up", "label": "热身问答", "goal": "让考生放松，聊家乡/学习/工作"},
        {"name": "part1", "label": "Part 1 基础问答", "goal": "日常生活话题"},
        {"name": "part2", "label": "Part 2 话题陈述", "goal": "给考生话题卡，准备后陈述2分钟"},
        {"name": "part3", "label": "Part 3 深度讨论", "goal": "抽象话题讨论"},
        {"name": "wrap_up", "label": "结束", "goal": "自然结束对话"},
    ],
    SceneType.RESTAURANT: [
        {"name": "greeting", "label": "迎客入座", "goal": "打招呼，安排座位"},
        {"name": "drinks", "label": "点饮品", "goal": "询问饮品"},
        {"name": "ordering", "label": "点餐", "goal": "推荐特色菜，确认订单"},
        {"name": "check_in", "label": "餐中问候", "goal": "询问菜品是否满意"},
        {"name": "bill", "label": "结账", "goal": "买单告别"},
    ],
    SceneType.MEETING: [
        {"name": "intros", "label": "自我介绍", "goal": "团队成员互相认识"},
        {"name": "scope", "label": "项目范围", "goal": "讨论项目目标和范围"},
        {"name": "timeline", "label": "时间线", "goal": "讨论里程碑和截止日期"},
        {"name": "next_steps", "label": "行动计划", "goal": "分配任务，确定下次会议"},
    ],
    SceneType.CASUAL: [],  # 自由对话，无阶段
}


REPORT_SYSTEM_PROMPT = """You are an expert English language assessor. Based on the full conversation transcript, generate a comprehensive evaluation report.

Output JSON:
{
  "vocabulary_score": 0-100,
  "grammar_accuracy": 0-100,
  "fluency_score": 0-100,
  "overall_score": 0-100,
  "highlights": ["list of things the student did well"],
  "improvements": ["list of specific areas to work on"],
  "summary": "a 2-3 sentence encouraging summary in Chinese"
}

Scoring reference:
- Vocabulary: range, appropriateness, use of collocations and idioms
- Grammar accuracy: tense, subject-verb agreement, article usage, sentence structure
- Fluency: natural flow, appropriate response length, turn-taking
- Overall: weighted average, slightly weighted toward communication effectiveness

Be specific in highlights and improvements — mention actual examples from the conversation."""


def _strip_markdown_fence(text: str) -> str:
    """去掉 DeepSeek 可能包裹的 ```json ... ``` """
    text = text.strip()
    if text.startswith("```"):
        lines = text.split("\n")
        if lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        text = "\n".join(lines)
    return text.strip()


class DirectorAgent:
    """会话导演 — 管理场景阶段，控制对话节奏，生成终局报告"""

    def __init__(self):
        self.client = AsyncOpenAI(
            api_key=settings.llm_api_key,
            base_url=settings.llm_base_url,
        )
        self._sessions: dict[str, dict] = {}

    # ---- 会话生命周期管理 ----

    def create_session(self, session_id: str, scene: SceneType) -> dict:
        phases = SCENE_PHASES.get(scene, [])
        session = {
            "session_id": session_id,
            "scene": scene,
            "current_phase_index": 0,
            "phases": phases,
            "turn_count": 0,
            "cumulative_score": 50.0,  # 起始基准分
            "started_at": time.time(),
            "transcript": [],
            "score_history": [],
            "status": "idle",
        }
        self._sessions[session_id] = session
        return session

    def get_session(self, session_id: str) -> Optional[dict]:
        return self._sessions.get(session_id)

    def advance_phase(self, session_id: str) -> Optional[str]:
        """尝试推进到下一阶段，返回新阶段名或 None"""
        session = self._sessions.get(session_id)
        if not session:
            return None
        phases = session["phases"]
        if not phases:
            return None
        session["current_phase_index"] += 1
        idx = session["current_phase_index"]
        if idx >= len(phases):
            return None  # 所有阶段完成
        return phases[idx]["name"]

    def get_current_phase(self, session_id: str) -> Optional[dict]:
        session = self._sessions.get(session_id)
        if not session:
            return None
        phases = session["phases"]
        if not phases or session["current_phase_index"] >= len(phases):
            return None
        return phases[session["current_phase_index"]]

    def record_turn(self, session_id: str, user_text: str, tutor_text: str):
        """记录一轮对话"""
        session = self._sessions.get(session_id)
        if session:
            session["turn_count"] += 1
            session["transcript"].append({
                "turn": session["turn_count"],
                "user": user_text,
                "tutor": tutor_text,
            })

    def apply_score_delta(self, session_id: str, delta: float):
        """累加评分"""
        session = self._sessions.get(session_id)
        if session:
            session["cumulative_score"] = max(0, min(100, session["cumulative_score"] + delta))
            session["score_history"].append(session["cumulative_score"])

    def should_advance_phase(self, session_id: str) -> bool:
        """
        判断是否应该推进阶段。
        简单策略：每 4 轮对话推进一次，或场景没有阶段定义时返回 False。
        """
        session = self._sessions.get(session_id)
        if not session or not session["phases"]:
            return False
        idx = session["current_phase_index"]
        if idx >= len(session["phases"]) - 1:
            return False  # 已是最后一阶段
        # 每 4 轮推进
        return session["turn_count"] > 0 and session["turn_count"] % 4 == 0

    def can_end_session(self, session_id: str) -> bool:
        """判断会话是否可以结束（至少8轮且到了最后一个阶段或自由对话达到10轮）"""
        session = self._sessions.get(session_id)
        if not session:
            return False
        if session["turn_count"] < 8:
            return False
        if not session["phases"]:
            return session["turn_count"] >= 10
        return session["current_phase_index"] >= len(session["phases"]) - 1

    # ---- 终局报告生成 ----

    async def generate_report(self, session_id: str) -> dict:
        """生成可量化的终局总结报告"""
        session = self._sessions.get(session_id)
        if not session:
            return {"error": "Session not found"}

        # 构建对话记录文本
        transcript_text = "\n".join([
            f"Turn {t['turn']}: Student said \"{t['user']}\" → Tutor replied \"{t['tutor']}\""
            for t in session["transcript"]
        ])

        try:
            response = await self.client.chat.completions.create(
                model=settings.llm_model,
                messages=[
                    {"role": "system", "content": REPORT_SYSTEM_PROMPT},
                    {"role": "user", "content": f"""Scene: {session['scene'].value}
Total turns: {session['turn_count']}
Progressive score history: {session['score_history']}
Final cumulative score: {session['cumulative_score']:.1f}

Full transcript:
{transcript_text}

Generate the evaluation report based on this conversation."""},
                ],
                temperature=0.3,
                max_tokens=1000,
                response_format={"type": "json_object"},
            )

            report = json.loads(_strip_markdown_fence(response.choices[0].message.content.strip()))
            report["session_id"] = session_id
            report["scene"] = session["scene"].value
            report["duration_seconds"] = time.time() - session["started_at"]
            report["transcript"] = session["transcript"]

            return report

        except Exception as e:
            return {
                "session_id": session_id,
                "scene": session["scene"].value,
                "duration_seconds": time.time() - session["started_at"],
                "vocabulary_score": session["cumulative_score"],
                "grammar_accuracy": session["cumulative_score"],
                "fluency_score": session["cumulative_score"],
                "overall_score": session["cumulative_score"],
                "highlights": [],
                "improvements": [],
                "transcript": session["transcript"],
                "error": str(e),
            }

    def end_session(self, session_id: str):
        """清理会话"""
        self._sessions.pop(session_id, None)
