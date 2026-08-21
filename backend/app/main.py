import json
from typing import Annotated

from fastapi import Depends, FastAPI, Form, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response
from twilio.jwt.access_token import AccessToken
from twilio.jwt.access_token.grants import VoiceGrant
from twilio.rest import Client
from twilio.twiml.voice_response import Dial, Number, Start, Stream, VoiceResponse

from .call_store import store
from .coach import SalesCoach, create_sales_coach
from .config import Settings, get_settings
from .models import TranscriptTurn
from .providers.stt_factory import create_stt_bridge
from .services.call_service import CallService
from .services.model_warmup import warm_hugging_face_models

app = FastAPI(title="AI Sales Coach")
settings_for_middleware = get_settings()
app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings_for_middleware.frontend_origin, "http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
async def warm_models_on_startup() -> None:
    settings = get_settings()
    if settings.preload_hf_models:
        await warm_hugging_face_models(settings)


def get_coach(settings: Annotated[Settings, Depends(get_settings)]) -> SalesCoach:
    return create_sales_coach(settings)


def get_call_service(settings: Annotated[Settings, Depends(get_settings)]) -> CallService:
    return CallService(store, settings, lambda: create_sales_coach(settings))


@app.get("/health")
async def health() -> dict:
    return {"ok": True}


@app.get("/api/config")
async def client_config(settings: Annotated[Settings, Depends(get_settings)]) -> dict:
    return {
        "twilioReady": bool(settings.twilio_account_sid and settings.twilio_api_key_sid and settings.twilio_twiml_app_sid),
        "sttProvider": settings.stt_provider,
        "sttReady": settings.stt_provider.lower() in {"browser", "local_hf"} or bool(settings.deepgram_api_key),
        "llmProvider": settings.llm_provider,
        "llmReady": (
            settings.llm_provider.lower() in {"heuristic", "local_hf"}
            or bool(settings.openai_api_key)
            or bool(settings.groq_api_key)
            or bool(settings.gemini_api_key)
            or bool(settings.hf_api_token)
        ),
    }


@app.post("/api/models/warmup")
async def warmup_models(settings: Annotated[Settings, Depends(get_settings)]) -> dict:
    return await warm_hugging_face_models(settings)


@app.get("/api/token")
async def voice_token(settings: Annotated[Settings, Depends(get_settings)]) -> dict:
    missing = [
        name
        for name, value in {
            "TWILIO_ACCOUNT_SID": settings.twilio_account_sid,
            "TWILIO_API_KEY_SID": settings.twilio_api_key_sid,
            "TWILIO_API_KEY_SECRET": settings.twilio_api_key_secret,
            "TWILIO_TWIML_APP_SID": settings.twilio_twiml_app_sid,
        }.items()
        if not value
    ]
    if missing:
        raise HTTPException(status_code=400, detail=f"Missing Twilio settings: {', '.join(missing)}")

    token = AccessToken(settings.twilio_account_sid, settings.twilio_api_key_sid, settings.twilio_api_key_secret, identity="agent")
    token.add_grant(VoiceGrant(outgoing_application_sid=settings.twilio_twiml_app_sid, incoming_allow=False))
    return {"token": token.to_jwt()}


@app.post("/api/hangup")
async def hangup(
    settings: Annotated[Settings, Depends(get_settings)],
    call_service: Annotated[CallService, Depends(get_call_service)],
) -> dict:
    snapshot = await store.snapshot()
    call_sid = snapshot.get("call_sid")
    if (
        call_sid
        and call_sid not in {"demo", "manual"}
        and str(call_sid).startswith("CA")
        and settings.twilio_account_sid
        and settings.twilio_auth_token
    ):
        Client(settings.twilio_account_sid, settings.twilio_auth_token).calls(call_sid).update(status="completed")
    await call_service.finish_call()
    return {"ok": True}


@app.post("/api/demo/turn")
async def demo_turn(turn: TranscriptTurn, call_service: Annotated[CallService, Depends(get_call_service)]) -> dict:
    await call_service.add_transcript_turn(turn)
    return {"ok": True}


@app.post("/api/manual/start")
async def manual_start(
    target: Annotated[str | None, Form(alias="target")] = None,
) -> dict:
    await store.reset("manual", target)
    await store.set_status("connected")
    return {"ok": True}


