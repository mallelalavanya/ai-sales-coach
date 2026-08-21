import React, { useEffect, useMemo, useRef, useState } from 'react';
import { createRoot } from 'react-dom/client';
import { Device } from '@twilio/voice-sdk';
import { Mic, MicOff, Phone, PhoneOff, Send, Sparkles } from 'lucide-react';
import './styles.css';

const API_BASE = (import.meta.env.VITE_API_BASE || 'https://constraint-trend-rebate-ink.trycloudflare.com').replace(/\/+$/, '');
const WS_BASE = API_BASE.replace(/^http/, 'ws');

const demoLines = [
  { speaker: 'agent', text: 'Hi, this is Alex from Prime Estates. I saw your enquiry about the Oak Avenue property. What prompted the move?' },
  { speaker: 'customer', text: 'We like the area, but we are not sure if the price is too high for our budget.' },
  { speaker: 'agent', text: 'That makes sense. Have you spoken with a lender and set a comfortable monthly payment?' },
  { speaker: 'customer', text: 'Yes, we have a mortgage agreement and would like to view this weekend if possible.' }
];

function App() {
  const [config, setConfig] = useState({ twilioReady: false, sttReady: false, llmReady: false });
  const [status, setStatus] = useState('idle');
  const [number, setNumber] = useState('');
  const [device, setDevice] = useState(null);
  const [connection, setConnection] = useState(null);
  const [transcript, setTranscript] = useState([]);
  const [coach, setCoach] = useState(null);
  const [summary, setSummary] = useState(null);
  const [demoIndex, setDemoIndex] = useState(0);
  const [speechSpeaker, setSpeechSpeaker] = useState('agent');
  const [manualCall, setManualCall] = useState(false);
  const [speechActive, setSpeechActive] = useState(false);
  const [pasteText, setPasteText] = useState('');
  const speechRef = useRef(null);
  const transcriptEnd = useRef(null);

  useEffect(() => {
    fetch(`${API_BASE}/api/config`).then((r) => r.json()).then(setConfig).catch(() => {});
  }, []);

  useEffect(() => {
    const ws = new WebSocket(`${WS_BASE}/ws/ui`);
    ws.onmessage = (event) => {
      const message = JSON.parse(event.data);
      if (message.type === 'snapshot') {
        setStatus(message.payload.status);
        setTranscript(message.payload.transcript || []);
        setCoach(message.payload.coach);
        setSummary(message.payload.summary);
      }
      if (message.type === 'status') setStatus(message.payload.status);
      if (message.type === 'transcript_turn') setTranscript((items) => [...items, message.payload]);
      if (message.type === 'coach') setCoach(message.payload);
      if (message.type === 'summary') setSummary(message.payload);
    };
    return () => ws.close();
  }, []);

  useEffect(() => {
    transcriptEnd.current?.scrollIntoView({ behavior: 'smooth' });
  }, [transcript.length]);

  const canCall = useMemo(() => status === 'idle' || status === 'ended', [status]);

  async function startCall() {
    if (!number.trim()) return;
    const tokenResponse = await fetch(`${API_BASE}/api/token`);
    if (!tokenResponse.ok) {
      alert('Twilio is not configured. Fill backend/.env or use the demo transcript button.');
      return;
    }
    const { token } = await tokenResponse.json();
    const nextDevice = new Device(token, { logLevel: 1 });
    nextDevice.on('registered', () => setStatus('ready'));
    nextDevice.on('error', (error) => alert(error.message));
    await nextDevice.register();
    const nextConnection = await nextDevice.connect({ params: { To: number.trim() } });
    nextConnection.on('accept', () => setStatus('connected'));
    nextConnection.on('disconnect', () => setStatus('ended'));
    nextConnection.on('cancel', () => setStatus('ended'));
    nextConnection.on('reject', () => setStatus('ended'));
    setDevice(nextDevice);
    setConnection(nextConnection);
    setStatus('dialing');
  }

  async function startManualCall() {
    await fetch(`${API_BASE}/api/manual/start`, { method: 'POST', headers: { 'Content-Type': 'application/x-www-form-urlencoded' } });
    setManualCall(true);
    setStatus('connected');
  }

  async function endManualCall() {
    await fetch(`${API_BASE}/api/manual/end`, { method: 'POST' });
    setManualCall(false);
    setStatus('ended');
  }

  async function triggerSummary() {
    const res = await fetch(`${API_BASE}/api/summary`, { method: 'POST' });
    if (res.ok) {
      const body = await res.json();
      setSummary(body.summary || null);
    }
  }

  async function injectPastedTranscript() {
    if (!pasteText.trim()) return;
    const lines = pasteText.split(/\r?\n/).map((l) => l.trim()).filter(Boolean);
    for (const line of lines) {
      await fetch(`${API_BASE}/api/demo/turn`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ speaker: speechSpeaker, text: line }),
      });
    }
    setPasteText('');
  }

  function switchRoles() {
    setSpeechSpeaker((prev) => (prev === 'agent' ? 'customer' : 'agent'));
  }

  async function hangup() {
    try {
      if (manualCall) {
        await endManualCall();
        return;
      }
      connection?.disconnect();
      device?.destroy();
      setConnection(null);
      setDevice(null);
      await fetch(`${API_BASE}/api/hangup`, { method: 'POST' });
    } catch (error) {
      console.error('Hang up failed:', error);
    } finally {
      setConnection(null);
      setDevice(null);
      setManualCall(false);
      setStatus('ended');
    }
  }

  async function injectDemoTurn() {
    const turn = demoLines[demoIndex % demoLines.length];
    setDemoIndex((value) => value + 1);
    await fetch(`${API_BASE}/api/demo/turn`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(turn)
    });
  }

  async function sendTranscriptTurn(turn) {
    await fetch(`${API_BASE}/api/demo/turn`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(turn)
    });
  }

  function startBrowserSpeech() {
    const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!SpeechRecognition) {
      alert('Browser speech recognition is not available. Use Chrome/Edge or the demo transcript button.');
      return;
    }
    const recognition = new SpeechRecognition();
    recognition.continuous = true;
    recognition.interimResults = false;
    recognition.lang = 'en-US';
    recognition.onresult = (event) => {
      for (let index = event.resultIndex; index < event.results.length; index += 1) {
        const result = event.results[index];
        if (result.isFinal) {
          const text = result[0].transcript.trim();
          if (text) sendTranscriptTurn({ speaker: speechSpeaker, text });
        }
      }
    };
    recognition.onend = () => setSpeechActive(false);
    recognition.onerror = () => setSpeechActive(false);
    speechRef.current = recognition;
    recognition.start();
    setSpeechActive(true);
  }

  function stopBrowserSpeech() {
    speechRef.current?.stop();
    speechRef.current = null;
    setSpeechActive(false);
  }

  return (
    <main className="shell">
      <section className="callBar">
        <div>
          <p className="eyebrow">Real-time call intelligence</p>
          <h1>AI Sales Coach</h1>
        </div>
        <div className={`status ${status}`}>{status}</div>
      </section>

      <section className="workspace">
        <aside className="dialer">
          <label htmlFor="phone">Phone number</label>
          <input id="phone" value={number} onChange={(event) => setNumber(event.target.value)} placeholder="+15551234567" />
          <div style={{ marginTop: 12 }}>
            <label htmlFor="paste">Paste transcript (one line per turn)</label>
            <textarea id="paste" value={pasteText} onChange={(e) => setPasteText(e.target.value)} placeholder="Agent: Hello\nCustomer: I'm interested..." style={{ width: '100%', minHeight: 100, marginTop: 8, padding: 10, borderRadius: 8, border: '1px solid #c9c0b2' }} />
            <div style={{ display: 'flex', gap: 8, marginTop: 8 }}>
              <button className="ghost" onClick={injectPastedTranscript} disabled={!pasteText.trim()}>
                Inject pasted transcript
              </button>
              <button className="ghost" onClick={() => setPasteText('')}>
                Clear
              </button>
            </div>
          </div>
          <div className="controls">
            <button className="primary" onClick={startCall} disabled={!canCall}>
              <Phone size={18} /> Dial
            </button>
            <button className="primary" onClick={startManualCall} disabled={!canCall}>
              <Phone size={18} /> Start manual call
            </button>
            <button className="danger" onClick={hangup} disabled={status === 'idle' || status === 'ended'}>
              <PhoneOff size={18} /> Hang up
            </button>
            <button className="danger" onClick={endManualCall} disabled={!manualCall}>
              <PhoneOff size={18} /> End manual call
            </button>
          </div>
          <button className="ghost" onClick={injectDemoTurn}>
            <Send size={17} /> Add demo transcript turn
          </button>
          <div className="speechBox">
            <label htmlFor="speaker">Browser speech speaker</label>
            <select id="speaker" value={speechSpeaker} onChange={(event) => setSpeechSpeaker(event.target.value)} disabled={speechActive}>
              <option value="agent">Agent</option>
              <option value="customer">Customer</option>
            </select>
            <button className="ghost" onClick={switchRoles} style={{ marginLeft: 8 }}>
              Switch roles
            </button>
            <button className="ghost" onClick={speechActive ? stopBrowserSpeech : startBrowserSpeech}>
              {speechActive ? <MicOff size={17} /> : <Mic size={17} />}
              {speechActive ? 'Stop browser STT' : 'Start browser STT'}
            </button>
            <button className="ghost" onClick={triggerSummary} style={{ marginLeft: 8 }}>
              Generate summary
            </button>
          </div>
          <div className="readiness">
            <span className={config.twilioReady ? 'ok' : 'warn'}>Twilio</span>
            <span className={config.sttReady ? 'ok' : 'warn'}>{config.sttProvider || 'STT'}</span>
            <span className={config.llmReady ? 'ok' : 'warn'}>{config.llmProvider || 'LLM'}</span>
          </div>
        </aside>

        <section className="transcript">
          <div className="panelHeader">
            <h2>Live Transcript</h2>
          </div>
          <div className="turns">
            {transcript.length === 0 && <p className="empty">Transcript appears here as the call audio streams in.</p>}
            {transcript.map((turn) => (
              <article className={`turn ${turn.speaker}`} key={turn.id || `${turn.speaker}-${turn.created_at}`}>
                <span>{turn.speaker}</span>
                <p>{turn.text}</p>
              </article>
            ))}
            <div ref={transcriptEnd} />
          </div>
        </section>

        <aside className="coach">
          <div className="panelHeader">
            <h2>Coach</h2>
            <Sparkles size={18} />
          </div>
          <div className="coachBlock">
            <span>Stage</span>
            <strong>{coach?.stage || 'opening'}</strong>
          </div>
          <div className="coachBlock">
            <span>Temperature</span>
            <strong>{coach?.sentiment || 'neutral'}</strong>
          </div>
          <div className="nextMove">
            <span>Next move</span>
            <p>{coach?.next_move || 'Start the call and qualify motivation, timing, budget, and next action.'}</p>
          </div>
          <p className="rationale">{coach?.rationale}</p>
        </aside>
      </section>

      <section className="summary">
        <h2>Post-call Summary</h2>
        {!summary && <p className="empty">A summary is generated when the call ends.</p>}
        {summary && (
          <div className="summaryGrid">
            <SummaryList title="Key points" items={summary.key_points} />
            <SummaryList title="Objections" items={summary.objections} />
            <SummaryList title="Commitments" items={summary.commitments} />
            <SummaryList title="Next steps" items={summary.recommended_next_steps} />
          </div>
        )}
      </section>
    </main>
  );
}

function SummaryList({ title, items = [] }) {
  return (
    <div>
      <h3>{title}</h3>
      <ul>{items.map((item, index) => <li key={`${title}-${index}`}>{item}</li>)}</ul>
    </div>
  );
}

createRoot(document.getElementById('root')).render(<App />);
