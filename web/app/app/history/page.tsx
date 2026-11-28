"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { api, getToken, type Job } from "../../../lib/api";

export default function History() {
  const [jobs, setJobs] = useState<Job[]>([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(true);

  const load = useCallback(async () => {
    if (!(await getToken())) return;
    try {
      const res = await api<{ total: number; jobs: Job[] }>("/api/v1/jobs?limit=20");
      setJobs(res.jobs);
      setTotal(res.total);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { load(); }, [load]);

  const remove = async (id: string) => {
    await api(`/api/v1/jobs/${id}`, { method: "DELETE" });
    load();
  };

  return (
    <main className="page container-wide">
      <div className="page-head">
        <h2 style={{ fontSize: "var(--size-5)" }}>History</h2>
        <p className="meta">{total} jobs · files are removed after the retention window</p>
      </div>
      {loading ? (
        <div className="skeleton">Loading…</div>
      ) : jobs.length === 0 ? (
        <div className="empty">No jobs yet. <Link href="/">Protect an image</Link>.</div>
      ) : (
        <div className="panel" style={{ overflowX: "auto" }}>
          <table className="table">
            <thead>
              <tr><th>Image</th><th>Profile</th><th>Status</th><th>Created</th><th></th></tr>
            </thead>
            <tbody>
              {jobs.map((j) => (
                <tr key={j.id}>
                  <td><Link href={`/app/jobs/${j.id}`}>{j.image?.display_name || j.id.slice(0, 8)}</Link></td>
                  <td>{j.profile}</td>
                  <td><span className={`badge ${j.status === "completed" ? "badge-ok" : j.status === "failed" ? "badge-err" : "badge-active"}`}>{j.status}</span></td>
                  <td className="tabular">{new Date(j.created_at).toLocaleString()}</td>
                  <td><button className="btn btn-ghost btn-sm" onClick={() => remove(j.id)}>Delete</button></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </main>
  );
}
