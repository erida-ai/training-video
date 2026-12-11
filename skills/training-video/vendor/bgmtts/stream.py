"""Streaming synthesis without retraining: the decoder is split into a whole-sentence prosody part and a generator that
runs on growing frame windows (tools/split_decoder.py makes decoder_prosody.int8.onnx + decoder_gen.int8.onnx).

    from bgmtts import TTS
    from bgmtts.stream import stream
    tts = TTS("hf/model")
    for chunk in stream(tts, "Здравейте! Как сте?", voice="woman"):
        play(chunk)          # float32 mono, 24 kHz

Per sentence (same sentence split, voice tags, stress and speed as TTS.synth):
  1. text model -> durations -> hard alignment (as TTS._sentence);
  2. prosody graph once over the whole sentence -> asr features, F0, energy (its InstanceNorm/LSTM need the whole
     sentence; ~ms);
  3. generator on frame windows [a, b) of `first`, 2*`first`, 4*`first`, ... frames (at most `max_chunk`), each run on
     [a - ctx, b + ctx) and cut back to [a, b); neighbouring windows overlap by `xfade_ms` around the joint and are
     joined with an equal-gain raised-cosine crossfade. The sine source's phase at each window start is passed in
     (`phase` input), so the sine excitation is continuous across windows.
  1 frame = 600 samples = 25 ms; F0/energy are at 2 values per frame.

Silence (TTS._pause_fit trims ~0.7 s lead-in and ~0.25 s tail by the loudness of the finished audio, keeps 60 ms, then
adds the end pause): here the audio is not known in advance, so the speech span is taken from the predicted energy
`n` (half-frames with n > N_THR = 0, from the whole-sentence prosody), widened by the same 60 ms; only frames in that
span (plus context) are generated, which also skips the ~0.7 s lead-in. The end pause (. 0.65 s, ? ! 0.8 s, … 1.05 s,
/ speed) is yielded as zeros after the sentence's last chunk. The cut points can differ from synth()'s by a frame or
so (tools/stream_check.py measures it).

Known approximation: the generator's AdaIN layers normalize over the time axis of the window they see, so a window is
not bit-identical to the whole-sentence output there (and the noise source is random per run anyway).
"""
from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Iterator

import numpy as np
import onnxruntime as ort

from .frontend.text import text_to_ipa
from .frontend.normalize import alone_text
from .tts import _END_PAUSE, _VTAG, SR, _sentences, _voice

HOP = 600            # samples per alignment frame (25 ms)
F0_HOP = 300         # samples per F0 / energy value
NHARM = 9            # sine harmonics in the generator's source
N_THR = 0.0          # predicted energy above this = speech
KEEP = 1440          # 60 ms kept around speech, as in TTS._pause_fit


class _Parts:
    def __init__(self, model_dir: Path, so: ort.SessionOptions | None = None):
        prov = ["CPUExecutionProvider"]
        so = so or ort.SessionOptions()
        pro, gen = model_dir / "decoder_prosody.int8.onnx", model_dir / "decoder_gen.int8.onnx"
        if not (pro.exists() and gen.exists()):
            raise FileNotFoundError(f"{pro.name} / {gen.name} not in {model_dir}: run tools/split_decoder.py "
                                    "--model-dir <that folder> first")
        self.pro = ort.InferenceSession(str(pro), so, providers=prov)
        self.gen = ort.InferenceSession(str(gen), so, providers=prov)


def _parts(tts, model_dir: str | os.PathLike | None) -> _Parts:
    key = str(model_dir or getattr(tts, "_model_dir", None) or (getattr(tts, "_repo", None), getattr(tts, "_revision", None)))
    p = getattr(tts, "_stream_parts", None)
    if p is None or getattr(tts, "_stream_key", None) != key:
        if model_dir is None and getattr(tts, "_model_dir", None) is None:  # models from the Hugging Face repo
            from huggingface_hub import hf_hub_download
            for f in ("decoder_prosody.int8.onnx", "decoder_gen.int8.onnx"):
                path = hf_hub_download(tts._repo, f, revision=tts._revision)
            md = Path(path).parent
        else:
            md = Path(model_dir or tts._model_dir)
        p = _Parts(md)
        tts._stream_parts, tts._stream_key = p, key
    return p


def _phase_table(f0: np.ndarray) -> np.ndarray:
    """[F+1, 9] radians: the sine source's accumulated phase before each F0 index (as the generator's CumSum would
    have it when run on the whole sentence)."""
    k = np.arange(1, NHARM + 1, dtype=np.float64)
    rad = np.mod(f0.astype(np.float64)[:, None] * k[None, :] / SR, 1.0)
    cyc = np.mod(F0_HOP * np.cumsum(rad, axis=0), 1.0)
    return 2 * np.pi * np.vstack([np.zeros((1, NHARM)), cyc])


