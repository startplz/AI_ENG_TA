"""语音服务 — STT 转写 + TTS 合成 (OpenAI / 千问)"""
from __future__ import annotations

import base64
import io
import tempfile
from pathlib import Path

import httpx
from openai import AsyncOpenAI

from ..config import settings

QWEN_API = "https://dashscope.aliyuncs.com/api/v1/services/aigc/multimodal-generation/generation"


class SpeechService:
    """封装 STT 和 TTS，支持 OpenAI 和千问双后端"""

    def __init__(self):
        self._http = None
        self._stt_client = None
        self._tts_client = None
        self._stt_available = bool(settings.stt_api_key)
        self._tts_available = bool(settings.tts_api_key)

    @property
    def http(self):
        if self._http is None:
            self._http = httpx.AsyncClient(timeout=30.0)
        return self._http

    @property
    def stt_client(self):
        if self._stt_client is None and self._stt_available:
            self._stt_client = AsyncOpenAI(
                api_key=settings.stt_api_key,
                base_url=settings.stt_base_url,
            )
        return self._stt_client

    @property
    def tts_client(self):
        if self._tts_client is None and self._tts_available:
            self._tts_client = AsyncOpenAI(
                api_key=settings.tts_api_key,
                base_url=settings.tts_base_url,
            )
        return self._tts_client

    # ========== STT ==========

    async def transcribe(self, audio_bytes: bytes, filename: str = "audio.webm") -> str:
        if not self._stt_available or not audio_bytes or len(audio_bytes) < 100:
            return ""

        if settings.stt_provider == "qwen":
            return await self._transcribe_qwen(audio_bytes)
        else:
            return await self._transcribe_openai(audio_bytes, filename)

    async def _transcribe_openai(self, audio_bytes: bytes, filename: str) -> str:
        suffix = Path(filename).suffix or ".webm"
        with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as tmp:
            tmp.write(audio_bytes)
            tmp_path = tmp.name
        try:
            with open(tmp_path, "rb") as audio_file:
                transcript = await self.stt_client.audio.transcriptions.create(
                    model=settings.stt_model,
                    file=audio_file,
                    response_format="text",
                    language="en",
                )
            return transcript.strip()
        finally:
            Path(tmp_path).unlink(missing_ok=True)

    async def _transcribe_qwen(self, audio_bytes: bytes) -> str:
        """千问 Audio 多模态模型做 ASR"""
        audio_b64 = base64.b64encode(audio_bytes).decode("utf-8")

        resp = await self.http.post(
            QWEN_API,
            headers={
                "Authorization": f"Bearer {settings.stt_api_key}",
                "Content-Type": "application/json",
            },
            json={
                "model": settings.stt_model,
                "input": {
                    "messages": [{
                        "role": "user",
                        "content": [
                            {"audio": f"data:audio/webm;base64,{audio_b64}"},
                            {"text": "Transcribe the English speech in this audio. Return ONLY the raw transcribed words. No introductions, no prefixes like 'The transcription is', no explanations — just the exact words spoken."},
                        ],
                    }]
                },
            },
        )
        resp.raise_for_status()
        data = resp.json()

        choices = data.get("output", {}).get("choices", [])
        if not choices:
            return ""
        content = choices[0].get("message", {}).get("content", [])
        if not content:
            return ""

        text = content[0].get("text", "").strip()

        # 清洗千问可能加的前缀
        for prefix in [
            "The transcription text is:",
            "The transcription is:",
            "Transcription:",
            "The transcript is:",
        ]:
            if text.lower().startswith(prefix.lower()):
                text = text[len(prefix):].strip()
        # 去掉可能的引号包裹
        if text.startswith('"') and text.endswith('"'):
            text = text[1:-1]
        if text.startswith("'") and text.endswith("'"):
            text = text[1:-1]

        return text

    # ========== TTS ==========

    async def synthesize(self, text: str) -> str:
        if not self._tts_available or not text.strip():
            return ""
        if settings.tts_provider == "qwen":
            return await self._synthesize_qwen(text)
        else:
            return await self._synthesize_openai(text)

    async def _synthesize_openai(self, text: str) -> str:
        response = await self.tts_client.audio.speech.create(
            model=settings.tts_model,
            voice=settings.tts_voice,
            input=text,
            response_format="mp3",
        )
        audio_bytes = io.BytesIO()
        for chunk in response.iter_bytes():
            audio_bytes.write(chunk)
        return base64.b64encode(audio_bytes.getvalue()).decode("utf-8")

    async def _synthesize_qwen(self, text: str) -> str:
        resp = await self.http.post(
            QWEN_API,
            headers={
                "Authorization": f"Bearer {settings.tts_api_key}",
                "Content-Type": "application/json",
            },
            json={
                "model": settings.tts_model,
                "input": {"text": text},
                "parameters": {"voice": settings.tts_voice, "format": "mp3"},
            },
        )
        resp.raise_for_status()
        data = resp.json()
        audio_url = data.get("output", {}).get("audio", {}).get("url", "")
        if not audio_url:
            return ""
        audio_resp = await self.http.get(audio_url)
        audio_resp.raise_for_status()
        audio_bytes = audio_resp.content
        if not audio_bytes:
            return ""
        return base64.b64encode(audio_bytes).decode("utf-8")
