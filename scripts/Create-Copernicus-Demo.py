r"""Create a real demo through the running local API/worker; no paid services or publishing.

Run from the repo: .venv\Scripts\python.exe scripts\Create-Copernicus-Demo.py
Use --project ID to resume a previously created demo (speech/image cache is reused).
"""

import argparse
import json
import time
import uuid
from pathlib import Path

import httpx

ESSAY = """Mikołaj Kopernik urodził się w Toruniu w tysiąc czterysta siedemdziesiątym trzecim roku. Jego dociekliwość miała zmienić sposób, w jaki ludzie rozumieją miejsce Ziemi we wszechświecie.

W Krakowie poznawał matematykę i astronomię. Studia w Akademii Krakowskiej dały mu podstawy do dalszych poszukiwań. Później kontynuował naukę we Włoszech.

Przez wiele lat mieszkał we Fromborku. Łączył obserwacje nieba z obowiązkami kanonika, pracą lekarza i sprawami administracyjnymi. Astronomia była częścią jego szerokich zainteresowań.

Według modelu Kopernika Ziemia obraca się wokół własnej osi i krąży wokół Słońca. Ta koncepcja pozwalała inaczej wyjaśnić obserwowane ruchy planet.

W tysiąc pięćset czterdziestym trzecim roku ukazało się jego dzieło, De revolutionibus orbium coelestium. Książkę wydrukowano w Norymberdze. Przedstawiała matematyczne podstawy nowego obrazu świata.

Kopernik zmarł w tym samym roku. Jego praca stała się punktem wyjścia dla kolejnych pokoleń badaczy. To historia odwagi zadawania pytań i cierpliwego szukania odpowiedzi."""


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--project")
    args = parser.parse_args()
    output = Path(__file__).resolve().parents[1] / ".logs" / "copernicus-demo"
    output.mkdir(parents=True, exist_ok=True)
    client = httpx.Client(base_url="http://127.0.0.1:8000", headers={"X-Editor-Request": "1"}, timeout=30)

    def request(method, url, body=None):
        response = client.request(method, url, json=body)
        if response.is_error:
            raise RuntimeError(f"Editor API {response.status_code}: {response.text[:1000]}")
        response.raise_for_status()
        return response.json()

    project = request("GET", f"/api/projects/{args.project}")["project"] if args.project else request("POST", "/api/projects", {"name": "Mikołaj Kopernik — narrated demo"})
    project_id = project["id"]
    (output / "project-id.txt").write_text(project_id, encoding="utf-8")
    print("PROJECT", project_id, flush=True)
    edit = project["settings"]
    edit.update(aspect_ratio="16:9", fit="contain", music_volume=.16, subtitle_style="classic")
    command = {key: project[key] for key in ("name", "version", "topic", "script", "language", "settings")}
    command.update(topic="Mikołaj Kopernik", script=ESSAY, language="pl", settings=edit)
    request("PUT", f"/api/projects/{project_id}", command)
    results = {}

    def job(label, kind, **kwargs):
        started = time.monotonic()
        queued = request("POST", f"/api/projects/{project_id}/jobs", {"kind": kind, "request_id": uuid.uuid4().hex, **kwargs})
        phase = None
        while time.monotonic() - started < 2400:
            current = request("GET", f"/api/jobs/{queued['id']}")
            if current["phase"] != phase:
                phase = current["phase"]
                print(label, current["status"], round(current["progress"]), phase, flush=True)
            if current["status"] in {"completed", "failed", "cancelled"}:
                results[label] = {"job_id": current["id"], "elapsed_seconds": round(time.monotonic() - started, 3), **current}
                (output / "results.json").write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
                if current["status"] != "completed":
                    raise RuntimeError(current["error"])
                print(label, "DONE", results[label]["elapsed_seconds"], current["result"].get("cache", {}), flush=True)
                return current
            time.sleep(2)
        raise TimeoutError("Demo job still running; inspect the editor job history before retrying.")

    job("story", "build_story", voice_provider="local", include_music=True)
    job("classic", "render")
    job("cinematic_prompt", "prompt_edit", prompt="Napisy filmowe")
    job("cinematic", "render")
    job("one_scene_prompt", "prompt_edit", prompt="Przybliż scenę 2")
    job("one_scene_edit", "render")
    detail = request("GET", f"/api/projects/{project_id}")
    (output / "project.json").write_text(json.dumps(detail, ensure_ascii=False, indent=2), encoding="utf-8")
    print("DEMO READY", output, flush=True)


if __name__ == "__main__":
    main()
