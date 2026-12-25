import { useEffect, useRef, useState } from "react";
import { api } from "./api.js";
import Answer, { CopyButton } from "./Answer.jsx";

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

// Kept outside the component, so a question keeps running when you open another chat.
const jobs = {};       // chat id -> question being answered
const failed = {};     // chat id -> question and error to show on return

function startJob(chatId, question) {
  const job = { id: crypto.randomUUID(), abort: new AbortController(), question };
  jobs[chatId] = job;
  delete failed[chatId];
  job.done = api(`/chats/${chatId}/ask`, { method: "POST", signal: job.abort.signal,
                                           body: { question, request_id: job.id } })
    .catch((err) => { if (!job.abort.signal.aborted) failed[chatId] = { question, error: err.message }; })
    .finally(() => { if (jobs[chatId] === job) delete jobs[chatId]; });
  return job;
}

export default function Chat({ chat, name }) {
  const [turns, setTurns] = useState([]);
  const [question, setQuestion] = useState("");
  const [pending, setPending] = useState(jobs[chat.id]?.question || "");
  const [error, setError] = useState("");
  const end = useRef(null);
  const box = useRef(null);
  const alive = useRef(true);

  const load = () =>
    api(`/chats/${chat.id}/messages`)
      .then((m) => { if (alive.current) setTurns(toTurns(m)); })
      .catch((e) => { if (alive.current) setError(e.message); });

  function showFailure() {
    const f = failed[chat.id];
    if (!f) return;
    delete failed[chat.id];
    setError(f.error);
    setQuestion((typed) => typed || f.question);     // put it back so it can be sent again
  }

  async function follow(job) {
    await job.done;
    if (!alive.current || job.abort.signal.aborted) return;
    await load();
    if (!alive.current || jobs[chat.id]) return;
    setPending("");
    showFailure();
  }

  useEffect(() => {
    alive.current = true;
    load();
    if (jobs[chat.id]) follow(jobs[chat.id]);
    else showFailure();
    return () => { alive.current = false; };
  }, []);
  useEffect(() => { if (turns.length || pending) end.current?.scrollIntoView(); }, [turns, pending]);

  function ask(e) {
    e?.preventDefault();
    const q = question.trim();
    if (!q || jobs[chat.id]) return;
    setQuestion("");                                   // empty the box as soon as it is sent
    setPending(q);
    setError("");
    follow(startJob(chat.id, q));
  }

  function stop() {
    const job = jobs[chat.id];
    if (!job) return;
    api(`/cancel/${job.id}`, { method: "POST" }).catch(() => {});   // so it is not saved
    job.abort.abort();
    delete jobs[chat.id];
    setPending("");
    setQuestion(job.question);                         // stopped: give the question back
  }

  const empty = !turns.length && !pending;

  return (
    <section className="chat">
        <header>
          <strong className="clip">▤ {chat.name}</strong>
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
            <div className="question-tools"><CopyButton text={t.question} label="Copy question" /></div>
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
          <small>Graph search reads up to 9 passages per question, so a summary of a long document covers only part of it.</small>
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
