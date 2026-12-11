#!/usr/bin/env python3
"""One narration line: bgmtts on this computer → levelled → wav. Free and repeatable: the same text and voice give
the same sound, so a line is made again only when its text or the voice changed.

The voice and the speed come from the video (video.json next to audio/), so every line sounds the same.
--probe makes voice samples outside a video: the same text in both voices (or just --voice woman|man), for the
person to pick the voice before the script is spoken in full.

Usage: tts.py <in.txt> <out.wav>
       tts.py --probe [--voice woman|man] [--speed 1.0] <in.txt> <out|dir.wav>
  --probe with both voices writes <out> for the woman and <out> with _man before .wav for the man — compare them.
The last log line says voice, speed, gain and length; voices.py reads it.
"""
import argparse
import array
import os
import re
import subprocess
import wave
from pathlib import Path

import tvlib

RATE = 24000
LEVEL = -20         # LUFS of every line; the whole mix gets loudnorm -16 at the end


def level(pcm):
    """Same loudness for every line (LEVEL LUFS, linear gain, peaks at most -1 dBFS). Returns (pcm, gain dB)."""
    src = ["-f", "s16le", "-ar", str(RATE), "-ac", "1"]
    err = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", *src, "-i", "pipe:0", "-af", "ebur128=peak=sample",
                          "-f", "null", "-"], input=pcm, capture_output=True, check=True).stderr.decode()
    summary = err[err.rfind("Summary:"):]
    i, peak = (float(re.search(rf"{k}:\s+(-?[\d.]+|-inf)", summary).group(1)) for k in ("I", "Peak"))
    if i < -60:
        return pcm, 0.0
    gain = round(min(LEVEL - i, -1 - peak), 2)
    out = subprocess.run(["ffmpeg", "-v", "error", *src, "-i", "pipe:0", "-af", f"volume={gain}dB", *src, "pipe:1"],
                         input=pcm, capture_output=True, check=True).stdout
    return out, gain


def write_wav(path, pcm):
    """Written beside it first and renamed: a stopped run never leaves half a wav that looks finished."""
    path = Path(path)
    part = path.with_name(path.name + ".partial")
    with wave.open(str(part), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(pcm)
    os.replace(part, path)
    return len(pcm) / 2 / RATE


def samples(audio):
    """float32 mono → 16-bit little-endian samples with the peaks just below full scale."""
    peak = max((abs(x) for x in audio), default=0.0)
    k = 0.9 * 32767 / peak if peak else 0.0
    a = array.array("h", (int(max(-32768, min(32767, round(x * k)))) for x in audio))
    return a.tobytes()


def say(text, voice, speed, out):
    audio, _ = tvlib.speak(text, voice, speed)
    pcm, gain = level(samples(audio))
    d = write_wav(out, pcm)
    print(f"{out}: model={tvlib.TTS_MODEL} voice={voice} speed={float(speed):g} {d:.2f}s audio, {len(text)} chars, "
          f"{d / max(1, len(text)):.3f}s/char, gain={gain:+.1f}dB, free")
    return d


def main():
    p = argparse.ArgumentParser()
    p.add_argument("infile")
    p.add_argument("outfile")
    p.add_argument("--probe", action="store_true", help="samples outside a video: --voice/--speed allowed")
    p.add_argument("--voice", choices=["woman", "man"])
    p.add_argument("--speed", type=float)
    a = p.parse_args()

    out = Path(a.outfile)
    if not a.probe and (a.voice or a.speed):
        raise SystemExit("--voice/--speed change the voice of one line only: set them in video.json, or use --probe")
    cfg = {} if a.probe else tvlib.video_config(out.resolve().parent.parent)
    voice = a.voice or cfg.get("voice") or tvlib.language(cfg.get("lang", "bg"))["voice"]
    speed = a.speed or float(cfg.get("speed", 1.0))
    text = Path(a.infile).read_text(encoding="utf-8").strip()
    if not a.probe:
        say(text, voice, speed, out)
        return
    if a.voice:
        say(text, a.voice, speed, out)
        return
    # both voices, side by side, to choose from
    woman, man = out, out.with_name(f"{out.stem}_man{out.suffix}")
    d1 = say(text, "woman", speed, woman)
    d2 = say(text, "man", speed, man)
    print(f"проба: жена {woman} ({d1:.1f}s), мъж {man} ({d2:.1f}s) — пуснете ги и изберете")


if __name__ == "__main__":
    main()
