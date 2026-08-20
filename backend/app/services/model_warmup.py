import asyncio

from ..config import Settings
from ..providers.hf_cache import get_asr_pipeline, get_text_generation_pipeline


async def warm_hugging_face_models(settings: Settings) -> dict:
    warmed: list[str] = []

    if settings.stt_provider.lower() == "local_hf":
        await asyncio.to_thread(get_asr_pipeline, settings.hf_stt_model)
        warmed.append(settings.hf_stt_model)

    if settings.llm_provider.lower() == "local_hf":
        await asyncio.to_thread(get_text_generation_pipeline, settings.hf_llm_model)
        warmed.append(settings.hf_llm_model)

    return {"warmed": warmed}
