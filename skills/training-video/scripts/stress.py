#!/usr/bin/env python3
"""Pronunciation of the names and rare words: where the voice's stress is not sure, ask the person.

Глас БГ (bgmtts) puts the stress itself: right for most words, but it can be wrong on rare names and on homographs
(Борис / Борис). A mark before the stressed vowel wins over the model: „Си+гма“, „О+бър“.

Usage: stress.py <video dir> [--only id …] [--rare]
  — the words of audio/txt whose stress the model was less than sure about, so the agent asks the person and puts
    the marks in „say“. A word that already has a mark in the text („пра+ва“) is not shown: the mark wins.
    Each word is shown as written in the text; a word the voice makes from a number („90“ → „деведесет“, its own
    phonetic spelling) is marked so — not in the text to search for, and usually fine.
  A known homograph (права, пари, вълна …) without a mark is always shown, however sure the model is.
  --rare  only what is worth asking about in a long video: known homographs, names (a capital
          inside a sentence) the model is unsure of, and any word it is very unsure of (below 0.80) — not every
          ordinary word, and not the words made from numbers.
Exit 1 when there are such words.
"""
import argparse
import re
import sys
from pathlib import Path

import tvlib

SURE = 0.97        # below this the model is guessing: about 1 % of the words of ordinary prose
VERY_UNSURE = 0.80  # --rare: an ordinary word is shown only below this
MARKS = "+`\u0300\u0301"
# words whose meaning changes with the stress: worth asking about even when they look ordinary
HOMOGRAPHS = {"права", "пари", "пара", "вълна", "кола", "вина", "замък", "места", "брани", "полета", "въглища",
              "дори", "крака", "ръце", "вълни", "стари", "бели", "мира", "сили", "гори", "рани", "бира"}


def unsure(text):
    """[(word as the voice reads it, probability, rare)] — one per word the model was not sure about and the text
    has no mark on; rare = a homograph, a name, or a word the model is very unsure of.

    Uses the stress model's own pieces, because the public API (stress_text) marks the words but does not say how
    sure it was: tokenize each sentence, run the model over its words, and keep the words with low probability."""
    import numpy as np
    from bgmtts.frontend import stress as st
    from bgmtts.frontend.stress_dict import DATA

    tts = tvlib.tts_engine()
    st.load(str(DATA / "vocab.txt"))
    marked = marked_words(text)
    # the same text the voice reads: numbers and dates written out, your marks kept, nothing else marked yet
    norm = st.normalize_text(text, stress=True, mark="grave", stress_fn=lambda w: None)
    out = []
    for seg, _ in st._segments(norm):
        plain = st.unmark(seg)
        words = st._words(plain)       # [start, end, folded word, vowels, capital, …], the words of two or more vowels
        manual = st._manual          # a mark in the text wins over the model — those are not the model's guesses
        if not words or not any(mm[0] is None for mm in (manual(m.group()) for m in st.TOK.finditer(seg))):
            continue
        f = st._feats(plain, words)
        T, Nw, V = len(f["ids"]), f["Nw"], f["V"]
        lg = tts._stress.run(["logits"], {
            "ids": np.array([f["ids"]], np.int64), "att": np.ones((1, T), np.int64),
            "tok_word": np.array([f["tok_word"]], np.int64),
            "chars": np.array(f["chars"], np.int64).reshape(Nw, f["L"]),
            "vpos": np.array(f["vpos"], np.int64).reshape(Nw, V),
            "vmask": np.array(f["vmask"], bool).reshape(Nw, V),
            "cap": np.array(f["cap"], np.float32)})[0].reshape(Nw, V).astype(np.float64)
        for ws, row in zip(words, lg):
            conf = 1.0 / np.exp(row - row.max()).sum()
            # a homograph is asked about even when the model is sure: sure and wrong is how „права“ went wrong
            if (conf < SURE or ws[2] in HOMOGRAPHS) and ws[2] not in marked:
                word = plain[ws[0]:ws[1]]
                # a capital after a colon, a bracket or a dash starts a phrase too: not a name
                name = bool(ws[4]) and plain[:ws[0]].rstrip()[-1:] not in ".!?…—–-:;(\"„“«"
                rare = ws[2] in HOMOGRAPHS or (name and plain[:ws[0]].strip() != "") or conf < VERY_UNSURE
                out.append((word, float(conf), rare))
    return out


def plain_text(text):
    return "".join(c for c in text if c not in MARKS)


def marked_words(text):
    """The words the text already marks („пра+ва“, „пра́ва“), folded: the mark wins, the model's guess is not asked."""
    from bgmtts.frontend import stress as st
    return {st.fold(plain_text(w)) for w in re.findall(r"[\w" + MARKS + r"]+", text) if any(m in w for m in MARKS)}


def as_written(word, text):
    """The word as it is in the text (same letters, any case, marks left out), or None when the voice made it from a
    number or an abbreviation and it is not in the text."""
    m = re.search(r"(?<!\w)" + re.escape(word) + r"(?!\w)", plain_text(text), re.IGNORECASE)
    return m.group() if m else None


def main():
    p = argparse.ArgumentParser()
    p.add_argument("video")
    p.add_argument("--only", nargs="+")
    p.add_argument("--rare", action="store_true")
    a = p.parse_args()
    video = Path(a.video).resolve()
    tvlib.video_config(video)
    ids = a.only or sorted(x.stem for x in (video / "audio" / "txt").glob("*.txt"))
    tvlib.tts_engine()
    found = skipped = 0
    for i in ids:
        text = (video / "audio" / "txt" / f"{i}.txt").read_text(encoding="utf-8").strip()
        seen = set()
        for word, conf, rare in sorted(unsure(text), key=lambda x: x[1]):
            if word.lower() in seen:            # the same word twice in one line: once, with the lower confidence
                continue
            seen.add(word.lower())
            written = as_written(word, text)
            if a.rare and (not rare or not written):
                skipped += 1
                continue
            found += 1
            where = written if written else (f"{word} (така гласът изписва число от текста — не се търси така; "
                                             "обикновено е наред)" if re.search(r"\d", text) else
                                             f"{word} (гласът я прави от съкращение — не се търси така)")
            print(f"{i}: {where} (увереност {conf:.2f})")
    if skipped:
        print(f"(--rare: още {skipped} обикновени думи и думи от числа не са показани)")
    if found:
        print(f"{found} думи за питане (несигурно ударение или омограф) — питайте как се казват („Си+гма“ или „Си́гма“) и ги дайте в script.json „say“")
        sys.exit(1)
    print(f"{len(ids)} реплики: всички думи звучат сигурни")


if __name__ == "__main__":
    main()
