"""核心 API 路由 — Multi-Agent 协同编排"""
from __future__ import annotations

import asyncio
import base64

from fastapi import APIRouter, HTTPException

from ..agents.director import DirectorAgent
from ..agents.evaluator import EvaluatorAgent
from ..agents.tutor import TutorAgent
from ..models.schemas import (
    AudioChunkRequest,
    EvaluationNote,
    SceneType,
    SessionCreateRequest,
    SessionReport,
    TextMessageRequest,
    TutorResponse,
)
from ..services.session import SessionManager
from ..services.speech import SpeechService

router = APIRouter(prefix="/api", tags=["chat"])

# ---- 全局服务实例 (PoC 阶段使用模块级单例) ----
session_mgr = SessionManager()
speech_svc = SpeechService()
tutor_agent = TutorAgent()
evaluator_agent = EvaluatorAgent()
director_agent = DirectorAgent()

# 用于存放待推送的评估结果（session_id -> list of EvaluationNote）
_pending_evaluations: dict[str, list[dict]] = {}


# ---- 会话管理 ----

@router.post("/session/create")
async def create_session(req: SessionCreateRequest):
    """创建新会话"""
    session_id = session_mgr.create(req.scene)
    director_agent.create_session(session_id, req.scene)

    # 生成开场白
    opening = await tutor_agent.generate_reply(
        conversation_history=[],
        scene=req.scene.value,
        difficulty=req.difficulty,
        user_name=req.user_name,
    )

    # 生成 TTS
    audio_b64 = await speech_svc.synthesize(opening)

    session_mgr.add_message(session_id, "tutor", opening)
    _pending_evaluations[session_id] = []

    return {
        "session_id": session_id,
        "scene": req.scene.value,
        "tutor_opening": opening,
        "audio_base64": audio_b64,
    }


@router.post("/session/{session_id}/end")
async def end_session(session_id: str):
    """结束会话并生成报告"""
    report = await director_agent.generate_report(session_id)

    sessions = getattr(director_agent, "_sessions", {})
    session = sessions.get(session_id, {})

    return SessionReport(
        session_id=session_id,
        scene=session.get("scene", SceneType.CASUAL),
        duration_seconds=report.get("duration_seconds", 0),
        vocabulary_score=report.get("vocabulary_score", 50),
        grammar_accuracy=report.get("grammar_accuracy", 50),
        fluency_score=report.get("fluency_score", 50),
        overall_score=report.get("overall_score", 50),
        highlights=report.get("highlights", []),
        improvements=report.get("improvements", []),
        transcript=report.get("transcript", []),
    )


# ---- 核心对话接口 ----

@router.post("/chat/voice")
async def chat_voice(req: AudioChunkRequest):
    """
    语音对话接口 — 核心 Multi-Agent 流水线:
    1. Whisper STT 转写
    2. Tutor Agent 生成回复
    3. TTS 合成语音
    4. Evaluator Agent 异步旁听分析
    5. Director Agent 阶段管理
    """
    session_id = req.session_id
    if session_id not in session_mgr._conversations:
        raise HTTPException(status_code=404, detail="Session not found")

    # Step 1: STT
    audio_bytes = base64.b64decode(req.audio_base64)
    user_text = await speech_svc.transcribe(audio_bytes)

    if not user_text:
        return {
            "session_id": session_id,
            "recognized_text": "",
            "tutor_text": "Sorry, I didn't catch that. Could you say it again?",
            "audio_base64": "",
            "phase_info": None,
        }

    user_text = user_text.strip()
    session_mgr.add_message(session_id, "user", user_text)

    # Step 2: Tutor Agent 生成回复
    history = session_mgr.get_history(session_id)
    session_data = director_agent.get_session(session_id) or {}
    scene = session_data.get("scene", SceneType.CASUAL)

    tutor_text = await tutor_agent.generate_reply(
        conversation_history=history,
        scene=scene.value if hasattr(scene, "value") else "casual",
        difficulty="intermediate",
        user_name="Student",
    )

    session_mgr.add_message(session_id, "tutor", tutor_text)

    # Step 3: TTS (与 Step 4 并行)
    audio_task = asyncio.create_task(speech_svc.synthesize(tutor_text))

    # Step 4: Evaluator Agent 异步旁听
    context = session_mgr.get_recent_context(session_id)
    eval_task = asyncio.create_task(
        evaluator_agent.evaluate(user_text, tutor_text, context)
    )

    # Step 5: Director Agent 阶段管理
    director_agent.record_turn(session_id, user_text, tutor_text)
    phase_info = None
    if director_agent.should_advance_phase(session_id):
        new_phase = director_agent.advance_phase(session_id)
        if new_phase:
            phase_info = {
                "new_phase": new_phase,
                "phase_label": director_agent.get_current_phase(session_id),
            }

    # 等待并行任务完成
    audio_b64 = await audio_task
    eval_result = await eval_task

    # 处理评估结果
    eval_notes = []
    score_delta = eval_result.get("score_adjustment", 0)
    director_agent.apply_score_delta(session_id, score_delta)

    for mistake in eval_result.get("grammar_mistakes", []):
        eval_notes.append({
            "type": "grammar_mistake",
            "original": mistake.get("original", ""),
            "correction": mistake.get("correction", ""),
            "explanation": mistake.get("explanation", ""),
        })

    for expr in eval_result.get("better_expressions", []):
        eval_notes.append({
            "type": "better_expression",
            "original": expr.get("original", ""),
            "correction": expr.get("suggestion", ""),
            "explanation": expr.get("explanation", ""),
        })

    # 重新读取评分（apply_score_delta 之后的最新值）
    updated_session = director_agent.get_session(session_id) or {}
    current_score = updated_session.get("cumulative_score", 50)
    eval_notes.append({
        "type": "score_update",
        "score": current_score,
        "delta": score_delta,
    })

    # 存储待推送的评估
    if session_id not in _pending_evaluations:
        _pending_evaluations[session_id] = []
    _pending_evaluations[session_id].extend(eval_notes)

    can_end = director_agent.can_end_session(session_id)

    return {
        "session_id": session_id,
        "recognized_text": user_text,
        "tutor_text": tutor_text,
        "audio_base64": audio_b64,
        "evaluation_notes": eval_notes,
        "phase_info": phase_info,
        "can_end": can_end,
        "current_score": current_score,
    }


