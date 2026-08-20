import asyncio
import sqlite3
import json
from dataclasses import dataclass, field
from pathlib import Path

from .models import CallSummary, CoachState, TranscriptTurn

DB_PATH = Path(__file__).resolve().parents[1] / "data.db"


def _ensure_db() -> None:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS calls (
            call_sid TEXT PRIMARY KEY,
            status TEXT,
            target_number TEXT,
            started_at TEXT,
            ended_at TEXT
        )
        """
    )
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS transcript (
            id TEXT PRIMARY KEY,
            call_sid TEXT,
            speaker TEXT,
            text TEXT,
            created_at TEXT
        )
        """
    )
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS summaries (
            call_sid TEXT PRIMARY KEY,
            summary_json TEXT
        )
        """
    )
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS coaches (
            call_sid TEXT PRIMARY KEY,
            coach_json TEXT
        )
        """
    )
    conn.commit()
    conn.close()


_ensure_db()


@dataclass
class CallSession:
    call_sid: str = "demo"
    status: str = "idle"
    target_number: str | None = None
    transcript: list[TranscriptTurn] = field(default_factory=list)
    coach: CoachState = field(default_factory=CoachState)
    summary: CallSummary | None = None


class CallStore:
    def __init__(self) -> None:
        self._session = CallSession()
        self._subscribers: set[asyncio.Queue[dict]] = set()
        self._lock = asyncio.Lock()
        self._db_path = DB_PATH

    async def snapshot(self) -> dict:
        async with self._lock:
            return {
                "call_sid": self._session.call_sid,
                "status": self._session.status,
                "target_number": self._session.target_number,
                "transcript": [turn.model_dump(mode="json") for turn in self._session.transcript],
                "coach": self._session.coach.model_dump(mode="json"),
                "summary": self._session.summary.model_dump(mode="json") if self._session.summary else None,
            }

    async def reset(self, call_sid: str = "demo", target_number: str | None = None) -> None:
        async with self._lock:
            self._session = CallSession(call_sid=call_sid, status="dialing", target_number=target_number)
        await self.publish("snapshot", await self.snapshot())
        # persist call record
        conn = sqlite3.connect(self._db_path)
        cur = conn.cursor()
        cur.execute(
            "INSERT OR REPLACE INTO calls (call_sid, status, target_number, started_at) VALUES (?, ?, ?, datetime('now'))",
            (call_sid, self._session.status, target_number),
        )
        conn.commit()
        conn.close()

    async def set_status(self, status: str, call_sid: str | None = None) -> None:
        async with self._lock:
            self._session.status = status
            if call_sid:
                self._session.call_sid = call_sid
            payload = {"status": self._session.status, "call_sid": self._session.call_sid}
        await self.publish("status", payload)

    async def add_turn(self, turn: TranscriptTurn) -> list[TranscriptTurn]:
        async with self._lock:
            self._session.transcript.append(turn)
            transcript = list(self._session.transcript)
        await self.publish("transcript_turn", turn.model_dump(mode="json"))
        # persist transcript
        conn = sqlite3.connect(self._db_path)
        cur = conn.cursor()
        cur.execute(
            "INSERT OR REPLACE INTO transcript (id, call_sid, speaker, text, created_at) VALUES (?, ?, ?, ?, ?)",
            (turn.id, self._session.call_sid, turn.speaker, turn.text, turn.created_at.isoformat()),
        )
        conn.commit()
        conn.close()
        return transcript

    async def set_coach(self, coach: CoachState) -> None:
        async with self._lock:
            self._session.coach = coach
        await self.publish("coach", coach.model_dump(mode="json"))
        # persist coach state
        conn = sqlite3.connect(self._db_path)
        cur = conn.cursor()
        cur.execute(
            "INSERT OR REPLACE INTO coaches (call_sid, coach_json) VALUES (?, ?)",
            (self._session.call_sid, json.dumps(coach.model_dump(mode="json"))),
        )
        conn.commit()
        conn.close()

    async def set_summary(self, summary: CallSummary) -> None:
        async with self._lock:
            self._session.summary = summary
        await self.publish("summary", summary.model_dump(mode="json"))
        # persist summary
        conn = sqlite3.connect(self._db_path)
        cur = conn.cursor()
        cur.execute(
            "INSERT OR REPLACE INTO summaries (call_sid, summary_json) VALUES (?, ?)",
            (self._session.call_sid, json.dumps(summary.model_dump(mode="json"))),
        )
        conn.commit()
        conn.close()

    async def subscribe(self) -> asyncio.Queue[dict]:
        queue: asyncio.Queue[dict] = asyncio.Queue(maxsize=200)
        self._subscribers.add(queue)
        await queue.put({"type": "snapshot", "payload": await self.snapshot()})
        return queue

    def unsubscribe(self, queue: asyncio.Queue[dict]) -> None:
        self._subscribers.discard(queue)

    async def publish(self, event_type: str, payload: dict) -> None:
        event = {"type": event_type, "payload": payload}
        dead: list[asyncio.Queue[dict]] = []
        for queue in self._subscribers:
            try:
                queue.put_nowait(event)
            except asyncio.QueueFull:
                dead.append(queue)
        for queue in dead:
            self.unsubscribe(queue)


store = CallStore()
