import asyncio
import base64
import json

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

    async def start(self) -> None:
        if not self.settings.deepgram_api_key:
            return
        await self._connect("agent")
        await self._connect("customer")

    async def close(self) -> None:
        for conn in self._connections.values():
            await conn.close()
        for task in self._tasks:
            task.cancel()
        self._connections.clear()

    async def send_twilio_media(self, track: str, payload: str) -> None:
        speaker = self._speaker_for_track(track)
        conn = self._connections.get(speaker)
        if conn:
            await conn.send(base64.b64decode(payload))

    async def _connect(self, speaker: Speaker) -> None:
        url = (
            "wss://api.deepgram.com/v1/listen"
            "?encoding=mulaw&sample_rate=8000&channels=1&interim_results=false"
            "&punctuate=true&smart_format=true&model=nova-2-phonecall"
        )
        conn = await websockets.connect(url, additional_headers={"Authorization": f"Token {self.settings.deepgram_api_key}"})
        self._connections[speaker] = conn
        task = asyncio.create_task(self._listen(speaker, conn))
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    async def _listen(self, speaker: Speaker, conn: websockets.ClientConnection) -> None:
        async for message in conn:
            data = json.loads(message)
            alternatives = data.get("channel", {}).get("alternatives", [])
            if not data.get("is_final") or not alternatives:
                continue
            text = alternatives[0].get("transcript", "").strip()
            if text:
                await self.on_turn(TranscriptTurn(speaker=speaker, text=text, is_final=True))

    def _speaker_for_track(self, track: str) -> Speaker:
        return "agent" if track == "inbound" else "customer"
