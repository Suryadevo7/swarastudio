/** Typed client for the SwaraStudio backend. */

export interface Song {
  id: string;
  title: string;
  filename: string;
  duration: number;
  created_at: string;
  audio_url: string;
  peaks_url: string;
}

export type JobStatus = "queued" | "running" | "done" | "failed";

export interface Job<R = Record<string, unknown>> {
  id: string;
  kind: string;
  song_id: string | null;
  params: Record<string, unknown>;
  status: JobStatus;
  progress: number;
  message: string;
  result: R | null;
  error_code: string | null;
  error_message: string | null;
}

export interface ModelInfo {
  name: string;
  label: string;
  purpose: string;
  size_mb: number;
  downloaded: boolean;
}

export interface SystemInfo {
  version: string;
  device: string;
  tools: Record<string, boolean>;
  fake_models: boolean;
  lan_urls: string[];
  models_ready: boolean;
}

export class ApiError extends Error {
  constructor(
    public code: string,
    message: string,
    public status: number,
  ) {
    super(message);
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response;
  try {
    res = await fetch(path, init);
  } catch {
    throw new ApiError("offline", "Can't reach SwaraStudio. Is the laptop on and the app running?", 0);
  }
  if (!res.ok) {
    let body: { error?: string; message?: string; detail?: unknown } = {};
    try {
      body = await res.json();
    } catch {
      /* not JSON */
    }
    throw new ApiError(body.error ?? "http", body.message ?? `Request failed (${res.status})`, res.status);
  }
  return (await res.json()) as T;
}

export const get = <T>(path: string) => request<T>(path);
export const post = <T>(path: string, body?: unknown) =>
  request<T>(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
export const put = <T>(path: string, body: unknown) =>
  request<T>(path, { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
export const patch = <T>(path: string, body: unknown) =>
  request<T>(path, { method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
export const del = <T>(path: string) => request<T>(path, { method: "DELETE" });

/** Upload with progress (fetch has no upload progress, so use XHR). */
export function uploadSong(file: File, onProgress: (pct: number) => void): Promise<Song> {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open("POST", "/api/songs");
    xhr.upload.onprogress = (e) => e.lengthComputable && onProgress((100 * e.loaded) / e.total);
    xhr.onload = () => {
      let body: { error?: string; message?: string } & Partial<Song> = {};
      try {
        body = JSON.parse(xhr.responseText);
      } catch {
        /* ignore */
      }
      if (xhr.status >= 200 && xhr.status < 300) resolve(body as Song);
      else reject(new ApiError(body.error ?? "http", body.message ?? "Upload failed", xhr.status));
    };
    xhr.onerror = () => reject(new ApiError("offline", "Upload failed: lost connection to SwaraStudio.", 0));
    const form = new FormData();
    form.append("file", file);
    xhr.send(form);
  });
}

export const fileUrl = (songId: string, rel: string, download = false) =>
  `/api/songs/${songId}/files/${rel.split("/").map(encodeURIComponent).join("/")}${download ? "?download=true" : ""}`;

export function formatTime(sec: number): string {
  if (!Number.isFinite(sec)) return "0:00";
  const m = Math.floor(sec / 60);
  const s = Math.floor(sec % 60);
  return `${m}:${s.toString().padStart(2, "0")}`;
}
