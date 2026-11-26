r"""Create four original sample slides, import through the API, and verify cache reuse.

Run from the project root with the API and worker already running:
  .\.venv\Scripts\python.exe scripts\Create-SceneDemo.py --verify
No external media, AI credits, or publishing calls are used.
"""

import argparse
import json
import time
from pathlib import Path

import httpx
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]


def font(size: int, bold=False):
    for name in (f"C:/Windows/Fonts/{'segoeuib' if bold else 'segoeui'}.ttf", "DejaVuSans.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            pass
    return ImageFont.load_default(size=size)


def make_slides(directory: Path):
    directory.mkdir(parents=True, exist_ok=True)
    titles = [("A city. A story.", "Four scenes to shape your next video."),
              ("Start with a question.", "Give each idea its own scene."),
              ("Look a little closer.", "A slow zoom brings a photograph to life."),
              ("Make your next move.", "Review the story. Export when it is ready.")]
    colours = [(28, 54, 61), (45, 66, 43), (85, 45, 42), (48, 42, 76)]
    paths = []
    for index, ((title, subtitle), colour) in enumerate(zip(titles, colours)):
        image = Image.new("RGB", (1280, 720), colour)
        draw = ImageDraw.Draw(image)
        accent = (222, 189, 123)
        draw.ellipse((860, 80, 1130, 350), fill=accent)
        # Original geometric city illustration; no channel artwork is copied.
        for building in range(13):
            x = building * 110 - 20
            height = 90 + ((building * 47 + index * 33) % 150)
            draw.rectangle((x, 720 - height, x + 86, 720), fill=(16, 29, 34))
            for row in range(height // 28 - 1):
                for column in range(3):
                    draw.rectangle((x + 13 + column * 23, 730 - height + row * 28,
                                    x + 21 + column * 23, 742 - height + row * 28), fill=accent)
        draw.text((72, 64), f"STORYBOARD DEMO  /  {index + 1:02}", font=font(22, True), fill=accent)
        draw.text((72, 268), title, font=font(57, True), fill=(250, 247, 235))
        draw.text((74, 354), subtitle, font=font(26), fill=(223, 225, 214))
        path = directory / f"scene-{index + 1}.png"
        image.save(path)
        paths.append(path)
    return paths


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify", action="store_true", help="Render cold, unchanged, and one-scene-changed versions.")
    args = parser.parse_args()
    paths = make_slides(ROOT / "storage" / "scene-demo-sources")
    with httpx.Client(base_url="http://127.0.0.1:8000", headers={"X-Editor-Request": "1"}, timeout=30) as client:
        def request(method, path, **kwargs):
            response = client.request(method, path, **kwargs)
            response.raise_for_status()
            return response.json()
        status = request("GET", "/api/status")
        if args.verify and not status["worker_online"]:
            raise SystemExit("Start the worker before running --verify.")
        project = request("POST", "/api/projects", json={"name": "Four-slide incremental demo"})
        assets = []
        for path in paths:
            with path.open("rb") as file:
                assets.append(request("POST", f"/api/projects/{project['id']}/assets", files={"file": (path.name, file, "image/png")}))
        command = {key: project[key] for key in ("name", "topic", "script", "language", "settings", "version")}
        command["settings"].update(timing_mode="scenes", aspect_ratio="16:9", subtitles=False,
                                   clips=[{"id": f"demo-scene-{i+1}", "asset_id": asset["id"], "duration": 4}
                                          for i, asset in enumerate(assets)])
        project = request("PUT", f"/api/projects/{project['id']}", json=command)
        evidence = {"project_id": project["id"], "project_name": project["name"], "runs": []}
        print(f"Imported four slides into {project['name']} ({project['id']}).", flush=True)
        if args.verify:
            def render(label):
                started = time.perf_counter()
                job = request("POST", f"/api/projects/{project['id']}/jobs", json={"kind": "render", "request_id": f"{project['id']}-{label}"})
                deadline = time.monotonic() + 600
                while job["status"] in {"queued", "running"}:
                    if time.monotonic() > deadline:
                        raise RuntimeError(f"Job {job['id']} is still running; inspect it before retrying.")
                    time.sleep(.5)
                    job = request("GET", f"/api/jobs/{job['id']}")
                if job["status"] != "completed":
                    raise RuntimeError(job["error"])
                record = {"label": label, "elapsed_seconds": round(time.perf_counter() - started, 3),
                          "job_id": job["id"], "result": job["result"]}
                evidence["runs"].append(record)
                print(json.dumps({"run": label, "seconds": record["elapsed_seconds"], "cache": job["result"]["cache"]}), flush=True)
                return record
            render("initial")
            unchanged = render("unchanged")
            assert unchanged["result"]["cache"]["visual_reused"] == 4
            command.update(version=project["version"], settings=project["settings"])
            command["settings"]["clips"][2]["effect"] = "zoom_in"
            project = request("PUT", f"/api/projects/{project['id']}", json=command)
            changed = render("scene-three-zoom")
            # Rerunning this demo can already have this exact zoom cached.
            assert changed["result"]["cache"]["visual_rendered"] <= 1
            assert changed["result"]["cache"]["visual_reused"] >= 3
            assert changed["result"]["cache"]["audio_reused"] == 1
        destination = ROOT / ".logs" / f"scene-demo-{project['id']}.json"
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_text(json.dumps(evidence, indent=2), encoding="utf-8")
        print(f"Evidence: {destination}", flush=True)


if __name__ == "__main__":
    main()
