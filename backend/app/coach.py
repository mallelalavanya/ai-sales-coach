import asyncio
import json

from .config import Settings
from .models import CallSummary, CoachState, TranscriptTurn, utc_now
from .providers.contracts import CoachProvider
from .providers.heuristic_coach import HeuristicCoachProvider
from .providers.hf_cache import get_text_generation_pipeline


SYSTEM_PROMPT = """
You are an expert real-estate sales coach listening to a live outbound call.
Return concise JSON only.

Conversation stages: opening, qualification, discovery, objection_handling, appointment_setting, closing, follow_up.
Classify customer sentiment as cold, neutral, warm, hot, anxious, resistant, or frustrated.

Coach rules:
- Ground every suggestion in the latest customer signal.
- Suggest one specific next move the agent can say or do now.
- Prefer real-estate outcomes: qualify budget, motivation, timeline, chain/status, viewing, valuation, instruction, offer, or follow-up.
- Never give generic advice like "keep talking".
 - When producing summaries: deduplicate identical or near-duplicate key points. Return each unique fact once and order facts by importance (highest priority first).
 - Extract explicit commitments: look for clear commitments or next actions (e.g., "I'll book", "we'll meet on Friday", "schedule viewing", "I'll call back on Tuesday"). Put verbatim short phrases into `commitments` when present. If no explicit commitment found, return an empty array (do NOT return placeholder text).
 - For objections, extract concise objection statements and avoid repeating identical lines.
"""


class SalesCoach:
    def __init__(self, provider: CoachProvider) -> None:
        self.provider = provider

    async def analyze(self, transcript: list[TranscriptTurn]) -> CoachState:
        return await self.provider.analyze(transcript)

    async def summarize(self, transcript: list[TranscriptTurn]) -> CallSummary:
        return await self.provider.summarize(transcript)


def create_sales_coach(settings: Settings) -> SalesCoach:
    provider_name = settings.llm_provider.lower()
    fallback = HeuristicCoachProvider()

    if provider_name in {"hf_api", "huggingface", "huggingface_api"} and settings.hf_api_token:
        return SalesCoach(
            HuggingFaceApiCoachProvider(
                api_key=settings.hf_api_token,
                model=settings.hf_api_model,
                fallback=fallback,
            )
        )
    if provider_name == "local_hf":
        return SalesCoach(
            LocalHuggingFaceCoachProvider(
                model=settings.hf_llm_model,
                fallback=fallback,
                live_max_new_tokens=settings.hf_live_max_new_tokens,
                summary_max_new_tokens=settings.hf_summary_max_new_tokens,
                use_local_summary=settings.local_hf_summary,
            )
        )
    if provider_name == "groq" and settings.groq_api_key:
        return SalesCoach(OpenAiCompatibleCoachProvider(settings.groq_api_key, settings.groq_model, fallback, "https://api.groq.com/openai/v1"))
    if provider_name == "openai" and settings.openai_api_key:
        return SalesCoach(OpenAiCompatibleCoachProvider(settings.openai_api_key, settings.openai_model, fallback))
    return SalesCoach(fallback)


class HuggingFaceApiCoachProvider:
    def __init__(
        self,
        api_key: str,
        model: str,
        fallback: HeuristicCoachProvider,
    ) -> None:
        from huggingface_hub import InferenceClient

        self.client = InferenceClient(api_key=api_key)
        self.model = model
        self.fallback = fallback

    async def analyze(self, transcript: list[TranscriptTurn]) -> CoachState:
        try:
            data = await asyncio.to_thread(
                self._generate_json,
                self._prompt(transcript[-16:], "Return JSON with keys: stage, sentiment, next_move, rationale."),
                220,
            )
        except Exception:
            return self.fallback.analyze_sync(transcript)
        return CoachState(
            stage=data.get("stage", "discovery"),
            sentiment=data.get("sentiment", "neutral"),
            next_move=data.get("next_move", "Ask a specific real-estate follow-up based on the latest customer signal."),
            rationale=data.get("rationale", "Hugging Face API analysis of the latest transcript."),
            updated_at=utc_now(),
        )

    async def summarize(self, transcript: list[TranscriptTurn]) -> CallSummary:
        try:
            data = await asyncio.to_thread(
                self._generate_json,
                self._prompt(
                    transcript,
                    "Return a concise JSON with arrays: key_points (deduplicated, most important first), objections (unique), commitments (explicit short verbatim commitments only; empty array if none), recommended_next_steps (practical next actions). Return JSON only.",
                ),
                420,
            )
        except Exception:
            return self.fallback.summarize_sync(transcript)
        return CallSummary(**{key: data.get(key, []) for key in CallSummary.model_fields})

    def _prompt(self, transcript: list[TranscriptTurn], instruction: str) -> str:
        turns = "\n".join(f"{turn.speaker}: {turn.text}" for turn in transcript)
        return f"{SYSTEM_PROMPT}\n{instruction}\nTranscript:\n{turns}\nJSON:"

    def _generate_json(self, prompt: str, max_tokens: int) -> dict:
        response = self.client.chat_completion(
            model=self.model,
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": prompt},
            ],
            temperature=0.2,
            max_tokens=max_tokens,
            response_format={"type": "json_object"},
        )
        content = response.choices[0].message.content or "{}"
        return self._extract_json(content)

    def _extract_json(self, text: str) -> dict:
        start = text.find("{")
        end = text.rfind("}")
        if start == -1 or end == -1 or end <= start:
            raise ValueError("Model did not return JSON")
        return json.loads(text[start:end + 1])


