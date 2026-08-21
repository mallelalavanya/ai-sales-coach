from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    public_base_url: str = Field(default="http://localhost:8000")
    frontend_origin: str = Field(default="http://localhost:5173")

    twilio_account_sid: str = ""
    twilio_auth_token: str = ""
    twilio_api_key_sid: str = ""
    twilio_api_key_secret: str = ""
    twilio_twiml_app_sid: str = ""
    twilio_caller_id: str = ""

    stt_provider: str = "local_hf"
    deepgram_api_key: str = ""
    gemini_api_key: str = ""
    hf_stt_model: str = "distil-whisper/distil-small.en"
    stt_chunk_seconds: float = 4.0

    llm_provider: str = "local_hf"
    openai_api_key: str = ""
    openai_model: str = "gpt-4o-mini"
    groq_api_key: str = ""
    groq_model: str = "llama-3.1-8b-instant"
    hf_api_token: str = ""
    hf_api_model: str = "Qwen/Qwen2.5-7B-Instruct"
    hf_llm_model: str = "Qwen/Qwen2.5-0.5B-Instruct"
    hf_live_max_new_tokens: int = 96
    hf_summary_max_new_tokens: int = 180
    local_hf_summary: bool = False
    preload_hf_models: bool = False

    coach_every_turns: int = 2

    @property
    def ws_base_url(self) -> str:
        if self.public_base_url.startswith("https://"):
            return self.public_base_url.replace("https://", "wss://", 1)
        return self.public_base_url.replace("http://", "ws://", 1)


@lru_cache
def get_settings() -> Settings:
    return Settings()
