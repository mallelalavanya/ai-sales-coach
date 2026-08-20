from datetime import datetime, timezone
from typing import Literal
from uuid import uuid4

from pydantic import BaseModel, Field


Speaker = Literal["agent", "customer"]


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class TranscriptTurn(BaseModel):
    id: str = Field(default_factory=lambda: uuid4().hex)
    speaker: Speaker
    text: str
    is_final: bool = True
    created_at: datetime = Field(default_factory=utc_now)


class CoachState(BaseModel):
    stage: str = "opening"
    sentiment: str = "neutral"
    next_move: str = "Confirm who you are speaking with, state the reason for the call, and ask what prompted their enquiry."
    rationale: str = "Waiting for enough conversation context."
    updated_at: datetime = Field(default_factory=utc_now)


class CallSummary(BaseModel):
    key_points: list[str] = Field(default_factory=list)
    objections: list[str] = Field(default_factory=list)
    commitments: list[str] = Field(default_factory=list)
    recommended_next_steps: list[str] = Field(default_factory=list)


class UiEvent(BaseModel):
    type: str
    payload: dict
