import React, { useEffect, useRef, useState } from "react";

const RISK_TEXT = { Green: "Green: minor", Amber: "Amber: see a doctor soon", Red: "Red: urgent" };

async function post(url, body) {
  let res;
  try {
    res = await fetch(url, {
      method: "POST",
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

export default function App() {
  const [session, setSession] = useState(null);
  const [items, setItems] = useState([]); // chat lines, banners and notices in order
  const [agent, setAgent] = useState({ name: "General Physician", specialty: "General medicine" });
  const [risk, setRisk] = useState("Green");
  const [urgent, setUrgent] = useState(null);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [lost, setLost] = useState(false); // the consultation cannot continue (not started, or not found)
  const endRef = useRef(null);

  function apply(data, reset) {
    const lines = [];
    if (data.handoff && !reset) {
      // the old agent's line comes first, then the banner, then the new agent's opening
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
  }

  async function begin() {
    setError("");
    try {
      const data = await post("/api/session");
      setSession(data.session_id);
      setLost(false);
      apply(data, true);
    } catch (e) {
      setError(e.message);
      setLost(true);
    }
  }

  useEffect(() => { begin(); }, []);
  useEffect(() => { endRef.current?.scrollIntoView({ behavior: "smooth" }); }, [items, busy, urgent]);

  async function send(e) {
    e.preventDefault();
    const msg = text.trim();
    if (!msg || busy || !session) return;
    setError("");
    setBusy(true);
    setItems((prev) => [...prev, { kind: "patient", text: msg }]);
    setText("");
    try {
      apply(await post("/api/chat", { session_id: session, message: msg }), false);
    } catch (err) {
      setError(err.message);
      if (err.status === 404) setLost(true);
      setItems((prev) => prev.slice(0, -1)); // the message was not saved, so let the patient resend it
      setText(msg);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="page">
      <header className="top">
        <div className="chip" aria-live="polite">
          <span className="chip-name">{agent.name}</span>
          <span className="chip-spec">{agent.specialty}</span>
        </div>
        <div className={`risk risk-${risk.toLowerCase()}`}>{RISK_TEXT[risk]}</div>
      </header>

      <p className="notice">
        This is a preliminary check, not a doctor. It cannot diagnose. If you think it is an emergency, go to a hospital.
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
