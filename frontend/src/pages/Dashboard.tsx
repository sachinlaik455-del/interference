import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api, Job, ProfilesConfig, Stats } from "../api";
import UploadBox from "../components/UploadBox";
import { JobsTable } from "../components/JobsTable";

function fmtBytes(n: number): string {
  if (n < 1024) return `${n} B`;
  if (n < 1024 * 1024) return `${(n / 1024).toFixed(0)} KB`;
  return `${(n / 1024 / 1024).toFixed(1)} MB`;
}

export default function Dashboard() {
  const [stats, setStats] = useState<Stats | null>(null);
  const [config, setConfig] = useState<ProfilesConfig | null>(null);
  const [recent, setRecent] = useState<Job[]>([]);

  const load = useCallback(async () => {
    const [s, c, j] = await Promise.all([
      api.get<Stats>("/api/stats"),
      api.get<ProfilesConfig>("/api/config"),
      api.get<{ jobs: Job[] }>("/api/jobs?limit=8"),
    ]);
    setStats(s);
    setConfig(c);
    setRecent(j.jobs);
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  // Refresh while anything is in flight so statuses stay real.
  useEffect(() => {
    const active = recent.some((j) => ["queued", "validating", "processing", "evaluating", "cancelling"].includes(j.status));
    if (!active) return;
    const t = setInterval(load, 2000);
    return () => clearInterval(t);
  }, [recent, load]);

  const failed = stats?.jobs_by_status?.failed || 0;
  const completed = stats?.jobs_by_status?.completed || 0;

  return (
    <main className="page container-wide">
      <div className="page-head">
        <div>
          <h2 style={{ fontSize: "var(--size-5)" }}>Workspace</h2>
          <p className="meta">Protect images, inspect results, download outputs.</p>
        </div>
        <Link to="/app/history" className="btn btn-ghost btn-sm">
          Full history
        </Link>
      </div>

      <div className="stat-row">
        <div className="stat">
          <div className="label">Images</div>
          <div className="value tabular">{stats ? stats.images : "—"}</div>
          <div className="sub">{stats ? `${fmtBytes(stats.storage_bytes)} of ${fmtBytes(stats.storage_quota_bytes)} storage` : ""}</div>
        </div>
        <div className="stat">
          <div className="label">Completed jobs</div>
          <div className="value tabular">{stats ? completed : "—"}</div>
          <div className="sub">{stats ? `${failed} failed` : ""}</div>
        </div>
        <div className="stat">
          <div className="label">Jobs this month</div>
          <div className="value tabular">{stats ? stats.jobs_this_month : "—"}</div>
          <div className="sub">{stats ? `of ${stats.monthly_quota} on the ${stats.plan} plan` : ""}</div>
        </div>
        <div className="stat">
          <div className="label">Retention</div>
          <div className="value tabular">{config ? `${config.retention_days}d` : "—"}</div>
          <div className="sub">files are purged after this window</div>
        </div>
      </div>

      <div className="card">
        <h3>Protect images</h3>
        <div style={{ marginTop: "var(--s-4)" }}>
          <UploadBox config={config} />
        </div>
      </div>

      <h3 style={{ margin: "var(--s-7) 0 var(--s-4)" }}>Recent jobs</h3>
      {recent.length === 0 ? (
        <div className="empty">No jobs yet. Upload an image above to protect it.</div>
      ) : (
        <JobsTable jobs={recent} />
      )}
    </main>
  );
}