class OpenAiCompatibleCoachProvider:
    def __init__(
        self,
        api_key: str,
        model: str,
        fallback: HeuristicCoachProvider,
        base_url: str | None = None,
    ) -> None:
        from openai import AsyncOpenAI

        self.client = AsyncOpenAI(api_key=api_key, base_url=base_url)
        self.model = model
        self.fallback = fallback

    async def analyze(self, transcript: list[TranscriptTurn]) -> CoachState:
        try:
            data = await self._generate_json(
                "Analyze the rolling transcript and return JSON with keys stage, sentiment, next_move, rationale.",
                transcript[-16:],
                max_tokens=220,
            )
        except Exception:
            return self.fallback.analyze_sync(transcript)
        return CoachState(
            stage=data.get("stage", "discovery"),
            sentiment=data.get("sentiment", "neutral"),
            next_move=data.get("next_move", "Ask a specific follow-up question tied to the buyer or vendor's last concern."),
            rationale=data.get("rationale", "LLM analysis of the latest transcript."),
            updated_at=utc_now(),
        )

    async def summarize(self, transcript: list[TranscriptTurn]) -> CallSummary:
        try:
            data = await self._generate_json(
                "Create a concise post-call JSON summary with arrays: key_points (deduplicated, most important first), objections (unique), commitments (explicit short verbatim commitments only; empty array if none), recommended_next_steps (practical next actions). Return valid JSON only.",
                transcript,
                max_tokens=420,
            )
        except Exception:
            return self.fallback.summarize_sync(transcript)
        return CallSummary(**{key: data.get(key, []) for key in CallSummary.model_fields})

    async def _generate_json(self, instruction: str, transcript: list[TranscriptTurn], max_tokens: int) -> dict:
        payload = "\n".join(f"{turn.speaker}: {turn.text}" for turn in transcript)
        response = await self.client.chat.completions.create(
            model=self.model,
            temperature=0.2,
            max_tokens=max_tokens,
            response_format={"type": "json_object"},
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": f"{instruction}\n\n{payload}"},
            ],
        )
        return json.loads(response.choices[0].message.content or "{}")


class LocalHuggingFaceCoachProvider:
    def __init__(
        self,
        model: str,
        fallback: HeuristicCoachProvider,
        live_max_new_tokens: int,
        summary_max_new_tokens: int,
        use_local_summary: bool,
    ) -> None:
        self.model = model
        self.fallback = fallback
        self.live_max_new_tokens = live_max_new_tokens
        self.summary_max_new_tokens = summary_max_new_tokens
        self.use_local_summary = use_local_summary

    async def analyze(self, transcript: list[TranscriptTurn]) -> CoachState:
        try:
            data = await asyncio.to_thread(
                self._generate_json,
                self._prompt(transcript[-14:], "Return JSON with keys: stage, sentiment, next_move, rationale."),
                self.live_max_new_tokens,
            )
        except Exception:
            return self.fallback.analyze_sync(transcript)
        return CoachState(
            stage=data.get("stage", "discovery"),
            sentiment=data.get("sentiment", "neutral"),
            next_move=data.get("next_move", "Ask a specific real-estate follow-up based on the latest customer signal."),
            rationale=data.get("rationale", "Local Hugging Face model analysis."),
            updated_at=utc_now(),
        )

    async def summarize(self, transcript: list[TranscriptTurn]) -> CallSummary:
        if not self.use_local_summary:
            return self.fallback.summarize_sync(transcript)
        try:
            data = await asyncio.to_thread(
                self._generate_json,
                self._prompt(
                    transcript,
                    "Return a concise JSON with arrays: key_points (deduplicated, most important first), objections (unique), commitments (explicit short verbatim commitments only; empty array if none), recommended_next_steps (practical next actions). Return JSON only.",
                ),
                self.summary_max_new_tokens,
            )
        except Exception:
            return self.fallback.summarize_sync(transcript)
        return CallSummary(**{key: data.get(key, []) for key in CallSummary.model_fields})

    def _prompt(self, transcript: list[TranscriptTurn], instruction: str) -> str:
        turns = "\n".join(f"{turn.speaker}: {turn.text}" for turn in transcript)
        return f"{SYSTEM_PROMPT}\n{instruction}\nTranscript:\n{turns}\nJSON:"

    def _generate_json(self, prompt: str, max_new_tokens: int) -> dict:
        cached = get_text_generation_pipeline(self.model)
        tokenizer = cached.pipeline.tokenizer
        outputs = cached(
            prompt,
            max_new_tokens=max_new_tokens,
            do_sample=False,
            return_full_text=False,
            pad_token_id=tokenizer.eos_token_id,
        )
        return self._extract_json(outputs[0]["generated_text"])

    def _extract_json(self, text: str) -> dict:
        start = text.find("{")
        end = text.rfind("}")
        if start == -1 or end == -1 or end <= start:
            raise ValueError("Model did not return JSON")
        return json.loads(text[start:end + 1])
