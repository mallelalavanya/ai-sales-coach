from collections.abc import Awaitable, Callable
from typing import Protocol

from ..models import CallSummary, CoachState, TranscriptTurn


TranscriptCallback = Callable[[TranscriptTurn], Awaitable[None]]


class CoachProvider(Protocol):
    async def analyze(self, transcript: list[TranscriptTurn]) -> CoachState:
        ...

    async def summarize(self, transcript: list[TranscriptTurn]) -> CallSummary:
        ...


class SttBridge(Protocol):
    async def start(self) -> None:
        ...

    async def close(self) -> None:
        ...

    async def send_twilio_media(self, track: str, payload: str) -> None:
        ...