@router.post("/chat/text")
async def chat_text(req: TextMessageRequest):
    """文本对话接口 — 与 voice 相同但跳过 STT"""
    session_id = req.session_id
    if session_id not in session_mgr._conversations:
        raise HTTPException(status_code=404, detail="Session not found")

    user_text = req.text.strip()
    session_mgr.add_message(session_id, "user", user_text)

    history = session_mgr.get_history(session_id)
    session_data = director_agent.get_session(session_id) or {}
    scene = session_data.get("scene", SceneType.CASUAL)

    # Tutor + TTS 并行
    tutor_text = await tutor_agent.generate_reply(
        conversation_history=history,
        scene=scene.value if hasattr(scene, "value") else "casual",
        difficulty="intermediate",
        user_name="Student",
    )
    session_mgr.add_message(session_id, "tutor", tutor_text)

    audio_task = asyncio.create_task(speech_svc.synthesize(tutor_text))

    # Evaluator 异步旁听
    context = session_mgr.get_recent_context(session_id)
    eval_task = asyncio.create_task(
        evaluator_agent.evaluate(user_text, tutor_text, context)
    )

    # Director 阶段管理
    director_agent.record_turn(session_id, user_text, tutor_text)
    phase_info = None
    if director_agent.should_advance_phase(session_id):
        new_phase = director_agent.advance_phase(session_id)
        if new_phase:
            phase_info = {
                "new_phase": new_phase,
                "phase_label": director_agent.get_current_phase(session_id),
            }

    audio_b64 = await audio_task
    eval_result = await eval_task

    # 处理评估结果
    eval_notes = []
    score_delta = eval_result.get("score_adjustment", 0)
    director_agent.apply_score_delta(session_id, score_delta)

    for mistake in eval_result.get("grammar_mistakes", []):
        eval_notes.append({
            "type": "grammar_mistake",
            "original": mistake.get("original", ""),
            "correction": mistake.get("correction", ""),
            "explanation": mistake.get("explanation", ""),
        })
    for expr in eval_result.get("better_expressions", []):
        eval_notes.append({
            "type": "better_expression",
            "original": expr.get("original", ""),
            "correction": expr.get("suggestion", ""),
            "explanation": expr.get("explanation", ""),
        })

    # 重新读取——apply_score_delta 之后的最新值
    updated_session = director_agent.get_session(session_id) or {}
    current_score = updated_session.get("cumulative_score", 50)
    eval_notes.append({"type": "score_update", "score": current_score, "delta": score_delta})

    if session_id not in _pending_evaluations:
        _pending_evaluations[session_id] = []
    _pending_evaluations[session_id].extend(eval_notes)

    can_end = director_agent.can_end_session(session_id)

    return {
        "session_id": session_id,
        "recognized_text": user_text,
        "tutor_text": tutor_text,
        "audio_base64": audio_b64,
        "evaluation_notes": eval_notes,
        "phase_info": phase_info,
        "can_end": can_end,
        "current_score": current_score,
    }


# ---- 评估结果轮询 ----

@router.get("/session/{session_id}/evaluations")
async def get_evaluations(session_id: str):
    """获取并清空待推送的评估结果"""
    notes = _pending_evaluations.pop(session_id, [])
    return {"session_id": session_id, "notes": notes}
