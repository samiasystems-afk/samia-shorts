#!/usr/bin/env python3
"""
render-qa — verify a rendered video master before it is ever called "delivered".

Every gate here exists because a real render shipped broken once:
  FREEZE  — `-t` binds per output and overlay repeats its last frame, so a cut
            can end on a still image at exit code 0.
  DUPES   — 50% dupes at 60fps usually means real 30fps doubled.
  AUDIO   — a chime mixed 20 dB under the voice measures fine as "has audio".
  BLACK   — a bad concat leaves black between segments.

Usage:
  qa.py VIDEO [--expect WxH] [--expect-fps N] [--target-lufs N]
              [--min-duration SEC] [--json]

Exit 0 = every gate PASS. Exit 1 = at least one FAIL. Exit 2 = could not run.
"""

import argparse
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

FREEZE_MAX_S = 1.0      # a frozen run longer than this is a defect, not a hold
BLACK_MAX_S = 0.5
DUPE_WARN_RATIO = 0.40
LUFS_TOLERANCE = 3.0    # +/- dB around the target


def run(cmd):
    return subprocess.run(cmd, capture_output=True, text=True)


def probe(path):
    r = run(["ffprobe", "-v", "error", "-print_format", "json",
             "-show_streams", "-show_format", str(path)])
    if r.returncode != 0:
        return None
    return json.loads(r.stdout)


def parse_fps(rate):
    """'60000/1001' -> 59.94"""
    try:
        num, den = rate.split("/")
        return round(int(num) / int(den), 3) if int(den) else 0.0
    except (ValueError, ZeroDivisionError, AttributeError):
        return 0.0


class Report:
    def __init__(self):
        self.rows = []

    def add(self, gate, status, detail):
        self.rows.append({"gate": gate, "status": status, "detail": detail})

    def passed(self):
        return not any(r["status"] == "FAIL" for r in self.rows)

    def render(self):
        width = max(len(r["gate"]) for r in self.rows)
        lines = []
        for r in self.rows:
            mark = {"PASS": "PASS", "FAIL": "FAIL", "WARN": "WARN"}[r["status"]]
            lines.append(f"  {mark:4}  {r['gate']:<{width}}  {r['detail']}")
        return "\n".join(lines)


def gate_container(rep, path, args):
    info = probe(path)
    if info is None:
        rep.add("container", "FAIL", "ffprobe could not read the file")
        return None, None, None

    v = next((s for s in info["streams"] if s["codec_type"] == "video"), None)
    a = next((s for s in info["streams"] if s["codec_type"] == "audio"), None)
    dur = float(info["format"].get("duration", 0) or 0)
    size_mb = int(info["format"].get("size", 0) or 0) / 1_048_576

    if v is None:
        rep.add("container", "FAIL", "no video stream")
        return None, None, None

    w, h = v.get("width"), v.get("height")
    fps = parse_fps(v.get("avg_frame_rate", "0/0"))
    nominal = parse_fps(v.get("r_frame_rate", "0/0"))
    # 30 Nov 2026: chunked renders joined with concat -c copy left ~57 ms gaps per join; avg fps fell to 29.8
    # and the picture slid ~0.5 s behind the voice by the end while both streams still ENDED together.
    if nominal and fps and abs(fps - nominal) / nominal > 0.002:
        rep.add("timebase", "FAIL", f"average {fps:.3f} fps vs nominal {nominal:.3f}: timestamp gaps, picture drifts against the audio (re-time with setpts=N/(FPS*TB))")
    else:
        rep.add("timebase", "PASS", f"average fps matches nominal {nominal}")
    rep.add("container", "PASS",
            f"{w}x{h} @ {fps}fps  {dur:.2f}s  {size_mb:.1f} MB  "
            f"{v.get('codec_name')}/{v.get('pix_fmt')}")

    if args.expect:
        want_w, want_h = (int(x) for x in args.expect.lower().split("x"))
        if (w, h) == (want_w, want_h):
            rep.add("resolution", "PASS", f"matches {want_w}x{want_h}")
        else:
            rep.add("resolution", "FAIL",
                    f"got {w}x{h}, brief says {want_w}x{want_h}")

    if args.expect_fps:
        if abs(fps - args.expect_fps) <= 0.5:
            rep.add("fps", "PASS", f"{fps} matches {args.expect_fps}")
        else:
            rep.add("fps", "FAIL", f"got {fps}, brief says {args.expect_fps}")

    if args.min_duration:
        if dur >= args.min_duration:
            rep.add("duration", "PASS", f"{dur:.2f}s >= {args.min_duration}s")
        else:
            rep.add("duration", "FAIL",
                    f"{dur:.2f}s is short of {args.min_duration}s — "
                    "a truncated render exits 0")

    if a is None:
        rep.add("audio-stream", "FAIL", "no audio stream in the master")
    else:
        rep.add("audio-stream", "PASS",
                f"{a.get('codec_name')} {a.get('channels')}ch "
                f"{a.get('sample_rate')}Hz")
    return dur, a, v


