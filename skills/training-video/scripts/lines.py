#!/usr/bin/env python3
"""script.json → audio/txt/<id>.txt, one file per line, in video order; then the warnings and the forecast.

script.json: {"chapters": [{"id": "s01", "title": "…", "beats": [{"id": "s01_00", "text": "…", "say": "…"}]}]}
  text — what the subtitles show; say (optional) — what the voice says when the text reads badly aloud.
  Without say the voice reads text without the brackets that hold only Latin: „Обобщаване (generalization)“ is said
  as „Обобщаване“ and shown with the English term in the subtitles.
  Missing ids are filled in (s<chapter>_<beat>, zero-padded so that sorting keeps the video order) and saved back.
  A chapter is one slide; a topic over several slides is several chapters with the same "part" — the line ids stay
  as they were (s03_05 may be in chapter s03b), so splitting a chapter after narration needs no new voice.
A line whose spoken text changed loses its old wav and log, so narrate.py generates it again; lines that no
longer exist are removed. Prints what changed, then warnings (exit code stays 0):
  LONG <id>      a line over 250 characters — split it (a line is 1–2 sentences, 40–200 characters)
  CHAPTER <id>   a chapter of more than 6 lines or over ~90 s of voice on one slide — split it into several slides
  FORMULA <id>   symbols the voice does not read (≥ ≤ √ ε δ …) and no "say" — write in "say" how it is read
and last the forecast of the whole video: „Прогноза: 71 реплики, ~22,6 мин. глас, ~24,1 мин. видео“.

Usage: lines.py <video dir>
"""
import json
import re
import sys
from pathlib import Path

import cost
import tvlib

LONG = 250              # characters of text or say
CHAPTER_LINES = 6
CHAPTER_SECONDS = 90
# what the voice cannot say: maths and Greek letters (it would skip them or spell something odd)
FORMULA = set("≥≤≠≈√∑∏∫∂∞∈∉∀∃⟨⟩′″±εδφλμσθαβγπΣΔΩω")
# a bracket of Latin only (with digits, spaces, signs) after a space: a term for the subtitles, not for the voice.
# One glued to a word stays — R(h), f(x) are part of a formula.
LATIN_BRACKET = re.compile(r"\s+\((?=[^()]*[A-Za-z])[^()Ѐ-ӿ]*\)")


def spoken(b):
    """What the voice says: say, or text without its Latin-only brackets."""
    if b.get("say"):
        return b["say"].strip()
    return re.sub(r"\s+([,.;:!?])", r"\1", LATIN_BRACKET.sub("", b["text"])).strip()


def sync(video):
    path = video / "script.json"
    script = json.loads(path.read_text(encoding="utf-8"))
    filled = False
    for ci, ch in enumerate(script["chapters"]):
        if not ch.get("id"):
            ch["id"], filled = f"s{ci:02d}", True
        for bi, b in enumerate(ch["beats"]):
            if not b.get("id"):
                b["id"], filled = f"{ch['id']}_{bi:02d}", True
    if filled:
        path.write_text(json.dumps(script, ensure_ascii=False, indent=1), encoding="utf-8")
    beats = [b for ch in script["chapters"] for b in ch["beats"]]
    ids = [b["id"] for b in beats]
    if ids != sorted(ids) or len(set(ids)) != len(ids):
        raise SystemExit("line ids must be unique and sort in video order (e.g. s01_00, s01_01, s02_00)")
    txt = video / "audio" / "txt"
    txt.mkdir(parents=True, exist_ok=True)
    changed, new = [], []
    reference_had_voice = (video / "audio" / f"{ids[0]}.wav").exists() if ids else False
    for b in beats:
        say = spoken(b)
        f = txt / f"{b['id']}.txt"
        if f.exists() and f.read_text(encoding="utf-8").strip() == say:
            continue
        (changed if f.exists() else new).append(b["id"])
        f.write_text(say, encoding="utf-8")
        for old in (video / "audio" / f"{b['id']}.wav", video / "audio" / f"{b['id']}.log"):
            old.unlink(missing_ok=True)
    gone = [f.stem for f in txt.glob("*.txt") if f.stem not in ids]
    for i in gone:
        for old in (txt / f"{i}.txt", video / "audio" / f"{i}.wav", video / "audio" / f"{i}.log"):
            old.unlink(missing_ok=True)
    print(f"{len(ids)} lines; new {len(new)}, changed {len(changed)} {' '.join(changed)}, removed {len(gone)} {' '.join(gone)}")
    # only when the first line had a voice before: then the rest were made to match it
    if reference_had_voice and ids[0] in changed:
        print("the reference line changed: generate it first and listen, then narrate.py --force for a uniform voice")
    warn(video, script)


def warn(video, script):
    cfg = tvlib.video_config(video)
    pace = tvlib.language(cfg["lang"])["pace"] * float(cfg["speed"])
    for ch in script["chapters"]:
        for b in ch["beats"]:
            n = max(len(b["text"]), len(b.get("say") or ""))
            if n > LONG:
                print(f"LONG {b['id']}: {n} знака (препоръка 40–200) — разделете на няколко реплики")
            if not b.get("say") and FORMULA & set(b["text"]):
                signs = " ".join(sorted(FORMULA & set(b["text"])))
                print(f"FORMULA {b['id']}: {signs} — гласът не ги чете; напишете в \"say\" как се казва формулата")
        secs = sum(len(spoken(b)) for b in ch["beats"]) * pace
        if len(ch["beats"]) > CHAPTER_LINES or secs > CHAPTER_SECONDS:
            print(f"CHAPTER {ch['id']}: {len(ch['beats'])} реплики, ~{cost.minutes(secs)} мин на един слайд — "
                  "разделете главата на няколко слайда (reference/slides.md)")
    f = cost.forecast(video)
    print(f"Прогноза: {f['lines']} реплики, ~{cost.minutes(f['voice'])} мин. глас, ~{cost.minutes(f['video'])} мин. видео")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    sync(Path(sys.argv[1]).resolve())
