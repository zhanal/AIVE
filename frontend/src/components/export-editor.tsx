"use client";

import { useState } from "react";
import { API, Asset, Command, EditSettings, Job, Project, SystemStatus, activeJob, formatTime, videoUrl } from "@/lib/api";

export function ExportEditor({ project, assets, jobs, status, update, run, cancel, connect, disconnect, canRun, applyResult }: {
  project: Project; assets: Asset[]; jobs: Job[]; status: SystemStatus | null;
  update: (patch: Partial<EditSettings>) => void; run: (command: Command) => Promise<void>;
  cancel: (job: Job) => Promise<void>; connect: () => Promise<void>; disconnect: () => Promise<void>;
  canRun: boolean; applyResult: (job: Job) => void;
}) {
  const [exportId, setExportId] = useState("");
  const [confirmPublish, setConfirmPublish] = useState(false);
  const exports = jobs.filter(job => job.kind === "render" && job.status === "completed");
  const selected = exports.find(job => job.id === exportId) ?? exports[0];
  const publishing = project.settings.publishing;
  const published = selected && jobs.some(job => job.kind === "publish" && job.payload.command.export_job_id === selected.id && job.result.video_id);
  const active = jobs.find(activeJob);
  function changePublishing(patch: Partial<typeof publishing>) { setConfirmPublish(false); update({ publishing: { ...publishing, ...patch } }); }
  return <div className="stack">
    <section className="panel">
      <div className="section-heading"><div><p className="eyebrow">06 / THE FINISHED CUT</p><h2>Preview & export</h2></div><span className="pill">H.264 + AAC · MP4</span></div>
      <div className="export-summary"><span>{project.settings.aspect_ratio} · 1080p · 30 fps</span><button className="button primary" disabled={!canRun || !status?.media_tools_ready || !project.settings.clips.length} onClick={() => void run({ kind: "render" })}>Render video <span aria-hidden="true">↗</span></button></div>
      <p className="muted">Rendering saves your current edits first. Completed exports stay available when you change the project.</p>
      {active && <div className="job-active" role="status"><div className="section-heading"><strong>{active.kind} · {active.phase}</strong><span>{Math.round(active.progress)}%</span></div><progress value={active.progress} max={100} aria-label="Job progress" /><button className="button small" disabled={Boolean(active.cancel_requested)} onClick={() => void cancel(active)}>{active.cancel_requested ? "Cancellation requested…" : "Cancel job"}</button><small>Cancellation waits for an in-flight AI request or upload chunk. A paid result is retained if it finishes first.</small></div>}
      {selected ? <>
        <label>Completed export<select value={selected.id} onChange={e => { setExportId(e.target.value); setConfirmPublish(false); }}>{exports.map(job => <option value={job.id} key={job.id}>{new Date(job.created_at * 1000).toLocaleString()} · {job.result.width} × {job.result.height} · {formatTime(job.result.duration)}</option>)}</select></label>
        <div className="export-preview"><video key={selected.id} src={videoUrl(selected.id)} controls preload="metadata" aria-label="Export preview" /></div>
        <div className="button-row"><a className="button primary" href={`${videoUrl(selected.id)}?download=true`}>Download MP4</a><span className="muted">Saved project version {selected.payload.project.version} · {formatTime(selected.result.duration)}</span></div>
        {selected.result.credits_path && <a className="text-link" href={`${API}/api/jobs/${selected.id}/credits`}>Download image credits · keep with the film</a>}
        {selected.result.cache && <p className="notice" role="status">Scenes: {selected.result.cache.visual_reused} reused, {selected.result.cache.visual_rendered} rendered. Caption layers: {selected.result.cache.captions_rendered} rendered. Audio: {selected.result.cache.audio_reused ? "reused" : "mixed"}. {selected.result.export_reused ? "The completed video was reused." : "Final video assembled without re-encoding."}</p>}
        {selected.result.cache_storage?.over_budget && <p className="notice">This export&apos;s cached scenes exceed the 8 GiB reuse budget. They were retained for editing; free disk space before continuing.</p>}
      </> : <div className="empty export-empty"><span aria-hidden="true">▷</span><h3>Your next story goes here</h3><p>Add your media, build a sequence, and render your first video.</p></div>}
    </section>
    <section className="panel">
      <div className="section-heading"><div><p className="eyebrow">07 / SHARE YOUR STORY</p><h2>Publish to YouTube</h2></div><span className="pill">{status?.youtube.connected ? "Connected" : "Not connected"}</span></div>
      <div className="connection-row"><p className="muted">{status?.youtube.connected ? `Channel: ${status.youtube.channel_title} (${status.youtube.channel_id})` : "Connect your own channel to upload a completed export."}</p><button className="button small" disabled={!status?.youtube.configured || Boolean(active)} onClick={() => void (status?.youtube.connected ? disconnect() : connect())}>{status?.youtube.connected ? "Disconnect locally" : "Connect YouTube"}</button></div>
      {!status?.youtube.configured && <p className="notice">Save your Google Desktop OAuth client file to <code>storage/private/google-client.json</code>. Follow the integration guide before connecting.</p>}
      <div className="form-grid">
        <label className="wide">YouTube title<input maxLength={100} value={publishing.title} onChange={e => changePublishing({ title: e.target.value })} placeholder={project.name} /></label>
        <label className="wide">Description<textarea rows={4} maxLength={5000} value={publishing.description} onChange={e => changePublishing({ description: e.target.value })} /></label>
        <label>Visibility<select value={publishing.privacy} onChange={e => changePublishing({ privacy: e.target.value as typeof publishing.privacy })}><option value="private">Private · only you and invited viewers</option><option value="unlisted">Unlisted · anyone with the link</option><option value="public">Public · visible to everyone</option></select></label>
        <label>Thumbnail<select value={publishing.thumbnail_asset_id ?? ""} onChange={e => changePublishing({ thumbnail_asset_id: e.target.value || null })}><option value="">Let YouTube choose</option>{assets.filter(asset => asset.kind === "image").map(asset => <option value={asset.id} key={asset.id}>{asset.name}</option>)}</select><small>Custom thumbnail access depends on your channel and video type.</small></label>
        <label className="checkbox wide"><input type="checkbox" checked={publishing.made_for_kids} onChange={e => changePublishing({ made_for_kids: e.target.checked })} />This video is made for children.</label>
        <label className="checkbox wide"><input type="checkbox" checked={publishing.synthetic_media} onChange={e => changePublishing({ synthetic_media: e.target.checked })} />This video contains realistic altered or synthetic content that needs disclosure.</label>
      </div>
      {published ? <p className="notice">The selected export already has a YouTube video. Open its link in the job history below.</p> : <>
        <button className="button" disabled={!canRun || !status?.youtube.connected || !selected || !publishing.title.trim()} onClick={() => setConfirmPublish(true)}>Review upload</button>
        {confirmPublish && selected && <div className="publish-confirm" role="region" aria-label="Confirm YouTube upload"><strong>Upload “{publishing.title}” as {publishing.privacy}?</strong><p>Channel: {status?.youtube.channel_title}. Export: {selected.result.width} × {selected.result.height}, {formatTime(selected.result.duration)}. This sends the video to YouTube.</p><div className="button-row"><button className="button primary" disabled={!canRun} onClick={() => { setConfirmPublish(false); void run({ kind: "publish", export_job_id: selected.id, ...publishing }); }}>Upload to YouTube</button><button className="button quiet" onClick={() => setConfirmPublish(false)}>Keep editing</button></div></div>}
      </>}
    </section>
    <section className="panel">
      <div className="section-heading"><div><p className="eyebrow">WORK IN PROGRESS, SAVED</p><h2>Job history</h2></div><span className="pill">{jobs.length} jobs</span></div>
      {!jobs.length && <p className="muted">AI requests, transcription, renders, and uploads appear here.</p>}
      <div className="job-list">{jobs.map(job => <article className="job" key={job.id}>
        <div className="section-heading"><strong className="capitalize">{job.kind}</strong><span className={`job-status ${job.status}`}>{job.status}</span></div>
        <p className="muted">{new Date(job.created_at * 1000).toLocaleString()} · {job.phase}</p>
        {job.error && <p className="error-text">{job.error}</p>}{job.result.warning && <p className="notice">{job.result.warning}</p>}
        {job.result.message && <p className="notice">{job.result.message}</p>}
        {job.result.video_id && <a className="text-link" href={`https://www.youtube.com/watch?v=${encodeURIComponent(job.result.video_id)}`} target="_blank" rel="noreferrer">Open uploaded video ↗</a>}
        {job.result.narration && <details><summary>Generated script</summary><p className="script-result">{job.result.narration}</p></details>}
        {job.result.applied_to_project === false && <div className="notice">Your project changed while this job ran. Its result is saved separately. <button className="button small" onClick={() => applyResult(job)}>Use this result</button></div>}
        {activeJob(job) && <button className="button small" disabled={Boolean(job.cancel_requested)} onClick={() => void cancel(job)}>Cancel</button>}
        {(job.status === "failed" || job.status === "cancelled") && !job.result.video_id && <button className="button small" disabled={!canRun} onClick={() => {
          const { kind, asset_id, voice_id, export_job_id, title, description, privacy, thumbnail_asset_id, made_for_kids, synthetic_media, prompt, prompt_provider, plan_job_id, voice_provider, include_music } = job.payload.command;
          void run({ kind, asset_id, voice_id, export_job_id, title, description, privacy, thumbnail_asset_id, made_for_kids, synthetic_media, prompt, prompt_provider, plan_job_id, voice_provider, include_music });
        }}>Retry {job.kind === "publish" ? "saved upload" : "with current project"}</button>}
      </article>)}</div>
    </section>
  </div>;
}
