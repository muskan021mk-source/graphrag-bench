import { useState } from "react";

const icon = { flex: "none", padding: "4px 8px", background: "none", borderColor: "transparent" };
const row = { display: "flex", alignItems: "center", gap: 2, flex: "none" };

export default function ChatList({ chats, openId, onOpen, onRename, onDelete }) {
  const [edit, setEdit] = useState(null);        // { id, type: "rename" | "delete", name }
  const [busy, setBusy] = useState(false);

  async function run(action) {
    setBusy(true);
    try {
      await action();
      setEdit(null);
    } catch (e) {
      alert(e.message);
    }
    setBusy(false);
  }

  function save(e) {
    e.preventDefault();
    const name = edit.name.trim();
    if (name) run(() => onRename(edit.id, name));
  }

  return (
    <nav>
      {chats.map((c) => {
        if (edit?.id === c.id && edit.type === "rename")
          return (
            <form key={c.id} style={row} onSubmit={save} onKeyDown={(e) => e.key === "Escape" && setEdit(null)}>
              <input autoFocus aria-label="New chat name" maxLength={100} value={edit.name}
                     onChange={(e) => setEdit({ ...edit, name: e.target.value })} />
              <button style={icon} disabled={busy} aria-label="Save name">✓</button>
              <button type="button" style={icon} onClick={() => setEdit(null)} aria-label="Cancel">✕</button>
            </form>
          );
        if (edit?.id === c.id)
          return (
            <div key={c.id} style={row}>
              <small className="clip" style={{ flex: 1 }}>Delete “{c.name}”?</small>
              <button className="danger" disabled={busy} onClick={() => run(() => onDelete(c.id))}>Delete</button>
              <button onClick={() => setEdit(null)}>Keep</button>
            </div>
          );
        return (
          <div key={c.id} style={row}>
            <button className={openId === c.id ? "active" : ""} style={{ flex: 1, minWidth: 0 }}
                    onClick={() => onOpen(c)} title={c.name}>
              <span className="tile">▤</span><span className="clip">{c.name}</span>
            </button>
            <button style={icon} title="Rename" aria-label={`Rename ${c.name}`}
                    onClick={() => setEdit({ id: c.id, type: "rename", name: c.name })}>✎</button>
            <button style={icon} title="Delete" aria-label={`Delete ${c.name}`}
                    onClick={() => setEdit({ id: c.id, type: "delete" })}>🗑</button>
          </div>
        );
      })}
      {!chats.length && <small>No chats found</small>}
    </nav>
  );
}
