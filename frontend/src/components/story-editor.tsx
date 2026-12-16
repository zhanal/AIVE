"use client";

import { useState } from "react";
import { Asset, Command, EditSettings, Job, Project, SystemStatus, assetUrl } from "@/lib/api";
import { PromptEditor } from "./prompt-editor";

export function StoryEditor({ project, assets, status, update, updateSettings, run, canRun, jobs, dirty, importScript }: {
  project: Project; assets: Asset[]; status: SystemStatus | null;
  jobs: Job[]; dirty: boolean;
  update: (patch: Partial<Project>) => void; updateSettings: (patch: Partial<EditSettings>) => void;
  run: (command: Command) => Promise<void>; canRun: boolean;
  importScript: (file: File) => Promise<void>;
}) {
  const [voice, setVoice] = useState("");
  const [provider, setProvider] = useState<"local" | "elevenlabs">("local");
  const settings = project.settings;
  const sources = assets.filter(asset => asset.metadata.has_audio);
  const narration = assets.find(asset => asset.id === settings.narration_asset_id);
  return <div className="stack">
    <section className="panel">
      <div className="section-heading"><h2>Script</h2><span className="pill">{project.script.trim().split(/\s+/).filter(Boolean).length} words</span></div>
      <label className="script-import">Import an existing script (.txt or .docx)<input type="file" aria-label="Import narration script" accept=".txt,.docx,text/plain,application/vnd.openxmlformats-officedocument.wordprocessingml.document" onChange={event => { const file = event.target.files?.[0]; event.target.value = ""; if (file) void importScript(file); }} /><small>Up to 2 MB and 12,000 characters. Paragraphs become scenes. Review before rebuilding.</small></label>
      <label className="script-field">Narration script<textarea rows={8} maxLength={12000} value={project.script} onChange={e => update({ script: e.target.value })} placeholder="Write, paste, or import your narration here." /></label>
      <details className="script-generator"><summary>Generate a script with AI</summary><div className="form-grid"><label className="wide">What is your video about?<textarea rows={3} maxLength={2000} value={project.topic} onChange={e => update({ topic: e.target.value })} placeholder="A short biography of Nicolaus Copernicus…" /></label>
        <div className="field-action wide"><button className="button" disabled={!canRun || !status?.openai_configured || !project.topic.trim()} onClick={() => void run({ kind: "script" })}>Generate script</button><small>{status?.openai_configured ? "Uses your OpenAI account. Review the facts before recording." : "OpenAI is not configured."}</small></div>
      </div></details>
      <div className="form-grid">
        <label>Spoken language<select value={project.language} onChange={e => update({ language: e.target.value })}><option value="pl">Polish</option><option value="en">English</option><option value="de">German</option><option value="es">Spanish</option><option value="fr">French</option><option value="uk">Ukrainian</option></select></label>
        <label>Story voice<select value={provider} onChange={e => setProvider(e.target.value as typeof provider)}><option value="local">Local Polish voice · no API key</option><option value="elevenlabs" disabled={!status?.elevenlabs_configured}>ElevenLabs · uses your credits</option></select></label>
        <div className="field-action"><button className="button primary" disabled={!canRun || !project.script.trim() || (provider === "local" && project.language !== "pl")} onClick={() => void run({ kind: "build_story", voice_provider: provider, include_music: true, ...(voice ? { voice_id: voice } : {}) })}>Build narrated film</button></div>
      </div>
      <small>Narration sets scene lengths. Photos are selected from Wikimedia Commons; you can replace them in Scenes & media.</small>
      {settings.timeline_narration && <p className="notice">{settings.clips.length} narrated scenes ready. Moving or splitting a scene keeps its speech and subtitles attached. Rebuild after changing the essay.</p>}
    </section>
    <PromptEditor project={project} jobs={jobs} status={status} dirty={dirty} canRun={canRun} run={run} />
    <section className="panel">
      <div className="section-heading"><h2>Voice & music</h2></div>
      <div className="form-grid">
        <label>ElevenLabs voice ID<input value={voice} onChange={e => setVoice(e.target.value)} placeholder={status?.default_voice_id || "Your ElevenLabs voice ID"} maxLength={100} autoComplete="off" /></label>
        <div className="field-action"><button className="button" disabled={!canRun || !status?.elevenlabs_configured || !project.script.trim() || !(voice || status?.default_voice_id)} onClick={() => void run({ kind: "narration", ...(voice ? { voice_id: voice } : {}) })}>Generate narration</button><small>{status?.elevenlabs_configured ? "Uses ElevenLabs credits. An unchanged script and voice reuse the saved audio." : "Configure ElevenLabs or import your own recording."}</small></div>
        <label>Narration source<select value={settings.narration_asset_id ?? ""} onChange={e => {
          const asset = sources.find(item => item.id === e.target.value);
          updateSettings({ narration_asset_id: asset?.id ?? null, timeline_narration: false, captions: asset?.metadata.captions ?? [], captions_audio_id: asset?.id ?? null });
        }}><option value="">No narration</option>{sources.map(asset => <option key={asset.id} value={asset.id}>{asset.name}</option>)}</select></label>
        <label>Narration volume · {Math.round(settings.narration_volume * 100)}%<input type="range" min={0} max={2} step={0.05} value={settings.narration_volume} onChange={e => updateSettings({ narration_volume: Number(e.target.value) })} /></label>
        {narration && <div className="wide"><audio className="full-audio" src={assetUrl(narration.id)} controls preload="metadata" aria-label="Narration preview" /></div>}
        <label>Background music<select value={settings.music_asset_id ?? ""} onChange={e => updateSettings({ music_asset_id: e.target.value || null })}><option value="">No background music</option>{sources.map(asset => <option key={asset.id} value={asset.id}>{asset.name}</option>)}</select></label>
        <label>Music volume · {Math.round(settings.music_volume * 100)}%<input type="range" min={0} max={1} step={0.01} value={settings.music_volume} onChange={e => updateSettings({ music_volume: Number(e.target.value) })} /><small>Music loops to fill the video and fades at the end.</small></label>
        <label>Music starts at (seconds)<input type="number" min={0} max={1800} step={0.1} value={settings.music_offset ?? 0} onChange={event => updateSettings({ music_offset: Number(event.target.value) })} /><small>Moving the music keeps the visual scenes reusable.</small></label>
        <div className="field-action"><button className="button" disabled={!canRun} onClick={() => void run({ kind: "ambient" })}>Add original ambient music</button></div>
      </div>
      <p className="muted">Audio from the visual clips is muted. Select a recording above to use it as the narration or music track.</p>
    </section>
    <section className="panel">
      <div className="section-heading"><h2>Captions</h2><label className="checkbox"><input type="checkbox" checked={settings.subtitles} onChange={e => updateSettings({ subtitles: e.target.checked })} />Include captions</label></div>
      <label>Subtitle style<select value={settings.subtitle_style ?? "classic"} onChange={e => updateSettings({ subtitle_style: e.target.value as "classic" | "cinematic" })}><option value="classic">Classic · white with outline</option><option value="cinematic">Cinematic · warm gold on dark backing</option></select></label>
      {settings.timeline_narration ? <><p className="muted">Timings are measured from generated speech. These captions move with their scene. You can correct the displayed words below; rebuild the essay to change the spoken words.</p><div className="caption-list">{settings.clips.map((clip, index) => <details key={clip.id}><summary>Scene {index + 1} · {clip.local_captions?.length ?? 0} captions</summary>{clip.local_captions?.map((cue, cueIndex) => <label key={cueIndex}>{cue.start.toFixed(1)}–{cue.end.toFixed(1)} s<input maxLength={300} value={cue.text} onChange={e => updateSettings({ clips: settings.clips.map(item => item.id === clip.id ? { ...item, local_captions: item.local_captions?.map((caption, i) => i === cueIndex ? { ...caption, text: e.target.value } : caption) } : item) })} /></label>)}</details>)}</div></> : <>
      <p className="muted">Generate captions from your selected narration, then correct the words and timing. ElevenLabs narration includes timing automatically. The first local transcription downloads a speech model.</p>
      <div className="button-row"><button className="button" disabled={!canRun || !settings.narration_asset_id} onClick={() => void run({ kind: "transcription", asset_id: settings.narration_asset_id! })}>Transcribe narration</button><button className="button quiet" disabled={!settings.narration_asset_id || settings.captions.length >= 2000} onClick={() => {
        const start = settings.captions.at(-1)?.end ?? 0;
        updateSettings({ captions_audio_id: settings.narration_asset_id, captions: [...settings.captions, { start, end: start + 2, text: "New caption" }] });
      }}>Add caption</button><span className="muted">{settings.captions.length} captions</span></div>
      <div className="caption-list">{settings.captions.map((caption, index) => <div className="caption" key={index}>
        <label>Start (s)<input type="number" min={0} step={0.01} value={caption.start} onChange={e => updateSettings({ captions: settings.captions.map((item, i) => i === index ? { ...item, start: Number(e.target.value) } : item) })} /></label>
        <label>End (s)<input type="number" min={0} step={0.01} value={caption.end} onChange={e => updateSettings({ captions: settings.captions.map((item, i) => i === index ? { ...item, end: Number(e.target.value) } : item) })} /></label>
        <label className="caption-text">Caption {index + 1}<input value={caption.text} maxLength={300} onChange={e => updateSettings({ captions: settings.captions.map((item, i) => i === index ? { ...item, text: e.target.value } : item) })} /></label>
        <button className="icon-button" aria-label={`Remove caption ${index + 1}`} onClick={() => updateSettings({ captions: settings.captions.filter((_, i) => i !== index) })}>×</button>
      </div>)}</div>
      {!settings.captions.length && <p className="empty small-empty">No captions yet. Select narration and transcribe it, or add captions manually.</p>}
      </>}
    </section>
  </div>;
}
