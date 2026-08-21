# AI Sales Coach

FastAPI + React prototype for the Quantum Gandiva AI sales coach assignment. The app places an outbound browser call through Twilio Voice, can stream Twilio Media Streams into FastAPI, and updates a live real-estate coaching panel plus post-call summary. It defaults to no-API-key Hugging Face local STT and local LLM providers.

## UI Screenshot

Add your UI image here later:

```text
frontend/public/ui.png
```
![AI Sales Coach UI](frontend/public/ui.png)
## Architecture

- `frontend/`: React + Vite single-page app with dial pad, call controls, transcript, coach panel, and post-call summary.
- `backend/`: FastAPI app with Twilio token/webhook routes, Twilio media WebSocket, UI WebSocket, Deepgram bridge, and LLM coaching.
- `backend/app/providers/`: provider implementations and contracts for STT, LLM coaching, and Hugging Face model caching.
- `backend/app/services/`: application services that coordinate calls, transcript turns, summaries, and model warm-up.
- `docs/domain-research-and-prompt-design.md`: Part D research and prompt design.
- `docs/system-design.md`: Part E production evolution write-up and diagram.

## Service Choices

- **Twilio Voice**: browser agent calling to PSTN with trial-account support for verified numbers.
- **Twilio Media Streams**: forks both call tracks to the backend in real time.
- **Hugging Face local STT by default**: `distil-whisper/distil-small.en` through Transformers.
- **Hugging Face API coach option**: `Qwen/Qwen2.5-7B-Instruct` through the Hugging Face hosted inference API when `LLM_PROVIDER=hf_api`.
- **Hugging Face local LLM fallback**: `Qwen/Qwen2.5-0.5B-Instruct` through Transformers.
- **Browser STT optional**: no-key local/demo transcription through the browser speech API.
- **Deepgram optional and disabled**: low-latency phone-call transcription using 8 kHz mulaw audio from Twilio when `STT_PROVIDER=deepgram`.
- **Groq/OpenAI optional and disabled**: only used if you explicitly configure those providers.
- **Heuristic fallback**: no-key real-estate coaching rules when no external LLM is configured.

## Run Locally

Backend:

```bash
cd backend
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements-hf.txt
copy .env.example .env
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

Use `requirements.txt` instead if you only want the lightweight heuristic/browser demo. Use `requirements-hf.txt` for local Hugging Face STT and LLM.

## Local Model Caching

Hugging Face models are cached in two layers:

- Hugging Face downloads model files into the normal local HF cache.
- The backend keeps loaded Transformers pipelines in process memory through `backend/app/providers/hf_cache.py`.

The first request is still slow because it downloads and loads weights. Later requests reuse the same loaded pipelines and are much faster.

Warm models manually before a demo:

```bash
curl -X POST http://localhost:8000/api/models/warmup
```

Or preload during backend startup:

```text
PRELOAD_HF_MODELS=true
```

Keep `PRELOAD_HF_MODELS=false` while developing if you want server restarts to stay fast.

## Backend Navigation

- `app/main.py`: FastAPI routes and WebSocket entry points only.
- `app/services/call_service.py`: call transcript, coach update, and summary workflow.
- `app/services/model_warmup.py`: explicit local model warm-up.
- `app/coach.py`: coach provider factory plus Hugging Face API, OpenAI-compatible, local HF, and heuristic implementations.
- `app/providers/heuristic_coach.py`: deterministic fallback coaching logic.
- `app/providers/local_hf_stt.py`: local Hugging Face STT bridge for Twilio media chunks.
- `app/providers/hf_cache.py`: cached Transformers pipeline registry.
- `app/providers/stt_factory.py`: STT provider selection.

Frontend:

```bash
cd frontend
npm install
npm run dev
```

Open `http://localhost:5173`.

## Twilio Setup

1. Create a Twilio trial account and verify the phone number you will call.
2. Buy or use a Twilio trial caller ID number.
3. Create a TwiML App in Twilio Console.
4. Set the TwiML App voice request URL to:

