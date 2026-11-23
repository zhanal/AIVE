"use client";

import { Asset, Clip, EditSettings, assetUrl, formatTime } from "@/lib/api";

export function MediaEditor({ assets, settings, update, upload, uploading }: {
  assets: Asset[]; settings: EditSettings; update: (value: Partial<EditSettings>) => void;
  upload: (files: File[]) => Promise<void>; uploading: string;
}) {
  function add(asset: Asset) {
    update({ clips: [...settings.clips, { asset_id: asset.id, start: 0,
      duration: Math.min(5, asset.metadata.duration ?? 5) }] });
  }
  function change(index: number, value: Partial<Clip>) {
    update({ clips: settings.clips.map((clip, position) => position === index ? { ...clip, ...value } : clip) });
  }
  function move(index: number, offset: number) {
    const clips = [...settings.clips];
    [clips[index], clips[index + offset]] = [clips[index + offset], clips[index]];
    update({ clips });
  }
  return <div className="stack">
    <section className="panel">
      <div className="section-heading"><div><p className="eyebrow">01 / SOURCE MATERIAL</p><h2>Media library</h2></div><span className="pill">{assets.length} files</span></div>
      <label className="upload-zone">
        <span className="upload-symbol" aria-hidden="true">＋</span><strong>Bring your footage, photos, and sound</strong>
        <span>MP4, MOV, MKV, WebM · JPG, PNG, WebP · MP3, WAV, M4A, AAC, FLAC, OGG</span>
        <span>Up to 200 MB per file · 2 GB of source media per project</span>
        <input aria-label="Import media" type="file" multiple
          accept=".mp4,.mov,.mkv,.webm,.jpg,.jpeg,.png,.webp,.mp3,.wav,.m4a,.aac,.flac,.ogg"
          onChange={(event) => { const files = Array.from(event.target.files ?? []); event.target.value = ""; void upload(files); }} />
      </label>
      {uploading && <p role="status" className="notice">{uploading}</p>}
      {assets.length > 0 && <div className="asset-grid">{assets.map(asset => <article className="asset" key={asset.id}>
        <div className="asset-preview">
          {asset.kind === "image" ? <img src={assetUrl(asset.id)} alt={asset.name} loading="lazy" />
            : asset.kind === "video" ? <video src={assetUrl(asset.id)} controls preload="metadata" aria-label={asset.name} />
              : <div className="audio-preview"><span aria-hidden="true">♫</span><audio src={assetUrl(asset.id)} controls preload="none" aria-label={asset.name} /></div>}
        </div>
        <div className="asset-info"><strong title={asset.name}>{asset.name}</strong><span>{asset.kind} · {(asset.size / 1024 / 1024).toFixed(1)} MB{asset.metadata.duration ? ` · ${formatTime(asset.metadata.duration)}` : ""}</span>
          {asset.kind !== "audio" && <button className="button small" disabled={settings.clips.length >= 40} onClick={() => add(asset)}>Add to sequence</button>}
          {asset.metadata.has_audio && <button className="button small" onClick={() => update({ narration_asset_id: asset.id,
            captions: asset.metadata.captions ?? [], captions_audio_id: asset.id })}>Use as narration</button>}
        </div>
      </article>)}</div>}
    </section>
    <section className="panel">
      <div className="section-heading"><div><p className="eyebrow">02 / THE CUT</p><h2>Build your sequence</h2></div><span className="pill">{settings.clips.length} / 40 clips</span></div>
      <p className="muted">Clips play in this order. Start selects where a video begins; duration sets its maximum usable length. The renderer shortens clips to fit your narration and can extend photos when more time is needed.</p>
      {!settings.clips.length && <div className="empty small-empty">Add a video or photo from your library to start your sequence.</div>}
      <ol className="sequence">{settings.clips.map((clip, index) => {
        const asset = assets.find(item => item.id === clip.asset_id);
        return <li className="clip" key={`${clip.asset_id}-${index}`}>
          <span className="clip-number">{String(index + 1).padStart(2, "0")}</span>
          <div className="clip-name"><strong>{asset?.name ?? "Missing file"}</strong><span>{asset?.kind ?? "unknown"}</span></div>
          <label>Start (s)<input type="number" min={0} max={1800} step={0.1} value={clip.start} disabled={asset?.kind === "image"} onChange={e => change(index, { start: Number(e.target.value) })} /></label>
          <label>Duration (s)<input type="number" min={0.25} max={600} step={0.1} value={clip.duration} onChange={e => change(index, { duration: Number(e.target.value) })} /></label>
          <div className="clip-actions"><button className="icon-button" aria-label={`Move clip ${index + 1} earlier`} disabled={!index} onClick={() => move(index, -1)}>↑</button><button className="icon-button" aria-label={`Move clip ${index + 1} later`} disabled={index === settings.clips.length - 1} onClick={() => move(index, 1)}>↓</button><button className="icon-button" aria-label={`Remove clip ${index + 1}`} onClick={() => update({ clips: settings.clips.filter((_, position) => position !== index) })}>×</button></div>
        </li>;
      })}</ol>
      <div className="form-grid">
        <label>Output format<select value={settings.aspect_ratio} onChange={e => update({ aspect_ratio: e.target.value as EditSettings["aspect_ratio"] })}><option value="9:16">9:16 · Vertical · 1080 × 1920</option><option value="16:9">16:9 · Landscape · 1920 × 1080</option></select></label>
        <label>Frame fitting<select value={settings.fit} onChange={e => update({ fit: e.target.value as EditSettings["fit"] })}><option value="contain">Fit whole image with black bars</option><option value="crop">Fill frame with a centered crop</option></select></label>
        <label>Target duration (seconds)<input type="number" min={2} max={600} value={settings.target_duration} onChange={e => update({ target_duration: Number(e.target.value) })} /><small>Without narration: 2–600 seconds. With narration: its actual length determines the export.</small></label>
      </div>
    </section>
  </div>;
}
