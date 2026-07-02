"""
Streamlit 前端 — AI 英语口语陪练系统
功能：场景选择、音频录制、对话历史、实时评估侧边栏、终局报告
"""
from __future__ import annotations

import base64
import io
import time
from datetime import datetime

import requests
import streamlit as st

# ---- 配置 ----
BACKEND_URL = "http://localhost:8000"
API_PREFIX = f"{BACKEND_URL}/api"

st.set_page_config(
    page_title="AI English Tutor",
    page_icon="🎤",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ---- Session State 初始化 ----
DEFAULTS = {
    "session_id": None,
    "scene": None,
    "chat_history": [],        # list of {"role": str, "text": str, "timestamp": datetime}
    "evaluation_notes": [],    # list of evaluation notes
    "current_score": 50.0,
    "score_history": [50.0],
    "phase_label": None,
    "session_active": False,
    "report": None,
    "pending_audio": None,     # base64 of latest tutor TTS
}
for key, val in DEFAULTS.items():
    if key not in st.session_state:
        st.session_state[key] = val

if "_last_audio_hash" not in st.session_state:
    st.session_state["_last_audio_hash"] = None


# ---- 辅助函数 ----

def call_api(method: str, path: str, json_data: dict | None = None) -> dict:
    """调用后端 API"""
    url = f"{API_PREFIX}{path}"
    try:
        if method == "POST":
            resp = requests.post(url, json=json_data, timeout=30)
        else:
            resp = requests.get(url, timeout=10)
        resp.raise_for_status()
        return resp.json()
    except requests.exceptions.ConnectionError:
        st.error("⚠️ 无法连接后端服务，请确保 FastAPI 已启动在 localhost:8000")
        return {}
    except requests.exceptions.RequestException as e:
        st.error(f"API 请求失败: {e}")
        return {}


def render_audio_player(audio_base64: str, autoplay: bool = True):
    """渲染音频播放器（用于播放 TTS），自动检测 WAV/MP3"""
    if not audio_base64:
        return
    autoplay_attr = "autoplay" if autoplay else ""
    mime = "audio/wav" if audio_base64[:4] == "UklG" else "audio/mp3"
    audio_html = f"""
    <audio {autoplay_attr} controls style="width:100%;margin-top:8px;">
        <source src="data:{mime};base64,{audio_base64}" type="{mime}">
    </audio>
    """
    st.markdown(audio_html, unsafe_allow_html=True)




# ---- 页面标题 ----
st.title("🎤 AI 英语口语陪练")
st.caption("Multi-Agent 架构 · Tutor 对话 · Evaluator 实时评估 · Director 场景管理")

# ---- 侧边栏：评估面板 ----
with st.sidebar:
    st.header("📊 实时评估")

    # 评分仪表盘
    score = st.session_state.current_score
    st.metric(
        label="综合评分",
        value=f"{score:.0f}/100",
        delta=f"{score - st.session_state.score_history[0]:+.0f}" if len(st.session_state.score_history) > 1 else None,
    )

    # 评分进度条
    st.progress(score / 100, text=f"{'🟢' if score >= 70 else '🟡' if score >= 40 else '🔴'} {'优秀' if score >= 80 else '良好' if score >= 60 else '加油'}")

    # 评分历史折线图
    if len(st.session_state.score_history) > 1:
        st.line_chart(
            {"评分": st.session_state.score_history},
            height=150,
        )

    st.divider()

    # 评估笔记
    st.subheader("📝 评估笔记")

    if not st.session_state.evaluation_notes:
        st.caption("开始对话后，这里会实时显示评估反馈...")

    for i, note in enumerate(st.session_state.evaluation_notes):
        if note.get("type") == "grammar_mistake":
            with st.container(border=True):
                st.markdown(f"**❌ 语法纠正**")
                st.caption(f"你说: _{note.get('original', '')}_")
                st.markdown(f"✅ {note.get('correction', '')}")
                if note.get("explanation"):
                    st.caption(f"💡 {note.get('explanation', '')}")
        elif note.get("type") == "better_expression":
            with st.container(border=True):
                st.markdown(f"**✨ 更地道的表达**")
                st.caption(f"你说: _{note.get('original', '')}_")
                st.markdown(f"🎯 {note.get('correction', '')}")
                if note.get("explanation"):
                    st.caption(f"💡 {note.get('explanation', '')}")
        elif note.get("type") == "score_update":
            pass  # 评分更新不占空间，用仪表盘展示

    st.divider()

    # 结束会话按钮
    if st.session_state.session_active:
        if st.button("🏁 结束会话 & 生成报告", type="primary", use_container_width=True):
            with st.spinner("正在生成评估报告..."):
                report = call_api("POST", f"/session/{st.session_state.session_id}/end")
                if report:
                    st.session_state.report = report
                    st.session_state.session_active = False
                    st.rerun()


# ---- 主区域 ----

# === Step 1: 场景选择（会话未开始时） ===
if not st.session_state.session_active:
    st.subheader("Step 1: 选择练习场景")

    col1, col2, col3, col4 = st.columns(4)

    scenes = {
        "💼 雅思面试": ("interview", "模拟雅思口语考试，涵盖 Part 1-3"),
        "🍽️ 餐厅点餐": ("restaurant", "在纽约餐厅与服务员对话"),
        "📊 商务会议": ("meeting", "项目启动会议，讨论方案"),
        "💬 日常闲聊": ("casual", "轻松随意的英语对话"),
    }

    cols = [col1, col2, col3, col4]
    selected = None

    for i, (label, (key, desc)) in enumerate(scenes.items()):
        with cols[i]:
            if st.button(label, use_container_width=True, help=desc):
                selected = key
                st.session_state.scene = selected
            st.caption(desc)

    if selected or st.session_state.scene:
        scene = selected or st.session_state.scene
        st.divider()
        st.subheader("Step 2: 开始会话")

        if st.button("🚀 开始对话", type="primary", use_container_width=True):
            with st.spinner("AI 导师正在准备..."):
                result = call_api("POST", "/session/create", json_data={
                    "scene": scene,
                    "user_name": "Student",
                    "difficulty": "intermediate",
                })

                if result.get("session_id"):
                    st.session_state.session_id = result["session_id"]
                    st.session_state.scene = result.get("scene", scene)
                    st.session_state.session_active = True
                    st.session_state.chat_history = []
                    st.session_state.evaluation_notes = []
                    st.session_state.current_score = 50.0
                    st.session_state.score_history = [50.0]
                    st.session_state.report = None

                    # 导师开场白
                    opening = result.get("tutor_opening", "")
                    st.session_state.chat_history.append({
                        "role": "tutor",
                        "text": opening,
                        "timestamp": datetime.now(),
                    })
                    st.session_state.pending_audio = result.get("audio_base64", "")
                    st.rerun()


# === Step 3: 进行中的会话 ===
if st.session_state.session_active:
    session_id = st.session_state.session_id
    phase_label = st.session_state.phase_label

    # 场景信息栏
    scene_names = {
        "interview": "💼 雅思面试",
        "restaurant": "🍽️ 餐厅点餐",
        "meeting": "📊 商务会议",
        "casual": "💬 日常闲聊",
    }
    scene_display = scene_names.get(st.session_state.scene, st.session_state.scene)

    info_col1, info_col2, info_col3 = st.columns([2, 1, 1])
    with info_col1:
        st.markdown(f"**场景**: {scene_display}")
    with info_col2:
        st.markdown(f"**评分**: {st.session_state.current_score:.0f}/100")
    with info_col3:
        if st.button("🔄 重新开始", use_container_width=True):
            # 清理旧会话
            call_api("GET", f"/session/{session_id}/end")
            for key in DEFAULTS:
                st.session_state[key] = DEFAULTS[key]
            st.rerun()

    st.divider()

    # ---- 对话历史区域 ----
    st.subheader("💬 对话")

    chat_container = st.container(height=450, border=True)

    with chat_container:
        for msg in st.session_state.chat_history:
            if msg["role"] == "tutor":
                with st.chat_message("assistant", avatar="👩‍🏫"):
                    st.markdown(msg["text"])
            elif msg["role"] == "user":
                with st.chat_message("user", avatar="🧑‍🎓"):
                    st.markdown(msg["text"])
            elif msg["role"] == "system":
                with st.chat_message("system", avatar="🤖"):
                    st.caption(msg["text"])

    # 播放最新的 TTS（如果有）
    if st.session_state.pending_audio:
        render_audio_player(st.session_state.pending_audio, autoplay=True)
        st.session_state.pending_audio = None

    # ---- 输入区域 ----
    st.divider()

    tab_voice, tab_text = st.tabs(["🎙️ 语音输入", "⌨️ 文本输入"])

    # --- 语音输入 Tab ---
    with tab_voice:
        st.caption("点击录音按钮说话，说完再次点击停止（千问 ASR 自动转写）")
        st.info("🎧 语音识别 + 语音播报均由千问提供，支持 Chrome / Safari")

        # 用递增 key 强制 st.audio_input 在每次成功处理后重置
        voice_key = f"voice_recorder_{st.session_state.get('_voice_reset_counter', 0)}"
        audio_input = st.audio_input("点击录音", key=voice_key)

        if audio_input is not None:
            try:
                audio_bytes = audio_input.read()
            except Exception:
                st.error("录音读取失败，请重试")
                audio_input = None

        if audio_input is not None:
            # 用音频数据长度+前8字节做去重指纹
            fingerprint = f"{len(audio_bytes)}-{audio_bytes[:8].hex()}"
            if st.session_state.get("_last_voice_fp") == fingerprint:
                audio_input = None
            else:
                st.session_state["_last_voice_fp"] = fingerprint

        if audio_input is not None:
            with st.spinner("🎯 AI 正在处理语音..."):
                try:
                    audio_b64 = base64.b64encode(audio_bytes).decode("utf-8")

                    result = call_api("POST", "/chat/voice", json_data={
                        "session_id": session_id,
                        "audio_base64": audio_b64,
                    })

                    if result:
                        user_text = result.get("recognized_text", "")

                        if user_text:
                            st.session_state.chat_history.append({
                                "role": "user", "text": user_text,
                                "timestamp": datetime.now(),
                            })

                        tutor_text = result.get("tutor_text", "")
                        if tutor_text:
                            st.session_state.chat_history.append({
                                "role": "tutor", "text": tutor_text,
                                "timestamp": datetime.now(),
                            })

                        for note in result.get("evaluation_notes", []):
                            if note.get("type") == "score_update":
                                st.session_state.current_score = note.get("score", st.session_state.current_score)
                                st.session_state.score_history.append(st.session_state.current_score)
                            elif note.get("type") in ("grammar_mistake", "better_expression"):
                                if note not in st.session_state.evaluation_notes:
                                    st.session_state.evaluation_notes.append(note)

                        if result.get("phase_info"):
                            phase_info = result["phase_info"]
                            label = phase_info.get("phase_label", {}).get("label", "")
                            st.session_state.phase_label = label
                            st.session_state.chat_history.append({
                                "role": "system",
                                "text": f"📍 进入新阶段: {label}",
                                "timestamp": datetime.now(),
                            })

                        if result.get("can_end"):
                            st.info("🏁 已达到足够的对话轮数，你可以结束会话获取评估报告。")

                        st.session_state.pending_audio = result.get("audio_base64", "")

                        # 递增计数器，让下一次录音用新的 widget key
                        st.session_state["_voice_reset_counter"] = st.session_state.get("_voice_reset_counter", 0) + 1
                        st.rerun()
                except Exception as e:
                    st.error(f"语音处理失败: {e}")

    # --- 文本输入 Tab ---
    with tab_text:
        text_input = st.chat_input("输入英文回复...")

        if text_input:
            with st.spinner("AI 导师正在回复..."):
                result = call_api("POST", "/chat/text", json_data={
                    "session_id": session_id,
                    "text": text_input,
                })

                if result:
                    user_text = result.get("recognized_text", text_input)
                    if user_text:
                        st.session_state.chat_history.append({
                            "role": "user",
                            "text": user_text,
                            "timestamp": datetime.now(),
                        })

                    tutor_text = result.get("tutor_text", "")
                    if tutor_text:
                        st.session_state.chat_history.append({
                            "role": "tutor",
                            "text": tutor_text,
                            "timestamp": datetime.now(),
                        })

                    # 处理评估结果
                    eval_notes = result.get("evaluation_notes", [])
                    for note in eval_notes:
                        if note.get("type") == "score_update":
                            st.session_state.current_score = note.get("score", st.session_state.current_score)
                            st.session_state.score_history.append(st.session_state.current_score)
                        elif note.get("type") in ("grammar_mistake", "better_expression"):
                            if note not in st.session_state.evaluation_notes:
                                st.session_state.evaluation_notes.append(note)

                    # 阶段推进
                    if result.get("phase_info"):
                        phase_info = result["phase_info"]
                        label = phase_info.get("phase_label", {}).get("label", "")
                        st.session_state.phase_label = label
                        st.session_state.chat_history.append({
                            "role": "system",
                            "text": f"📍 进入新阶段: {label}",
                            "timestamp": datetime.now(),
                        })

                    if result.get("can_end"):
                        st.info("🏁 已达到足够的对话轮数，你可以结束会话获取评估报告。")

                    st.session_state.pending_audio = result.get("audio_base64", "")
                    st.rerun()


# === Step 4: 终局报告 ===
if st.session_state.report:
    report = st.session_state.report

    st.divider()
    st.header("📋 学习报告")

    if st.button("🔄 开始新会话", type="primary"):
        for key in DEFAULTS:
            st.session_state[key] = DEFAULTS[key]
        st.rerun()

    # 量化评分
    col1, col2, col3, col4 = st.columns(4)
    with col1:
        st.metric("📚 词汇量", f"{report.get('vocabulary_score', 0):.0f}/100")
    with col2:
        st.metric("📝 语法准确度", f"{report.get('grammar_accuracy', 0):.0f}/100")
    with col3:
        st.metric("💨 流畅度", f"{report.get('fluency_score', 0):.0f}/100")
    with col4:
        overall = report.get("overall_score", 0)
        emoji = "🏆" if overall >= 80 else "👍" if overall >= 60 else "📖"
        st.metric(f"{emoji} 综合评分", f"{overall:.0f}/100")

    st.divider()

    # 亮点和改进
    col_good, col_improve = st.columns(2)
    with col_good:
        st.subheader("✨ 亮点")
        for h in report.get("highlights", []):
            st.markdown(f"- {h}")
        if not report.get("highlights"):
            st.caption("（无）")

    with col_improve:
        st.subheader("🎯 需要改进")
        for imp in report.get("improvements", []):
            st.markdown(f"- {imp}")
        if not report.get("improvements"):
            st.caption("（无）")

    # 对话记录
    st.divider()
    st.subheader("📜 完整对话记录")
    transcript = report.get("transcript", [])
    for turn_data in transcript:
        with st.expander(f"Turn {turn_data.get('turn', '?')}", expanded=False):
            st.markdown(f"**🧑‍🎓 Student**: {turn_data.get('user', '')}")
            st.markdown(f"**👩‍🏫 Tutor**: {turn_data.get('tutor', '')}")

    # 会话时长
    duration = report.get("duration_seconds", 0)
    st.caption(f"会话时长: {duration:.0f} 秒 ({duration/60:.1f} 分钟)")
