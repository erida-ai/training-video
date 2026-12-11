"""Bulgarian text-to-speech: text -> stress marks -> IPA -> two small ONNX graphs -> 24 kHz audio. CPU, onnxruntime."""
from __future__ import annotations

import json
import os
import re
from pathlib import Path

import numpy as np
import onnxruntime as ort

from .frontend import stress as _stress
from .frontend.stress_dict import DATA
from .frontend.normalize import alone_text
from .frontend.text import text_to_ipa

SR = 24000
REPO = "monydochev/bgmtts"
VOICES = ("woman", "man")  # index = the model's voice input
_VTAG = re.compile(r"\[\s*(мъжки|мъж|man|женски|жена|woman)\s*\]", re.I)
_END_PAUSE = {".": 0.65, "?": 0.8, "!": 0.8, "…": 1.05}
STRESS_MODELS = ("small",)


def _voice(name: str) -> int:
    n = name.strip().lower()
    if n in ("man", "мъж", "мъжки", "male", "m"):
        return 1
    if n in ("woman", "жена", "женски", "female", "f"):
        return 0
    raise ValueError(f"unknown voice {name!r}: use 'woman' / 'жена' or 'man' / 'мъж'")


def _sentences(text: str) -> list[str]:
    parts = re.findall(r"[^.!?…]+[.!?…]*[\"»“”]?\s*", re.sub(r"\s+", " ", text).strip())
    out, cur = [], ""
    for p in parts:
        cur = (cur + " " + p).strip()
        if len(cur) >= 20:
            out.append(cur)
            cur = ""
    if cur:
        out.append(cur)
    return out


def _pause_fit(w: np.ndarray, s: str, speed: float, pause: float | None = None) -> np.ndarray:
    """The model starts every sentence with silence and ends with ~0.25 s: trim both (keep 60 ms), then add a pause by
    the end mark (. 0.65 s, ? ! 0.8 s, … 1.05 s; `pause` seconds instead when given), scaled with the speed."""
    B = 240
    nb = len(w) // B
    if nb < 3:
        return w.copy()
    peak = float(np.abs(w).max()) if len(w) else 0.0
    rms = np.sqrt((w[: nb * B].reshape(nb, B) ** 2).mean(1))
    e = rms ** 2
    win = np.sqrt((np.r_[0.0, e[:-1]] / 2 + e + np.r_[e[1:], 0.0] / 2) / 2)
    loud = np.nonzero(win > 0.01 * peak)[0]
    if not len(loud):
        return w.copy()
    keep = 1440
    a, z = max(0, loud[0] * B - keep), min(len(w), (loud[-1] + 1) * B + keep)
    mark = re.sub(r"[\"»“”'\s]+$", "", s)[-1:]
    sec = _END_PAUSE.get(mark, 0.65) if pause is None else max(0.0, pause)
    pad = int(round(sec * SR / speed))
    return np.concatenate([w[a:z], np.zeros(pad, np.float32)])


def wsola(x: np.ndarray, rate: float, win: int = 720, tol: int = 240) -> np.ndarray:
    """Time-stretch with the pitch kept (WSOLA): rate 2.0 = twice as fast. 30 ms Hann windows, 50 % overlap, each next
    window taken within +-10 ms where it best continues the previous one (no phasiness, no pitch change)."""
    n_out = int(len(x) / rate)
    if rate == 1.0 or n_out == 0:
        return x.astype(np.float32)[:n_out] if rate != 1.0 else x.astype(np.float32)
    hop = win // 2
    w = (0.5 - 0.5 * np.cos(2 * np.pi * np.arange(win) / win)).astype(np.float32)  # periodic Hann: sums to 1
    xp = np.concatenate([np.zeros(tol, np.float32), x.astype(np.float32), np.zeros(win + tol + int(hop * rate) + 1, np.float32)])
    out = np.zeros(n_out + win, np.float32)
    prev = tol  # start (in xp) of the previous window
    k = 0
    while k * hop < n_out:
        target = tol + int(round(k * hop * rate))
        if k == 0:
            best = target
        else:
            nat = xp[prev + hop: prev + hop + win]  # what would naturally follow the previous window
            lo = max(0, target - tol)
            seg = xp[lo: target + tol + win]
            c = np.correlate(seg, nat, mode="valid")
            best = lo + int(np.argmax(c))
        out[k * hop: k * hop + win] += xp[best: best + win] * w
        prev = best
        k += 1
    return out[:n_out]


