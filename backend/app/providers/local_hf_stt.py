import asyncio
import audioop
import base64
from collections import defaultdict

import numpy as np

from ..config import Settings
from ..models import Speaker, TranscriptTurn
from .contracts import TranscriptCallback
from .hf_cache import get_asr_pipeline


class LocalHuggingFaceSttBridge:
    def __init__(self, settings: Settings, on_turn: TranscriptCallback) -> None:
        self.settings = settings
        self.on_turn = on_turn
        self._buffers: dict[Speaker, bytearray] = defaultdict(bytearray)
        self._lock = asyncio.Lock()
        self._task: asyncio.Task | None = None

    async def start(self) -> None:
        self._task = asyncio.create_task(self._flush_loop())

    async def close(self) -> None:
        if self._task:
            self._task.cancel()
        await self._flush_all()

    async def send_twilio_media(self, track: str, payload: str) -> None:
        speaker = self._speaker_for_track(track)
        pcm_8k = audioop.ulaw2lin(base64.b64decode(payload), 2)
        pcm_16k, _ = audioop.ratecv(pcm_8k, 2, 1, 8000, 16000, None)
        async with self._lock:
            self._buffers[speaker].extend(pcm_16k)
        print(f"[stt] buffered track={track} speaker={speaker} bytes={len(pcm_16k)}")

    async def _flush_loop(self) -> None:
        while True:
            await asyncio.sleep(self.settings.stt_chunk_seconds)
            await self._flush_all()

    async def _flush_all(self) -> None:
        async with self._lock:
            chunks = {speaker: bytes(buffer) for speaker, buffer in self._buffers.items() if buffer}
            self._buffers.clear()
        for speaker, pcm in chunks.items():
            text = await asyncio.to_thread(self._transcribe_pcm, pcm)
            print(f"[stt] flush speaker={speaker} bytes={len(pcm)} text={text!r}")
            if text:
                await self.on_turn(TranscriptTurn(speaker=speaker, text=text, is_final=True))

    def _transcribe_pcm(self, pcm: bytes) -> str:
        audio = np.frombuffer(pcm, dtype=np.int16).astype(np.float32) / 32768.0
        if audio.size < 16000:
            return ""
        result = get_asr_pipeline(self.settings.hf_stt_model)({"array": audio, "sampling_rate": 16000})
        return str(result.get("text", "")).strip()

    def _speaker_for_track(self, track: str) -> Speaker:
        return "agent" if track == "inbound" else "customer"
