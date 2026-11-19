import { useCallback, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { api } from "../api";

// Structural subset satisfied by both /api/config and /api/public-config.
export interface UploadConfig {
  profiles: Array<{ name: string; label: string; description: string }>;
  limits: { max_upload_mb: number; max_batch_files: number; formats: string[] };
}

interface Item {
  file: File;
  name: string;
  size: number;
  state: "pending" | "uploading" | "done" | "error";
  error?: string;
}

const SIGNATURES: Array<[string, (b: Uint8Array) => boolean]> = [
  ["JPEG", (b) => b[0] === 0xff && b[1] === 0xd8 && b[2] === 0xff],
  ["PNG", (b) => b[0] === 0x89 && b[1] === 0x50 && b[2] === 0x4e && b[3] === 0x47],
  ["WEBP", (b) => b[8] === 0x57 && b[9] === 0x45 && b[10] === 0x42 && b[11] === 0x50],
];

// Honest expectations measured on the current deployment's GPU; larger images take a
// little longer (the perturbation is computed at a fixed working resolution).
const TIME_HINTS: Record<string, string> = {
  balanced: "Typically about 3-5 minutes per image on current hardware.",
  strong: "The reference configuration — about 4x longer than Balanced.",
  research: "Experimental, strongest bound — expect the longest wait.",
};

async function detectType(file: File): Promise<string | null> {
  const head = new Uint8Array(await file.slice(0, 12).arrayBuffer());
  for (const [name, test] of SIGNATURES) {
    if (test(head)) return name;
  }
  return null;
}

export default function UploadBox({ config, maxFiles }: { config: UploadConfig | null; maxFiles?: number }) {
  const [items, setItems] = useState<Item[]>([]);
  const [drag, setDrag] = useState(false);
  const [profile, setProfile] = useState("balanced");
  const inputRef = useRef<HTMLInputElement>(null);
  const navigate = useNavigate();

  const limits = config?.limits;
  // Guests upload fewer files per batch than account holders; the caller knows which applies.
  const effectiveBatch = maxFiles ?? limits?.max_batch_files ?? 8;

  const addFiles = useCallback(
    async (files: FileList | File[]) => {
      const maxBytes = (limits?.max_upload_mb || 20) * 1024 * 1024;
      const maxBatch = effectiveBatch;
      const incoming = Array.from(files).slice(0, maxBatch);
      const next: Item[] = [];
      for (const file of incoming) {
        const kind = await detectType(file);
        if (!kind) {
          next.push({ file, name: file.name, size: file.size, state: "error", error: "Unsupported file (JPEG, PNG, or WebP only)." });
        } else if (file.size > maxBytes) {
          next.push({ file, name: file.name, size: file.size, state: "error", error: `Larger than ${limits?.max_upload_mb} MB limit.` });
        } else {
          next.push({ file, name: file.name, size: file.size, state: "pending" });
        }
      }
      setItems(next);
    },
    [limits, effectiveBatch]
  );

  async function start() {
    const uploadable = items.filter((i) => i.state === "pending");
    if (uploadable.length === 0) return;
    const form = new FormData();
    for (const it of uploadable) form.append("files", it.file, it.name);
    setItems((prev) => prev.map((i) => (i.state === "pending" ? { ...i, state: "uploading" } : i)));
    try {
      const res = await api.post<{ images: Array<{ id: string }> }>("/api/images", form);
      setItems((prev) => prev.map((i) => (i.state === "uploading" ? { ...i, state: "done" } : i)));
      // Create one job per uploaded image with the selected profile.
      for (const img of res.images) {
        await api.post<{ id: string }>("/api/jobs", { image_id: img.id, profile });
      }
      if (res.images[0]) navigate(`/app/images/${res.images[0].id}`);
    } catch (err) {
      const message = (err as Error).message;
      setItems((prev) => prev.map((i) => (i.state === "uploading" ? { ...i, state: "error", error: message } : i)));
    }
  }

  return (
    <div>
      {limits && (
        <p className="meta" style={{ marginBottom: "var(--s-3)" }}>
          Up to {effectiveBatch} files per upload, {limits.max_upload_mb} MB each, formats:{" "}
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
                <span className="badge badge-err" title={it.error}>
                  rejected
                </span>
              )}
            </div>
          ))}
        </div>
      )}

      <div className="toolbar" style={{ marginTop: "var(--s-4)" }}>
        <div className="field" style={{ marginBottom: 0 }}>
          <label htmlFor="profile">Protection profile</label>
          <select id="profile" className="input" value={profile} onChange={(e) => setProfile(e.target.value)} disabled={!!config && !config.profiles.length}>
            {(config?.profiles || []).map((p) => (
              <option key={p.name} value={p.name}>
                {p.label}
              </option>
            ))}
            {!config && <option value="balanced">Balanced</option>}
          </select>
          {config && (
            <span className="hint">
              {config.profiles.find((p) => p.name === profile)?.description}
            </span>
          )}
          <span className="hint">{TIME_HINTS[profile] || ""}</span>
        </div>
        <span style={{ flex: 1 }} />
        <button className="btn btn-primary btn-protect" onClick={start} disabled={!items.some((i) => i.state === "pending")}>
          Protect Image
        </button>
      </div>
    </div>
  );
}
