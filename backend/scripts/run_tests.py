import asyncio
import json
import os
import random
import sys
from typing import List

# Ensure backend package is on sys.path when running the script directly
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[1]))

os.environ.setdefault("LLM_PROVIDER", "heuristic")

from app.call_store import store
from app.coach import create_sales_coach
from app.config import get_settings
from app.services.call_service import CallService
from app.models import TranscriptTurn


SAMPLE_AGENT = [
    "Hi, this is Alex from Prime Estates. I'm calling about your enquiry.",
    "Can you tell me your timeline for moving?",
    "Have you arranged financing or seen a lender?",
    "Would you like to schedule a viewing this weekend?",
    "What is your budget range for this property?",
]

SAMPLE_CUSTOMER = [
    "We're just looking, not ready yet.",
    "We have a mortgage in principle and can move next month.",
    "The price seems a bit high for our budget.",
    "We've had the property on the market for three months already.",
    "I'm concerned about the fees and process.",
]


async def run_one_test(idx: int, call_service: CallService) -> dict:
    call_sid = f"test-{idx}"
    await store.reset(call_sid, None)
    # build a random-length dialogue
    turns = []
    length = random.randint(4, 12)
    speaker = random.choice(["agent", "customer"])  # who starts
    for i in range(length):
        text = random.choice(SAMPLE_AGENT if speaker == "agent" else SAMPLE_CUSTOMER)
        turn = TranscriptTurn(speaker=speaker, text=text)
        await call_service.add_transcript_turn(turn)
        turns.append({"speaker": speaker, "text": text})
        # alternate
        speaker = "customer" if speaker == "agent" else "agent"
    # finish and get summary
    await call_service.finish_call()
    snapshot = await store.snapshot()
    return {"call_sid": call_sid, "turns": turns, "coach": snapshot.get("coach"), "summary": snapshot.get("summary")}


async def main():
    settings = get_settings()
    call_service = CallService(store, settings, lambda: create_sales_coach(settings))
    results: List[dict] = []
    for i in range(100):
        res = await run_one_test(i, call_service)
        results.append(res)
    out = "../test_results.json"
    with open(out, "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2)
    print(f"Wrote results to {out}")


if __name__ == "__main__":
    asyncio.run(main())
