import { FormEvent, useState } from "react";
import { api } from "../api";

export default function Contact() {
  const [sent, setSent] = useState(false);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setBusy(true);
    setError("");
    const form = new FormData(e.currentTarget);
    try {
      await api.post("/api/contact", {
        email: String(form.get("email") || ""),
        message: String(form.get("message") || ""),
      });
      setSent(true);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="page container" style={{ maxWidth: 720 }}>
      <div className="page-head">
        <h2 style={{ fontSize: "var(--size-5)" }}>Contact</h2>
      </div>
      <p style={{ color: "var(--text-2)", maxWidth: "60ch" }}>
        Questions, bug reports, or a file that did not process correctly — send us a message. We
        read everything and reply by email when a reply is useful.
      </p>
      {sent ? (
        <div className="form-ok" style={{ marginTop: "var(--s-5)" }}>
          Message received. Thank you.
        </div>
      ) : (
        <div className="card" style={{ marginTop: "var(--s-5)" }}>
          {error && <div className="form-error">{error}</div>}
          <form onSubmit={submit}>
            <div className="field">
              <label htmlFor="email">Your email</label>
              <input className="input" id="email" name="email" type="email" required autoComplete="email" />
            </div>
            <div className="field">
              <label htmlFor="message">Message</label>
              <textarea className="input" id="message" name="message" required minLength={10} maxLength={5000} rows={6} />
              <span className="hint">Describe what happened, and when. Do not attach images.</span>
            </div>
            <button className="btn btn-primary" type="submit" disabled={busy}>
              {busy ? "Sending…" : "Send message"}
            </button>
          </form>
        </div>
      )}
    </main>
  );
}
