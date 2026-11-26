"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { Asset, EditSettings, assetUrl, formatTime } from "@/lib/api";
import { buildTimeline, sceneAtFrame } from "@/lib/timeline";

export function ScenePreview({ settings, assets }: { settings: EditSettings; assets: Asset[] }) {
  const timeline = useMemo(() => buildTimeline(settings, assets), [settings, assets]);
  const [frame, setFrame] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [audioError, setAudioError] = useState("");
  const frameRef = useRef(0);
  const videoRef = useRef<HTMLVideoElement>(null);
  const narrationRef = useRef<HTMLAudioElement>(null);
  const musicRef = useRef<HTMLAudioElement>(null);
  const safeFrame = Math.min(frame, Math.max(0, timeline.frames - 1));
  const scene = sceneAtFrame(timeline.scenes, safeFrame);
  const time = safeFrame / 30;
  const byId = useMemo(() => new Map(assets.map(asset => [asset.id, asset])), [assets]);
  const narration = byId.get(settings.narration_asset_id ?? "");
  const music = byId.get(settings.music_asset_id ?? "");
  const cues = settings.captions.length ? settings.captions : narration?.metadata.captions ?? [];
  const caption = settings.subtitles ? cues.filter(cue => cue.start <= time && cue.end > time).map(cue => cue.text).join("\n") : "";

  useEffect(() => { setPlaying(false); }, [settings]);
  useEffect(() => { frameRef.current = safeFrame; }, [safeFrame]);
  useEffect(() => {
    if (!playing) return;
    const started = performance.now(), first = frameRef.current;
    let request = 0;
    const tick = (now: number) => {
      const next = first + Math.floor((now - started) * 30 / 1000);
      if (next >= timeline.frames) { setFrame(Math.max(0, timeline.frames - 1)); setPlaying(false); return; }
      setFrame(next); request = requestAnimationFrame(tick);
    };
    request = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(request);
  }, [playing, timeline.frames]);

  useEffect(() => {
    const sync = (element: HTMLMediaElement | null, wanted: number, active: boolean, volume: number, loop = false) => {
      if (!element) return;
      element.volume = Math.min(1, volume);
      if (loop && Number.isFinite(element.duration) && element.duration > 0) wanted %= element.duration;
      if (Number.isFinite(element.duration) && wanted >= element.duration) active = false;
      if (element.readyState > 0 && Math.abs(element.currentTime - Math.max(0, wanted)) > .12) element.currentTime = Math.max(0, wanted);
      if (playing && active) {
        if (element.paused) void element.play().catch(() => setAudioError("Preview playback was blocked. Press Pause and Play, or review the exported video."));
      } else element.pause();
    };
    sync(videoRef.current, (scene?.clip.start ?? 0) + (safeFrame - (scene?.startFrame ?? 0)) / 30, !!scene, 0);
    sync(narrationRef.current, time, true, settings.narration_volume);
    const offset = settings.music_offset ?? 0;
    const fade = Math.min(1, Math.max(0, timeline.frames / 30 - time));
    sync(musicRef.current, time - offset, time >= offset, settings.music_volume * fade, true);
  }, [safeFrame, playing, scene, time, timeline.frames, settings.narration_volume, settings.music_volume, settings.music_offset]);

  const progress = scene ? (safeFrame - scene.startFrame) / Math.max(1, scene.endFrame - scene.startFrame - 1) : 0;
  const scale = scene?.clip.effect === "zoom_in" ? 1 + progress * .15 : scene?.clip.effect === "zoom_out" ? 1.15 - progress * .15 : 1;
  return <section className="panel draft-preview" aria-label="Draft scene preview">
    <div className="section-heading"><div><p className="eyebrow">DRAFT PREVIEW</p><h2>Watch your story take shape</h2></div><span className="pill">No render required</span></div>
    {timeline.error ? <p role="status" className="notice">{timeline.error}</p> : !scene ? <p className="muted">Add a photo or video to preview your scenes.</p> : <>
      <div className={`scene-screen ${settings.aspect_ratio === "9:16" ? "portrait" : ""}`} style={{ aspectRatio: settings.aspect_ratio.replace(":", "/") }}>
        <div className="scene-picture" style={{ transform: `scale(${scale})` }}>
          {scene.asset.kind === "image" ? <img src={assetUrl(scene.asset.id)} alt={scene.asset.name} style={{ objectFit: settings.fit === "crop" ? "cover" : "contain" }} />
            : <video key={scene.clip.id + scene.asset.id} ref={videoRef} src={assetUrl(scene.asset.id)} muted playsInline preload="auto" style={{ objectFit: settings.fit === "crop" ? "cover" : "contain" }} onLoadedMetadata={event => { event.currentTarget.currentTime = scene.clip.start + (safeFrame - scene.startFrame) / 30; }} />}
        </div>
        {caption && <div className="scene-caption">{caption}</div>}
      </div>
      <div className="button-row"><button type="button" className="button" onClick={() => { setAudioError(""); if (!playing && safeFrame >= timeline.frames - 1) { setFrame(0); frameRef.current = 0; } setPlaying(!playing); }}>{playing ? "Pause draft" : "Play draft"}</button><span className="muted">{formatTime(time)} / {formatTime(timeline.frames / 30)} · Scene {scene.index + 1} of {timeline.scenes.length}</span></div>
      <label>Preview position<input aria-label="Preview position" type="range" min={0} max={Math.max(0, timeline.frames - 1)} step={1} value={safeFrame} onChange={event => { setPlaying(false); setFrame(Number(event.target.value)); }} /></label>
      <p className="muted">Changes appear from your source files immediately. Review the final export for exact subtitle layout and audio balance.</p>
    </>}
    {audioError && <p role="status" className="notice">{audioError}</p>}
    {narration && <audio ref={narrationRef} src={assetUrl(narration.id)} preload="metadata" />}
    {music && <audio ref={musicRef} src={assetUrl(music.id)} preload="metadata" loop />}
  </section>;
}