```text
https://your-public-domain/twilio/voice
```

5. Expose the backend with ngrok or another tunnel:

```bash
ngrok http 8000
```

6. Fill `backend/.env` using `.env.example`.

## Demo Without API Keys

The default `.env.example` uses:

```text
STT_PROVIDER=local_hf
HF_STT_MODEL=distil-whisper/distil-small.en
LLM_PROVIDER=hf_api
HF_API_TOKEN=
HF_API_MODEL=Qwen/Qwen2.5-7B-Instruct
LOCAL_HF_SUMMARY=false
```

These do not require API keys. The first run downloads model weights from Hugging Face to the local cache, so internet access is needed once unless the models are already cached.
`LOCAL_HF_SUMMARY=false` keeps post-call summaries fast on CPU by using deterministic summary rules while live coaching can still use the local HF model.

For a lighter laptop demo, you can switch to:

```text
STT_PROVIDER=browser
LLM_PROVIDER=heuristic
```

Then use **Start browser STT** in Chrome/Edge or **Add demo transcript turn**.

## Known Limitations

- Prototype stores one active call in memory.
- Speaker mapping assumes Twilio inbound track is the browser agent and outbound track is the PSTN customer for outbound Twilio Client calls.
- Local Hugging Face STT is buffered in short chunks, so it is near-real-time rather than token-streaming.
- Local model quality and latency depend heavily on CPU/GPU/RAM.
- Browser STT is best for local/demo testing and does not capture both PSTN call tracks from Twilio. Use `STT_PROVIDER=local_hf`, `STT_PROVIDER=deepgram`, or another server-side streaming STT provider for true call-audio transcription.
- Deepgram diarization is not used because Twilio Media Streams already separates tracks.
- No persistent call history, authentication, retry queue, or multi-agent routing in this prototype.
 - No persistent call history, authentication, retry queue, or multi-agent routing in this prototype.

## Developer Guide & Transfer Checklist

This section helps a new developer get the project running and explains what should NOT be committed when transferring the repository.

1) Required files you must not commit
- `backend/.env` — contains secrets and API keys (TWILIO_*, DEEPGRAM_API_KEY, OPENAI_API_KEY, GEMINI_API_KEY, etc.). Use `.env.example` as a template.
- `backend/.venv/` or any Python virtual environment directory — use local venv instead.
- `frontend/node_modules/` and build artifacts (`frontend/dist/`, `dist/`).
- Hugging Face model weights and caches (`~/.cache/huggingface/`, any `transformers_cache` folders).

2) Project layout recap
- `frontend/` — React + Vite UI. Dev server port `5173` by default. Use `frontend/.env` to set VITE_API_BASE (e.g. `http://localhost:8000` or your public tunnel URL).
- `backend/` — FastAPI app. Main app is `backend/app/main.py`. Environment variables are read from `backend/.env` via `pydantic-settings`.

3) Environment variables (important)
- Copy `backend/.env.example` → `backend/.env` and fill values:
- `PUBLIC_BASE_URL` — public reachable URL for Twilio webhooks (set after creating tunnel)
- `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN`, `TWILIO_API_KEY_SID`, `TWILIO_API_KEY_SECRET`, `TWILIO_TWIML_APP_SID`, `TWILIO_CALLER_ID`
- `STT_PROVIDER` — `local_hf` (default), `browser`, or `deepgram`
- `DEEPGRAM_API_KEY` — required when `STT_PROVIDER=deepgram`
- `LLM_PROVIDER` — `hf_api`, `local_hf`, `heuristic`, `openai`, `groq`, `gemini`
- `HF_API_TOKEN` — required when `LLM_PROVIDER=hf_api`
- `HF_API_MODEL` — hosted coach model id, e.g. `Qwen/Qwen2.5-7B-Instruct`
- `OPENAI_API_KEY`, `GROQ_API_KEY`, `GEMINI_API_KEY` — optional provider keys