def gate_sync(rep, path, video, audio, tol_ms, drift_ms):
    """A/V sync. Added 1 Aug 2026 after a delivered cut shipped with audible
    voice lag and every existing gate passed it — nothing here ever measured
    sync, so the defect was invisible to QA and only Yousif caught it.

    Two distinct failures, two different causes:
      offset — the streams do not START together. Classic `-ss` before `-i`
               without `setpts=PTS-STARTPTS`, or a concat that kept the
               source PTS. Constant lag for the whole video.
      drift  — the streams start together and END apart. VFR source (Screen
               Studio), a wrong -r, or concatenated chunks whose audio and
               video rounded differently. Lag grows as it plays, so the
               opening looks fine and the end is unwatchable.
    """
    if video is None or audio is None:
        rep.add("av-sync", "FAIL", "cannot check sync without both streams")
        return

    def f(stream, key, default=0.0):
        try:
            return float(stream.get(key) or default)
        except (TypeError, ValueError):
            return default

    v_start, a_start = f(video, "start_time"), f(audio, "start_time")
    offset_ms = (a_start - v_start) * 1000.0
    if abs(offset_ms) <= tol_ms:
        rep.add("av-sync-offset", "PASS",
                f"streams start within {offset_ms:+.0f} ms (tol {tol_ms:.0f})")
    else:
        rep.add("av-sync-offset", "FAIL",
                f"audio starts {offset_ms:+.0f} ms from video (tol {tol_ms:.0f}) — "
                "constant lag for the whole cut. Check for `-ss` before `-i` "
                "without setpts=PTS-STARTPTS, or a concat that kept source PTS")

    v_dur, a_dur = f(video, "duration"), f(audio, "duration")
    if v_dur and a_dur:
        d_ms = (a_dur - v_dur) * 1000.0
        if abs(d_ms) <= drift_ms:
            rep.add("av-sync-drift", "PASS",
                    f"streams end within {d_ms:+.0f} ms (tol {drift_ms:.0f})")
        else:
            rep.add("av-sync-drift", "FAIL",
                    f"audio is {d_ms:+.0f} ms longer/shorter than video "
                    f"(tol {drift_ms:.0f}) — lag GROWS through the cut, so the "
                    "opening will sound fine and the end will not. Snap to the "
                    "fps grid and use PCM chunks before concat")
    else:
        rep.add("av-sync-drift", "WARN",
                "stream durations not reported — check the tail by ear")


