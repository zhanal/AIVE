"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import Link from "next/link";
import { Asset, Command, Detail, EditSettings, Job, Project, SystemStatus, activeJob, api } from "@/lib/api";
import { MediaEditor } from "./media-editor";
import { StoryEditor } from "./story-editor";
import { ExportEditor } from "./export-editor";
import { ScenePreview } from "./scene-preview";

const defaultPublishing = { title: "", description: "", privacy: "private" as const, thumbnail_asset_id: null, made_for_kids: false, synthetic_media: false };
function normalize(project: Project): Project { return { ...project, settings: { ...project.settings, publishing: project.settings.publishing ?? defaultPublishing } }; }

export function Workspace() {
  const [projects, setProjects] = useState<Project[]>([]);
  const [selected, setSelected] = useState("");
  const [draft, setDraft] = useState<Project | null>(null);
  const [detail, setDetail] = useState<Detail | null>(null);
  const [status, setStatus] = useState<SystemStatus | null>(null);
  const [tab, setTab] = useState("story");
  const [dirty, setDirty] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const [newName, setNewName] = useState("");
  const [uploading, setUploading] = useState("");
  const selectedRef = useRef("");
  const dirtyRef = useRef(false);
  const draftRef = useRef<Project | null>(null);
  const jobStates = useRef(new Map<string, Job["status"]>());

  const acceptDraft = useCallback((project: Project, changed: boolean) => {
    draftRef.current = normalize(project); dirtyRef.current = changed;
    setDraft(draftRef.current); setDirty(changed);
  }, []);
  const refresh = useCallback(async (id = selectedRef.current) => {
    const [list, system] = await Promise.all([api<Project[]>("/api/projects"), api<SystemStatus>("/api/status")]);
    setProjects(list); setStatus(system);
    if (id) {
      const result = await api<Detail>(`/api/projects/${id}`);
      if (selectedRef.current !== id) return;
      const finished = result.jobs.find(job => {
        const previous = jobStates.current.get(job.id);
        return (previous === "queued" || previous === "running") && !activeJob(job);
      });
      jobStates.current = new Map(result.jobs.map(job => [job.id, job.status]));
      if (finished) {
        setMessage(finished.kind === "prompt_plan" && finished.status === "completed" ? "Edit plan ready. Review the proposed changes in Story & sound." : `${finished.kind[0].toUpperCase() + finished.kind.slice(1)} ${finished.status}. Review the result in Export & publish.`);
        if (finished.error) setError(finished.error);
      }
      setDetail(result);
      // Polling the same saved version must not interrupt draft playback.
      if (!dirtyRef.current && result.project.version > (draftRef.current?.version ?? 0)) acceptDraft(result.project, false);
    }
  }, [acceptDraft]);

  useEffect(() => {
    let stopped = false;
    let timer: ReturnType<typeof setTimeout>;
    const poll = async () => {
      try { await refresh(); if (!stopped) setError(previous => previous.startsWith("Connection lost:") ? "" : previous); }
      catch (cause) { if (!stopped) setError(`Connection lost: ${cause instanceof Error ? cause.message : "Check the backend."}`); }
      if (!stopped) timer = setTimeout(poll, 2500);
    };
    void poll();
    return () => { stopped = true; clearTimeout(timer); };
  }, [refresh]);
  useEffect(() => {
    function beforeUnload(event: BeforeUnloadEvent) { if (dirtyRef.current) event.preventDefault(); }
    window.addEventListener("beforeunload", beforeUnload);
    return () => window.removeEventListener("beforeunload", beforeUnload);
  }, []);

  function update(patch: Partial<Project>) { if (draftRef.current) acceptDraft({ ...draftRef.current, ...patch }, true); }
  function updateSettings(patch: Partial<EditSettings>) { if (draftRef.current) update({ settings: { ...draftRef.current.settings, ...patch } }); }
  async function action(work: () => Promise<void>) {
    if (busy) return;
    setBusy(true); setError(""); setMessage("");
    try { await work(); } catch (cause) { setError(cause instanceof Error ? cause.message : "The action failed. Please retry."); }
    finally { setBusy(false); }
  }
  async function selectProject(id: string) {
    if (dirtyRef.current && !window.confirm("Discard the unsaved edits and open another project?")) return;
    await action(async () => {
      selectedRef.current = id; setSelected(id); setDetail(null); setDraft(null); draftRef.current = null;
      dirtyRef.current = false; setDirty(false); setTab("story"); await refresh(id);
    });
  }
  async function createProject() {
    if (dirtyRef.current && !window.confirm("Discard the unsaved edits and create a new project?")) return;
    await action(async () => {
      const project = await api<Project>("/api/projects", { method: "POST", body: JSON.stringify({ name: newName.trim() }) });
      selectedRef.current = project.id; setSelected(project.id); acceptDraft(project, false); setNewName(""); setTab("story");
      await refresh(project.id); setMessage("Project created. Import your first video, photo, or audio file.");
    });
  }
  async function save(): Promise<Project> {
    const current = draftRef.current;
    if (!current) throw new Error("Choose a project first.");
    if (!dirtyRef.current) return current;
    const { name, topic, script, language, version, settings } = current;
    const saved = await api<Project>(`/api/projects/${current.id}`, { method: "PUT", body: JSON.stringify({ name, topic, script, language, version, settings }) });
    acceptDraft(saved, false); return saved;
  }
  async function run(command: Command) {
    await action(async () => {
      const current = await save();
      await api<Job>(`/api/projects/${current.id}/jobs`, { method: "POST", body: JSON.stringify({ ...command, request_id: crypto.randomUUID() }) });
      setMessage(`${command.kind[0].toUpperCase() + command.kind.slice(1)} queued. The worker will use the saved project settings.`);
      if (command.kind === "render" || command.kind === "publish") setTab("export");
      await refresh(current.id);
    });
  }
  async function upload(files: File[]) {
    if (!files.length) return;
    await action(async () => {
      const id = selectedRef.current;
      const failures: string[] = [];
      let imported = 0;
      try {
        for (const [index, file] of files.entries()) {
          setUploading(`Importing ${index + 1} of ${files.length}: ${file.name}`);
          if (file.size > (status?.max_upload_bytes ?? 200 * 1024 * 1024)) { failures.push(`${file.name}: exceeds 200 MB`); continue; }
          const form = new FormData(); form.append("file", file);
          try { await api<Asset>(`/api/projects/${id}/assets`, { method: "POST", body: form }); imported++; }
          catch (cause) { failures.push(`${file.name}: ${cause instanceof Error ? cause.message : "Import failed"}`); }
        }
        await refresh(id); setMessage(`Imported ${imported} of ${files.length} files.`);
        if (failures.length) setError(failures.join("\n"));
      } finally { setUploading(""); }
    });
  }
  async function cancel(job: Job) { await action(async () => { await api(`/api/jobs/${job.id}/cancel`, { method: "POST", body: "{}" }); await refresh(); }); }
  function applyResult(job: Job) {
    if (!draftRef.current) return;
    if (job.result.settings) updateSettings(job.result.settings);
    else if (job.result.narration) update({ script: job.result.narration });
    else if (job.kind === "narration" && job.result.asset_id) {
      const asset = detail?.assets.find(item => item.id === job.result.asset_id);
      updateSettings({ narration_asset_id: job.result.asset_id, timeline_narration: false, captions: asset?.metadata.captions ?? [], captions_audio_id: job.result.asset_id });
    } else if (job.result.captions) updateSettings({ captions: job.result.captions, captions_audio_id: job.result.asset_id ?? null });
    setMessage("Result copied into your draft. Review and save your edits.");
  }
  const hasJob = Boolean(detail?.jobs.some(activeJob));
  const canRun = !busy && !hasJob && Boolean(status?.worker_online);
  const stale = dirty && draft && detail && draft.version < detail.project.version;
  return <div className="workspace">
    <header className="app-header"><Link className="brand" href="/"><span aria-hidden="true">▶</span><span>AI Video Editor<small>YOUR LOCAL STUDIO</small></span></Link><div className="header-status"><span className={`status-dot ${status?.worker_online ? "online" : ""}`} />{status?.worker_online ? "Worker ready" : "Worker offline"}<span className="local-tag">LOCAL WORKSPACE</span></div></header>
    <div className="app-layout">
      <aside className="sidebar"><div className="section-heading"><h2>Projects</h2><span className="pill">{projects.length}</span></div>
        <form onSubmit={event => { event.preventDefault(); void createProject(); }}><label className="sr-only" htmlFor="new-project">New project name</label><input id="new-project" placeholder="Name your next story" value={newName} maxLength={100} onChange={event => setNewName(event.target.value)} disabled={busy} required /><button className="button primary full-width" disabled={busy || !newName.trim()}>＋ Create project</button></form>
        <nav className="project-list" aria-label="Projects">{projects.map(project => <button className={`project-button ${selected === project.id ? "selected" : ""}`} key={project.id} disabled={busy} onClick={() => void selectProject(project.id)}><span className="project-icon" aria-hidden="true">▤</span><span><strong>{project.name}</strong><small>{new Date(project.updated_at * 1000).toLocaleDateString()} · {project.settings.aspect_ratio}</small></span></button>)}</nav>
        <div className="sidebar-note"><span className="eyebrow">MADE ON YOUR MACHINE</span><p>Projects and media stay on this computer. AI generation sends the text you submit to your chosen provider. YouTube uploads start only when you confirm.</p><a href="https://github.com/bustler-asia/video_editor" target="_blank" rel="noreferrer">Source & documentation ↗</a></div>
      </aside>
      <main className="main-workspace">
        {error && <div className="alert error" role="alert"><p>{error}</p><button className="icon-button" aria-label="Dismiss error" onClick={() => setError("")}>×</button></div>}
        {message && <div className="alert success" role="status"><p>{message}</p><button className="icon-button" aria-label="Dismiss notification" onClick={() => setMessage("")}>×</button></div>}
        {!status?.worker_online && <p className="notice">Start the worker with <code>scripts/Start-Worker.ps1</code> to render, transcribe, or generate media. You can still edit and save projects.</p>}
        {draft && detail ? <>
          <div className="project-heading"><div><p className="eyebrow">FROM A FEW CLIPS TO A COMPLETE STORY</p><label className="sr-only" htmlFor="project-name">Project name</label><input id="project-name" className="project-title" maxLength={100} value={draft.name} disabled={busy} onChange={e => update({ name: e.target.value })} /></div><div className="save-controls"><span>{dirty ? "Unsaved changes" : "All changes saved"}</span><button className="button" disabled={busy || !dirty} onClick={() => void action(async () => { await save(); await refresh(); setMessage("Project saved."); })}>{busy ? "Working…" : "Save project"}</button></div></div>
          {stale && <div className="notice">The saved project changed while you were editing. Your unsaved draft has been kept. <button className="button small" onClick={() => { if (window.confirm("Discard your draft and load the latest saved version?")) acceptDraft(detail.project, false); }}>Reload saved version</button></div>}
          <nav className="editor-tabs" aria-label="Editing stages">{[["story", "01", "Story & sound"], ["media", "02", "Media & sequence"], ["export", "03", "Export & publish"]].map(([value, number, label]) => <button key={value} aria-current={tab === value ? "page" : undefined} className={tab === value ? "active" : ""} onClick={() => setTab(value)}><span>{number}</span>{label}</button>)}</nav>
          {tab !== "export" && detail.jobs.filter(activeJob).map(job => <div className="notice" role="status" key={job.id}><strong>{job.phase} · {Math.round(job.progress)}%</strong><progress value={job.progress} max={100} aria-label="Story job progress" /><button className="button small" onClick={() => setTab("export")}>View job details</button></div>)}
          <fieldset className="editor-fields" disabled={busy}>
            {tab !== "export" && <ScenePreview key={`preview-${draft.id}`} assets={detail.assets} settings={draft.settings} />}
            {tab === "media" && <MediaEditor key={`media-${draft.id}`} assets={detail.assets} settings={draft.settings} update={updateSettings} upload={upload} uploading={uploading} />}
            {tab === "story" && <StoryEditor key={`story-${draft.id}`} project={draft} assets={detail.assets} status={status} update={update} updateSettings={updateSettings} run={run} canRun={canRun} jobs={detail.jobs} dirty={dirty} />}
            {tab === "export" && <ExportEditor key={`export-${draft.id}`} project={draft} assets={detail.assets} jobs={detail.jobs} status={status} update={updateSettings} run={run} cancel={cancel} canRun={canRun} applyResult={applyResult}
              connect={() => action(async () => { await save(); const result = await api<{ authorization_url: string }>("/api/youtube/connect", { method: "POST", body: "{}" }); window.location.assign(result.authorization_url); })}
              disconnect={() => action(async () => { await api("/api/youtube/disconnect", { method: "POST", body: "{}" }); await refresh(); })} />}
          </fieldset>
        </> : <section className="welcome"><p className="eyebrow">A SMALL START. A COMPLETE STORY.</p><h1>Make something<br /><em>worth watching.</em></h1><p>Turn your clips, photos, and voice into a finished film. Start with a project, then shape the story one step at a time.</p><div className="welcome-steps"><div><span>01</span><strong>Bring your media</strong><p>Import footage, images, and sound.</p></div><div><span>02</span><strong>Tell your story</strong><p>Write a script, add a voice, and refine the captions.</p></div><div><span>03</span><strong>Share your film</strong><p>Export in portrait or landscape and publish when ready.</p></div></div><p className="welcome-hint">← Create a project or open one from your library.</p></section>}
        <footer className="workspace-footer"><span>AI Video Editor · Local studio</span><span>1080p · 9:16 & 16:9 · MP4</span></footer>
      </main>
    </div>
  </div>;
}
