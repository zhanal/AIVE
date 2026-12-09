"""Reproducible isolated cold/one-scene/warm export benchmark. No provider calls."""
from __future__ import annotations

import argparse
import json
import platform
import random
import shutil
import subprocess
import sys
import threading
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from app.config import Settings, binary, storage_path
from app.database import Database
from app.media import CREATE_FLAGS, inspect_media, probe, sha256
from app.worker import process_one, worker_lock


def create_slides(settings, database, project, count):
    """Unique, seeded city test patterns; never deduplicate 200 copies of a slide."""
    assets = []
    for index in range(count):
        rng = random.Random(1000 + index)
        image = Image.new("RGB", (1920, 1080), (22 + index % 25, 35, 60))
        draw = ImageDraw.Draw(image)
        for x in range(0, 1920, 80):
            top = rng.randrange(200, 650)
            draw.rectangle((x, top, x + 72, 930), fill=(rng.randrange(40, 100), 95, rng.randrange(100, 170)))
            for wx in range(x + 10, x + 60, 20):
                for wy in range(top + 15, 900, 36):
                    draw.rectangle((wx, wy, wx + 8, wy + 14), fill=(220, 170 + rng.randrange(60), 100))
        draw.rectangle((80, 70, 1840, 180), fill=(10, 20, 35))
        font = ImageFont.load_default(size=56)
        draw.text((110, 90), f"SLIDE {index + 1:03d} / {count} - RENDER BENCHMARK", font=font, fill="white")
        relative = f"projects/{project['id']}/assets/slide-{index + 1:03d}.png"
        path = storage_path(settings, relative)
        path.parent.mkdir(parents=True, exist_ok=True)
        image.save(path)
        kind, metadata = inspect_media(path, settings)
        assets.append(database.add_asset({"id": uuid.uuid4().hex, "project_id": project["id"],
                                         "name": path.name, "path": relative, "kind": kind,
                                         "size": path.stat().st_size, "sha256": sha256(path), "metadata": metadata},
                                        settings.max_project_bytes))
    return assets


def save_project(database, project):
    return database.update_project(project["id"], {key: project[key] for key in
                                   ("name", "topic", "script", "language", "settings", "version")})


def measure(settings, database, project, label):
    payload = {"project": project, "assets": database.assets(project["id"]), "command": {}}
    job = database.enqueue(project["id"], "render", payload, uuid.uuid4().hex)
    started = time.perf_counter()
    done = threading.Event()
    def monitor():
        while not done.wait(10):
            current = database.job(job["id"])
            print(f"{label}: {time.perf_counter() - started:.1f}s | {current['phase']}", flush=True)
    thread = threading.Thread(target=monitor, daemon=True)
    thread.start()
    try:
        assert process_one(database, settings)
    finally:
        elapsed = time.perf_counter() - started
        done.set()
        thread.join()
    finished = database.job(job["id"])
    if finished["status"] != "completed":
        raise RuntimeError(f"{label} failed: {finished['error']}")
    record = {"label": label, "seconds": elapsed, "job_id": job["id"], "result": finished["result"]}
    print(json.dumps({"label": label, "seconds": elapsed, "cache": finished["result"]["cache"],
                      "export_reused": finished["result"]["export_reused"]}), flush=True)
    return record