def _chunks(S: int, E: int, first: int, max_chunk: int) -> list[tuple[int, int]]:
    out, a, n = [], S, max(1, first)
    while a < E:
        b = min(E, a + n)
        if E - b < max(1, first // 2):  # do not leave a tiny last window
            b = E
        out.append((a, b))
        a, n = b, min(max_chunk, n * 2)
    return out


def span(n: np.ndarray, T: int, trim: bool = True) -> tuple[int, int]:
    """Sample span [st, en) of the sentence to output: predicted-energy speech span widened by 60 ms."""
    speech = np.nonzero(n.reshape(-1) > N_THR)[0]
    if not trim or not len(speech):
        return 0, T * HOP
    return max(0, int(speech[0]) * F0_HOP - KEEP), min(T * HOP, (int(speech[-1]) + 1) * F0_HOP + KEEP)


def prepare(tts, s: str, speed: float, vi: int, parts: _Parts, word_gap: int | None = 1):
    """One sentence (already stressed) -> (asr, f0, n, T) from the text model + prosody graph."""
    ids = [0] + [tts._sym[c] for c in text_to_ipa(s).replace("-", " ") if c in tts._sym]
    L = len(ids)
    dur, h, t_en = tts._text.run(["dur", "h", "t_en"], {"tokens": np.array([ids], np.int64),
                                                        "voice": np.array([vi], np.int64)})
    d = tts._frames(ids, dur, speed, word_gap)  # the same durations as TTS.synth
    T = int(d.sum())
    aln = np.zeros((1, L, T), np.float32)
    aln[0, np.repeat(np.arange(L), d), np.arange(T)] = 1
    asr, f0, n = parts.pro.run(["asr", "f0", "n"], {"h": h, "t_en": t_en, "aln": aln})
    return asr, f0, n, T


def stream_sentence(tts, s: str, speed: float, vi: int, first: int = 12, ctx: int = 6, xfade_ms: float = 20,
                    max_chunk: int = 96, parts: _Parts | None = None, trim: bool = True) -> Iterator[np.ndarray]:
    parts = parts or _parts(tts, None)
    asr, f0, n, T = prepare(tts, s, speed, vi, parts)
    st, en = span(n, T, trim)
    S, E = st // HOP, -(-en // HOP)
    phase = _phase_table(f0.reshape(-1)).astype(np.float32)
    v = np.array([vi], np.int64)
    h = max(0, int(round(xfade_ms * SR / 1000)) // 2) if ctx > 0 else 0
    h = min(h, ctx * HOP, first * HOP // 2)  # the overlap never longer than the samples on either side of a joint
    xf = 2 * h
    fade = (0.5 - 0.5 * np.cos(np.pi * (np.arange(xf) + 0.5) / xf)).astype(np.float32) if xf else None
    tail = None
    ch = _chunks(S, E, first, max_chunk)
    for i, (a, b) in enumerate(ch):
        last = i == len(ch) - 1
        wa, wb = max(0, a - ctx), min(T, b + ctx)
        y = parts.gen.run(["wav"], {"asr": asr[:, :, wa:wb], "f0": f0[:, 2 * wa:2 * wb], "n": n[:, 2 * wa:2 * wb],
                                    "voice": v, "phase": phase[2 * wa][None]})[0].reshape(-1)
        g0 = wa * HOP
        lo = st if i == 0 else a * HOP - h
        hi = en if last else min(b * HOP + h, wb * HOP)
        seg = y[lo - g0:hi - g0].astype(np.float32)
        if tail is not None:
            seg[:xf] = tail * fade[::-1] + seg[:xf] * fade
        if last:
            yield seg
        else:
            yield seg[:-xf] if xf else seg
            tail = seg[-xf:] if xf else None
    if trim:
        mark = re.sub(r"[\"»“”'\s]+$", "", s)[-1:]
        yield np.zeros(int(round(_END_PAUSE.get(mark, 0.65) * SR / speed)), np.float32)


def stream(tts, text: str, voice: str = "woman", speed: float = 1.0, first: int = 12, ctx: int = 6,
           xfade_ms: float = 20, max_chunk: int = 96, stress: bool = True,
           model_dir: str | os.PathLike | None = None) -> Iterator[np.ndarray]:
    """Like TTS.synth, but yields float32 chunks (24 kHz) as soon as they are made. The first chunk of each sentence
    is `first` frames (25 ms each) of speech; later ones double up to `max_chunk`. model_dir: folder with
    decoder_prosody.int8.onnx / decoder_gen.int8.onnx (default: the folder of the TTS object's decoder)."""
    if not (np.isfinite(speed) and speed > 0):
        raise ValueError("speed must be a positive number")
    if first < 1 or max_chunk < 1 or ctx < 0 or xfade_ms < 0:
        raise ValueError("first, max_chunk >= 1 and ctx, xfade_ms >= 0")
    parts = None
    segs, v, last = [], _voice(voice), 0
    for m in _VTAG.finditer(text):
        segs.append((v, text[last:m.start()]))
        v, last = _voice(m.group(1)), m.end()
    segs.append((v, text[last:]))
    for vi, s in segs:
        if not s.strip():
            continue
        s = alone_text(s) or s  # "?", "...", one letter alone: say the names, as TTS.synth does
        if stress:
            s = tts.stress_text(s.strip())
        parts = parts or _parts(tts, model_dir)  # only when there is something to say
        for x in _sentences(s):
            yield from stream_sentence(tts, x, speed, vi, first, ctx, xfade_ms, max_chunk, parts)
