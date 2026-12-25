#!/usr/bin/env python3
"""Run local render-qa and extract chronological proof from a single vertical master."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import subprocess
import sys

def run(*args):
    return subprocess.run([str(x) for x in args], check=True, capture_output=True, text=True).stdout

def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("master", type=Path)
    cli.add_argument("output", type=Path, help="new review folder inside the active job")
    cli.add_argument("--at", action="append", type=float, default=[], help="seconds to inspect at full frame rate, repeatable")
    cli.add_argument("--qa", type=Path, default=Path(__file__).resolve().parent/"qa.py")
    a = cli.parse_args()
    video = a.master.expanduser().resolve(strict=True)
    report = a.output.expanduser().resolve()
    qa = a.qa.expanduser()
    if not qa.is_file():
        cli.error("render-qa missing. Point --qa at its qa.py.")
    meta = json.loads(run("ffprobe", "-v", "error", "-select_streams", "v:0", "-show_streams", "-show_format", "-of", "json", video))
    if not meta["streams"]:
        cli.error("No video stream")
    v = meta["streams"][0]
    duration = float(v.get("duration") or meta["format"]["duration"])
    num, den = map(int, v["avg_frame_rate"].split("/"))
    fps = num / den
    if any(not 0 <= t < duration for t in a.at):
        cli.error("Choose timestamps inside the video")
    if report.exists():
        cli.error("Use a new review directory to preserve earlier evidence")
    report.mkdir(parents=True)
    digest = hashlib.sha256()
    with video.open("rb") as f:
        for chunk in iter(lambda: f.read(1048576), b""):
            digest.update(chunk)
    (report/"master.sha256").write_text(f"{digest.hexdigest()}  {video}\n")
    (report/"probe.json").write_text(json.dumps(meta, indent=2))
    # Keep frame zero and then the first decoded frame at each even second.
    # Split long edits into pages of at most 36 images.
    def sheet(expr, tiles, size, name, seek=(), limit=()):
        filters = f"{expr},scale={size}:-2,tile={tiles}:padding=3:color=0x343434"
        run("ffmpeg", "-nostdin", "-v", "error", "-xerror", *seek, "-i", video, *limit, "-an", "-vf", filters,
            "-fps_mode", "vfr", "-q:v", "2", report/name)
    cols = min(6, max(1, math.ceil(duration / 2)))
    rows = min(6, max(1, math.ceil(duration / (2*cols))))
    sheet(r"select=eq(n\,0)+gt(floor(t/2)\,floor(prev_t/2))", f"{cols}x{rows}", 216, "contact-%02d.jpg")
    for i, t in enumerate(a.at, 1):
        start = max(0, t-12/fps)
        sheet("trim=end_frame=24", "6x4", 180, f"detail-{i:02d}-{t:.3f}s.jpg", ("-ss", f"{start:.6f}"), ("-frames:v", "1"))
    if not list(report.glob("contact-*.jpg")) or len(list(report.glob("detail-*.jpg"))) != len(a.at):
        raise RuntimeError("Incomplete review sheets")
    print(f"{v['width']}x{v['height']} {fps:.3f} fps • {duration:.3f} s • {report}")
    result = subprocess.run([sys.executable, str(qa), str(video)], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    (report/"qa.txt").write_text(result.stdout)
    print(result.stdout)
    if result.returncode:
        return result.returncode
    if (v["width"], v["height"]) != (1080,1920) or abs(fps-30) > .01:
        print("Check the dimensions and frame rate against this brief. The style default is 1080×1920 at 30 fps.")
    print("Open the sheets and check the audio before handoff.")
    return 0

if __name__ == "__main__":
    try:
        sys.exit(main())
    except subprocess.CalledProcessError as err:
        sys.exit(err.stderr or str(err))
