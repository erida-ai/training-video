#!/usr/bin/env python3
"""Length and cost of voicing a video — a short fact for the person, before anything is generated.

The voice (Глас БГ / bgmtts) runs on this computer and is free: what it takes is a few minutes of processor time.

Usage: cost.py <video dir>        (reads audio/txt/*.txt, script.json and video.json)
Prints a few lines in Bulgarian: how much narration there is, how long the video will be, how long it takes to voice
at 20x real time, and that the only cost is the time on this computer.
"""
import json
import sys
from pathlib import Path

import tvlib

# the pauses render.cjs puts around the lines (LEAD0, LEAD, GAP, TAIL there): keep them in step
LEAD0, LEAD, GAP, TAIL = 1.2, 0.75, 0.5, 1.1


def forecast(video_dir):
    """{lines, chapters, chars, voice (s), video (s)} from audio/txt and script.json, by the pace of the language."""
    video = Path(video_dir)
    cfg = tvlib.video_config(video)
    pace = tvlib.language(cfg["lang"])["pace"] * float(cfg["speed"])
    texts = [p.read_text(encoding="utf-8").strip() for p in sorted((video / "audio" / "txt").glob("*.txt"))]
    if not texts:
        raise SystemExit("no lines in audio/txt — lines.py first")
    script = json.loads((video / "script.json").read_text(encoding="utf-8")) if (video / "script.json").exists() else {}
    chapters = len(script.get("chapters", [])) or 1
    chars = sum(len(t) for t in texts)
    voice = chars * pace
    pauses = LEAD0 + LEAD * (chapters - 1) + GAP * (len(texts) - chapters) + TAIL * chapters
    return {"lines": len(texts), "chapters": chapters, "chars": chars, "voice": voice, "video": voice + pauses}


def minutes(seconds):
    return f"{seconds / 60:.1f}".replace(".", ",")


def estimate(video_dir):
    cfg = tvlib.video_config(video_dir)
    f = forecast(video_dir)
    lang = tvlib.language(cfg["lang"])
    voice = "мъжки" if cfg["voice"] == "man" else "женски"
    return "\n".join([
        f"Видео: {f['lines']} реплики, около {minutes(f['voice'])} мин. глас, ~{minutes(f['video'])} мин. видео "
        f"({lang['native_name']}, {voice} глас).",
        f"Озвучаване: на този компютър, около {minutes(f['voice'] / 20)} мин. работа (bgmtts е ~20× по-бърз от реалното).",
        "Цена: 0 — гласът е локален (Глас БГ, MIT); няма ключ, няма сметка.", ])


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    print(estimate(sys.argv[1]))
