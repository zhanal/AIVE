import { ConnectionCheck } from "@/components/connection-check";
import Link from "next/link";

export default function SetupPage() {
  return <main className="mx-auto max-w-2xl px-6 py-16">
    <Link className="text-link" href="/">← Back to the editor</Link>
    <p className="eyebrow mt-10">STAGE 1 / UNDERSTAND THE CONNECTION</p>
    <h1 className="mb-4 text-4xl font-semibold tracking-tight">Check your foundation.</h1>
    <p className="mb-8 leading-7 text-slate-600">This button makes a real HTTP request from the browser to your local FastAPI server. Open your browser&apos;s Network panel to inspect it.</p>
    <ConnectionCheck />
    <p className="mt-6 text-sm leading-6 text-slate-500">A successful health check means the API responds. The worker, media pipeline, and external providers have separate checks.</p>
  </main>;
}
