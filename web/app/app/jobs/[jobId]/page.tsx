"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { useParams } from "next/navigation";
import Link from "next/link";
import { CompareViewer } from "../../../../components/compare-viewer";
import { api, getToken, getDownloadUrl, type Job } from "../../../../lib/api";

const ACTIVE = ["queued", "validating", "processing", "evaluating", "cancelling"];

export default function Workspace() {
  const { jobId } = useParams<{ jobId: string }>();
  const [job, setJob] = useState<Job | null>(null);
  const [notFound, setNotFound] = useState(false);
  const [originalUrl, setOriginalUrl] = useState<string | null>(null);
  const [protectedUrl, setProtectedUrl] = useState<string | null>(null);

  const load = useCallback(async () => {
    if (!(await getToken())) return;
    try {
      setJob(await api<Job>(`/api/v1/jobs/${jobId}`));
    } catch {
      setNotFound(true);
    }
  }, [jobId]);

  useEffect(() => {
    load();
  }, [load]);

  const jobStatus = job?.status;
  const outputId = job?.output?.id;
  const imageId = job?.image?.id;

  useEffect(() => {
    if (!job || !ACTIVE.includes(job.status)) return;
    const t = setInterval(load, 2000);
    return () => clearInterval(t);
  }, [job, load]);

  useEffect(() => {
    if (jobStatus === "completed" && outputId && imageId) {
      Promise.all([getDownloadUrl(imageId), getDownloadUrl(outputId)])
        .then(([o, p]) => {
          setOriginalUrl(o);
          setProtectedUrl(p);
        })
        .catch(() => {});
    }
  }, [jobStatus, outputId, imageId]);

  if (notFound) {
    return (
      <main className="page container">
        <div className="empty">Job not found. <Link href="/">Back</Link></div>
      </main>
    );
  }
  if (!job) return <main className="page container"><div className="skeleton">Loading…</div></main>;

  const pct = Math.round(job.progress * 100);
  const metrics = job.metrics as
    | { psnr: number; ssim: number; max_delta_8bit: number }
    | undefined;
  const output = job.output;
  const image = job.image;

  return (
    <main className="page container-wide">
      <div className="page-head">
        <div>
          <h2 style={{ fontSize: "var(--size-4)" }}>{image?.display_name || "Job"}</h2>
          <p className="meta">
            Job {job.id.slice(0, 8)} · profile “{job.profile}” ·{" "}
            {new Date(job.created_at).toLocaleString()}
          </p>
        </div>
        <div style={{ display: "flex", gap: "var(--s-2)" }}>
          {job.status === "completed" && output?.id && (
            <a className="btn btn-primary btn-sm" href={protectedUrl ?? "#"} download>
              Download protected image
            </a>
          )}
          {ACTIVE.includes(job.status) && (
            <button
              className="btn btn-ghost btn-sm"
              onClick={async () => {
                await api(`/api/v1/jobs/${job.id}/cancel`, { method: "POST" });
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
                await api(`/api/v1/jobs/${job.id}/retry`, { method: "POST" });
                load();
              }}
            >
              Retry
            </button>
          )}
        </div>
      </div>

      <div className="card" style={{ marginBottom: "var(--s-5)" }}>
        <div style={{ display: "flex", alignItems: "center", gap: "var(--s-4)", flexWrap: "wrap" }}>
          <span className={`badge ${job.status === "completed" ? "badge-ok" : job.status === "failed" ? "badge-err" : job.status === "cancelled" ? "badge-warn" : ACTIVE.includes(job.status) ? "badge-active" : ""}`}>
            {job.status}
          </span>
          {job.status === "queued" && job.queue_position !== undefined && (
            <span className="meta">position in queue: {job.queue_position}</span>
          )}
          {job.status === "processing" && <span className="meta">{job.stage} · {pct}%</span>}
        </div>
        {ACTIVE.includes(job.status) && (
          <div className="progressbar" style={{ marginTop: "var(--s-3)" }} role="progressbar" aria-valuenow={pct} aria-valuemin={0} aria-valuemax={100}>
            <div style={{ width: `${pct}%` }} />
          </div>
        )}
        {job.status === "failed" && (
          <p className="form-error" style={{ marginTop: "var(--s-3)", marginBottom: 0 }}>
            {job.error_message || "Processing failed."} Use Retry to run it again.
          </p>
        )}
      </div>

      {job.status === "completed" && output?.id && image?.id && originalUrl && protectedUrl && (
        <>
          <CompareViewer
            originalUrl={originalUrl}
            protectedUrl={protectedUrl}
            width={output.width || image.width || 1}
            height={output.height || image.height || 1}
          />
          {metrics && (
            <>
              <h3 style={{ margin: "var(--s-7) 0 var(--s-4)" }}>Visual quality</h3>
              <p className="hint" style={{ marginBottom: "var(--s-4)" }}>
                These measurements describe how much the protected image differs from your
                original. They are not a measure of protection effectiveness.
              </p>
              <div className="metrics-grid">
                <div className="metric">
                  <div className="label">PSNR</div>
                  <div className="value tabular">{metrics.psnr.toFixed(1)} dB</div>
                  <div className="what">Higher = closer to the original.</div>
                </div>
                <div className="metric">
                  <div className="label">SSIM</div>
                  <div className="value tabular">{metrics.ssim.toFixed(4)}</div>
                  <div className="what">Structural similarity, 1 = identical.</div>
                </div>
                <div className="metric">
                  <div className="label">Max pixel change</div>
                  <div className="value tabular">{metrics.max_delta_8bit} / 255</div>
                  <div className="what">Largest per-channel change anywhere in the image.</div>
                </div>
              </div>
              <p className="hint" style={{ marginTop: "var(--s-4)" }}>
                Protection effectiveness was not measured for this image and cannot be
                certified. The report and documentation describe what was and was not tested.
              </p>
            </>
          )}
        </>
      )}
    </main>
  );
}
