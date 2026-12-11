#!/usr/bin/env python3
"""Voices a whole video: audio/txt/<id>.txt → audio/<id>.wav (+ .log), then the report.

There is nothing to listen to and nothing to compare: bgmtts says the text the same way every time, in the voice
of video.json. A line whose log already says voice=… speed=… of video.json is skipped unless --force (a changed
text is picked up by lines.py, which removes the wav and the log).

Usage: narrate.py <video dir> [--only id …] [--sample N] [--force] [--jobs 6]
  --sample N   only the first N lines — the voice sample for approval
  --only       just these lines (e.g. the REDO list of the report) in the same voice
"""
import argparse
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import tvlib
import voices

HERE = Path(__file__).resolve().parent


def run(video, i):
    audio = video / "audio"
    cmd = [sys.executable, "-B", str(HERE / "tts.py"), str(audio / "txt" / f"{i}.txt"), str(audio / f"{i}.wav")]
    with open(audio / f"{i}.log", "w", encoding="utf-8") as log:
        # the child writes Cyrillic into the log; TV_PROJECT carries the project for the report
        r = subprocess.run(cmd, stdout=log, stderr=subprocess.STDOUT, env={**os.environ, "PYTHONUTF8": "1"})
    tail = (audio / f"{i}.log").read_text(encoding="utf-8", errors="replace").strip().splitlines()[-1:] or [""]
    status = "ok" if r.returncode == 0 else "FAIL"
    print(f"{status} {i}: …{tail[0][-160:]}", flush=True)
    return r.returncode == 0


def fresh(video, i, voice, speed):
    """The wav is there and was made in the voice and speed this video uses now."""
    log = video / "audio" / f"{i}.log"
    text = log.read_text(encoding="utf-8", errors="replace") if log.exists() else ""
    return (video / "audio" / f"{i}.wav").exists() and f"voice={voice} speed={float(speed):g} " in text


def main():
    p = argparse.ArgumentParser()
    p.add_argument("video")
    p.add_argument("--only", nargs="+")
    p.add_argument("--sample", type=int)
    p.add_argument("--force", action="store_true")
    p.add_argument("--jobs", type=int, default=6)
    a = p.parse_args()
    video = Path(a.video).resolve()
    cfg = tvlib.video_config(video)
    ids = sorted(x.stem for x in (video / "audio" / "txt").glob("*.txt"))
    if not ids:
        raise SystemExit(f"no lines in {video}/audio/txt — write the script first")
    todo = a.only or (ids[: a.sample] if a.sample else ids)
    with tvlib.lock(video / "audio" / ".narrate.lock", "озвучаването (narrate.py)"):
        # only now: printed before the lock, a refused run looked as if the voicing had started
        print(f"voice: {cfg['voice']} (bgmtts, на този компютър, без цена); speed={float(cfg['speed']):g}; "
              f"lang={cfg['lang']}", flush=True)
        if a.sample:
            # several lines in parallel would muddle how fast the first one sounds: make the first one first
            ok = run(video, todo[0])
            if not ok:
                raise SystemExit("the first line failed — see its log")
            todo = todo[1:]
        if not a.force:
            todo = [i for i in todo if not fresh(video, i, cfg["voice"], cfg["speed"])]
        with ThreadPoolExecutor(a.jobs) as pool:
            list(pool.map(lambda i: run(video, i), todo))
        if a.sample:
            print(f"sample ready: {' '.join(str(video / 'audio' / f'{i}.wav') for i in ids[: a.sample])}")
            return
    sys.exit(1 if voices.report(video) else 0)


if __name__ == "__main__":
    main()
