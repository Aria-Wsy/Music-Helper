const configuredApiBase = process.env.NEXT_PUBLIC_API_BASE?.replace(/\/$/, "");

export function getApiBase(): string {
  if (configuredApiBase) return configuredApiBase;
  if (typeof window !== "undefined") {
    const hostname = window.location.hostname === "0.0.0.0" ? "127.0.0.1" : window.location.hostname;
    return `${window.location.protocol}//${hostname}:8000`;
  }
  return "http://127.0.0.1:8000";
}

export const API_BASE = getApiBase();

export type Project = {
  id: string;
  title: string;
  brief: string;
  target_duration_sec: number | null;
  status: string;
  created_at: string;
  updated_at: string;
};

export type Asset = {
  id: string;
  kind: string;
  filename: string;
  duration_seconds: number | null;
  metadata_json: Record<string, unknown>;
};

export type ProviderHealth = {
  provider: string;
  configured: boolean;
  role: string;
  recommendation: string;
};

export type CuePoint = {
  timestamp_ms: number;
  label: string;
  weight: number;
};

export async function apiGet<T>(path: string): Promise<T> {
  const response = await safeFetch(`${getApiBase()}${path}`, { cache: "no-store" });
  if (!response.ok) {
    throw new Error(await response.text());
  }
  return response.json() as Promise<T>;
}

export async function apiPost<T>(path: string, body: unknown): Promise<T> {
  const response = await safeFetch(`${getApiBase()}${path}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body)
  });
  if (!response.ok) {
    throw new Error(await response.text());
  }
  return response.json() as Promise<T>;
}

export async function uploadAsset(projectId: string, kind: string, file: File): Promise<Asset> {
  const form = new FormData();
  form.append("kind", kind);
  form.append("file", file);
  const response = await safeFetch(`${getApiBase()}/projects/${projectId}/assets`, {
    method: "POST",
    body: form
  });
  if (!response.ok) {
    throw new Error(await response.text());
  }
  return response.json() as Promise<Asset>;
}

export async function refreshMusicPlan(projectId: string, musicPlanId: string): Promise<Record<string, unknown>> {
  return apiPost<Record<string, unknown>>(`/projects/${projectId}/music-plans/${musicPlanId}/refresh`, {});
}

export type ReferenceTuneResult = {
  run_id: string;
  reference_filename: string;
  source_filename: string;
  tuned_wav_url: string;
  tuned_m4a_url: string;
  output_duration_seconds: number;
  tempo_factor: number;
  pitch_shift_semitones: number;
  pitch_factor: number;
  metrics: Record<string, unknown>;
  notes: string[];
};

export type AutoTuneResult = {
  run_id: string;
  source_filename: string;
  tuned_wav_url: string;
  tuned_m4a_url: string;
  output_duration_seconds: number;
  key: string;
  scale: string;
  style: string;
  strength: number;
  metrics: Record<string, unknown>;
  notes: string[];
};

export async function tuneReferenceAudio(
  reference: File,
  source: File,
  pitchShiftSemitones?: number | null
): Promise<ReferenceTuneResult> {
  const form = new FormData();
  form.append("reference", reference);
  form.append("source", source);
  if (typeof pitchShiftSemitones === "number" && Number.isFinite(pitchShiftSemitones)) {
    form.append("pitch_shift_semitones", String(pitchShiftSemitones));
  }
  const response = await safeFetch(`${getApiBase()}/tuning/reference`, {
    method: "POST",
    body: form
  });
  if (!response.ok) {
    throw new Error(await response.text());
  }
  return response.json() as Promise<ReferenceTuneResult>;
}

export async function autoTuneAudio(
  source: File,
  key: string,
  scale: string,
  style: string,
  strength?: number | null
): Promise<AutoTuneResult> {
  const form = new FormData();
  form.append("source", source);
  form.append("key", key);
  form.append("scale", scale);
  form.append("style", style);
  if (typeof strength === "number" && Number.isFinite(strength)) {
    form.append("strength", String(strength));
  }
  const response = await safeFetch(`${getApiBase()}/tuning/autotune`, {
    method: "POST",
    body: form
  });
  if (!response.ok) {
    throw new Error(await response.text());
  }
  return response.json() as Promise<AutoTuneResult>;
}

async function safeFetch(input: RequestInfo | URL, init?: RequestInit): Promise<Response> {
  try {
    return await fetch(input, init);
  } catch (error) {
    const message = error instanceof Error ? error.message : String(error);
    if (message === "Load failed" || message.includes("Failed to fetch")) {
      throw new Error(`无法连接后端 API：${getApiBase()}。请确认后端正在运行，并刷新当前页面。`);
    }
    throw error;
  }
}
