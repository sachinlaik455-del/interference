import { useCallback, useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { api, Job, QualityMetrics } from "../api";
import ComparisonViewer from "../components/ComparisonViewer";
import { fmtBytes, fmtDate } from "../components/JobsTable";

const ACTIVE = ["queued", "validating", "processing", "evaluating", "cancelling"];

export default function Workspace() {
  const { imageId, jobId } = useParams();
  const [job, setJob] = useState<Job | null>(null);
  const [notFound, setNotFound] = useState(false);

  const load = useCallback(async () => {
    try {
      const data = jobId
        ? await api.get<Job>(`/api/jobs/${jobId}`)
        : (await api.get<{ jobs: Job[] }>(`/api/jobs?limit=1&image_id=${imageId}`)).jobs[0] || null;
      setJob(data);
    } catch {
      setNotFound(true);
    }
  }, [jobId, imageId]);

  useEffect(() => {
    load();
  }, [load]);

  useEffect(() => {
    if (!job || !ACTIVE.includes(job.status)) return;
    const t = setInterval(load, 1500);
    return () => clearInterval(t);
  }, [job, load]);

  if (notFound) {
    return (
      <main className="page container">
        <div className="empty">
          <p>Image or job not found.</p>
          <Link to="/app" className="btn btn-ghost btn-sm" style={{ marginTop: "var(--s-4)" }}>
            Back to workspace
          </Link>
        </div>
      </main>
    );
  }

  if (!job) {
    return (
      <main className="page container">
        <div className="skeleton">Loading…</div>
      </main>
    );
  }

  const metrics = job.metrics as QualityMetrics | undefined;
  const output = job.output;
  const original = job.image;

  return (
    <main className="page container-wide">
      <div className="page-head">
        <div>
          <h2 style={{ fontSize: "var(--size-4)" }}>{original?.display_name || "Job"}</h2>
          <p className="meta">
            Job {job.id.slice(0, 8)} · {job.method} · profile “{job.profile}” · seed {job.seed ?? "—"} ·{" "}
            {fmtDate(job.created_at)}
          </p>
        </div>
        <div style={{ display: "flex", gap: "var(--s-2)" }}>
          {job.status === "completed" && output?.id && (
            <>
              <a className="btn btn-primary btn-sm" href={`/api/images/${output.id}/content`} download>
                Download protected image
              </a>
              <a className="btn btn-ghost btn-sm" href={`/api/jobs/${job.id}/report`} download="protection-report.json">
                Report (JSON)
              </a>
            </>
          )}
          {ACTIVE.includes(job.status) && (
            <button
              className="btn btn-ghost btn-sm"
              onClick={async () => {
                await api.post(`/api/jobs/${job.id}/cancel`);
                load();
              }}
            >
              Cancel
            </button>
          )}
          {(job.status === "failed" || job.status === "cancelled") && (
            <button
              className="btn btn-ghost btn-sm"
              onClick={async () => {
                await api.post(`/api/jobs/${job.id}/retry`);
                load();
              }}
            >
              Retry
            </button>
          )}
        </div>
      </div>

      <JobStatusPanel job={job} />

      {job.status === "completed" && output?.id && original?.id && (
        <>
          <ComparisonViewer
            originalUrl={`/api/images/${original.id}/content`}
            protectedUrl={`/api/images/${output.id}/content`}
            width={output.width || original.width || 1}
            height={output.height || original.height || 1}
          />
          {metrics && <MetricsPanel metrics={metrics} job={job} />}
        </>
      )}
    </main>
  );
}

function JobStatusPanel({ job }: { job: Job }) {
  const active = ACTIVE.includes(job.status);
  const pct = Math.round(job.progress * 100);
  return (
    <div className="card" style={{ marginBottom: "var(--s-5)" }}>
      <div style={{ display: "flex", alignItems: "center", gap: "var(--s-4)", flexWrap: "wrap" }}>
        <span className={`badge ${job.status === "completed" ? "badge-ok" : job.status === "failed" ? "badge-err" : job.status === "cancelled" ? "badge-warn" : active ? "badge-active" : ""}`}>
          {job.status}
        </span>
        {job.status === "queued" && job.queue_position !== undefined && (
          <span className="meta">position in queue: {job.queue_position}</span>
        )}
        {active && <span className="meta">{job.stage}{job.status === "processing" ? ` · ${pct}%` : ""}</span>}
        <span style={{ flex: 1 }} />
        <Link to="/app/history" className="meta">
          history
        </Link>
      </div>
      {active && (
        <div className="progressbar" style={{ marginTop: "var(--s-3)" }} role="progressbar" aria-valuenow={pct} aria-valuemin={0} aria-valuemax={100}>
          <div style={{ width: `${pct}%` }} />
        </div>
      )}
      {job.status === "failed" && (
        <p className="form-error" style={{ marginTop: "var(--s-3)", marginBottom: 0 }}>
          {job.error_message || "Processing failed."} Use Retry to run it again.
        </p>
      )}
      {job.status === "cancelled" && (
        <p className="hint" style={{ marginTop: "var(--s-3)" }}>Cancelled. Use Retry to run it again.</p>
      )}
      {job.status === "completed" && !job.output && (
        <p className="form-error" style={{ marginTop: "var(--s-3)", marginBottom: 0 }}>
          Job completed but the output file is missing from storage. Retry to regenerate it.
        </p>
      )}
    </div>
  );
}

function MetricsPanel({ metrics, job }: { metrics: QualityMetrics; job: Job }) {
  const origKb = fmtBytes(job.image?.size_bytes || 0);
  return (
    <>
      <h3 style={{ margin: "var(--s-7) 0 var(--s-4)" }}>Visual quality</h3>
      <p className="hint" style={{ marginBottom: "var(--s-4)" }}>
        These measurements describe how much the protected image differs from your original. They
        are not a measure of protection effectiveness.
      </p>
      <div className="metrics-grid">
        <div className="metric">
          <div className="label">PSNR</div>
          <div className="value tabular">{metrics.psnr === null ? "identical" : `${metrics.psnr.toFixed(1)} dB`}</div>
          <div className="what">Higher = closer to the original.</div>
        </div>
        <div className="metric">
          <div className="label">SSIM</div>
          <div className="value tabular">{metrics.ssim.toFixed(4)}</div>
          <div className="what">Structural similarity, 1 = identical.</div>
        </div>
        <div className="metric">
          <div className="label">LPIPS</div>
          <div className="value tabular">{metrics.lpips !== null ? metrics.lpips.toFixed(4) : "not measured"}</div>
          <div className="what">Learned perceptual distance, 0 = identical.</div>
        </div>
        <div className="metric">
          <div className="label">Max pixel change</div>
          <div className="value tabular">{metrics.max_delta_8bit} / 255</div>
          <div className="what">Largest per-channel change anywhere in the image.</div>
        </div>
        <div className="metric">
          <div className="label">Mean pixel change</div>
          <div className="value tabular">{metrics.mean_delta_8bit.toFixed(2)} / 255</div>
          <div className="what">Average absolute change per channel.</div>
        </div>
        <div className="metric">
          <div className="label">File size</div>
          <div className="value tabular">{fmtBytes(metrics.output_size_bytes)}</div>
          <div className="what">
            Original {origKb} ({job.image?.format}) → PNG (lossless, keeps the perturbation intact).
          </div>
        </div>
      </div>

      <h3 style={{ margin: "var(--s-7) 0 var(--s-4)" }}>Processing details</h3>
      <div className="card">
        <dl className="kv">
          <dt>Method</dt>
          <dd>{job.method} (algorithm {job.algorithm_version})</dd>
          <dt>Model</dt>
          <dd className="mono">{job.model_id}</dd>
          <dt>Attack resolution</dt>
          <dd className="tabular">
            {metrics.attack_stats.attack_resolution[0]}×{metrics.attack_stats.attack_resolution[1]} (perturbation upsampled to full size)
          </dd>
          <dt>Optimization</dt>
          <dd className="tabular">
            {metrics.attack_stats.iterations} iterations · {metrics.attack_stats.elapsed_seconds}s
          </dd>
          <dt>Final objective</dt>
          <dd className="tabular">{metrics.attack_stats.final_loss}</dd>
          <dt>Original SHA-256</dt>
          <dd className="mono">{metrics.original_sha256.slice(0, 32)}…</dd>
          <dt>Output SHA-256</dt>
          <dd className="mono">{metrics.output_sha256.slice(0, 32)}…</dd>
        </dl>
        <p className="hint" style={{ marginTop: "var(--s-4)" }}>
          Protection effectiveness was not measured for this image and cannot be certified. The
          report and docs describe what was and was not tested.
        </p>
      </div>
    </>
  );
}
