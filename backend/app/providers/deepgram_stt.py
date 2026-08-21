import asyncio
import base64
import json
from collections import defaultdict

import websockets

from ..config import Settings
from ..models import Speaker, TranscriptTurn
from .contracts import TranscriptCallback


class DeepgramBridge:
    def __init__(self, settings: Settings, on_turn: TranscriptCallback) -> None:
        self.settings = settings
        self.on_turn = on_turn
        self._connections: dict[str, websockets.ClientConnection] = {}
        self._tasks: set[asyncio.Task] = set()
        self._pending_audio: dict[str, bytearray] = defaultdict(bytearray)

    async def start(self) -> None:
        if not self.settings.deepgram_api_key:
            return
        for speaker in ("agent", "customer"):
            task = asyncio.create_task(self._connect(speaker))
            self._tasks.add(task)
            task.add_done_callback(self._tasks.discard)

    async def close(self) -> None:
        for conn in self._connections.values():
            await conn.close()
        for task in self._tasks:
            task.cancel()
        self._connections.clear()
        self._pending_audio.clear()

    async def send_twilio_media(self, track: str, payload: str) -> None:
        speaker = self._speaker_for_track(track)
        chunk = base64.b64decode(payload)
        conn = self._connections.get(speaker)
        if conn:
            await conn.send(chunk)
            print(f"[deepgram] sent track={track} speaker={speaker} bytes={len(chunk)} connected=true")
        else:
            self._pending_audio[speaker].extend(chunk)
            print(f"[deepgram] buffered track={track} speaker={speaker} bytes={len(chunk)} connected=false")

    async def _connect(self, speaker: Speaker) -> None:
        url = (
            "wss://api.deepgram.com/v1/listen"
            "?encoding=mulaw&sample_rate=8000&channels=1&interim_results=false"
            "&punctuate=true&smart_format=true&model=nova-2-phonecall"
        )
        try:
            conn = await websockets.connect(
                url,
                additional_headers={"Authorization": f"Token {self.settings.deepgram_api_key}"},
                open_timeout=20,
                close_timeout=5,
            )
        except Exception as exc:
            print(f"[deepgram] connect failed speaker={speaker} error={exc}")
            return

        self._connections[speaker] = conn
        pending = self._pending_audio.pop(speaker, bytearray())
        if pending:
            try:
                await conn.send(bytes(pending))
            except Exception as exc:
                print(f"[deepgram] flush failed speaker={speaker} error={exc}")
        task = asyncio.create_task(self._listen(speaker, conn))
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    async def _listen(self, speaker: Speaker, conn: websockets.ClientConnection) -> None:
        try:
            async for message in conn:
                data = json.loads(message)
                alternatives = data.get("channel", {}).get("alternatives", [])
                if not data.get("is_final") or not alternatives:
                    continue
                text = alternatives[0].get("transcript", "").strip()
                print(f"[deepgram] transcript speaker={speaker} text={text!r}")
                if text:
                    await self.on_turn(TranscriptTurn(speaker=speaker, text=text, is_final=True))
        except Exception as exc:
            print(f"[deepgram] listen ended speaker={speaker} error={exc}")

    def _speaker_for_track(self, track: str) -> Speaker:
        return "agent" if track == "inbound" else "customer"
