# Production System Design

## Prototype Shape

```text
React agent UI
  | Twilio Voice SDK
  v
Twilio Voice / PSTN
  | Media Streams
  v
FastAPI WebSocket
  | per-track audio
  v
Streaming STT
  | transcript events
  v
Coach service / LLM
  | UI events
  v
React transcript + coach panel
```

The prototype is intentionally one backend service and one active in-memory call.

## Production Evolution

I would split the system around real-time boundaries:

- API gateway/auth service for agents, teams, and call permissions.
- Call orchestration service for Twilio tokens, call lifecycle, webhooks, and recording policy.
- Media workers that receive Twilio streams and manage STT connections.
- Transcript event stream such as Redis Streams, Kafka, or managed pub/sub.
- Coach workers that consume rolling transcript windows and publish coaching events.
- Persistent storage for call metadata, transcript turns, summaries, and audit logs.
- WebSocket gateway for browser fan-out and reconnection.

## Bottlenecks

The prototype bottlenecks are in-memory state, one process owning WebSockets, direct LLM calls in the media path, and no backpressure strategy. In production, media ingestion must not wait on the LLM. Transcript events should be durable enough to tolerate coach-worker restarts without dropping call context.

## Reliability

Important failure modes:

- Twilio stream disconnects: reconnect UI state and mark transcript as partial.
- STT provider latency or outage: fail over to another provider or degrade to recording plus delayed transcription.
- LLM timeout: continue showing last good coaching state and retry on the next transcript window.
- Browser disconnect: keep call state server-side and replay the latest snapshot on reconnect.
- Webhook duplication: make call lifecycle updates idempotent by `CallSid` and event timestamp.

## Measurements

Track call setup success, time to first transcript token, transcript finalization latency, coach update latency, LLM error rate, STT disconnect rate, WebSocket fan-out lag, call completion reason, and human feedback on suggestion quality. Suggestion quality should be measured with thumbs-up/down and later deal outcomes where available.

## First Changes After Prototype

The first production change would be externalizing state and events: store call sessions in Postgres, transcript/coach events in a stream, and move coach analysis off the WebSocket receive loop. That gives horizontal scaling, replay, and observability before adding multi-team features.
