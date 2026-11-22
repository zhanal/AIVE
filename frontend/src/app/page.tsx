import { ConnectionCheck } from "@/components/connection-check";

export default function Home() {
  return (
    <div className="min-h-screen">
      <header className="border-b border-slate-200 bg-white">
        <div className="mx-auto flex max-w-5xl items-center justify-between gap-4 px-6 py-5">
          <a className="flex items-center gap-3 font-semibold tracking-tight" href="/">
            <span aria-hidden="true" className="flex h-9 w-9 items-center justify-center rounded-xl bg-emerald-800 text-white">▶</span>
            AI Video Editor
          </a>
          <span className="rounded-full bg-slate-100 px-3 py-1.5 text-sm text-slate-600">Local workspace</span>
        </div>
      </header>

      <main className="mx-auto max-w-5xl px-6 py-12 sm:py-20">
        <p className="mb-5 text-sm font-semibold uppercase tracking-widest text-emerald-800">A small start. A complete story.</p>
        <h1 className="max-w-3xl text-4xl font-semibold leading-tight tracking-tight sm:text-6xl">
          Your video workspace<br className="hidden sm:block" /> starts here.
        </h1>
        <p className="mt-6 max-w-2xl text-lg leading-8 text-slate-600">
          A focused editor for short, narrated videos. We&apos;re building it one
          working step at a time, starting with the connection behind the scenes.
        </p>

        <div className="mt-12 grid items-start gap-6 md:grid-cols-2">
          <ConnectionCheck />
          <section aria-labelledby="scope-heading" className="rounded-2xl border border-slate-200 bg-white p-7">
            <p className="text-sm font-medium text-slate-500">The first version</p>
            <h2 id="scope-heading" className="mt-2 text-xl font-semibold">One simple editing flow</h2>
            <ol className="mt-6 space-y-4 text-base leading-6 text-slate-600">
              <li><strong className="font-medium text-slate-900">Bring your clips.</strong> Choose their order.</li>
              <li><strong className="font-medium text-slate-900">Shape the story.</strong> Review the script and narration.</li>
              <li><strong className="font-medium text-slate-900">Make it yours.</strong> Export a vertical MP4 with subtitles.</li>
            </ol>
            <p className="mt-7 border-t border-slate-100 pt-5 text-sm leading-6 text-slate-500">
              Planned output: 30–60 seconds · 9:16 · 1080p<br />
              Uploading and rendering will arrive in later stages.
            </p>
          </section>
        </div>

        <footer className="mt-12 flex flex-wrap items-center justify-between gap-3 border-t border-slate-200 pt-6 text-sm text-slate-600">
          <span>Stage 1 · Project foundation</span>
          <a className="underline decoration-slate-300 underline-offset-4 hover:text-emerald-800" href="https://github.com/bustler-asia/video_editor">Project repository</a>
        </footer>
      </main>
    </div>
  );
}
