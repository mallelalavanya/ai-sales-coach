from .typing import CoachFactory
from ..call_store import CallStore
from ..config import Settings
from ..models import TranscriptTurn


class CallService:
    def __init__(self, store: CallStore, settings: Settings, coach_factory: CoachFactory) -> None:
        self.store = store
        self.settings = settings
        self.coach_factory = coach_factory

    async def add_transcript_turn(self, turn: TranscriptTurn) -> None:
        transcript = await self.store.add_turn(turn)
        if len(transcript) % self.settings.coach_every_turns == 0:
            coach = self.coach_factory()
            await self.store.set_coach(await coach.analyze(transcript))

    async def finish_call(self) -> None:
        snapshot = await self.store.snapshot()
        transcript = [TranscriptTurn(**turn) for turn in snapshot["transcript"]]
        if transcript:
            coach = self.coach_factory()
            await self.store.set_summary(await coach.summarize(transcript))
        await self.store.set_status("ended")
