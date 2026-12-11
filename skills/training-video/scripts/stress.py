#!/usr/bin/env python3
"""Pronunciation of the names and rare words: where the voice's stress is not sure, ask the person.

Глас БГ (bgmtts) puts the stress itself: right for most words, but it can be wrong on rare names and on homographs
(Борис / Борис). A mark before the stressed vowel wins over the model: „Си+гма“, „О+бър“.

Usage: stress.py <video dir> [--only id …]   — the words of audio/txt whose stress the model was less than sure
                                               about, so the agent asks the person and puts the marks in „say“.
Exit 1 when there are such words.
"""
import argparse
import sys
from pathlib import Path

import tvlib

SURE = 0.97        # below this the model is guessing: about 1 % of the words of ordinary prose


def unsure(text):
    """[(word without the mark, probability of the vowel the model chose)] — one per word with a mark.

    Uses the stress model's own pieces, because the public API (stress_text) marks the words but does not say how
    sure it was: tokenize each sentence, run the model over its words, and keep the words with low probability."""
    import numpy as np
    from bgmtts.frontend import stress as st
    from bgmtts.frontend.stress_dict import DATA

    tts = tvlib.tts_engine()
    st.load(str(DATA / "vocab.txt"))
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
            if conf < SURE:
                out.append((plain[ws[0]:ws[1]], float(conf)))
    return out


def main():
    p = argparse.ArgumentParser()
    p.add_argument("video")
    p.add_argument("--only", nargs="+")
    a = p.parse_args()
    video = Path(a.video).resolve()
    tvlib.video_config(video)
    ids = a.only or sorted(x.stem for x in (video / "audio" / "txt").glob("*.txt"))
    tvlib.tts_engine()
    found = 0
    for i in ids:
        for word, conf in unsure((video / "audio" / "txt" / f"{i}.txt").read_text(encoding="utf-8").strip()):
            found += 1
            print(f"{i}: {word} (увереност {conf:.2f})")
    if found:
        print(f"{found} думи с несигурно ударение — питайте как се казват („Си+гма“ или „Си́гма“) и ги дайте в script.json „say“")
        sys.exit(1)
    print(f"{len(ids)} реплики: всички думи звучат сигурни")


if __name__ == "__main__":
    main()