def validate_outputs(settings, records, scene_count, scene_frames, changed_index):
    expected = scene_count * scene_frames
    inspections, hashes = [], []
    for record in records[:2]:
        path = storage_path(settings, record["result"]["path"])
        details = probe(path)
        video = next(stream for stream in details["streams"] if stream["codec_type"] == "video")
        audio = next(stream for stream in details["streams"] if stream["codec_type"] == "audio")
        assert (video["width"], video["height"], video["r_frame_rate"]) == (1920, 1080, "30/1")
        assert video["codec_name"] == "h264" and audio["codec_name"] == "aac"
        assert int(video["nb_frames"]) == expected
        assert abs(float(video["duration"]) - expected / 30) < 1 / 30
        assert abs(float(audio["duration"]) - expected / 30) < .1
        # Picture packet hashes prove unchanged scenes survived assembly intact.
        process = subprocess.run([binary("ffmpeg"), "-v", "error", "-i", str(path), "-map", "0:v:0",
                                  "-c", "copy", "-bsf:v", "filter_units=pass_types=1-5", "-f", "framehash", "-"],
                                 capture_output=True, check=True, timeout=600, creationflags=CREATE_FLAGS)
        frames = [line.rsplit(",", 1)[-1].strip() for line in process.stdout.decode().splitlines()
                  if not line.startswith("#")]
        assert len(frames) == expected
        hashes.append(frames)
        inspections.append({"path": str(path), "frames": expected, "duration": float(video["duration"]),
                            "width": video["width"], "height": video["height"], "bytes": path.stat().st_size})
    first = changed_index * scene_frames
    last = first + scene_frames
    assert hashes[0][:first] == hashes[1][:first]
    assert hashes[0][last:] == hashes[1][last:]
    assert hashes[0][first:last] != hashes[1][first:last]
    for record in records[:2]:
        path = storage_path(settings, record["result"]["path"])
        print(f"Decoding all frames to validate {record['label']} (outside measured export time)", flush=True)
        subprocess.run([binary("ffmpeg"), "-v", "error", "-xerror", "-threads", "2", "-i", str(path),
                        "-map", "0:v:0", "-map", "0:a:0", "-f", "null", "-"],
                       check=True, timeout=1800, creationflags=CREATE_FLAGS)
    return {"outputs": inspections, "unchanged_picture_packets": expected - scene_frames,
            "changed_scene": changed_index + 1, "full_decode_passed": True}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scenes", type=int, default=200)
    parser.add_argument("--seconds", type=int, default=9)
    parser.add_argument("--parallel", type=int, choices=(1, 2), default=2)
    args = parser.parse_args()
    if not 2 <= args.scenes <= 200 or not 1 <= args.seconds <= 600 or args.scenes * args.seconds > 1800:
        parser.error("Use 2-200 scenes and a total duration of at most 1800 seconds.")
    directory = ROOT / ".logs" / ("bench-" + datetime.now().strftime("%Y%m%d-%H%M%S"))
    directory.mkdir(parents=True, exist_ok=False)
    if shutil.disk_usage(directory).free < 12 * 1024**3:
        raise RuntimeError("Allow at least 12 GiB free for this isolated benchmark.")
    settings = Settings(directory, render_parallel_scenes=args.parallel)
    settings.prepare()
    database = Database(settings.database)
    project = database.create_project("Isolated rendering benchmark")
    print(f"Evidence directory: {directory}", flush=True)
    assets = create_slides(settings, database, project, args.scenes)
    project["settings"].update(timing_mode="scenes", aspect_ratio="16:9", subtitles=True,
                               clips=[{"id": f"scene-{i + 1}", "asset_id": asset["id"], "duration": args.seconds,
                                       "effect": "zoom_in"} for i, asset in enumerate(assets)],
                               captions=[{"start": i * args.seconds + .1, "end": (i + 1) * args.seconds - .1,
                                          "text": f"Scene {i + 1}: independent rendering"} for i in range(args.scenes)])
    project = save_project(database, project)
    report = {"created_utc": datetime.now(timezone.utc).isoformat(), "platform": platform.platform(),
              "python": platform.python_version(), "scenes": args.scenes, "seconds_per_scene": args.seconds,
              "parallel_scenes": args.parallel, "content": f"{args.scenes} unique seeded synthetic city patterns; zoom; burned captions; silent AAC",
              "timing_scope": "process_one including durable job, SQL progress/cancellation, render, validation and completion; excludes input generation and post-run full decode",
              "records": []}
    evidence = directory / "results.json"
    def save():
        evidence.write_text(json.dumps(report, indent=2), encoding="utf-8")
    with worker_lock(settings):
        report["records"].append(measure(settings, database, project, "cold"))
        assert report["records"][0]["result"]["cache"]["visual_rendered"] == args.scenes
        assert report["records"][0]["result"]["cache"]["captions_rendered"] == args.scenes
        save()
        changed_index = min(124, args.scenes - 1)
        project["settings"]["clips"][changed_index]["effect"] = "zoom_out"
        project = save_project(database, project)
        report["records"].append(measure(settings, database, project, "one-slide-change"))
        changed = report["records"][1]["result"]["cache"]
        assert changed["visual_rendered"] == changed["captions_rendered"] == 1
        assert changed["visual_reused"] == changed["captions_reused"] == args.scenes - 1
        assert changed["audio_reused"] == 1
        save()
        report["records"].append(measure(settings, database, project, "unchanged"))
        assert report["records"][2]["result"]["export_reused"]
        save()
    report["validation"] = validate_outputs(settings, report["records"], args.scenes, args.seconds * 30, changed_index)
    save()
    print(f"COMPLETE: {evidence}", flush=True)


if __name__ == "__main__":
    main()