def gate_freeze(rep, path, dur):
    """The last-frame-repeat bug: exits 0, looks like a finished render."""
    r = run(["ffmpeg", "-v", "info", "-i", str(path),
             "-vf", f"freezedetect=n=-60dB:d={FREEZE_MAX_S}",
             "-map", "0:v:0", "-f", "null", "-"])
    # Walk the log in order. freezedetect emits freeze_start, then freeze_end
    # when the picture moves again. A freeze that runs to EOF emits a start
    # and NO end -- that unmatched start is precisely the defect signature.
    events = re.findall(r"freeze_(start|end):\s*([\d.]+)", r.stderr)
    spans, open_start = [], None
    for kind, value in events:
        if kind == "start":
            open_start = float(value)
        elif open_start is not None:
            spans.append((open_start, float(value) - open_start))
            open_start = None

    if open_start is not None:
        rep.add("freeze", "FAIL",
                f"ENDS FROZEN from {open_start:.2f}s to the end ({dur:.2f}s) — "
                "overlay ran past its input, or -t truncated this output")
        return

    if not spans:
        rep.add("freeze", "PASS", f"no frozen run longer than {FREEZE_MAX_S}s")
        return

    # A static screen recording is legitimately frozen for seconds at a time,
    # so a mid-clip freeze is only worth a WARN.
    worst = max(d for _, d in spans)
    if worst >= 4.0:
        where = ", ".join(f"{s:.2f}s" for s, _ in spans[:4])
        rep.add("freeze", "WARN",
                f"{len(spans)} static run(s), longest {worst:.2f}s at {where} "
                "— normal for screen recording, confirm it is intentional")
    else:
        rep.add("freeze", "PASS",
                f"{len(spans)} short static run(s), longest {worst:.2f}s, none at the tail")


def gate_black(rep, path):
    r = run(["ffmpeg", "-v", "info", "-i", str(path),
             "-vf", f"blackdetect=d={BLACK_MAX_S}:pic_th=0.98",
             "-map", "0:v:0", "-f", "null", "-"])
    hits = re.findall(r"black_start:([\d.]+) black_end:([\d.]+)", r.stderr)
    # A black frame at 0.0 is a legitimate fade-in.
    real = [(float(s), float(e)) for s, e in hits if float(s) > 0.3]
    if not real:
        rep.add("black", "PASS", f"no black run longer than {BLACK_MAX_S}s")
    else:
        where = ", ".join(f"{s:.2f}-{e:.2f}s" for s, e in real[:4])
        rep.add("black", "FAIL", f"{len(real)} black gap(s): {where}")


def gate_white(rep, path):
    """An empty card renders as a blank white frame; blackdetect cannot see it (60 s short, 17 Dec:
    a 0.23 s white gap passed all 9 gates). Negate the picture and reuse blackdetect."""
    r = run(["ffmpeg", "-v", "info", "-i", str(path),
             "-vf", "negate,blackdetect=d=0.2:pic_th=0.98",
             "-map", "0:v:0", "-f", "null", "-"])
    hits = [(float(s), float(e)) for s, e in re.findall(r"black_start:([\d.]+) black_end:([\d.]+)", r.stderr)]
    if not hits:
        rep.add("white", "PASS", "no blank white run longer than 0.2s")
    else:
        rep.add("white", "FAIL", f"{len(hits)} blank white gap(s): " + ", ".join(f"{s:.2f}-{e:.2f}s" for s, e in hits[:4]))


def gate_loudness(rep, path, audio, target):
    if audio is None:
        return
    r = run(["ffmpeg", "-v", "info", "-i", str(path),
             "-map", "0:a:0", "-af", "ebur128=peak=true",
             "-f", "null", "-"])
    m = re.search(r"I:\s*(-?[\d.]+)\s*LUFS", r.stderr.split("Summary")[-1])
    peak = re.search(r"Peak:\s*(-?[\d.]+)\s*dBFS", r.stderr.split("Summary")[-1])
    if not m:
        rep.add("loudness", "WARN", "ebur128 returned no integrated value")
        return
    lufs = float(m.group(1))
    peak_s = f", true peak {peak.group(1)} dBFS" if peak else ""

    if lufs < -70:
        rep.add("loudness", "FAIL", f"{lufs} LUFS — the master is effectively silent")
    elif abs(lufs - target) <= LUFS_TOLERANCE:
        rep.add("loudness", "PASS", f"{lufs} LUFS (target {target}){peak_s}")
    else:
        rep.add("loudness", "FAIL",
                f"{lufs} LUFS is {abs(lufs - target):.1f} dB off target "
                f"{target}{peak_s} — solve for the gain, do not guess it")


