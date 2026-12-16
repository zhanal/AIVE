"use client";

import { useMemo, useRef, useState } from "react";
import { Asset, Clip, EditSettings, MAX_SCENES, MAX_FILM_SECONDS, assetUrl, formatTime } from "@/lib/api";
import { moveClip } from "@/lib/sequence";

export function MediaEditor({ assets, settings, update, upload, uploading, selectedSceneId, selectScene }: {
  assets: Asset[]; settings: EditSettings; update: (value: Partial<EditSettings>) => void;
  upload: (files: File[]) => Promise<void>; uploading: string;
  selectedSceneId: string; selectScene: (id: string) => void;
}) {
  const assetById = useMemo(() => new Map(assets.map(asset => [asset.id, asset])), [assets]);
  const [draggedId, setDraggedId] = useState<string | null>(null);
  const [dropTargetId, setDropTargetId] = useState<string | null>(null);
  const [announcement, setAnnouncement] = useState("");
  const dragSource = useRef<string | null>(null);
  const [expandedId, setExpandedId] = useState<string | null>(null);

  function add(asset: Asset) {
    if (settings.clips.length >= MAX_SCENES) return;
    update({ clips: [...settings.clips, { id: crypto.randomUUID(), asset_id: asset.id, start: 0,
      duration: Math.min(5, asset.metadata.duration ?? 5), effect: "none", revision: 1 }] });
    setAnnouncement(`Added ${asset.name} at position ${settings.clips.length + 1}.`);
  }
  function change(id: string, value: Partial<Pick<Clip, "start" | "duration" | "asset_id" | "effect">>) {
    selectScene(id);
    update({ clips: settings.clips.map(clip => clip.id === id ? { ...clip, ...value, ...(value.asset_id ? { source_mode: "manual" as const } : {}) } : clip) });
  }
  function move(id: string, position: number) {
    const clips = moveClip(settings.clips, id, position);
    if (clips === settings.clips) return;
    selectScene(id);
    update({ clips });
    const node = clips[position];
    setAnnouncement(`Moved ${assetById.get(node.asset_id)?.name ?? "clip"} to position ${position + 1} of ${clips.length}.`);
  }
  function finishDrag() {
    dragSource.current = null;
    setDraggedId(null);
    setDropTargetId(null);
  }
  return <div className="stack">

    <section className="panel">
      <div className="section-heading"><h2>Scenes</h2><span className="pill">{settings.clips.length} / {MAX_SCENES}</span></div>
      <p className="muted">Select a scene to preview it. Drag the grip or use the arrows to reorder.</p>
      <details className="sequence-help"><summary>Keyboard shortcuts and timing</summary><p id="sequence-help">With a grip focused, use Alt + ↑ / ↓, Home, or End. You can also enter a position and press Enter. Start trims video footage. Independent scene durations leave neighbouring scenes unchanged.</p></details>
      <p className="sr-only" role="status" aria-live="polite" aria-atomic="true">{announcement}</p>
      {!settings.clips.length && <div className="empty small-empty">Add a video or photo from your library to start your sequence.</div>}
      <ol className="sequence" aria-label="Clip sequence">{settings.clips.map((clip, index) => {
        const asset = assetById.get(clip.asset_id);
        return <li className={`clip${selectedSceneId === clip.id ? " is-selected" : ""}${draggedId === clip.id ? " is-dragging" : ""}${dropTargetId === clip.id ? " is-drop-target" : ""}`} key={clip.id} data-clip-id={clip.id}
          onDragOver={event => {
            if (!dragSource.current || dragSource.current === clip.id || event.currentTarget.closest("fieldset")?.disabled) return;
            event.preventDefault(); event.dataTransfer.dropEffect = "move";
            setDropTargetId(clip.id);
          }}
          onDragLeave={event => {
            if (!(event.relatedTarget instanceof Node) || !event.currentTarget.contains(event.relatedTarget)) setDropTargetId(current => current === clip.id ? null : current);
          }}
          onDrop={event => {
            event.preventDefault();
            if (dragSource.current && !event.currentTarget.closest("fieldset")?.disabled) move(dragSource.current, index);
            finishDrag();
          }}>
          <button type="button" className="icon-button drag-handle" draggable aria-label={`Reorder clip ${index + 1}: ${asset?.name ?? "Missing file"}`} aria-describedby="sequence-help"
            onDragStart={event => {
              if (event.currentTarget.closest("fieldset")?.disabled) { event.preventDefault(); return; }
              dragSource.current = clip.id; setDraggedId(clip.id);
              event.dataTransfer.effectAllowed = "move"; event.dataTransfer.setData("text/plain", clip.id);
              const row = event.currentTarget.closest("li");
              if (row) event.dataTransfer.setDragImage(row, 20, 20);
            }} onDragEnd={finishDrag}
            onKeyDown={event => {
              let position: number | undefined;
              if (event.key === "Home") position = 0;
              if (event.key === "End") position = settings.clips.length - 1;
              if (event.altKey && event.key === "ArrowUp") position = index - 1;
              if (event.altKey && event.key === "ArrowDown") position = index + 1;
              if (position !== undefined) { event.preventDefault(); move(clip.id, position); }
            }}><span aria-hidden="true">⠿</span></button>
          <span className="clip-number">{String(index + 1).padStart(2, "0")}</span>
          <button type="button" className="clip-name" aria-label={`Preview scene ${index + 1}`} aria-pressed={selectedSceneId === clip.id} onClick={() => selectScene(clip.id)}><strong>{asset?.name ?? "Missing file"}</strong><span>{asset?.kind ?? "unknown"}</span></button>
          <label>Start (s)<input aria-label={`Clip ${index + 1} start`} type="number" min={0} max={1800} step={0.1} value={clip.start} disabled={asset?.kind === "image"} onChange={e => change(clip.id, { start: Number(e.target.value) })} /></label>
          <label>{settings.timeline_narration && clip.narration_start != null ? "Speech length (s)" : "Duration (s)"}<input aria-label={`Clip ${index + 1} duration`} type="number" min={0.25} max={600} step={0.1} value={clip.duration} disabled={settings.timeline_narration && clip.narration_start != null} onChange={e => change(clip.id, { duration: Number(e.target.value) })} /></label>
          <label className="clip-position">Move to<input key={`position-${index}`} aria-label={`Move clip ${index + 1} to position`} type="number" min={1} max={settings.clips.length} step={1} defaultValue={index + 1}
            onBlur={event => {
              const position = Number(event.currentTarget.value) - 1;
              event.currentTarget.value = String(index + 1);
              move(clip.id, position);
            }} onKeyDown={event => {
              if (event.key === "Enter") { event.preventDefault(); event.currentTarget.blur(); }
              if (event.key === "Escape") { event.currentTarget.value = String(index + 1); event.currentTarget.blur(); }
            }} /></label>
          <div className="clip-actions"><button className="icon-button" aria-label={`Move clip ${index + 1} earlier`} disabled={!index} onClick={() => move(clip.id, index - 1)}>↑</button><button className="icon-button" aria-label={`Move clip ${index + 1} later`} disabled={index === settings.clips.length - 1} onClick={() => move(clip.id, index + 1)}>↓</button><button className="icon-button" aria-label={`Remove clip ${index + 1}`} onClick={() => {
            update({ clips: settings.clips.filter(node => node.id !== clip.id) });
            setAnnouncement(`Removed ${asset?.name ?? "clip"}. ${settings.clips.length - 1} clips remain.`);
          }}>×</button></div>
          <button type="button" className="button small" aria-label={`Edit scene ${index + 1}`} aria-expanded={expandedId === clip.id} onClick={() => { selectScene(clip.id); setExpandedId(expandedId === clip.id ? null : clip.id); }}>Edit scene</button>
          {expandedId === clip.id && <div className="scene-options form-grid">
            <label>Scene {index + 1} source<select aria-label={`Scene ${index + 1} source`} value={clip.asset_id} onChange={event => change(clip.id, { asset_id: event.target.value, start: 0, effect: "none" })}>{assets.filter(item => item.kind !== "audio").map(item => <option value={item.id} key={item.id}>{item.name}</option>)}</select></label>
            <label>Photo motion<select aria-label={`Scene ${index + 1} motion`} value={clip.effect ?? "none"} disabled={asset?.kind !== "image"} onChange={event => change(clip.id, { effect: event.target.value as Clip["effect"] })}><option value="none">Still</option><option value="zoom_in">Slow zoom in</option><option value="zoom_out">Slow zoom out</option></select></label>
            {clip.narration_text && <p className="wide muted">{clip.narration_text}</p>}
          </div>}
        </li>;
      })}</ol>
      <div className="form-grid">
        <label>Timing mode<select disabled={settings.timeline_narration} value={settings.timing_mode ?? "fit"} onChange={event => update({ timing_mode: event.target.value as EditSettings["timing_mode"] })}><option value="scenes">Independent scene durations</option><option value="fit">Fit all scenes to narration / target</option></select><small>{settings.timeline_narration ? "Scene lengths follow the spoken essay." : "Fit mode can change several scene lengths when the overall timing changes."}</small></label>
        <label>Output format<select value={settings.aspect_ratio} onChange={e => update({ aspect_ratio: e.target.value as EditSettings["aspect_ratio"] })}><option value="9:16">9:16 · Vertical · 1080 × 1920</option><option value="16:9">16:9 · Landscape · 1920 × 1080</option></select></label>
        <label>Frame fitting<select value={settings.fit} onChange={e => update({ fit: e.target.value as EditSettings["fit"] })}><option value="contain">Fit whole image with black bars</option><option value="crop">Fill frame with a centered crop</option></select></label>
        <label>Target duration (seconds)<input type="number" min={2} max={MAX_FILM_SECONDS} disabled={settings.timing_mode === "scenes"} value={settings.target_duration} onChange={e => update({ target_duration: Number(e.target.value) })} /><small>Fit mode only: 2–1800 seconds, or the narration length. Scene mode uses the sum of scene durations.</small></label>
      </div>
    </section>
    <details className="panel media-library" open={!settings.clips.length}>
      <summary>Import and browse media ({assets.length} files)</summary>
      <div className="section-heading"><h2>Media library</h2><span className="pill">{assets.length} files</span></div>
      <label className="upload-zone">
        <strong>Import video, photos, or audio</strong>
        <span>MP4, MOV, MKV, WebM · JPG, PNG, WebP, GIF · MP3, WAV, M4A, AAC, FLAC, OGG</span>
        <span>Up to 200 MB per file · 2 GB of source media per project</span>
        <input aria-label="Import media" type="file" multiple
          accept=".mp4,.mov,.mkv,.webm,.jpg,.jpeg,.png,.webp,.gif,image/webp,image/gif,.mp3,.wav,.m4a,.aac,.flac,.ogg"
          onChange={(event) => { const files = Array.from(event.target.files ?? []); event.target.value = ""; void upload(files); }} />
      </label>
      {uploading && <p role="status" className="notice">{uploading}</p>}
      {assets.length > 0 && <div className="asset-grid">{assets.map(asset => <article className="asset" key={asset.id}>
        <div className="asset-preview">
          {asset.kind === "image" ? <img src={assetUrl(asset.id)} alt={asset.name} loading="lazy" />
            : asset.kind === "video" ? <video src={assetUrl(asset.id)} controls preload="none" aria-label={asset.name} />
              : <div className="audio-preview"><span aria-hidden="true">♫</span><audio src={assetUrl(asset.id)} controls preload="none" aria-label={asset.name} /></div>}
        </div>
        <div className="asset-info"><strong title={asset.name}>{asset.name}</strong><span>{asset.kind} · {(asset.size / 1024 / 1024).toFixed(1)} MB{asset.metadata.duration ? ` · ${formatTime(asset.metadata.duration)}` : ""}</span>
          {asset.kind !== "audio" && <button className="button small" disabled={settings.clips.length >= MAX_SCENES} onClick={() => add(asset)}>Add to sequence</button>}
          {asset.metadata.commons && <small><a href={asset.metadata.commons.page_url} target="_blank" rel="noreferrer">Commons source</a> · {asset.metadata.commons.license}</small>}
          {asset.metadata.has_audio && <button className="button small" onClick={() => update({ narration_asset_id: asset.id,
            timeline_narration: false, captions: asset.metadata.captions ?? [], captions_audio_id: asset.id })}>Use as narration</button>}
        </div>
      </article>)}</div>}
    </details>
  </div>;
}
