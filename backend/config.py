"""应用配置，从环境变量加载"""
import os
from pydantic_settings import BaseSettings
from dotenv import load_dotenv

load_dotenv()


class Settings(BaseSettings):
    # ---- LLM (DeepSeek / OpenAI 兼容) ----
    llm_api_key: str = os.getenv("LLM_API_KEY", os.getenv("OPENAI_API_KEY", ""))
    llm_base_url: str = os.getenv("LLM_BASE_URL", "https://api.deepseek.com")
    llm_model: str = os.getenv("LLM_MODEL", "deepseek-chat")

    # ---- STT (Whisper / Qwen) ----
    stt_provider: str = os.getenv("STT_PROVIDER", "openai")  # "openai" | "qwen"
    stt_api_key: str = os.getenv("STT_API_KEY", os.getenv("OPENAI_API_KEY", ""))
    stt_base_url: str = os.getenv("STT_BASE_URL", os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1"))
    stt_model: str = os.getenv("STT_MODEL", "whisper-1")

    # ---- TTS ----
    tts_provider: str = os.getenv("TTS_PROVIDER", "openai")  # "openai" | "qwen"
    tts_api_key: str = os.getenv("TTS_API_KEY", os.getenv("OPENAI_API_KEY", ""))
    tts_base_url: str = os.getenv("TTS_BASE_URL", os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1"))
    tts_model: str = os.getenv("TTS_MODEL", "tts-1")
    tts_voice: str = os.getenv("TTS_VOICE", "alloy")

    # ---- 服务端口 ----
    backend_port: int = int(os.getenv("BACKEND_PORT", "8000"))

    class Config:
        env_file = ".env"
        extra = "ignore"


settings = Settings()
