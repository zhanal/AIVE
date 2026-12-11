"use client";

import { useState } from "react";
import { Command, Job, Project, SystemStatus } from "@/lib/api";

export function PromptEditor({ project, jobs, status, dirty, canRun, run }: {
  project: Project; jobs: Job[]; status: SystemStatus | null; dirty: boolean;
  canRun: boolean; run: (command: Command) => Promise<void>;
}) {
  const latest = jobs.find(job => job.kind === "prompt_plan");
  const [prompt, setPrompt] = useState(latest?.payload.command.prompt ?? "");
  const [provider, setProvider] = useState<"local" | "openai">(latest?.payload.command.prompt_provider ?? "local");
  const [dismissed, setDismissed] = useState("");
  const plan = latest?.status === "completed" && latest.id !== dismissed ? latest : undefined;
  const applied = plan && jobs.some(job => job.kind === "prompt_edit" &&
    job.payload.command.plan_job_id === plan.id && job.result.applied_to_project === true);
  const matches = plan && plan.payload.command.prompt === prompt.trim() && (plan.payload.command.prompt_provider ?? "local") === provider;
  const stale = dirty || plan?.result.project_version !== project.version;
  return <section className="panel" aria-label="Prompt editing">
    <div className="section-heading"><div><p className="eyebrow">EDIT WITH WORDS</p><h2>Tell the editor what to change</h2></div><span className="pill">Review before applying</span></div>
    <label>Prompt interpreter<select value={provider} onChange={event => setProvider(event.target.value as typeof provider)}>
      <option value="local">Local commands · no API cost</option>
      <option value="openai" disabled={!status?.openai_configured}>OpenAI · flexible wording · uses your credits</option>
    </select></label>
    <label>Editing prompt<textarea rows={3} maxLength={2000} value={prompt} onChange={event => setPrompt(event.target.value)} placeholder="Proszę przybliżyć drugą scenę, ustawić muzykę na 8% i włączyć napisy filmowe." /></label>
    <p className="muted">{provider === "openai" ? "Sends your request, scene descriptions and image names to OpenAI. Review its proposed commands before applying them. Ambiguous requests may need clarification." : "Works locally with supported Polish and English commands. Flexible requests need OpenAI; a vague request such as ‘make it dramatic’ is not a supported local command."}</p>
    <div className="button-row"><button className="button primary" disabled={!canRun || !prompt.trim() || !project.settings.clips.length || (provider === "openai" && !status?.openai_configured)} onClick={() => { setDismissed(""); void run({ kind: "prompt_plan", prompt, prompt_provider: provider }); }}>Review proposed edits</button></div>
    {matches && <div className="publish-confirm" role="region" aria-label="Proposed edits">
      <strong>{applied ? "These changes were applied to the project" : "These changes are ready for review"}</strong>
      <ol>{plan.result.commands?.map((command, i) => <li key={i}>{command}</li>)}</ol>
      <p>Scenes: {plan.result.scene_count_before} → {plan.result.scene_count_after}. Commands run in this order; scene numbers follow earlier changes.</p>
      {plan.result.warning && <p className="notice">{plan.result.warning}</p>}
      {applied ? <p role="status">Review a new plan to make further changes.</p> : stale && <p role="status">The project has changed. Review a new plan before applying edits.</p>}
      <div className="button-row">{!applied && <button className="button primary" disabled={!canRun || stale} onClick={() => void run({ kind: "prompt_edit", plan_job_id: plan.id })}>Apply reviewed edits</button>}<button className="button quiet" onClick={() => setDismissed(plan.id)}>Dismiss plan</button></div>
    </div>}
    <details><summary>Supported local commands and examples</summary><p className="muted">Przybliż scenę 2 · Oddal scenę 3 · Przenieś scenę 3 przed 1 · Podziel scenę 2 po 4 s · Muzyka 12% · Napisy klasyczne / filmowe · Zamień zdjęcie 2 na nazwa-pliku.jpg · Znajdź zdjęcie 2: Frombork cathedral. Separate commands with semicolons. A split can cut mid-sentence; preview the result.</p></details>
  </section>;
}
