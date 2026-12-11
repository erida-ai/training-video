#!/usr/bin/env python3
"""By default: a short sample of each of the two voices, the same sentences, for the person to choose.

Glas BG (bgmtts) has a woman and a man voice; the person hears both before the script is spoken in full.

With a video dir instead: the report over audio/*.log — every line in the same voice and speed, nothing written.

The voice is bgmtts on this computer: there is nobody to listen and nothing to bill, so the report only finds what
would make the video sound uneven or what is missing — a line made in another voice or speed, no voice yet, a line
whose pace is far from the others (it was probably made with a different speed). Lines to make again are REDO.

Usage: voices.py [--project <folder>]    — samples of both voices in <Документи>/Обучителни видеа/гласове/
                                            (no Documents folder, e.g. the claude.ai sandbox: ~/.training-video/гласове/);
                                            the folder is a project, or a video folder (its video.json "project", if any);
                                            without it the samples need no project at all
       voices.py <video dir>            — the report; exit 1 when a line has to be generated again
"""
import argparse
import datetime
import re
import statistics
import sys
from pathlib import Path

import tts
import tvlib

PACE_TOLERANCE = 0.15  # ±15 % from the median seconds per character
SHORT = 40             # short titles pause more; left out of the pace median and the pace check
LINE = re.compile(r"model=(?P<model>\S+) voice=(?P<voice>\S+) speed=(?P<speed>\S+) [\d.]+s audio, "
                  r"(?P<chars>\d+) chars, (?P<pace>[\d.]+)s/char")


def report(video_dir):
    """Prints the report; returns the reasons to make lines again (empty = all good)."""
    audio = Path(video_dir) / "audio"
    ids = sorted(p.stem for p in (audio / "txt").glob("*.txt"))
    cfg = tvlib.video_config(video_dir)
    rows, redo = [], []
    for i in ids:
        log = audio / f"{i}.log"
        m = LINE.search(log.read_text(encoding="utf-8", errors="replace")) if log.exists() else None
        if not m:
            redo.append((i, "няма глас (още не е озвучена — пуснете narrate.py или вижте лога)"))
            continue
        rows.append({"id": i, **m.groupdict()})
    speed = f"{float(cfg['speed']):g}"
    mine = [r for r in rows if r["voice"] == cfg["voice"] and r["speed"] == speed]
    for r in rows:
        if r not in mine:
            redo.append((r["id"], f"глас {r['voice']} ×{r['speed']} вместо {cfg['voice']} ×{speed} — "
                                  "ще се чува друг на фона на останалите"))
    long = [float(r["pace"]) for r in mine if int(r["chars"]) >= SHORT]
    med = statistics.median(long) if long else 0
    for r in mine:
        if int(r["chars"]) >= SHORT and abs(float(r["pace"]) - med) > PACE_TOLERANCE * med:
            redo.append((r["id"], f"темпо {float(r['pace']):.3f}s/знак при медиана {med:.3f}"))
    print(f"{len(rows)}/{len(ids)} реплики, глас {cfg['voice']} ×{speed}, "
          f"медиана на темпото {med:.3f}s/знак")
    print("цена: 0 — гласът е на този компютър")
    for i, why in redo:
        print(f"REDO {i}: {why}")
    return redo


# One sentence at a time: the voice pauses between sentences the way a narrator would. The same words for both,
# with a greeting, a date, numbers and money — what training videos talk about.
SAMPLES = ["Здравейте, колеги.",
           "Днес ще разгледаме как се обработва заявката: стъпка по стъпка, без излишни подробности.",
           "Формулярът се подава до 15 март 2027 година, а отговорът идва в рамките на три работни дни.",
           "В справката виждате общо 1 250 заявления, като одобрените са 1 180, а останалите 70 чакат решение.",
           "Броят 2+2 е четири, а цената е 310 €."]


def samples_dir():
    docs = Path.home() / "Documents"
    return docs / "Обучителни видеа" / "гласове" if docs.is_dir() else tvlib.HOME / "гласове"


def samples(project=None):
    """A wav for each voice: <Документи>/Обучителни видеа/гласове/<voice>-<date>.wav (a newer list never overwrites)."""
    if project:
        folder = Path(project).resolve()
        if tvlib.read_project(folder):
            tvlib.use_project(folder)
        elif (folder / "video.json").exists():
            tvlib.video_config(folder)          # takes the video's project, if it names one; the samples need none
        else:
            print(f"{folder}: не е проект (няма .training-video/project.json) — пробите се правят и без него")
    text = "\n".join(SAMPLES)
    d = samples_dir()
    d.mkdir(parents=True, exist_ok=True)
    day = datetime.date.today().isoformat()
    print(f"Гласове на {tvlib.TTS_MODEL}: едни и същи изречения за сравнение (числа, дата, пари).")
    for voice in ("woman", "man"):
        tts.say(text, voice, 1.0, d / f"{voice}-{day}.wav")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("video", nargs="?", help="a video folder: the report of its lines")
    p.add_argument("--project", help="a project or a video folder (optional)")
    a = p.parse_args()
    if a.video:
        sys.exit(1 if report(Path(a.video).resolve()) else 0)
    samples(a.project)
