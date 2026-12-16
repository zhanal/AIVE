import type { Asset, Clip, EditSettings } from "./api.ts";

export type Scene = { clip: Clip; asset: Asset; index: number; startFrame: number; endFrame: number };
export type Timeline = { scenes: Scene[]; frames: number; error: string };
export type PreviewPosition = { clipId: string; offset: number };

/** A stable scene ID keeps the preview on the same content after rearranging. */
export function previewFrame(timeline: Timeline, position: PreviewPosition): number {
  const scene = timeline.scenes.find(item => item.clip.id === position.clipId) ?? timeline.scenes[0];
  return scene ? scene.startFrame + Math.max(0, Math.min(position.offset, scene.endFrame - scene.startFrame - 1)) : 0;
}

export function previewPosition(timeline: Timeline, frame: number): PreviewPosition {
  const scene = sceneAtFrame(timeline.scenes, frame) ?? timeline.scenes[0];
  return { clipId: scene?.clip.id ?? "", offset: scene ? Math.max(0, frame - scene.startFrame) : 0 };
}

/** Mirrors render planning; browser frames reference originals, never an encoded draft. */
export function buildTimeline(settings: EditSettings, assets: Asset[]): Timeline {
  const empty = (error = ""): Timeline => ({ scenes: [], frames: 0, error });
  if (!settings.clips.length) return empty();
  const byId = new Map(assets.map(asset => [asset.id, asset]));
  const selected = settings.clips.map(clip => byId.get(clip.asset_id));
  if (selected.some(asset => !asset || asset.kind === "audio")) return empty("Choose a photo or video for each scene.");
  if (settings.clips.some(clip => !Number.isFinite(clip.duration) || clip.duration < .25 || !Number.isFinite(clip.start) || clip.start < 0)) return empty("Enter valid scene durations and trim starts.");
  const narration = byId.get(settings.narration_asset_id ?? "");
  const narrationDuration = narration?.metadata.audio_duration ?? narration?.metadata.duration;
  let counts: number[];
  if (settings.timing_mode === "scenes") {
    counts = settings.clips.map(clip => Math.ceil(clip.duration * 30 - 1e-8));
    if (settings.clips.some((clip, i) => selected[i]!.kind === "video" && clip.start + counts[i] / 30 > (selected[i]!.metadata.duration ?? 0) + 1/30)) return empty("A scene exceeds its video's available footage.");
    if (!settings.timeline_narration && narrationDuration && narrationDuration > counts.reduce((sum, value) => sum + value, 0) / 30 + .01) return empty("Narration is longer than the scene timeline. Extend scenes or shorten the recording.");
    if (settings.timeline_narration && settings.clips.some((clip, i) => clip.narration_start != null && clip.narration_start + counts[i] / 30 > (narrationDuration ?? 0) + .001)) return empty("A scene points beyond its narration. Rebuild the story from the essay.");
  } else {
    const duration = narrationDuration ?? settings.target_duration;
    const capacities = settings.clips.map((clip, index) => selected[index]!.kind === "image" ? clip.duration : Math.min(clip.duration, (selected[index]!.metadata.duration ?? 0) - clip.start));
    if (capacities.some(value => value < .25)) return empty("A trim starts past the usable end of its video.");
    let available = capacities.reduce((sum, value) => sum + value, 0);
    const images = selected.map((asset, index) => asset!.kind === "image" ? index : -1).filter(index => index >= 0);
    if (available + .01 < duration) {
      if (!images.length) return empty("Add footage or a photo to cover the requested duration.");
      for (const index of images) capacities[index] += (duration - available) / images.length;
      available = capacities.reduce((sum, value) => sum + value, 0);
    }
    const total = Math.ceil(duration * 30);
    if (total < capacities.length) return empty("Too many scenes for this duration.");
    counts = capacities.map(capacity => Math.max(1, Math.floor(capacity / available * total)));
    let sum = counts.reduce((a, b) => a + b, 0);
    while (sum > total) { const largest = counts.indexOf(Math.max(...counts)); counts[largest]--; sum--; }
    const remainder = total - sum;
    for (let i = 0; i < remainder; i++) counts[i % counts.length]++;
  }
  let frames = 0;
  const scenes = settings.clips.map((clip, index) => {
    const startFrame = frames; frames += counts[index];
    return { clip, asset: selected[index]!, index, startFrame, endFrame: frames };
  });
  if (frames < 60 || frames > 54000) return empty("The film must be between 2 seconds and 30 minutes.");
  return { scenes, frames, error: "" };
}

/** Binary search keeps preview scene lookup logarithmic as projects grow. */
export function sceneAtFrame(scenes: Scene[], frame: number): Scene | undefined {
  let low = 0, high = scenes.length - 1;
  while (low <= high) {
    const middle = (low + high) >>> 1, scene = scenes[middle];
    if (frame < scene.startFrame) high = middle - 1;
    else if (frame >= scene.endFrame) low = middle + 1;
    else return scene;
  }
}
