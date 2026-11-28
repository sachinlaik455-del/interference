"use client";

const TOKEN_KEY = "imagecard_token";

export interface Session {
  access_token: string;
  is_guest: boolean;
}

export function getToken(): string | null {
  if (typeof window === "undefined") return null;
  return window.localStorage.getItem(TOKEN_KEY);
}

function saveToken(s: Session) {
  window.localStorage.setItem(TOKEN_KEY, s.access_token);
}

export async function ensureSession(): Promise<string | null> {
  const existing = getToken();
  if (existing) return existing;
  const res = await fetch("/api/v1/auth/guest", { method: "POST" });
  if (!res.ok) return null;
  const data = (await res.json()) as Session;
  saveToken(data);
  return data.access_token;
}

export async function api<T>(path: string, options: RequestInit = {}): Promise<T> {
  const token = await ensureSession();
  const res = await fetch(path, {
    ...options,
    headers: {
      ...(options.body && !(options.body instanceof FormData)
        ? { "Content-Type": "application/json" }
        : {}),
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
      ...(options.headers || {}),
    },
  });
  if (!res.ok) {
    let code = "error";
    let message = `Request failed (${res.status})`;
    try {
      const body = (await res.json()) as { error?: { code?: string; message?: string } };
      code = body.error?.code || code;
      message = body.error?.message || message;
    } catch {
      /* non-JSON */
    }
    throw new Error(message);
  }
  return (await res.json()) as T;
}

export interface ImageSummary {
  id: string;
  display_name: string;
  width: number;
  height: number;
  format: string;
  size_bytes: number;
}

export interface Job {
  id: string;
  status: string;
  created_at: string;
  stage: string;
  progress: number;
  queue_position?: number;
  profile: string;
  error_message?: string | null;
  image?: Partial<ImageSummary>;
  output?: Partial<ImageSummary> | null;
  metrics?: {
    psnr: number;
    ssim: number;
    lpips?: number;
    max_delta_8bit: number;
    mean_delta_8bit: number;
    output_size_bytes: number;
  };
}

export interface PublicConfig {
  profiles: Array<{ name: string; label: string; description: string }>;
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

export async function getDownloadUrl(imageId: string): Promise<string> {
  const res = await api<{ url: string }>(`/api/v1/images/${imageId}/download-url`);
  return res.url;
}

export async function contentUrl(imageId: string): Promise<string> {
  return getDownloadUrl(imageId);
}
