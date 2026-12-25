import React, { useEffect, useRef, useState } from "react";

const RISK_TEXT = { Green: "Green: minor", Amber: "Amber: see a doctor soon", Red: "Red: urgent" };
const MODE_TEXT = { local: "Local model (stays on this computer)", online: "Online model (text is sent to Gemini)" };
const STORE_KEY = "consultation-ids";

async function call(method, url, body) {
  let res;
  try {
    res = await fetch(url, {
      method,
      headers: { "Content-Type": "application/json" },
      body: body ? JSON.stringify(body) : undefined,
    });
  } catch {
    throw new Error("Cannot reach the server. Please check that the application is running.");
  }
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const err = new Error(typeof data.detail === "string" ? data.detail : "Something went wrong. Please try again.");
    err.status = res.status;
    throw err;
  }
  return data;
}

function rememberId(id) {
  try {
    const ids = JSON.parse(localStorage.getItem(STORE_KEY) || "[]").filter((x) => x !== id);
    localStorage.setItem(STORE_KEY, JSON.stringify([id, ...ids].slice(0, 50)));
  } catch { /* the history screen simply stays empty */ }
}
function rememberedIds() {
  try { return JSON.parse(localStorage.getItem(STORE_KEY) || "[]"); } catch { return []; }
}
function forgetId(id) {
  try { localStorage.setItem(STORE_KEY, JSON.stringify(rememberedIds().filter((x) => x !== id))); } catch { /* ignore */ }
}

function History({ onBack }) {
  const [rows, setRows] = useState(null);
  const [open, setOpen] = useState(null);
  const [error, setError] = useState("");

  async function load() {
    try {
      const ids = rememberedIds();
      setRows(ids.length ? (await call("POST", "/api/history", { session_ids: ids })).consultations : []);
    } catch (e) { setError(e.message); }
  }
  useEffect(() => { load(); }, []);

  async function show(id) {
    setError("");
    try { setOpen(await call("GET", `/api/history/${id}`)); } catch (e) { setError(e.message); }
  }
  async function remove(id) {
    setError("");
    try { await call("DELETE", `/api/history/${id}`); forgetId(id); setOpen(null); load(); } catch (e) { setError(e.message); }
  }

  return (
    <div className="page">
      <header className="top">
        <div className="chip"><span className="chip-name">History</span><span className="chip-spec">Consultations from this browser</span></div>
        <button className="plain" onClick={onBack}>Back to chat</button>
      </header>
      <p className="notice">Only consultations started in this browser are listed. Nothing here identifies you.</p>
      {error && <div className="error" role="alert">{error}</div>}
      {open ? (
        <main className="chat">
          <div className="line-head">
            <span className={`risk risk-${open.risk_level.toLowerCase()}`}>{RISK_TEXT[open.risk_level]}</span>
            <button className="plain" onClick={() => setOpen(null)}>Back to the list</button>
            <button className="plain danger" onClick={() => remove(open.session_id)}>Delete this consultation</button>
          </div>
          {open.messages.map((m, i) => (
            <div key={i} className={`line ${m.role === "patient" ? "patient" : "agent"}`}>
              {m.role !== "patient" && <div className="who">{m.agent_name || "System"}</div>}
              <div className="bubble">{m.text}</div>
            </div>
          ))}
        </main>
      ) : (
        <main className="chat">
          {rows === null && <p className="notice">Loading...</p>}
          {rows && rows.length === 0 && <p className="notice">No consultations yet.</p>}
          {rows && rows.map((r) => (
            <button key={r.session_id} className="row" onClick={() => show(r.session_id)}>
              <span className={`dot dot-${r.risk_level.toLowerCase()}`} aria-hidden="true" />
              <span className="row-main">
                <span className="row-title">{r.first_message || "(no message)"}</span>
                <span className="row-sub">{new Date(r.created_at).toLocaleString()}, {r.messages} message(s), {r.risk_level}</span>
              </span>
            </button>
          ))}
        </main>
      )}
    </div>
  );
}