def gate_dupes(rep, path, dur):
    """50% dupes at 60 usually means real 30 doubled."""
    if dur and dur > 240:
        rep.add("dupes", "WARN", "skipped — clip over 4 min, run manually if suspect")
        return
    r = run(["ffmpeg", "-v", "info", "-i", str(path),
             "-vf", "mpdecimate", "-map", "0:v:0", "-f", "null", "-"])
    # ffmpeg prints `frame=` on every progress tick; the LAST one is the real total.
    # Taking the first match reported the count at the first tick as the whole file.
    ticks = re.findall(r"frame=\s*(\d+)", r.stderr)
    kept = int(ticks[-1]) if ticks else 0
    info = probe(path)
    v = next((s for s in info["streams"] if s["codec_type"] == "video"), {})
    total = int(v.get("nb_frames") or 0)
    if not total and dur:
        total = int(dur * parse_fps(v.get("avg_frame_rate", "0/0")))
    if not total or not kept:
        rep.add("dupes", "WARN", "could not count frames")
        return
    ratio = 1 - (kept / total)
    detail = f"{ratio:.0%} duplicate frames ({kept}/{total} unique)"
    if ratio >= DUPE_WARN_RATIO:
        rep.add("dupes", "WARN",
                detail + " — measure at the candidate fps before re-encoding")
    else:
        rep.add("dupes", "PASS", detail)


def _gray_frame(path, t, w=270, h=480):
    r = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{t:.2f}", "-i", str(path),
                        "-frames:v", "1", "-vf", f"scale={w}:{h},format=gray",
                        "-f", "rawvideo", "-"], capture_output=True)
    return r.stdout if len(r.stdout) == w * h else None


def _picture_box(frame, w, h, lit=10, row_min=0.3):
    """Largest run of rows that are mostly lit = the shown video picture on a dark canvas.
    Title and caption rows are sparse text, so they fall below row_min."""
    rows = [sum(1 for x in range(w) if frame[y * w + x] > lit) / w for y in range(h)]
    best, start, gap = (0, 0), None, 0
    for y, f in enumerate(rows + [0]):
        if f >= row_min:
            start, gap = (y if start is None else start), 0
        elif start is not None:
            gap += 1
            if gap > 3:
                end = y - gap + 1
                if end - start > best[1] - best[0]:
                    best = (start, end)
                start, gap = None, 0
    top, bottom = best
    if bottom - top < h * 0.15:
        return None
    cols = [x for x in range(w)
            if sum(1 for y in range(top, bottom) if frame[y * w + x] > lit) / (bottom - top) >= 0.5]
    if not cols:
        return None
    return {"top": top, "bottom": bottom, "left": cols[0], "right": cols[-1] + 1, "rows": rows}