4) Running locally (developer quickstart)
- Backend (recommended):
	```bash
	cd backend
	python -m venv .venv
	.venv\Scripts\activate
	pip install -r requirements-hf.txt   # or requirements.txt for lightweight demo
	copy .env.example .env               # then edit backend/.env with your values
	uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
	```
- Frontend:
	```bash
	cd frontend
	npm install
	# use frontend/.env to set VITE_API_BASE if needed
	npm run dev
	```

5) Tunneling: Cloudflare (`cloudflared`) and ngrok examples
- Cloudflare (`cloudflared`) quick tunnel (ephemeral):
	```bash
	# Start tunnel to local backend port 8000
	cloudflared tunnel --url http://localhost:8000
	# cloudflared will print a public URL such as https://abc-xyz.trycloudflare.com
	# Set PUBLIC_BASE_URL in backend/.env to that URL and configure TwiML App accordingly.
	```
- Persistent Cloudflare Tunnel (recommended for multi-day demos): follow Cloudflare docs to create a named tunnel and run `cloudflared tunnel run <NAME>`.
- ngrok example (if preferred):
	```bash
	ngrok http 8000
	# note the https://... ngrok URL and set PUBLIC_BASE_URL accordingly
	```

6) Twilio setup (end-to-end)
- Create a Twilio account (upgrade from trial to avoid the trial voice message) or verify destination numbers while on trial.
- Create a TwiML App and set its Voice Request URL to:
	```text
	<PUBLIC_BASE_URL>/twilio/voice
	```
- Ensure your Twilio TwiML App SID and credentials are set in `backend/.env`.

7) Manual / demo flows (no-PSTN testing)
- Use `STT_PROVIDER=browser` and `LLM_PROVIDER=heuristic` to run a fully no-key demo.
- The UI has buttons for "Start manual call", "Start browser STT", and a paste-inject textarea to simulate transcript lines.
- Manual API endpoints are available:
	- `POST /api/manual/start` — begins a manual demo session
	- `POST /api/manual/end` — ends the manual session and triggers summary
	- `POST /api/demo/turn` — inject a transcript turn (used by the UI/paste injector)
	- `POST /api/summary` — force-generate a summary from current transcript

8) Optional provider flags (how to enable Deepgram / HF API / Gemini / OpenAI)
- To use Deepgram for server-side STT, set:
	- `STT_PROVIDER=deepgram`
	- `DEEPGRAM_API_KEY=<your_key>`
- To use Hugging Face hosted coaching, set:
	- `LLM_PROVIDER=hf_api`
	- `HF_API_TOKEN=<your_hf_token>`
	- `HF_API_MODEL=Qwen/Qwen2.5-7B-Instruct`
- To use OpenAI/Gemini LLMs instead of local HF, set:
	- `LLM_PROVIDER=openai` and `OPENAI_API_KEY=<your_key>`
	- `LLM_PROVIDER=gemini` and `GEMINI_API_KEY=<your_key>`

9) Security & transfer checklist
- Remove or rotate any real API keys before transferring the repo. Do not commit `backend/.env`.
- Ensure `.gitignore` (root) is present — it excludes env and venv files.
- Provide the recipient with a copy of `.env.example` and instructions to create their own `backend/.env`.

10) Debugging tips
- If Twilio calls don't reach your local server, confirm the tunnel public URL is reachable and Twilio's webhook is configured to use the `https` URL.
- Check backend logs (the terminal running `uvicorn`) for `/twilio/voice` POSTs and `/twilio/media` WebSocket activity.
- For STT problems, examine which `STT_PROVIDER` is active and inspect provider logs (Deepgram or local HF model load errors).

If you want, I can:
- Remove any test secrets from the repo (I can scan for `.env` commits and redact; you must confirm).
- Create a short `TRANSFER.md` with step-by-step handoff instructions (credentials, recommended quickstart commands, and common pitfalls).
