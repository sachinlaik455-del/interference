import { Link } from "react-router-dom";
import { contentUrl, Job } from "../api";

const STATUS_BADGE: Record<string, string> = {
  completed: "badge-ok",
  failed: "badge-err",
  cancelled: "badge-warn",
  cancelling: "badge-warn",
  queued: "badge-active",
  validating: "badge-active",
  processing: "badge-active",
  evaluating: "badge-active",
};

export function fmtBytes(n: number): string {
  if (n < 1024) return `${n} B`;
  if (n < 1024 * 1024) return `${(n / 1024).toFixed(0)} KB`;
  return `${(n / 1024 / 1024).toFixed(1)} MB`;
}

export function fmtDate(iso: string): string {
  return new Date(iso).toLocaleString(undefined, {
    year: "numeric",
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

export function JobsTable({ jobs, onDelete }: { jobs: Job[]; onDelete?: (job: Job) => void }) {
  return (
    <div className="panel" style={{ overflowX: "auto" }}>
      <table className="table">
        <thead>
          <tr>
            <th>Image</th>
            <th>Profile</th>
            <th>Status</th>
            <th>Created</th>
            <th>Output</th>
            <th></th>
          </tr>
        </thead>
        <tbody>
          {jobs.map((job) => (
            <tr key={job.id}>
              <td>
                <div style={{ display: "flex", alignItems: "center", gap: "var(--s-3)" }}>
                  {job.image?.id ? (
                    <img className="thumb" src={contentUrl(job.image.id)} alt="" loading="lazy" />
                  ) : (
                    <span className="thumb" />
                  )}
                  <div>
                    <Link to={`/app/jobs/${job.id}`}>{job.image?.display_name || "image"}</Link>
                    <div className="meta">
                      {job.image?.width}×{job.image?.height} · {job.image?.format}
                    </div>
                  </div>
                </div>
              </td>
              <td>{job.profile}</td>
              <td>
                <span className={`badge ${STATUS_BADGE[job.status] || ""}`}>{job.status}</span>
                {job.status === "failed" && job.error_message && (
                  <div className="meta" title={job.error_message} style={{ maxWidth: "26ch", overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                    {job.error_message}
                  </div>
                )}
              </td>
              <td className="tabular">{fmtDate(job.created_at)}</td>
              <td>
                {job.output?.id ? (
                  <a href={`/api/images/${job.output.id}/content`} download>
                    download
                  </a>
                ) : (
                  <span className="meta">—</span>
                )}
              </td>
              <td>
                {onDelete && (
                  <button className="btn btn-ghost btn-sm" onClick={() => onDelete(job)}>
                    Delete
                  </button>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
