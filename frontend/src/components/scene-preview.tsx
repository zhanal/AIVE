"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { Asset, EditSettings, assetUrl, formatTime } from "@/lib/api";
import { buildTimeline, sceneAtFrame, previewFrame, previewPosition } from "@/lib/timeline";
import { createPreviewMediaController } from "@/lib/preview-media";

export function ScenePreview({ settings, assets, initialSceneId, onSceneChange }: {
  settings: EditSettings; assets: Asset[]; initialSceneId: string; onSceneChange: (id: string) => void;
}) {
  const timeline = useMemo(() => buildTimeline(settings, assets), [settings, assets]);
  const [position, setPosition] = useState({ clipId: initialSceneId, offset: 0 });
  const [playbackSettings, setPlaybackSettings] = useState<EditSettings | null>(null);
  const playing = playbackSettings === settings;
  const [audioError, setAudioError] = useState("");
  const frameRef = useRef(0);
  const videoRef = useRef<HTMLVideoElement>(null);
  const narrationRef = useRef<HTMLAudioElement>(null);
  const musicRef = useRef<HTMLAudioElement>(null);
  const [media] = useState(() => createPreviewMediaController(message => { setAudioError(message); setPlaybackSettings(null); }));
  const safeFrame = previewFrame(timeline, position);
  const scene = sceneAtFrame(timeline.scenes, safeFrame);
  const time = safeFrame / 30;
  const byId = useMemo(() => new Map(assets.map(asset => [asset.id, asset])), [assets]);
  const narration = byId.get(settings.narration_asset_id ?? "");
  const music = byId.get(settings.music_asset_id ?? "");
  const cues = settings.timeline_narration ? scene?.clip.local_captions ?? [] : settings.captions.length ? settings.captions : narration?.metadata.captions ?? [];
  const captionTime = settings.timeline_narration ? time - (scene?.startFrame ?? 0) / 30 : time;
  const caption = settings.subtitles ? cues.filter(cue => cue.start <= captionTime && cue.end > captionTime).map(cue => cue.text).join("\n") : "";

  useEffect(() => { frameRef.current = safeFrame; }, [safeFrame]);
  const activeSceneId = scene?.clip.id ?? "";
  useEffect(() => { onSceneChange(activeSceneId); }, [activeSceneId, onSceneChange]);
  useEffect(() => () => media.stop(), [media, settings]);
  useEffect(() => {
    if (!playing) return;
    const started = performance.now(), first = frameRef.current;
    let request = 0;
    const tick = (now: number) => {
      const next = first + Math.floor((now - started) * 30 / 1000);
      if (next >= timeline.frames) { setPosition(previewPosition(timeline, Math.max(0, timeline.frames - 1))); setPlaybackSettings(null); return; }
      setPosition(previewPosition(timeline, next)); request = requestAnimationFrame(tick);
    };
    request = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(request);
  }, [playing, timeline]);

  useEffect(() => {
    media.sync("video", videoRef.current, (scene?.clip.start ?? 0) + (safeFrame - (scene?.startFrame ?? 0)) / 30, playing && !!scene, 0);
    const narrationTime = settings.timeline_narration ? (scene?.clip.narration_start ?? 0) + time - (scene?.startFrame ?? 0) / 30 : time;
    media.sync("narration", narrationRef.current, narrationTime, playing && (!settings.timeline_narration || scene?.clip.narration_start != null), settings.narration_volume);
    const offset = settings.music_offset ?? 0;
    const fade = Math.min(1, Math.max(0, timeline.frames / 30 - time));
    media.sync("music", musicRef.current, time - offset, playing && time >= offset, settings.music_volume * fade, true);
  }, [media, safeFrame, playing, scene, time, timeline.frames, settings.narration_volume, settings.music_volume, settings.music_offset, settings.timeline_narration]);

  const progress = scene ? (safeFrame - scene.startFrame) / Math.max(1, scene.endFrame - scene.startFrame - 1) : 0;
  const scale = scene?.clip.effect === "zoom_in" ? 1 + progress * .15 : scene?.clip.effect === "zoom_out" ? 1.15 - progress * .15 : 1;
  return <section className="panel draft-preview" aria-label="Draft scene preview">
    <div className="section-heading"><h2>Preview</h2><span className="pill">Live draft</span></div>
    {timeline.error ? <p role="status" className="notice">{timeline.error}</p> : !scene ? <p className="muted">Add a photo or video to preview your scenes.</p> : <>
      <div className={`scene-screen ${settings.aspect_ratio === "9:16" ? "portrait" : ""}`} style={{ aspectRatio: settings.aspect_ratio.replace(":", "/") }}>
        <div className="scene-picture" style={{ transform: `scale(${scale})` }}>
          {scene.asset.kind === "image" ? <img src={assetUrl(scene.asset.id)} alt={scene.asset.name} style={{ objectFit: settings.fit === "crop" ? "cover" : "contain" }} />
            : <video key={scene.clip.id + scene.asset.id} ref={videoRef} src={assetUrl(scene.asset.id)} muted playsInline preload="auto" style={{ objectFit: settings.fit === "crop" ? "cover" : "contain" }} onLoadedMetadata={event => { event.currentTarget.currentTime = scene.clip.start + (safeFrame - scene.startFrame) / 30; }} />}
        </div>
        {caption && <div className={`scene-caption ${settings.subtitle_style === "cinematic" ? "cinematic" : ""}`}>{caption}</div>}
      </div>
      <div className="button-row"><button type="button" className="button" onClick={() => { setAudioError(""); if (!playing && safeFrame >= timeline.frames - 1) { setPosition(previewPosition(timeline, 0)); frameRef.current = 0; } setPlaybackSettings(playing ? null : settings); }}>{playing ? "Pause draft" : "Play draft"}</button><span className="muted">{formatTime(time)} / {formatTime(timeline.frames / 30)} · Scene {scene.index + 1} of {timeline.scenes.length}</span></div>
      <label>Preview position<input aria-label="Preview position" type="range" min={0} max={Math.max(0, timeline.frames - 1)} step={1} value={safeFrame} onChange={event => { setPlaybackSettings(null); setPosition(previewPosition(timeline, Number(event.target.value))); }} /></label>
      <small>Select a scene to preview it. Check the export for final subtitle layout and sound.</small>
      {scene.asset.metadata.commons && <small>Image: <a href={scene.asset.metadata.commons.page_url} target="_blank" rel="noreferrer">{scene.asset.metadata.commons.title}</a> · {scene.asset.metadata.commons.artist} · {scene.asset.metadata.commons.license}</small>}
    </>}
    {audioError && <p role="status" className="notice">{audioError}</p>}
    {narration && <audio ref={narrationRef} src={assetUrl(narration.id)} preload="metadata" />}
    {music && <audio ref={musicRef} src={assetUrl(music.id)} preload="metadata" loop />}
  </section>;
}
