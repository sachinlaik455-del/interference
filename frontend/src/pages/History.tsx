import { useCallback, useEffect, useState } from "react";
import { api, Job } from "../api";
import { JobsTable } from "../components/JobsTable";

const FILTERS = ["", "completed", "processing", "queued", "failed", "cancelled"];

export default function History() {
  const [jobs, setJobs] = useState<Job[]>([]);
  const [total, setTotal] = useState(0);
  const [status, setStatus] = useState("");
  const [q, setQ] = useState("");
  const [sort, setSort] = useState("newest");
  const [page, setPage] = useState(0);
  const [deletedNote, setDeletedNote] = useState("");
  const perPage = 20;

  const load = useCallback(async () => {
    const params = new URLSearchParams({
      limit: String(perPage),
      offset: String(page * perPage),
      sort,
    });
    if (status) params.set("status", status);
    if (q) params.set("q", q);
    const res = await api.get<{ total: number; jobs: Job[] }>(`/api/jobs?${params}`);
    setJobs(res.jobs);
    setTotal(res.total);
  }, [page, q, sort, status]);

  useEffect(() => {
    load();
  }, [load]);

  // Poll while jobs are in flight.
  useEffect(() => {
    if (!jobs.some((j) => ["queued", "validating", "processing", "evaluating", "cancelling"].includes(j.status))) return;
    const t = setInterval(load, 2000);
    return () => clearInterval(t);
  }, [jobs, load]);

  async function remove(job: Job) {
    if (!confirm(`Delete job for "${job.image?.display_name}" and its protected output? The original stays until you delete it in the workspace.`)) return;
    await api.del(`/api/jobs/${job.id}`);
    setDeletedNote("Job and its protected output were deleted.");
    load();
  }

  const pages = Math.max(1, Math.ceil(total / perPage));

  return (
    <main className="page container-wide">
      <div className="page-head">
        <div>
          <h2 style={{ fontSize: "var(--size-5)" }}>History</h2>
          <p className="meta">{total} jobs · outputs and originals are removed after the retention window</p>
        </div>
      </div>

      {deletedNote && <div className="form-ok">{deletedNote}</div>}

      <div className="toolbar">
        <input
          className="input"
          placeholder="Search by filename"
          aria-label="Search by filename"
          value={q}
          onChange={(e) => {
            setQ(e.target.value);
            setPage(0);
          }}
        />
        <select className="input" aria-label="Filter by status" value={status} onChange={(e) => { setStatus(e.target.value); setPage(0); }}>
          {FILTERS.map((f) => (
            <option key={f || "all"} value={f}>
              {f || "All statuses"}
            </option>
          ))}
        </select>
        <select className="input" aria-label="Sort" value={sort} onChange={(e) => setSort(e.target.value)}>
          <option value="newest">Newest first</option>
          <option value="oldest">Oldest first</option>
        </select>
      </div>

      {jobs.length === 0 ? (
        <div className="empty">No jobs match.</div>
      ) : (
        <JobsTable jobs={jobs} onDelete={remove} />
      )}

      {pages > 1 && (
        <div className="pagination">
          <button className="btn btn-ghost btn-sm" disabled={page === 0} onClick={() => setPage((p) => p - 1)}>
            Previous
          </button>
          <span className="meta tabular">
            Page {page + 1} of {pages}
          </span>
          <button className="btn btn-ghost btn-sm" disabled={page >= pages - 1} onClick={() => setPage((p) => p + 1)}>
            Next
          </button>
        </div>
      )}
    </main>
  );
}
