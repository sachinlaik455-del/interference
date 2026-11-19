const BASE = "";

export class ApiError extends Error {
  code: string;
  status: number;
  constructor(status: number, code: string, message: string) {
    super(message);
    this.status = status;
    this.code = code;
  }
}

async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const headers: Record<string, string> = {
    "X-Requested-With": "XMLHttpRequest",
    ...((options.headers as Record<string, string>) || {}),
  };
  const res = await fetch(BASE + path, { ...options, headers, credentials: "same-origin" });
  if (res.status === 204) return undefined as T;
  let body: { error?: { code?: string; message?: string } } & Record<string, unknown> = {};
  try {
    body = await res.json();
  } catch {
    /* non-JSON error */
  }
  if (!res.ok) {
    const err = body?.error || {};
    throw new ApiError(res.status, err.code || "error", err.message || `Request failed (${res.status})`);
  }
  return body as T;
}

export const api = {
  get: <T>(path: string) => request<T>(path),
  post: <T>(path: string, body?: unknown) =>
    request<T>(path, {
      method: "POST",
      headers: body instanceof FormData ? {} : { "Content-Type": "application/json" },
      body: body instanceof FormData ? body : JSON.stringify(body || {}),
    }),
  put: <T>(path: string, body?: unknown) =>
    request<T>(path, { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body || {}) }),
  del: <T>(path: string, body?: unknown) =>
    request<T>(path, { method: "DELETE", headers: { "Content-Type": "application/json" }, body: body ? JSON.stringify(body) : undefined }),
};

export function contentUrl(imageId: string): string {
  return `/api/images/${imageId}/content`;
}

export interface ImageSummary {
  id: string;
  display_name: string;
  width: number;
  height: number;
  format: string;
  size_bytes: number;
  sha256?: string;
  created_at: string;
}

export interface Job {
  id: string;
  status: "queued" | "validating" | "processing" | "evaluating" | "completed" | "failed" | "cancelling" | "cancelled";
  stage: string;
  progress: number;
  queue_position?: number;
  profile: string;
  method: string;
  seed: number | null;
  algorithm_version: string | null;
  model_id: string | null;
  error_code: string | null;
  error_message: string | null;
  created_at: string;
  started_at: string | null;
  finished_at: string | null;
  image?: Partial<ImageSummary>;
  output?: Partial<ImageSummary> | null;
  metrics?: Record<string, unknown>;
}

export interface QualityMetrics {
  psnr: number | null;
  ssim: number;
  lpips: number | null;
  max_delta_8bit: number;
  mean_delta_8bit: number;
  changed_pixel_ratio: number;
  output_format: string;
  output_size_bytes: number;
  original_sha256: string;
  output_sha256: string;
  attack_stats: {
    attack_resolution: [number, number];
    iterations: number;
    final_loss: number;
    elapsed_seconds: number;
  };
}

export interface ProfilesConfig {
  profiles: Array<{
    name: string;
    label: string;
    description: string;
    method: string;
    eps: number;
    iters: number;
    max_delta_8bit: number;
  }>;
  methods: Record<string, { available: boolean; description: string }>;
  limits: { max_upload_mb: number; max_pixels: number; max_batch_files: number; monthly_jobs: number; formats: string[] };
  retention_days: number;
}

export interface PublicConfig {
  product: string;
  profiles: ProfilesConfig["profiles"];
  limits: {
    max_upload_mb: number;
    max_pixels: number;
    max_batch_files: number;
    guest_max_files: number;
    formats: string[];
  };
  guest: { retention_hours: number; uploads_per_day: number };
  account_retention_days: number;
}

export interface Stats {
  images: number;
  storage_bytes: number;
  storage_quota_bytes: number;
  jobs_total: number;
  jobs_by_status: Record<string, number>;
  jobs_this_month: number;
  monthly_quota: number;
  plan: string;
}
