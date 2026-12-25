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
  const [open, setOpen] = useState(() => JSON.parse(sessionStorage.getItem("chat") || "null"));
  useEffect(() => { sessionStorage.setItem("chat", JSON.stringify(open)); }, [open]);
  const [search, setSearch] = useState("");
  const [side, setSide] = useState(window.innerWidth > 700);
  const [progress, setProgress] = useState("");
  const [error, setError] = useState("");
  const [leaving, setLeaving] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [password, setPassword] = useState("");
  const [deleteError, setDeleteError] = useState("");
  const [busy, setBusy] = useState(false);
  const [code, setCode] = useState("");
  const [codeSent, setCodeSent] = useState(false);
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
      const job = { id, name: file.name };
      sessionStorage.setItem("upload", JSON.stringify(job));     // survives a refresh
      await follow(job);
    } catch (err) {
      setError(err.message);
      setProgress("");
    }
  }

  useEffect(() => {
    const job = JSON.parse(sessionStorage.getItem("upload") || "null");
    if (job) { setProgress("Checking your upload..."); follow(job); }
  }, []);

  async function follow({ id, name: fileName }) {
    try {
      for (;;) {
        const job = await api(`/uploads/${id}`);
        if (job.status === "failed") throw new Error(job.message);
        if (job.status === "done") break;
        setProgress(job.message);
        await new Promise((r) => setTimeout(r, 2000));
      }
      await load();
      setOpen((current) => current ?? { id, name: fileName });
    } catch (err) {
      setError(err.message);
    }
    sessionStorage.removeItem("upload");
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

  function closeDelete() {
    setDeleting(false);
    setPassword("");
    setCode("");
    setCodeSent(false);
    setDeleteError("");
  }

  async function deleteAccount(e) {
    e.preventDefault();
    setBusy(true);
    setDeleteError("");
    try {
      if (!codeSent) {
        await api("/me/delete/code", { method: "POST", body: { password } });
        setCodeSent(true);
      } else {
        await api("/me/delete", { method: "POST", body: { code } });
        sessionStorage.clear();
        onLogout();
        return;
      }
    } catch (err) {
      setDeleteError(err.message);
    }
    setBusy(false);
  }

  async function logout() {
    await api("/logout", { method: "POST" }).catch(() => {});
    sessionStorage.clear();
    onLogout();
  }

  async function forgotPassword() {
    await api("/logout", { method: "POST" }).catch(() => {});
    sessionStorage.clear();
    sessionStorage.setItem("forgot", user);      // opens the Forgot password page
    onLogout();
  }

  function pick(e, action) {
    e.currentTarget.closest("details").open = false;
    action();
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
            <span className="clip">{name}</span>
            <details className="menu" onBlur={(e) => { if (!e.currentTarget.contains(e.relatedTarget)) e.currentTarget.open = false; }}>
              <summary aria-label="Account menu" tabIndex={0}>⋮</summary>
              <div>
                <button onClick={(e) => pick(e, editName)}>Change name</button>
                <button onClick={(e) => pick(e, forgotPassword)}>Forgot password</button>
                <button onClick={(e) => pick(e, () => setLeaving(true))}>Log out</button>
                <button className="danger" onClick={(e) => pick(e, () => setDeleting(true))}>Delete account</button>
              </div>
            </details>
          </div>
        </aside>
      )}
      <main>
        {!side && <button className="opener" onClick={() => setSide(true)}>☰ Chats</button>}
        {open ? (
          <Chat key={open.id} chat={open} name={name} />
        ) : (
          <UploadPage name={name} progress={progress} error={error} onFile={upload} />
        )}
      </main>
      {deleting && (
        <div className="overlay" onKeyDown={(e) => e.key === "Escape" && !busy && closeDelete()}>
          <form className="dialog" role="alertdialog" aria-modal="true" aria-labelledby="del" onSubmit={deleteAccount}>
            <h2 id="del">Delete your account?</h2>
            <p>This permanently removes your account, chats and documents.</p>
            {codeSent ? (
              <>
                <p role="status">Enter the 6-digit code we sent to your email.</p>
                <input key="code" autoFocus placeholder="6-digit code" aria-label="6-digit code" inputMode="numeric"
                       autoComplete="one-time-code" pattern="[0-9]{6}" maxLength={6} value={code}
                       onChange={(e) => setCode(e.target.value)} required />
              </>
            ) : (
              <input key="password" autoFocus type="password" placeholder="Your password" aria-label="Your password"
                     autoComplete="current-password" value={password}
                     onChange={(e) => setPassword(e.target.value)} required />
            )}
            {deleteError && <p className="error" role="alert">{deleteError}</p>}
            <button type="button" disabled={busy} onClick={closeDelete}>Keep account</button>
            <button className="danger" disabled={busy}>{busy ? "Please wait..." : codeSent ? "Delete account" : "Send code"}</button>
          </form>
        </div>
      )}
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