def presence_eq(x: np.ndarray, low_db: float = -2.0, mid_db: float = 4.0, high_db: float = 4.0) -> np.ndarray:
    """Optional brighter sound: a little less at ~250 Hz and below, more around 1.7 kHz and above 9 kHz (zero-phase,
    in the frequency domain). The peak is kept below full scale."""
    if not len(x):
        return x
    n = 1 << int(np.ceil(np.log2(len(x) + 1)))
    X = np.fft.rfft(x, n)
    f = np.maximum(np.fft.rfftfreq(n, 1 / SR), 1.0)
    lf = np.log2(f)
    g = (low_db / (1 + np.exp((lf - np.log2(250)) * 4))            # low shelf below ~250 Hz
         + mid_db * np.exp(-0.5 * ((lf - np.log2(1700)) / 0.7) ** 2)  # bell at 1.7 kHz, ~1.6 octaves wide
         + high_db / (1 + np.exp(-(lf - np.log2(9000)) * 4)))       # high shelf above ~9 kHz
    y = np.fft.irfft(X * 10 ** (g / 20), n)[: len(x)].astype(np.float32)
    peak = float(np.abs(y).max())
    return y * (0.98 / peak) if peak > 0.98 else y


class TTS:
    """tts = TTS(); audio = tts.synth("Здравейте!", voice="woman"); tts.save(audio, "out.wav")

    model_dir: a local folder with text.int8.onnx, decoder.int8.onnx, stress_<size>.onnx; default = download from the
    Hugging Face repo (cached). stress: "small" (18 MB, the only stress model) or None for no
    automatic stress (only your own marks)."""

    def __init__(self, model_dir: str | os.PathLike | None = None, stress: str | None = "small", threads: int = 0,
                 repo: str = REPO, revision: str | None = None):
        if stress is not None and stress not in STRESS_MODELS:
            raise ValueError(f"stress must be one of {STRESS_MODELS} or None")
        files = ["text.int8.onnx", "decoder.int8.onnx"] + ([f"stress_{stress}.onnx"] if stress else [])
        if model_dir is None:
            from huggingface_hub import hf_hub_download
            paths = {f: hf_hub_download(repo, f, revision=revision) for f in files}
        else:
            paths = {f: str(Path(model_dir) / f) for f in files}
        self._repo, self._revision, self._model_dir, self._threads = repo, revision, model_dir, threads
        so = ort.SessionOptions()
        if threads:
            so.intra_op_num_threads = threads
        prov = ["CPUExecutionProvider"]
        self._text = ort.InferenceSession(paths["text.int8.onnx"], so, providers=prov)
        self._dec = ort.InferenceSession(paths["decoder.int8.onnx"], so, providers=prov)
        self._stress = ort.InferenceSession(paths[f"stress_{stress}.onnx"], so, providers=prov) if stress else None
        sym = json.loads((DATA / "symbols.json").read_text(encoding="utf-8"))
        self._sym = {s: i for i, s in enumerate(sym)}
        self._space = self._sym[" "]
        self._punct = {self._sym[c] for c in ".,!?;:—…\"'«»“”–()" if c in self._sym}
        _stress.load(str(DATA / "vocab.txt"))

    # ------------------------------------------------------------------ text
    def stress_text(self, text: str) -> str:
        """Text -> the same text with a grave mark (U+0300) after every stressed vowel. Your own marks win:
        '+' before a vowel (муз+ика) or U+0301 / U+0300 after it."""
        feats = _stress.prepare(text)
        preds = []
        for f in feats:
            if f is None or self._stress is None:
                preds.append(None)
                continue
            T, Nw, V = len(f["ids"]), f["Nw"], f["V"]
            lg = self._stress.run(["logits"], {
                "ids": np.array([f["ids"]], np.int64), "att": np.ones((1, T), np.int64),
                "tok_word": np.array([f["tok_word"]], np.int64), "chars": np.array(f["chars"], np.int64).reshape(Nw, f["L"]),
                "vpos": np.array(f["vpos"], np.int64).reshape(Nw, V),
                "vmask": np.array(f["vmask"], bool).reshape(Nw, V), "cap": np.array(f["cap"], np.float32)})[0]
            lg = lg.reshape(Nw, V).astype(np.float64)
            k = lg.argmax(1)
            conf = 1.0 / np.exp(lg - lg.max(1, keepdims=True)).sum(1)
            preds.append([[int(a), float(b)] for a, b in zip(k, conf)])
        return _stress.finish(preds)[0]

    def ipa(self, text: str) -> str:
        """Text -> IPA with the stresses of stress_text()."""
        return text_to_ipa(self.stress_text(text))

    # ------------------------------------------------------------------ audio
    def _frames(self, ids: list[int], dur: np.ndarray, speed: float, word_gap: int | None) -> np.ndarray:
        """Frames (25 ms) per token from the predicted durations."""
        L = len(ids)
        # cumulative rounding: the exact tempo with no steps (per-token rounding made 1.3 -> x1.13 but 1.4 -> x1.65)
        cum = np.round(np.cumsum(dur.reshape(-1)[:L].astype(np.float64) / speed))
        d = np.maximum(1, np.diff(np.r_[0.0, cum])).astype(int)
        d[0] = min(d[0], 4)  # the model gives the first token ~30 frames of silence that _pause_fit cuts anyway
        if word_gap is not None:  # a space between two words (not next to punctuation): at most word_gap frames
            for i in range(1, L):
                if ids[i] == self._space and ids[i - 1] not in self._punct and (i + 1 >= L or ids[i + 1] not in self._punct):
                    d[i] = min(d[i], word_gap)
            d = np.maximum(d, 0)
            if d.sum() == 0:
                d[0] = 1
        return d

    def _sentence(self, s: str, speed: float, vi: int, word_gap: int | None, pause: float | None) -> np.ndarray:
        ids = [0] + [self._sym[c] for c in text_to_ipa(s).replace("-", " ") if c in self._sym]
        L = len(ids)
        dur, h, t_en = self._text.run(["dur", "h", "t_en"], {"tokens": np.array([ids], np.int64),
                                                             "voice": np.array([vi], np.int64)})
        d = self._frames(ids, dur, speed, word_gap)
        T = int(d.sum())
        aln = np.zeros((1, L, T), np.float32)
        aln[0, np.repeat(np.arange(L), d), np.arange(T)] = 1
        wav = self._dec.run(["wav"], {"h": h, "t_en": t_en, "aln": aln, "voice": np.array([vi], np.int64)})[0]
        w = wav.reshape(-1).astype(np.float32)
        return _pause_fit(w[: max(0, len(w) - 50)], s, speed, pause)

    def synth(self, text: str, voice: str = "woman", speed: float = 1.0, stress: bool = True, word_gap: int | None = 1,
              stretch_above: float | None = 1.2, end_pause: float | None = None, eq: bool = False) -> np.ndarray:
        """Text -> float32 mono audio at 24 kHz. [мъж] / [жена] (or [man] / [woman]) in the text switch the voice from
        there on.
        speed: 1.0 = normal, 1.2 = faster, 0.9 = slower. Above `stretch_above` the speech is made at 1.0 and then
          time-stretched with the pitch kept (clearer at 2x-4x); None = always change the model's durations.
        word_gap: frames (25 ms) at most between two words that have no punctuation between them (None = the model's
          own, usually 2 = 50 ms, which can split numbers: "сто двайсет _ и седем").
        end_pause: seconds of silence after the LAST sentence (None = by its end mark, 0.65-1.05 s; 0 = none).
        eq: a brighter sound (more 1.7 kHz and 9+ kHz, a little less 250 Hz)."""
        if not (np.isfinite(speed) and speed > 0):
            raise ValueError("speed must be a positive number")
        stretch = stretch_above is not None and speed > stretch_above
        model_speed = 1.0 if stretch else speed
        segs, v, last = [], _voice(voice), 0
        for m in _VTAG.finditer(text):
            segs.append((v, text[last:m.start()]))
            v, last = _voice(m.group(1)), m.end()
        segs.append((v, text[last:]))
        jobs = []
        for vi, s in segs:
            if not s.strip():
                continue
            s = alone_text(s) or s  # "?", "...", one letter alone: say the names (screen readers send such texts)
            if stress:
                s = self.stress_text(s.strip())
            jobs += [(x, vi) for x in _sentences(s)]
        out = [self._sentence(x, model_speed, vi, word_gap, end_pause if k == len(jobs) - 1 else None)
               for k, (x, vi) in enumerate(jobs)]
        a = np.concatenate(out) if out else np.zeros(0, np.float32)
        if stretch:
            a = wsola(a, speed)
        return presence_eq(a) if eq else a

    def stream(self, text: str, voice: str = "woman", speed: float = 1.0, ctx: int = 6):
        """Like synth(), but yields float32 audio chunks as they are made (first audio after ~12 frames of one
        sentence): for screen readers. Uses the decoder split in two (decoder_prosody / decoder_gen, downloaded on
        first use). word_gap 25 ms and the first-token rule as in synth(); no time-stretch and no EQ."""
        from .stream import stream
        return stream(self, text, voice=voice, speed=speed, ctx=ctx)

    @staticmethod
    def save(audio: np.ndarray, path: str | os.PathLike) -> None:
        import soundfile as sf
        sf.write(str(path), audio, SR)
