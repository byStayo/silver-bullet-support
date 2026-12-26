"""Test the public desktop's offline editing tools with a generated movie and a test tone."""

import json
import math
import os
from pathlib import Path
import subprocess
import sys
import tempfile


def check(bundle, root):
    os.environ.update(SILVER_BULLET_BUNDLE=str(bundle), SILVER_BULLET_DATA=str(root))
    sys.path.insert(0, str(bundle / "program"))
    from desktop import home

    studio = root / "Studio"
    home.install(bundle / "program", studio)
    os.environ.update(home.environment(48731))
    sys.path.insert(0, str(studio))
    from tools import cut_room_media as media, inspo_grade, reel_color, cut_room_watch as watch
    from tools.prepare_match_grade import audio_hash

    cfg = media.config()
    for name in ("ffmpeg", "ffprobe"):
        assert Path(cfg[name]).parent.samefile(bundle / "bin")
    assert inspo_grade.packaged().parent.samefile(studio / "tools" / "inspo-runtime")

    def ffmpeg(*args):
        return subprocess.check_output(
            [cfg["ffmpeg"], "-v", "error", "-nostdin", "-threads", "2", *args], timeout=90
        )

    folder = root / "Two shots"
    folder.mkdir()
    movie = folder / "source.mp4"
    guide = root / "Test target.mp4"
    output = root / "Finished.mp4"
    # A bright marker jumps from left to right at the first frame of the second shot.
    chart = (
        "testsrc2=size=720x1280:rate=30:duration=1,"
        "eq=contrast=0.74:saturation=0.50:brightness=-0.04,"
        "drawbox=0:0:iw:240:0x202020:t=fill,"
        "drawbox=90:50:140:140:0xdddddd:t=fill:enable='lt(n,15)',"
        "drawbox=490:50:140:140:0xdddddd:t=fill:enable='gte(n,15)'"
    )
    h264 = ["-c:v", "libx264", "-threads", "2", "-bf", "0", "-pix_fmt", "yuv420p"]
    ffmpeg("-f", "lavfi", "-i", chart, "-f", "lavfi", "-i",
           "sine=frequency=400:duration=1:sample_rate=48000", *h264, "-c:a", "aac", "-ac", "2", movie)
    ffmpeg("-i", movie, "-vf", "eq=brightness=0.04:contrast=1.03:saturation=1.08",
           *h264, "-c:a", "copy", guide)
    original, target = watch.digest(movie), watch.digest(guide)

    if os.name == "nt":
        raw = root / "Samples.rgb"
        ffmpeg("-i", movie, "-vf", "scale=180:320", "-frames:v", "3",
               "-pix_fmt", "rgb24", "-f", "rawvideo", raw)
        helper = bundle / "helpers" / "CutRoomVision.exe"
        frames = json.loads(subprocess.check_output(
            [helper, raw, "180", "320", "3"], cwd=studio, timeout=120
        ))
        assert len(frames) == 3 and math.isfinite(frames[1]["aesthetic"])
        assert isinstance(frames[1]["subjects"], list)
        print("The installed vision helper analyzed three generated frames offline.")

    shots = [{"first": 0, "end": 15, "referenceShot": 0},
             {"first": 15, "end": 30, "referenceShot": 1}]
    match = dict(originalReferenceStarts=[0, 0.5], originalReferenceDuration=1,
                 reference=dict(revision=target), shots=shots, aperture=None, timing=True)
    marks = [{}, {}]
    # This is the same shared path used by shot_finish.finish_plate for new edits.
    reel_color.finish(cfg, root, folder, match, guide, output, marks, print, fmt="9:16")
    profiles = [mark["finish"]["9:16"] for mark in marks]
    assert all(p["sight"] and not p["checks"][-1]["veto"] for p in profiles)
    assert [p["transfer"]["referenceShot"] for p in profiles] == [0, 1]
    assert watch.digest(movie) == original and watch.digest(guide) == target
    assert watch.digest(output) == profiles[0]["outputSHA"]
    assert profiles[0]["cameraPlateSHA"] == original
    assert profiles[0]["distance"] <= 0.012
    assert media.play_info(cfg, output, 30) == (30, 720, 1280)
    assert audio_hash(cfg, movie) == audio_hash(cfg, output)
    # Check the cut in the decoded movie independently of the renderer's receipt.
    for path in (movie, output):
        pixels = ffmpeg("-i", path, "-vf", "scale=72:128", "-pix_fmt", "gray", "-f", "rawvideo", "-")
        assert len(pixels) == 30 * 72 * 128
        for frame in range(30):
            row = (frame * 128 + 12) * 72
            difference = pixels[row + 16] - pixels[row + 56]
            assert difference > 90 if frame < 15 else difference < -90
    print("Passed 30 decoded portrait frames, cut at frame 15, intact audio and unchanged originals.")
    print("Verified the installed shot color renderer and both shot checks.",
          "Maximum decoded color error:", profiles[0]["distance"])


if __name__ == "__main__":
    application = Path(sys.argv[1]).resolve()
    bundle = application if os.name == "nt" else application / "Contents/Resources"
    with tempfile.TemporaryDirectory(prefix="Silver Bullet offline ") as temp:
        check(bundle, Path(temp).resolve())
