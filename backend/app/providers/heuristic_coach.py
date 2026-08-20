import re

from ..models import CallSummary, CoachState, TranscriptTurn, utc_now


class HeuristicCoachProvider:
    async def analyze(self, transcript: list[TranscriptTurn]) -> CoachState:
        return self.analyze_sync(transcript)

    async def summarize(self, transcript: list[TranscriptTurn]) -> CallSummary:
        return self.summarize_sync(transcript)

    def analyze_sync(self, transcript: list[TranscriptTurn]) -> CoachState:
        text = " ".join(turn.text.lower() for turn in transcript[-8:])
        latest_customer = next((turn.text for turn in reversed(transcript) if turn.speaker == "customer"), "")
        stage = "discovery"
        sentiment = "neutral"
        next_move = "Ask what matters most in their move: timing, price, location, or certainty."
        rationale = "Using built-in coaching rules because no external LLM provider is configured."

        if any(word in text for word in ["price", "budget", "afford", "mortgage"]):
            stage = "qualification"
            next_move = "Clarify their budget range and financing position, then match it to realistic properties or pricing expectations."
        if any(word in text for word in ["viewing", "see it", "visit", "available"]):
            stage = "appointment_setting"
            sentiment = "warm"
            next_move = "Offer two concrete viewing slots and confirm who else needs to attend before booking."
        if any(word in text for word in ["too expensive", "fee", "commission", "overpriced", "market for"]):
            stage = "objection_handling"
            sentiment = "resistant"
            next_move = "Acknowledge the concern, then anchor on evidence: recent comparable sales, time on market, and the plan to protect their price."
        if any(word in text for word in ["sell", "valuation", "agent", "listed"]):
            stage = "discovery"
            sentiment = "anxious" if any(word in text for word in ["worried", "stuck", "slow"]) else sentiment
            next_move = "Ask about their ideal move date and whether they are already listed, then propose a valuation appointment."
        if any(word in text for word in ["offer", "ready", "proceed", "instruct"]):
            stage = "closing"
            sentiment = "hot"
            next_move = "Confirm the exact commitment, recap the next administrative step, and set a deadline before ending the call."
        if latest_customer:
            rationale = f"Latest customer signal: \"{latest_customer[:140]}\""

        return CoachState(stage=stage, sentiment=sentiment, next_move=next_move, rationale=rationale, updated_at=utc_now())

    def summarize_sync(self, transcript: list[TranscriptTurn]) -> CallSummary:
        customer_lines = [turn.text for turn in transcript if turn.speaker == "customer"]
        joined = " ".join(customer_lines)
        objections = [
            turn.text for turn in transcript
            if re.search(r"\b(price|budget|fee|expensive|not sure|market|mortgage)\b", turn.text, re.I)
        ][:5]
        commitments = [
            turn.text for turn in transcript
            if re.search(r"\b(viewing|call back|send|book|offer|valuation|appointment)\b", turn.text, re.I)
        ][:5]
        return CallSummary(
            key_points=customer_lines[:5] or ([joined[:240]] if joined else ["No customer transcript captured."]),
            objections=objections or ["No explicit objection captured."],
            commitments=commitments or ["No clear commitment captured."],
            recommended_next_steps=[
                "Send a concise recap with the agreed next action.",
                "If no appointment was booked, follow up with two concrete time options.",
            ],
        )
