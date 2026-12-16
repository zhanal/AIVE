import subprocess

import numpy as np
import pytest
from PIL import Image, ImageDraw

from app.config import binary
from app.media import CREATE_FLAGS
from app.photo_motion import photo_motion_filter


@pytest.mark.media
@pytest.mark.parametrize("effect", ["zoom_in", "zoom_out"])
def test_subpixel_motion_reduces_crop_jitter(tmp_path, effect):
    image = Image.new("RGB", (640, 360), "black")
    ImageDraw.Draw(image).rectangle((130, 75, 165, 110), fill="white")
    source = tmp_path / "feature.png"
    image.save(source)
    old_zoom = "1+0.15*min(on/179,1)" if effect == "zoom_in" else "1.15-0.15*min(on/179,1)"
    old = f"zoompan=z='{old_zoom}':x='iw/2-iw/zoom/2':y='ih/2-ih/zoom/2':d=1:s=640x360:fps=30"
    jitter = []
    for filter_graph in (old, photo_motion_filter(effect, 180)):
        result = subprocess.run([binary("ffmpeg"), "-hide_banner", "-loglevel", "error", "-nostdin",
                                 "-filter_threads", "1", "-loop", "1", "-framerate", "30", "-i", str(source),
                                 "-vf", filter_graph + ",format=gray", "-frames:v", "180", "-f", "rawvideo", "-"],
                                check=True, capture_output=True, timeout=60, creationflags=CREATE_FLAGS)
        frames = np.frombuffer(result.stdout, np.uint8).reshape(180, 360, 640)
        weights = frames.sum(axis=1, dtype=float)
        centers = (weights * np.arange(640)).sum(axis=1) / weights.sum(axis=1)
        jitter.append(np.diff(centers).std())
        if filter_graph != old:
            expected = (147.5, 121.625) if effect == "zoom_in" else (121.625, 147.5)
            assert np.allclose(centers[[0, -1]], expected, atol=.2)
            assert np.max(np.abs(np.diff(centers))) < .25
    assert jitter[1] < jitter[0] / 5
