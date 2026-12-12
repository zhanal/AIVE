export const API = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://127.0.0.1:8000";

export type Caption = { start: number; end: number; text: string };
export const MAX_SCENES = 200;
export const MAX_FILM_SECONDS = 1800;
export type Clip = { id: string; asset_id: string; start: number; duration: number;
  effect: "none" | "zoom_in" | "zoom_out"; revision: number;
  narration_start?: number | null; narration_text?: string; local_captions?: Caption[];
  image_query?: string; source_mode?: "manual" | "automatic" };
export type Publishing = {
  title: string; description: string; privacy: "private" | "unlisted" | "public";
  thumbnail_asset_id: string | null; made_for_kids: boolean; synthetic_media: boolean;
};
export type EditSettings = {
  aspect_ratio: "9:16" | "16:9"; fit: "crop" | "contain"; target_duration: number;
  timing_mode: "fit" | "scenes"; music_offset: number;
  clips: Clip[]; narration_asset_id: string | null; music_asset_id: string | null;
  narration_volume: number; music_volume: number; subtitles: boolean;
  timeline_narration?: boolean; subtitle_style?: "classic" | "cinematic";
  captions: Caption[]; captions_audio_id: string | null; publishing: Publishing;
};
export type Project = {
  id: string; name: string; topic: string; script: string; language: string;
  version: number; settings: EditSettings; created_at: number; updated_at: number;
};
export type Asset = {
  id: string; name: string; kind: "video" | "image" | "audio"; size: number;
  metadata: { duration?: number; audio_duration?: number; width?: number; height?: number; has_audio?: boolean; captions?: Caption[]; animated?: boolean; frame_count?: number;
    commons?: { title: string; artist: string; license: string; page_url: string }; segmented_narration?: boolean };
};
export type Command = {
  kind: "script" | "narration" | "transcription" | "render" | "publish" | "build_story" | "prompt_edit" | "prompt_plan" | "ambient";
  prompt_provider?: "local" | "openai"; plan_job_id?: string;
  prompt?: string; voice_provider?: "local" | "elevenlabs"; include_music?: boolean;
  asset_id?: string; voice_id?: string; export_job_id?: string;
} & Partial<Publishing>;
export type Job = {
  id: string; kind: Command["kind"]; status: "queued" | "running" | "completed" | "failed" | "cancelled";
  progress: number; phase: string; error: string | null; cancel_requested: boolean;
  created_at: number; payload: { command: Command; project: Project };
  result: { duration?: number; width?: number; height?: number; asset_id?: string;
    commands?: string[]; provider?: "local" | "openai"; project_version?: number; scene_count_before?: number; scene_count_after?: number;
    settings?: EditSettings; previous_settings?: EditSettings; message?: string; credits_path?: string;
    narration?: string; title?: string; captions?: Caption[]; applied_to_project?: boolean;
    video_id?: string; url?: string; warning?: string; privacy?: string; cached?: boolean;
    cache?: { visual_rendered: number; visual_reused: number; captions_rendered: number; captions_reused: number; audio_rendered: number; audio_reused: number };
    cache_storage?: { bytes: number; budget_bytes: number; over_budget: boolean }; video_stream_copy?: boolean; export_reused?: boolean };
};
export type Detail = { project: Project; assets: Asset[]; jobs: Job[] };
export type SystemStatus = {
  worker_online: boolean; media_tools_ready: boolean; openai_configured: boolean;
  elevenlabs_configured: boolean; default_voice_id: string; max_upload_bytes: number;
  youtube: { configured: boolean; connected: boolean; channel_id?: string; channel_title?: string };
};

export async function api<T>(path: string, options: RequestInit = {}): Promise<T> {
  const headers = new Headers(options.headers);
  if (options.method && options.method !== "GET") headers.set("X-Editor-Request", "1");
  if (typeof options.body === "string") headers.set("Content-Type", "application/json");
  let response: Response;
  try {
    response = await fetch(API + path, { ...options, headers, cache: "no-store",
      signal: options.signal ?? AbortSignal.timeout(options.body instanceof FormData ? 120_000 : 15_000) });
  } catch {
    throw new Error("The API could not be reached. Check that the backend is running; refresh the job list before repeating an action.");
  }
  const body = await response.json().catch(() => ({}));
  if (!response.ok) {
    const detail = body.detail;
    const message = typeof detail === "string" ? detail : Array.isArray(detail)
      ? detail.map((item: { loc?: string[]; msg?: string }) => `${item.loc?.slice(1).join(".")}: ${item.msg}`).join("; ")
      : `Request failed (HTTP ${response.status}).`;
    throw new Error(message);
  }
  return body as T;
}

export function assetUrl(id: string) { return `${API}/api/assets/${id}/content`; }
export function videoUrl(id: string) { return `${API}/api/jobs/${id}/video`; }
export function formatTime(seconds = 0) {
  return `${Math.floor(seconds / 60)}:${String(Math.floor(seconds % 60)).padStart(2, "0")}`;
}
export const activeJob = (job: Job) => job.status === "queued" || job.status === "running";
