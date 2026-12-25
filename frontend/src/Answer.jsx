import { useState } from "react";
// Gemini replies use simple Markdown: show **bold** and bullet lists properly.
const bold = (line) =>
  line.split(/\*\*(.+?)\*\*/g).map((part, i) => (i % 2 ? <strong key={i}>{part}</strong> : part));

function format(text) {
  return text.split("\n").map((line, i) => {
    if (!line.trim()) return null;
    const bullet = line.match(/^(\s*)[*-]\s+(.*)$/);
    if (!bullet) return <p key={i} style={{ margin: "8px 0" }}>{bold(line)}</p>;
    const indent = bullet[1].length >= 2 ? 40 : 18;
    return (
      <div key={i} style={{ display: "list-item", marginLeft: indent, marginBottom: 4 }}>
        {bold(bullet[2])}
      </div>
    );
  });
}

// Small "two squares" button that copies the text and shows a tick.
export function CopyButton({ text, label }) {
  const [state, setState] = useState("");
  const copy = () => navigator.clipboard.writeText(text)
    .then(() => setState("done"), () => setState("failed"))
    .finally(() => setTimeout(() => setState(""), 1500));
  const title = state === "done" ? "Copied" : state === "failed" ? "Could not copy" : label;
  return (
    <button type="button" className="copy" onClick={copy} title={title} aria-label={title}>
      <svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" strokeWidth="2"
           strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
        {state === "done" ? <path d="M5 12l5 5 9-10" /> : state === "failed" ? <path d="M6 6l12 12M18 6L6 18" /> : (
          <><rect x="9" y="9" width="11" height="11" rx="2" /><path d="M5 15H4V4h11v1" /></>
        )}
      </svg>
    </button>
  );
}

export default function Answer({ text, sources = [] }) {
  const page = (s) => s.text.match(/^\((pages? \d+(?:-\d+)?)/)?.[1];
  return (
    <article className="answer">
      <h3>Answer</h3>
      <div style={{ fontSize: 15 }}>{format(text)}</div>
      <CopyButton text={text} label="Copy answer" />
      {sources.length > 0 && (
        <details>
          <summary>{sources.length} passages read</summary>
          {sources.map((s) => (
            <details key={s.cid} className="passage">
              <summary>
                Passage {s.cid + 1}{page(s) && `, ${page(s)}`}
                {s.via === "graph link" && <em> added by graph link</em>}
              </summary>
              <p>{s.text}</p>
            </details>
          ))}
        </details>
      )}
    </article>
  );
}
