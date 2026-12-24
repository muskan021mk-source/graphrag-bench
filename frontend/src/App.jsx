import { useEffect, useState } from "react";
import { api } from "./api.js";
import Login from "./Login.jsx";
import Chat from "./Chat.jsx";
import UploadPage from "./UploadPage.jsx";
import ChatList from "./ChatList.jsx";

export default function App() {
  const [user, setUser] = useState(sessionStorage.getItem("user"));
  return user ? <Workspace user={user} onLogout={() => setUser(null)} /> : <Login onLogin={setUser} />;
}

function Workspace({ user, onLogout }) {
  const [chats, setChats] = useState([]);
  const [open, setOpen] = useState(null);
  const [search, setSearch] = useState("");
  const [side, setSide] = useState(window.innerWidth > 700);
  const [progress, setProgress] = useState("");
  const [error, setError] = useState("");
  const [leaving, setLeaving] = useState(false);
  const [name, setName] = useState(sessionStorage.getItem("name") || user.split("@")[0]);

  async function editName() {
    const value = window.prompt("Your display name", name)?.trim();
    if (!value) return;
    try {
      const saved = await api("/me", { method: "PATCH", body: { name: value } });
      sessionStorage.setItem("name", saved.name);
      setName(saved.name);
    } catch (e) {
      setError(e.message);
    }
  }

  const load = () => api("/chats").then(setChats).catch((e) => setError(e.message));
  useEffect(() => { load(); }, []);

  async function upload(file) {
    if (!file) return;
    const form = new FormData();
    form.append("file", file);
    setError("");
    setProgress("Uploading...");
    try {
      const { id } = await api("/chats", { method: "POST", form });
      for (;;) {
        const job = await api(`/uploads/${id}`);
        if (job.status === "failed") throw new Error(job.message);
        if (job.status === "done") break;
        setProgress(job.message);
        await new Promise((r) => setTimeout(r, 2000));
      }
      await load();
      setOpen((current) => current ?? { id, name: file.name });
    } catch (err) {
      setError(err.message);
    }
    setProgress("");
  }

  async function remove(id) {
    await api(`/chats/${id}`, { method: "DELETE" });
    setOpen((current) => (current?.id === id ? null : current));
    await load();
  }

  async function rename(id, newName) {
    await api(`/chats/${id}`, { method: "PATCH", body: { name: newName } });
    setOpen((current) => (current?.id === id ? { id, name: newName } : current));
    await load();
  }

  async function logout() {
    await api("/logout", { method: "POST" }).catch(() => {});
    sessionStorage.clear();
    onLogout();
  }

  const shown = chats.filter((c) => c.name.toLowerCase().includes(search.toLowerCase()));

  return (
    <div className={`layout ${side ? "" : "closed"}`}>
      {side && (
        <aside>
          <div className="row">
            <strong className="brand"><span className="dot" /> GraphRAG</strong>
            <button className="link" onClick={() => setSide(false)} aria-label="Hide sidebar">«</button>
          </div>
          <button className="primary" onClick={() => setOpen(null)}>+ New chat</button>
          <input placeholder="Search chats" aria-label="Search chats" value={search}
                 onChange={(e) => setSearch(e.target.value)} />
          <small>Recent chats</small>
          <ChatList chats={shown} openId={open?.id} onOpen={setOpen} onRename={rename} onDelete={remove} />
          <div className="user">
            <span className="avatar">{name[0].toUpperCase()}</span>
            <button className="link clip" onClick={editName} title="Change your name">{name} ✎</button>
            <button className="link" onClick={() => setLeaving(true)}>Log out</button>
          </div>
        </aside>
      )}
      <main>
        {!side && <button className="opener" onClick={() => setSide(true)}>☰ Chats</button>}
        {open ? (
          <Chat key={open.id} chat={open} name={name} onDelete={remove} />
        ) : (
          <UploadPage name={name} progress={progress} error={error} onFile={upload} />
        )}
      </main>
      {leaving && (
        <div className="overlay" onKeyDown={(e) => e.key === "Escape" && setLeaving(false)}>
          <div className="dialog" role="alertdialog" aria-modal="true" aria-labelledby="leave">
            <h2 id="leave">Log out?</h2>
            <p>Your chats stay saved. You will need your password to come back.</p>
            <button autoFocus onClick={() => setLeaving(false)}>Stay</button>
            <button className="primary" onClick={logout}>Log out</button>
          </div>
        </div>
      )}
    </div>
  );
}