export default function App() {
  const [view, setView] = useState("chat");
  const [session, setSession] = useState(null);
  const [items, setItems] = useState([]);
  const [agent, setAgent] = useState({ name: "General Physician", specialty: "General medicine" });
  const [risk, setRisk] = useState("Green");
  const [urgent, setUrgent] = useState(null);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [lost, setLost] = useState(false);
  const [mode, setMode] = useState("local");
  const [usedBy, setUsedBy] = useState("");
  const [models, setModels] = useState({ local_model: "", online_model: "" });
  const endRef = useRef(null);

  function apply(data, reset) {
    const lines = [];
    if (data.handoff && !reset) {
      const [first, ...rest] = data.messages;
      lines.push({ kind: "agent", agent: first.agent_name, text: first.text });
      lines.push({ kind: "banner", text: data.handoff.banner });
      rest.forEach((m) => lines.push({ kind: "agent", agent: m.agent_name, text: m.text }));
    } else {
      data.messages.forEach((m) => {
        if (m.role === "system") return;
        lines.push({ kind: "agent", agent: m.agent_name, text: m.text });
      });
    }
    setItems((prev) => (reset ? lines : [...prev, ...lines]));
    setAgent({ name: data.active_agent_name, specialty: data.active_specialty });
    setRisk(data.risk_level);
    setUrgent(data.escalated ? data.urgent_message : null);
    if (data.provider) setUsedBy(data.provider);
  }

  async function begin() {
    setError("");
    try {
      const data = await call("POST", "/api/session");
      setSession(data.session_id);
      rememberId(data.session_id);
      setLost(false);
      setUsedBy("");
      apply(data, true);
    } catch (e) {
      setError(e.message);
      setLost(true);
    }
  }

  useEffect(() => {
    begin();
    call("GET", "/api/provider").then((p) => { setMode(p.mode); setModels(p); }).catch(() => {});
  }, []);
  useEffect(() => { endRef.current?.scrollIntoView({ behavior: "smooth" }); }, [items, busy, urgent]);

  async function changeMode(e) {
    const next = e.target.value;
    try { const p = await call("POST", "/api/provider", { mode: next }); setMode(p.mode); } catch (err) { setError(err.message); }
  }

  async function send(e) {
    e.preventDefault();
    const msg = text.trim();
    if (!msg || busy || !session) return;
    setError("");
    setBusy(true);
    setItems((prev) => [...prev, { kind: "patient", text: msg }]);
    setText("");
    try {
      apply(await call("POST", "/api/chat", { session_id: session, message: msg }), false);
    } catch (err) {
      setError(err.message);
      if (err.status === 404) setLost(true);
      setItems((prev) => prev.slice(0, -1));
      setText(msg);
    } finally {
      setBusy(false);
    }
  }

  if (view === "history") return <History onBack={() => setView("chat")} />;

  const usedText = usedBy === "local" ? `Answered on this computer (${models.local_model})`
    : usedBy === "gemini" ? `Answered online (${models.online_model})` : "";

  return (
    <div className="page">
      <header className="top">
        <div className="chip" aria-live="polite">
          <span className="chip-name">{agent.name}</span>
          <span className="chip-spec">{agent.specialty}</span>
        </div>
        <div className="tools">
          <label className="mode">
            <span>Model</span>
            <select value={mode} onChange={changeMode} aria-label="Which model answers">
              {Object.keys(MODE_TEXT).map((k) => <option key={k} value={k}>{MODE_TEXT[k]}</option>)}
            </select>
          </label>
          <button className="plain" onClick={() => setView("history")}>History</button>
          <div className={`risk risk-${risk.toLowerCase()}`}>{RISK_TEXT[risk]}</div>
        </div>
      </header>

      <p className="notice">
        This is a preliminary check, not a doctor. It cannot diagnose. If you think it is an emergency, go to a hospital.
        {usedText && <span className="used"> {usedText}.</span>}
      </p>

      <main className="chat">
        {items.map((it, i) =>
          it.kind === "banner" ? (
            <div key={i} className="banner">{it.text}</div>
          ) : (
            <div key={i} className={`line ${it.kind}`}>
              {it.kind === "agent" && <div className="who">{it.agent}</div>}
              <div className="bubble">{it.text}</div>
            </div>
          )
        )}
        {busy && <div className="line agent"><div className="bubble typing">Thinking...</div></div>}
        {urgent && <div className="urgent" role="alert">{urgent}</div>}
        <div ref={endRef} />
      </main>

      {error && <div className="error" role="alert">{error}</div>}

      {urgent || lost ? (
        <div className="bar">
          <button className="primary" onClick={begin}>Start a new consultation</button>
        </div>
      ) : (
        <form className="bar" onSubmit={send}>
          <input
            value={text}
            onChange={(e) => setText(e.target.value)}
            placeholder="Describe your problem here"
            maxLength={1500}
            aria-label="Your message"
            disabled={busy}
          />
          <button className="primary" disabled={busy || !text.trim()}>Send</button>
        </form>
      )}
      <p className="hint">Please do not type personal details such as your name, phone number, email or address.</p>
    </div>
  );
}