def gate_frame(rep, path, dur, source_aspect, captions_below):
    """No-crop + captions-below. Born 12 Nov 2026: he rejected v2 of the car short for
    cutting his frame ("do not like that you cut ... bring it in with good space, transcript
    under that"). Calibrated on that pair: v2 (864x1120 inset, captions over the picture) FAILs,
    v3 (648x1152 = whole 9:16 frame, captions under) PASSes.

    Measures the lit picture box on the dark canvas in 6 sampled frames and compares its
    width/height to the source. A full-bleed zoom (no canvas) cannot be measured this way:
    then the box is the whole render and the gate reports what it can."""
    if not dur:
        return
    W, H = 270, 480
    info = probe(path)
    v = next((s for s in info["streams"] if s["codec_type"] == "video"), {})
    if v.get("width") and v.get("height"):
        W, H = 270, round(270 * int(v["height"]) / int(v["width"]))
    boxes, below = [], 0
    for i in range(6):
        t = dur * (0.1 + 0.8 * i / 5)
        fr = _gray_frame(path, t, W, H)
        box = _picture_box(fr, W, H) if fr else None
        if not box:
            continue
        boxes.append(box)
        under = box["rows"][box["bottom"] + 2:]
        if any(0.005 < f < 0.3 for f in under):
            below += 1
    if not boxes:
        rep.add("no-crop", "WARN", "could not find a picture box in sampled frames")
        return
    aspects = sorted((b["right"] - b["left"]) / (b["bottom"] - b["top"]) for b in boxes)
    aspect = aspects[len(aspects) // 2]
    off = abs(aspect - source_aspect) / source_aspect
    detail = f"shown picture aspect {aspect:.3f} vs source {source_aspect:.3f} ({off:.0%} off)"
    rep.add("no-crop", "PASS" if off <= 0.06 else "FAIL",
            detail if off <= 0.06 else detail + " — the frame is cropped; show the whole frame")
    if captions_below:
        ok = below >= max(1, len(boxes) // 2)
        rep.add("captions-below", "PASS" if ok else "FAIL",
                f"caption text under the picture in {below}/{len(boxes)} sampled frames"
                + ("" if ok else " — captions are not under the frame (overlaid or missing)"))


MANUAL = [
    "Arabic text is shaped and joined — no tofu boxes, no unjoined letters",
    "No overlay or panel touches his face at ANY point (his PiP grows through a take)",
    "Burned captions cover the hook only, and quote him verbatim",
    "Captions sit inside the safe area, readable against what is behind them",
]


def main():
    p = argparse.ArgumentParser()
    p.add_argument("video")
    p.add_argument("--expect", help="expected resolution, e.g. 3840x2160")
    p.add_argument("--expect-fps", type=float)
    p.add_argument("--min-duration", type=float)
    p.add_argument("--target-lufs", type=float, default=-14.0)
    p.add_argument("--sync-tol-ms", type=float, default=40.0,
                   help="max audio/video START offset. 40 ms ~= 1 frame")
    p.add_argument("--drift-tol-ms", type=float, default=100.0,
                   help="max audio/video END difference (progressive drift)")
    p.add_argument("--source", help="raw/source clip: enables the no-crop gate (its aspect is the reference)")
    p.add_argument("--source-aspect", help="reference aspect instead of --source, e.g. 9:16")
    p.add_argument("--captions-below", action="store_true",
                   help="also require caption text under the picture (shorts with under-frame captions)")
    p.add_argument("--json", action="store_true")
    args = p.parse_args()

    for tool in ("ffmpeg", "ffprobe"):
        if not shutil.which(tool):
            print(f"render-qa: {tool} not on PATH", file=sys.stderr)
            return 2

    path = Path(args.video).expanduser()
    if not path.exists():
        print(f"render-qa: no such file: {path}", file=sys.stderr)
        return 2

    rep = Report()
    dur, audio, video = gate_container(rep, path, args)
    if dur is not None:
        gate_sync(rep, path, video, audio, args.sync_tol_ms, args.drift_tol_ms)
        gate_freeze(rep, path, dur)
        gate_black(rep, path)
        gate_white(rep, path)
        gate_loudness(rep, path, audio, args.target_lufs)
        gate_dupes(rep, path, dur)
        ref = None
        if args.source_aspect:
            a, b = args.source_aspect.split(":")
            ref = float(a) / float(b)
        elif args.source:
            s = probe(Path(args.source).expanduser())
            sv = next((x for x in (s or {}).get("streams", []) if x["codec_type"] == "video"), None)
            if sv:
                sw, sh = int(sv["width"]), int(sv["height"])
                rot = abs(int((sv.get("tags") or {}).get("rotate", 0) or 0))
                ref = sh / sw if rot in (90, 270) else sw / sh
        if ref:
            gate_frame(rep, path, dur, ref, args.captions_below)

    if args.json:
        print(json.dumps({"file": str(path), "pass": rep.passed(),
                          "rows": rep.rows}, indent=2))
    else:
        print(f"\nrender-qa  {path.name}")
        print(rep.render())
        print(f"\n  {'PASS' if rep.passed() else 'FAIL'} — "
              f"{sum(1 for r in rep.rows if r['status'] == 'PASS')} passed, "
              f"{sum(1 for r in rep.rows if r['status'] == 'FAIL')} failed, "
              f"{sum(1 for r in rep.rows if r['status'] == 'WARN')} warned")
        print("\n  Not automatable — check these by eye before delivering:")
        for item in MANUAL:
            print(f"    [ ] {item}")
        print()

    return 0 if rep.passed() else 1


if __name__ == "__main__":
    sys.exit(main())
