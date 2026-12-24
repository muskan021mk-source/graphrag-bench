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

export default function Answer({ text, sources = [] }) {
  const [copied, setCopied] = useState("Copy");
  const copy = () => navigator.clipboard.writeText(text)
    .then(() => setCopied("Copied"), () => setCopied("Could not copy"));
  const page = (s) => s.text.match(/^\(page (\d+)/)?.[1];
  return (
    <article className="answer">
      <h3>Answer</h3>
      <div style={{ fontSize: 15 }}>{format(text)}</div>
      <button type="button" className="link" onClick={copy}>{copied}</button>
      {sources.length > 0 && (
        <details>
          <summary>{sources.length} passages read</summary>
          {sources.map((s) => (
            <details key={s.cid} className="passage">
              <summary>
                Passage {s.cid + 1}{page(s) && `, page ${page(s)}`}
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