@app.post("/api/manual/end")
async def manual_end(call_service: Annotated[CallService, Depends(get_call_service)]) -> dict:
    await call_service.finish_call()
    return {"ok": True}


@app.post("/api/summary")
async def generate_summary(
    call_service: Annotated[CallService, Depends(get_call_service)]
) -> dict:
    snapshot = await store.snapshot()
    transcript = [TranscriptTurn(**turn) for turn in snapshot.get("transcript", [])]
    if transcript:
        coach = call_service.coach_factory()
        summary = await coach.summarize(transcript)
        await store.set_summary(summary)
        return {"ok": True, "summary": summary.model_dump(mode="json")}
    return {"ok": True, "summary": None}


@app.post("/twilio/voice")
async def twilio_voice(
    settings: Annotated[Settings, Depends(get_settings)],
    to: Annotated[str, Form(alias="To")],
    call_sid: Annotated[str | None, Form(alias="CallSid")] = None,
) -> Response:
    await store.reset(call_sid or "pending", to)
    response = VoiceResponse()
    start = Start()
    start.stream(
        url=f"{settings.ws_base_url}/twilio/media",
        track="both_tracks",
        status_callback=f"{settings.public_base_url}/twilio/stream-status",
        status_callback_method="POST",
    )
    response.append(start)
    dial = Dial(caller_id=settings.twilio_caller_id, answer_on_bridge=True)
    dial.append(Number(to))
    response.append(dial)
    return Response(str(response), media_type="application/xml")


@app.post("/twilio/status")
async def twilio_status(
    call_service: Annotated[CallService, Depends(get_call_service)],
    call_status: Annotated[str | None, Form(alias="CallStatus")] = None,
    call_sid: Annotated[str | None, Form(alias="CallSid")] = None,
) -> dict:
    normalized = {
        "queued": "dialing",
        "initiated": "dialing",
        "ringing": "ringing",
        "in-progress": "connected",
        "completed": "ended",
        "busy": "ended",
        "failed": "ended",
        "no-answer": "ended",
        "canceled": "ended",
    }.get(call_status or "", call_status or "unknown")
    await store.set_status(normalized, call_sid)
    if normalized == "ended":
        await call_service.finish_call()
    return {"ok": True}


@app.post("/twilio/stream-status")
async def twilio_stream_status(
    stream_event: Annotated[str | None, Form(alias="StreamEvent")] = None,
    stream_error: Annotated[str | None, Form(alias="StreamError")] = None,
    stream_sid: Annotated[str | None, Form(alias="StreamSid")] = None,
    stream_name: Annotated[str | None, Form(alias="StreamName")] = None,
    call_sid: Annotated[str | None, Form(alias="CallSid")] = None,
    timestamp: Annotated[str | None, Form(alias="Timestamp")] = None,
) -> dict:
    payload = {
        "stream_event": stream_event or "unknown",
        "stream_error": stream_error,
        "stream_sid": stream_sid,
        "stream_name": stream_name,
        "call_sid": call_sid,
        "timestamp": timestamp,
    }
    print(f"[twilio stream] {payload}")
    await store.publish("stream_status", payload)
    return {"ok": True}


@app.websocket("/twilio/media")
async def twilio_media(websocket: WebSocket, settings: Annotated[Settings, Depends(get_settings)]) -> None:
    await websocket.accept()
    call_service = CallService(store, settings, lambda: create_sales_coach(settings))

    async def on_turn(turn: TranscriptTurn) -> None:
        await call_service.add_transcript_turn(turn)

    bridge = create_stt_bridge(settings, on_turn)
    await bridge.start()
    try:
        while True:
            data = json.loads(await websocket.receive_text())
            event = data.get("event")
            if event == "start":
                await store.set_status("connected", data.get("start", {}).get("callSid"))
            elif event == "media":
                media = data.get("media", {})
                await bridge.send_twilio_media(media.get("track", "outbound"), media.get("payload", ""))
            elif event == "stop":
                await call_service.finish_call()
                break
    except WebSocketDisconnect:
        pass
    finally:
        await bridge.close()


@app.websocket("/ws/ui")
async def ui_events(websocket: WebSocket) -> None:
    await websocket.accept()
    queue = await store.subscribe()
    try:
        while True:
            event = await queue.get()
            await websocket.send_json(event)
    except WebSocketDisconnect:
        store.unsubscribe(queue)
