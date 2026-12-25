import { useEffect, useState } from "react";
import { api } from "./api.js";

const TITLES = {
  login: "Sign in to GraphRAG", signup: "Create your account", signupCode: "Enter your code",
  forgot: "Forgot password", forgotCode: "Enter your code", reset: "Set a new password",
};
const BUTTONS = {
  login: "Sign in", signup: "Send code", signupCode: "Create account",
  forgot: "Send code", forgotCode: "Verify code", reset: "Save password",
};

export default function Login({ onLogin }) {
  const [step, setStep] = useState(() => (sessionStorage.getItem("forgot") ? "forgot" : "login"));
  const [form, setForm] = useState(() => ({ name: "", email: sessionStorage.getItem("forgot") || "", password: "", confirm: "", code: "", token: "" }));
  useEffect(() => sessionStorage.removeItem("forgot"), []);
  const [show, setShow] = useState(false);
  const [error, setError] = useState("");
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);

  const set = (key) => (e) => setForm({ ...form, [key]: e.target.value });
  const post = (path, body) => api(path, { method: "POST", body });
  const isCode = step === "signupCode" || step === "forgotCode";

  function go(next, message = "") {
    setStep(next);
    setError("");
    setNote(message);
    setShow(false);
    setForm((f) => ({ ...f, password: "", confirm: "", code: "" }));
  }

  async function signIn() {
    const { token, user, name } = await post("/login", { email: form.email, password: form.password });
    sessionStorage.setItem("token", token);
    sessionStorage.setItem("user", user);
    sessionStorage.setItem("name", name);
    onLogin(user);
  }

  async function run(action) {
    setError("");
    setBusy(true);
    try {
      await action();
    } catch (err) {
      setError(err.message);
    }
    setBusy(false);
  }

  function submit(e) {
    e.preventDefault();
    if ((step === "signup" || step === "reset") && form.password !== form.confirm)
      return setError("The two passwords do not match.");
    run(async () => {
      if (step === "login") await signIn();
      if (step === "signup") {
        await post("/signup", form);
        setStep("signupCode");           // keeps the details, for Resend
        setNote(`We sent a 6-digit code to ${form.email}.`);
      }
      if (step === "signupCode") {
        await post("/signup/verify", form);
        await signIn();
      }
      if (step === "forgot") {
        await post("/forgot", form);
        go("forgotCode", `If ${form.email} has an account, a 6-digit code is on its way.`);
      }
      if (step === "forgotCode") {
        const { token } = await post("/forgot/verify", form);
        setForm((f) => ({ ...f, token }));
        go("reset");
      }
      if (step === "reset") {
        await post("/forgot/reset", form);
        go("login", "Password changed. Sign in with your new password.");
      }
    });
  }

  const resend = () => run(async () => {
    await post(step === "signupCode" ? "/signup" : "/forgot", form);
    setNote("A new code was requested. Use the latest email.");
  });

  const password = (key, label) => (
    <div className="password">
      <input type={show ? "text" : "password"} placeholder={label} aria-label={label} value={form[key]}
             minLength={step === "login" ? undefined : 8} maxLength={128} onChange={set(key)} required
             autoComplete={step === "login" ? "current-password" : "new-password"} />
      <button type="button" className="link" onClick={() => setShow(!show)}>{show ? "Hide" : "Show"}</button>
    </div>
  );

  return (
    <main className="login">
      <form className="card" onSubmit={submit}>
        <div className="orb small" />
        <h1>{TITLES[step]}</h1>
        {note && <p role="status">{note}</p>}
        {step === "signup" && (
          <input placeholder="Your name" aria-label="Your name" maxLength={50} value={form.name}
                 onChange={set("name")} required />
        )}
        {["login", "signup", "forgot"].includes(step) && (
          <input type={step === "login" ? "text" : "email"} placeholder="Email" aria-label="Email"
                 value={form.email} onChange={set("email")} required />
        )}
        {isCode && (
          <input key={step} autoFocus placeholder="6-digit code" aria-label="6-digit code" inputMode="numeric"
                 autoComplete="one-time-code" pattern="[0-9]{6}" maxLength={6} value={form.code}
                 onChange={set("code")} required />
        )}
        {["login", "signup"].includes(step) && password("password", "Password")}
        {step === "reset" && password("password", "New password")}
        {["signup", "reset"].includes(step) && password("confirm", "Confirm password")}
        {error && <p className="error" role="alert">{error}</p>}
        <button className="primary" disabled={busy}>{busy ? "Please wait..." : BUTTONS[step]}</button>
        {isCode && <button type="button" className="link" disabled={busy} onClick={resend}>Resend code</button>}
        {step === "login" && (
          <>
            <button type="button" className="link" onClick={() => go("forgot")}>Forgot password?</button>
            <button type="button" className="link" onClick={() => go("signup")}>New here? Create an account</button>
          </>
        )}
        {step !== "login" && <button type="button" className="link" onClick={() => go("login")}>Back to sign in</button>}
      </form>
    </main>
  );
}