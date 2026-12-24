import { useEffect, useRef, useState } from "react";
import { api } from "./api.js";
import Answer from "./Answer.jsx";

const IDEAS = [
  ["📝", "Summarise", "Summarise this document"],
  ["💡", "Key points", "What are the key points of this document?"],
  ["🔎", "Names", "Which people and organisations are mentioned?"],
  ["🧭", "Purpose", "What is the purpose of this document?"],
];

function toTurns(messages) {
  const turns = [];
  for (const m of messages) {
    if (m.role === "user") turns.push({ question: m.text, answers: [] });
    else turns.at(-1)?.answers.push({ mode: m.sources[0]?.mode, text: m.text, sources: m.sources });
  }
  // Older chats may hold a vector answer too: show only the graph one.
  return turns.map((t) => ({ ...t, answers: [t.answers.find((a) => a.mode === "graph") || t.answers[0]].filter(Boolean) }));
}

export default function Chat({ chat, name, onDelete }) {
  const [turns, setTurns] = useState([]);
  const [question, setQuestion] = useState("");
  const [pending, setPending] = useState("");
  const [error, setError] = useState("");
  const [confirming, setConfirming] = useState(false);
  const end = useRef(null);
  const box = useRef(null);
  const running = useRef(null);            // the question that can be stopped

  useEffect(() => {
    api(`/chats/${chat.id}/messages`).then((m) => setTurns(toTurns(m))).catch((e) => setError(e.message));
  }, []);
  useEffect(() => { if (turns.length || pending) end.current?.scrollIntoView(); }, [turns, pending]);

  async function ask(e) {
    e?.preventDefault();
    const q = question.trim();
    if (!q || running.current) return;
    const run = { id: crypto.randomUUID(), abort: new AbortController() };
    running.current = run;
    setPending(q);
    setError("");
    try {
      const r = await api(`/chats/${chat.id}/ask`, { method: "POST", signal: run.abort.signal,
                                                     body: { question: q, request_id: run.id } });
      setTurns((t) => [...t, { question: q, answers: [r.graph] }]);
      setQuestion("");
    } catch (err) {
      if (!run.abort.signal.aborted) setError(err.message);
    }
    if (running.current === run) {
      running.current = null;
      setPending("");
    }
  }

  function stop() {
    const run = running.current;
    if (!run) return;
    api(`/cancel/${run.id}`, { method: "POST" }).catch(() => {});   // so it is not saved
    run.abort.abort();
    running.current = null;
    setPending("");                          // the typed question stays in the box
  }

  const empty = !turns.length && !pending;

  return (
    <section className="chat">
        <header>
          <strong className="clip">▤ {chat.name}</strong>
          {confirming ? (
            <span>
              <button className="danger" onClick={() => onDelete(chat.id).catch((e) => setError(e.message))}>Confirm delete</button>
              <button onClick={() => setConfirming(false)}>Keep</button>
            </span>
          ) : <button onClick={() => setConfirming(true)}>Delete</button>}
        </header>

      <div className="scroll">
        {empty && (
          <div className="hero">
            <div className="orb" />
            <h1>Hello, <span>{name}</span><br />What would you like to know?</h1>
            <p>Your document is ready. Ask below, or pick an idea.</p>
          </div>
        )}
        {turns.map((t, i) => (
          <div key={i}>
            <p className="question">{t.question}</p>
            {t.answers.map((a, j) => <Answer key={j} {...a} />)}
          </div>
        ))}
        {pending && (
          <div>
            <p className="question">{pending}</p>
            <p className="thinking" role="status">Reading your document<i>.</i><i>.</i><i>.</i></p>
          </div>
        )}
        <div ref={end} />
      </div>

      {error && <p className="error" role="alert">{error}</p>}
      <form className="composer" onSubmit={ask}>
        <textarea ref={box} rows="2" value={question} maxLength={1000} aria-label="Question"
          placeholder="Ask me anything about this document..." readOnly={!!pending}
          onChange={(e) => setQuestion(e.target.value)}
          onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) ask(e); }} />
        <div className="row">
          <small>Graph search</small>
          {pending ? (
            <button type="button" key="stop" className="send" onClick={stop} aria-label="Stop">■</button>
          ) : (
            <button key="send" className="send" aria-label="Send" disabled={!question.trim()}>➤</button>
          )}
        </div>
      </form>

      {empty && (
        <div className="ideas">
          {IDEAS.map(([icon, title, text]) => (
            <button key={title} onClick={() => { setQuestion(text); box.current.focus(); }}>
              <span className="tile">{icon}</span>
              <span><strong>{title}</strong><small>{text}</small></span>
              <span>→</span>
            </button>
          ))}
        </div>
      )}
    </section>
  );
}
