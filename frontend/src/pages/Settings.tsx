import { FormEvent, useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { api, Stats } from "../api";
import { fmtBytes } from "../components/JobsTable";
import { useAuth } from "../auth";

export default function Settings() {
  const { user } = useAuth();
  const navigate = useNavigate();
  const [stats, setStats] = useState<Stats | null>(null);
  const [pwError, setPwError] = useState("");
  const [pwOk, setPwOk] = useState("");
  const [delError, setDelError] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    api.get<Stats>("/api/stats").then(setStats).catch(() => {});
  }, []);

  async function changePassword(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setPwError("");
    setPwOk("");
    const form = new FormData(e.currentTarget);
    try {
      await api.put("/api/auth/password", {
        current_password: String(form.get("current") || ""),
        new_password: String(form.get("next") || ""),
      });
      setPwOk("Password changed. All sessions were signed out — sign in again.");
      setTimeout(() => navigate("/login"), 1500);
    } catch (err) {
      setPwError((err as Error).message);
    }
  }

  async function deleteAccount(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setDelError("");
    if (!confirm("Delete your account, all images, outputs, and job history? This cannot be undone.")) return;
    const form = new FormData(e.currentTarget);
    setBusy(true);
    try {
      await api.del("/api/auth/account", { password: String(form.get("delpw") || "") });
      navigate("/");
    } catch (err) {
      setDelError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }
  return (
    <main className="page container">
      <div className="page-head">
        <h2 style={{ fontSize: "var(--size-5)" }}>Settings</h2>
      </div>

      <div className="card" style={{ marginBottom: "var(--s-5)" }}>
        <h3>Account</h3>
        <dl className="kv" style={{ marginTop: "var(--s-4)" }}>
          <dt>Email</dt>
          <dd>{user?.email}</dd>
          <dt>Plan</dt>
          <dd>{user?.plan} (research preview)</dd>
          <dt>Storage used</dt>
          <dd className="tabular">
            {stats ? `${fmtBytes(stats.storage_bytes)} of ${fmtBytes(stats.storage_quota_bytes)}` : "—"}
          </dd>
          <dt>Jobs this month</dt>
          <dd className="tabular">{stats ? `${stats.jobs_this_month} of ${stats.monthly_quota}` : "—"}</dd>
        </dl>
        <p className="hint" style={{ marginTop: "var(--s-4)" }}>
          Images are private to your account, are not used for training, and are never sent to
          third-party AI services. Files past the retention window are deleted automatically.
        </p>
      </div>

      <div className="card" style={{ marginBottom: "var(--s-5)" }}>
        <h3>Change password</h3>
        {pwError && <div className="form-error" style={{ marginTop: "var(--s-4)" }}>{pwError}</div>}
        {pwOk && <div className="form-ok" style={{ marginTop: "var(--s-4)" }}>{pwOk}</div>}
        <form onSubmit={changePassword} style={{ marginTop: "var(--s-4)" }}>
          <div className="field">
            <label htmlFor="current">Current password</label>
            <input className="input" id="current" name="current" type="password" required autoComplete="current-password" />
          </div>
          <div className="field">
            <label htmlFor="next">New password</label>
            <input className="input" id="next" name="next" type="password" required minLength={10} autoComplete="new-password" />
            <span className="hint">At least 10 characters. Signing out everywhere.</span>
          </div>
          <button className="btn btn-primary" type="submit">
            Change password
          </button>
        </form>
      </div>

      <div className="card" style={{ borderColor: "var(--line-2)" }}>
        <h3>Delete account</h3>
        <p className="hint" style={{ margin: "var(--s-3) 0 var(--s-4)" }}>
          Removes your account, every uploaded image, protected output, report, and job record
          immediately, plus the stored files.
        </p>
        {delError && <div className="form-error">{delError}</div>}
        <form onSubmit={deleteAccount}>
          <div className="field">
            <label htmlFor="delpw">Confirm with your password</label>
            <input className="input" id="delpw" name="delpw" type="password" required autoComplete="current-password" />
          </div>
          <button className="btn btn-danger" type="submit" disabled={busy}>
            {busy ? "Deleting…" : "Delete account permanently"}
          </button>
        </form>
      </div>
    </main>
  );
}
