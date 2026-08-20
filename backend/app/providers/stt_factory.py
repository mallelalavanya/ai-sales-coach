from ..config import Settings
from .contracts import SttBridge, TranscriptCallback
from .noop_stt import NoopSttBridge


def create_stt_bridge(settings: Settings, on_turn: TranscriptCallback) -> SttBridge:
    provider = settings.stt_provider.lower()
    if provider == "local_hf":
        from .local_hf_stt import LocalHuggingFaceSttBridge

        return LocalHuggingFaceSttBridge(settings, on_turn)
    if provider == "deepgram":
        from .deepgram_stt import DeepgramBridge

        return DeepgramBridge(settings, on_turn)
    return NoopSttBridge()
