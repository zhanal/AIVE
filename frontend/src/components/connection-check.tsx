"use client";

import { useState } from "react";

const apiBaseUrl = (
  process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://127.0.0.1:8000"
).replace(/\/$/, "");

type ConnectionStatus = "idle" | "checking" | "connected" | "unavailable";

const statusText: Record<ConnectionStatus, string> = {
  idle: "Ready to check",
  checking: "Checking connection…",
  connected: "Backend connected",
  unavailable: "Backend unavailable",
};

export function ConnectionCheck() {
  const [status, setStatus] = useState<ConnectionStatus>("idle");

  async function checkConnection() {
    setStatus("checking");

    try {
      const response = await fetch(`${apiBaseUrl}/health`, {
        cache: "no-store",
        signal: AbortSignal.timeout(5000),
      });
      if (!response.ok) throw new Error("The health request failed.");

      const result: unknown = await response.json();
      if (
        typeof result !== "object" ||
        result === null ||
        !("status" in result) ||
        result.status !== "ok" ||
        !("service" in result) ||
        result.service !== "ai-video-editor-api"
      ) {
        throw new Error("The server returned an unexpected response.");
      }
      setStatus("connected");
    } catch {
      setStatus("unavailable");
    }
  }

  return (
    <section aria-labelledby="connection-heading" className="rounded-2xl border border-emerald-200 bg-emerald-50 p-7">
      <p className="text-sm font-medium text-emerald-800">Workspace connection</p>
      <h2 id="connection-heading" className="mt-2 text-xl font-semibold">Check your setup</h2>
      <p className="mt-3 text-base leading-7 text-slate-600">
        Check that this page can reach the local API before we add editing tools.
      </p>
      <div className="mt-6 min-h-24" role="status" aria-live="polite">
        <p className={`font-semibold ${status === "unavailable" ? "text-red-800" : "text-emerald-900"}`}>
          {statusText[status]}
        </p>
        <p className="mt-2 text-sm leading-6 text-slate-600">
          {status === "connected"
            ? "The frontend and backend can communicate. Your foundation is working."
            : status === "unavailable"
              ? "Run scripts/Start-Backend.ps1 from the project root, then try again."
              : "Start both development servers, then check the connection."}
        </p>
      </div>
      <button
        type="button"
        onClick={checkConnection}
        disabled={status === "checking"}
        className="mt-4 w-full rounded-xl bg-emerald-800 px-5 py-3 text-base font-medium text-white transition-colors hover:bg-emerald-900 disabled:cursor-wait disabled:opacity-70"
      >
        {status === "checking" ? "Checking…" : "Check connection"}
      </button>
      <a className="mt-5 inline-block text-sm font-medium text-emerald-900 underline underline-offset-4" href={`${apiBaseUrl}/docs`} target="_blank" rel="noreferrer">
        Open API documentation
      </a>
    </section>
  );
}
