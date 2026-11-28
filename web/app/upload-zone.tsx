"use client";

import { useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { api, ensureSession, getToken, type PublicConfig } from "../lib/api";

const SIGNATURES: Array<[string, (b: Uint8Array) => boolean]> = [
  ["JPEG", (b) => b[0] === 0xff && b[1] === 0xd8 && b[2] === 0xff],
  ["PNG", (b) => b[0] === 0x89 && b[1] === 0x50 && b[2] === 0x4e && b[3] === 0x47],
  ["WEBP", (b) => b.length >= 12 && b[8] === 0x57 && b[9] === 0x45 && b[10] === 0x42 && b[11] === 0x50],
];

async function detectType(file: File): Promise<string | null> {
  const head = new Uint8Array(await file.slice(0, 12).arrayBuffer());
  for (const [name, test] of SIGNATURES) if (test(head)) return name;
  return null;
}

interface Item {
  file: File;
  name: string;
  size: number;
  state: "pending" | "uploading" | "done" | "error";
  error?: string;
}

export function UploadZone() {
  const [config, setConfig] = useState<PublicConfig | null>(null);
  const [items, setItems] = useState<Item[]>([]);
  const [profile, setProfile] = useState("balanced");
  const [drag, setDrag] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const inputRef = useRef<HTMLInputElement>(null);
  const router = useRouter();

  useEffect(() => {
    api<PublicConfig>("/api/v1/public-config").then(setConfig).catch(() => {});
  }, []);

  const limits = config?.limits;
  const batchCap = limits?.guest_max_files ?? 2;

  async function addFiles(files: FileList | File[]) {
    setError("");
    const maxBytes = (limits?.max_upload_mb || 20) * 1024 * 1024;
    const incoming = Array.from(files).slice(0, batchCap);
    const next: Item[] = [];
    for (const file of incoming) {
      const kind = await detectType(file);
      if (!kind) {
        next.push({ file, name: file.name, size: file.size, state: "error", error: "Unsupported format (JPEG, PNG, WebP only)." });
      } else if (file.size > maxBytes) {
        next.push({ file, name: file.name, size: file.size, state: "error", error: `Larger than ${limits?.max_upload_mb} MB.` });
      } else {
        next.push({ file, name: file.name, size: file.size, state: "pending" });
      }
    }
    setItems(next);
  }

  async function protect() {
    const uploadable = items.filter((i) => i.state === "pending");
    if (uploadable.length === 0) return;
    setBusy(true);
    setError("");
    try {
      await ensureSession();
      const form = new FormData();
      for (const it of uploadable) form.append("files", it.file, it.name);
      const res = await api<{ images: Array<{ id: string }> }>("/api/v1/images", {
        method: "POST",
        body: form,
      });
      setItems((prev) => prev.map((i) => (i.state === "pending" ? { ...i, state: "done" } : i)));
      let firstJobId = "";
      for (const img of res.images) {
        const job = await api<{ id: string }>("/api/v1/jobs", {
          method: "POST",
          body: JSON.stringify({ image_id: img.id, profile }),
        });
        if (!firstJobId) firstJobId = job.id;
      }
      router.push(`/app/jobs/${firstJobId}`);
    } catch (err) {
      setError((err as Error).message);
      setItems((prev) => prev.map((i) => (i.state === "uploading" ? { ...i, state: "error" } : i)));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div>
      {limits && (
        <p className="hint" style={{ marginBottom: "var(--s-3)" }}>
          Up to {batchCap} files per upload, {limits.max_upload_mb} MB each, formats:{" "}
          {limits.formats.join(", ")}. Originals are kept private and never overwritten.
        </p>
      )}
      <div
        className={`dropzone${drag ? " drag" : ""}`}
        role="button"
        tabIndex={0}
        aria-label="Upload images"
        onClick={() => inputRef.current?.click()}
        onKeyDown={(e) => {
          if (e.key === "Enter" || e.key === " ") inputRef.current?.click();
        }}
        onDragOver={(e) => {
          e.preventDefault();
          setDrag(true);
        }}
        onDragLeave={() => setDrag(false)}
        onDrop={(e) => {
          e.preventDefault();
          setDrag(false);
          addFiles(e.dataTransfer.files);
        }}
      >
        <h3>Drop images here</h3>
        <p className="meta">or click to choose files</p>
        <input
          ref={inputRef}
          type="file"
          accept="image/jpeg,image/png,image/webp"
          multiple
          hidden
          onChange={(e) => {
            if (e.target.files) addFiles(e.target.files);
            e.target.value = "";
          }}
        />
      </div>

      {items.length > 0 && (
        <div className="upload-list">
          {items.map((it, idx) => (
            <div className="upload-row" key={idx}>
              <span className="name">{it.name}</span>
              <span className="meta tabular">{(it.size / 1024 / 1024).toFixed(1)} MB</span>
              {it.state === "pending" && <span className="badge">ready</span>}
              {it.state === "uploading" && <span className="badge badge-active">uploading</span>}
              {it.state === "done" && <span className="badge badge-ok">uploaded</span>}
              {it.state === "error" && (
                <span className="badge badge-err" title={it.error}>rejected</span>
              )}
            </div>
          ))}
        </div>
      )}

      {error && <div className="form-error" style={{ marginTop: "var(--s-3)" }}>{error}</div>}

      <div className="toolbar">
        <div className="field" style={{ marginBottom: 0 }}>
          <label htmlFor="profile">Protection profile</label>
          <select id="profile" className="input" value={profile} onChange={(e) => setProfile(e.target.value)}>
            {(config?.profiles || [{ name: "balanced", label: "Balanced", description: "" }]).map((p) => (
              <option key={p.name} value={p.name}>{p.label}</option>
            ))}
          </select>
          <span className="hint">
            {config?.profiles.find((p) => p.name === profile)?.description ||
              "Shorter optimization at the reference perturbation bound."}
          </span>
        </div>
        <button className="btn btn-primary btn-protect" onClick={protect} disabled={busy || !items.some((i) => i.state === "pending")}>
          {busy ? "Working…" : "Protect Image"}
        </button>
      </div>
      <p className="hint" style={{ marginTop: "var(--s-3)" }}>
        Typically about 3-5 minutes per image on current hardware. The progress display shows
        the actual optimization, not a timer.
      </p>
    </div>
  );
}
