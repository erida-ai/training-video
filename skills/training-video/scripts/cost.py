#!/usr/bin/env python3
"""Cost of voicing a video — a short fact for the person, before anything is generated.

The voice (Глас БГ / bgmtts) runs on this computer and is free: what it takes is a few minutes of processor time.

Usage: cost.py <video dir>        (reads audio/txt/*.txt and video.json)
Prints a few lines in Bulgarian: how much narration there is, how long it takes to voice at 20x real time, and
that the only cost is the time on this computer.
"""
import sys
from pathlib import Path

import tvlib


def estimate(video_dir):
    video = Path(video_dir)
    cfg = tvlib.video_config(video)
    lang = tvlib.language(cfg["lang"])
    texts = [p.read_text(encoding="utf-8").strip() for p in sorted((video / "audio" / "txt").glob("*.txt"))]
    if not texts:
        raise SystemExit("no lines in audio/txt")
    chars = sum(len(t) for t in texts)
    seconds = chars * lang["pace"] * float(cfg["speed"])
    voice = "мъжки" if cfg["voice"] == "man" else "женски"
    return "\n".join([
        f"Видео: {len(texts)} реплики, около {seconds / 60:.1f} мин. глас ({lang['native_name']}, {voice} глас).",
        f"Озвучаване: на този компютър, около {seconds / 20 / 60:.1f} мин. работа (bgmtts е ~20× по-бърз от реалното).",
        "Цена: 0 — гласът е локален (Глас БГ, MIT); няма ключ, няма сметка.", ])


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    print(estimate(sys.argv[1]))
