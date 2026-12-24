import { useState } from "react";
import { api } from "./api.js";

export default function Login({ onLogin }) {
  const [isNew, setIsNew] = useState(false);
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [show, setShow] = useState(false);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(e) {
    e.preventDefault();
    setError("");
    setBusy(true);
    try {
      const body = { email, password, name: fullName };
      if (isNew) await api("/signup", { method: "POST", body });
      const { token, user, name } = await api("/login", { method: "POST", body });
      sessionStorage.setItem("token", token);
      sessionStorage.setItem("user", user);
      sessionStorage.setItem("name", name);
      onLogin(user);
    } catch (err) {
      setError(err.message);
      setBusy(false);
    }
  }

  return (
    <main className="login">
      <form className="card" onSubmit={submit}>
        <div className="orb small" />
        <h1>{isNew ? "Create your account" : "Sign in to GraphRAG"}</h1>
        <p>Upload a document and ask it anything.</p>
        {isNew && (
          <input placeholder="Your name" aria-label="Your name" maxLength={50} value={fullName}
                 onChange={(e) => setFullName(e.target.value)} required />
        )}
        <input type={isNew ? "email" : "text"} placeholder={isNew ? "Email" : "Email or username"}
               aria-label="Email" value={email} onChange={(e) => setEmail(e.target.value)} required />
        <div className="password">
          <input type={show ? "text" : "password"} placeholder="Password" aria-label="Password" value={password}
                 minLength={isNew ? 8 : undefined} onChange={(e) => setPassword(e.target.value)} required />
          <button type="button" className="link" onClick={() => setShow(!show)}>{show ? "Hide" : "Show"}</button>
        </div>
        {error && <p className="error" role="alert">{error}</p>}
        <button className="primary" disabled={busy}>{isNew ? "Create account" : "Get started"}</button>
        <button type="button" className="link" onClick={() => { setIsNew(!isNew); setError(""); }}>
          {isNew ? "I already have an account" : "New here? Create an account"}
        </button>
      </form>
    </main>
  );
}
