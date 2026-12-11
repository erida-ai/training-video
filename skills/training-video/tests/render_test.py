#!/usr/bin/env python3
"""Test of what long videos need from lines.py and render.cjs — without the voice (silence) and without the network.

  lines.py   LONG / CHAPTER / FORMULA warnings and the forecast; a topic split into chapters s03a / s03b with the
             line ids kept (s03_01 in chapter s03b)
  render     two renders of one folder at once: the second stops on the lock, the first makes a valid video
             a render killed half way goes on from the finished chapters; the video is as long as timeline.json
             --chapters renders only those segments
             a damaged silent video at the last step: a clear message, no ENOBUFS
  stills     OVERFLOW with pixels, side and the line the element appears on

Usage: <python> -B tests/render_test.py [--keep]
"""
import json
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path

for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass

SKILL = Path(__file__).resolve().parents[1]
PY = [sys.executable, "-B"]
NODE = shutil.which("node") or "node"
RENDER = [NODE, str(SKILL / "deck" / "render.cjs")]
results = []


def check(name, ok, detail=""):
    results.append((name, ok))
    print(f"{'OK  ' if ok else 'FAIL'} {name}" + (f": {detail}" if detail else ""), flush=True)


def run(cmd, timeout=600):
    r = subprocess.run(cmd, capture_output=True, timeout=timeout)
    return r.returncode, (r.stdout + r.stderr).decode("utf-8", "replace")


def duration(f):
    try:
        return float(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                                              "-of", "csv=p=0", str(f)]))
    except (OSError, subprocess.CalledProcessError, ValueError):
        return 0.0


def valid(f):
    r = subprocess.run(["ffmpeg", "-v", "error", "-i", str(f), "-f", "null", "-"], capture_output=True)
    return r.returncode == 0 and not r.stderr.strip()


LONG = ("Това е дълга реплика, която обяснява подробно метода и неговото приложение в практиката на екипа. " * 6).strip()


def make(v):
    (v / "slides").mkdir(parents=True)
    beats = lambda ch, n, start=0: [{"id": f"{ch}_{i:02d}", "text": f"Реплика номер {i + 1} от тази тема за тест."}
                                    for i in range(start, start + n)]
    script = {"chapters": [
        {"id": "s01", "title": "Първа", "beats": beats("s01", 1) + [
            {"id": "s01_01", "text": "Рискът R(h) е по-малък (risk), а f(x) расте."},
            {"id": "s01_02", "text": "Границата е m ≥ (1/ε)·(ln|H| + ln(1/δ)) за обобщаване (generalization)."}]},
        {"id": "s02", "title": "Втора", "beats": beats("s02", 10)},
        # one topic on two slides: the same part, the line ids go on (s03_01 is in chapter s03b)
        {"id": "s03a", "part": 3, "title": "Трета", "beats": [{"id": "s03_00", "text": LONG}]},
        {"id": "s03b", "part": 3, "title": "Трета, продължение", "beats": beats("s03", 2, 1)},
    ]}
    (v / "script.json").write_text(json.dumps(script, ensure_ascii=False, indent=1), encoding="utf-8")
    (v / "video.json").write_text(json.dumps({"name": "тест", "theme": "neutral"}), encoding="utf-8")
    (v / "slides" / "s01.html").write_text('<div class="lead" data-b="1">Кратко</div>', encoding="utf-8")
    (v / "slides" / "s02.html").write_text(
        '<div class="grid-2">' + "".join(f'<div class="card" data-b="{i}"><h3>Карта {i}</h3><p>Текст</p></div>'
                                         for i in range(10)) + "</div>", encoding="utf-8")
    (v / "slides" / "s03a.html").write_text('<div class="quote" data-b="0">Една тема</div>', encoding="utf-8")
    # data-b counts from 0 on every slide: the first line of s03b is s03_01
    (v / "slides" / "s03b.html").write_text('<div class="lead" data-b="0">Продължение</div>'
                                            '<div class="lead" data-b="1">Още</div>', encoding="utf-8")


def main():
    keep = "--keep" in sys.argv
    root = Path(tempfile.mkdtemp(prefix="tv-render-")) / "Дълго видео 'тест'"
    v = root / "видео"
    make(v)
    print(f"папка: {v}")

    code, out = run(PY + [str(SKILL / "scripts" / "lines.py"), str(v)])
    check("lines.py: изход 0", code == 0, out.strip().splitlines()[-1] if out.strip() else "")
    check("lines.py: LONG", "LONG s03_00" in out)
    check("lines.py: CHAPTER", "CHAPTER s02: 10 реплики" in out)
    check("lines.py: FORMULA", "FORMULA s01_02" in out)
    check("lines.py: прогноза", "Прогноза: 16 реплики" in out)
    check("lines.py: латинската скоба не се чете", "generalization" not in (v / "audio" / "txt" / "s01_02.txt").read_text(encoding="utf-8"))
    check("lines.py: без съобщение за еталонната реплика при първо пускане", "reference line" not in out)
    said = (v / "audio" / "txt" / "s01_01.txt").read_text(encoding="utf-8")
    check("lines.py: скоба, залепена за дума, остава", said == "Рискът R(h) е по-малък, а f(x) расте.", said)

    run(RENDER + [str(v), "silence"])
    code, out = run(RENDER + [str(v), "stills", "s02"])
    over = [l for l in out.splitlines() if l.startswith("OVERFLOW s02")]
    check("stills: OVERFLOW с пиксели и реплика", any("px" in l and "реплика s02_" in l for l in over), over[0] if over else out[-300:])
    check("stills: подсказка за твърде много съдържание", any("разделете главата" in l for l in over))

    # two at once: the second must stop on the lock
    first = subprocess.Popen(RENDER + [str(v), "all"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    lock = v / "build" / ".render.lock"
    for _ in range(100):
        if lock.exists():
            break
        time.sleep(0.1)
    code, out = run(RENDER + [str(v), "all"])
    check("заключване: вторият спира", code != 0 and "друг рендер вече върви" in out, out.strip().splitlines()[-1] if out.strip() else "")
    out1 = first.communicate(timeout=600)[0].decode("utf-8", "replace")
    final = v / "final" / "тест.mp4"
    tl = json.loads((v / "timeline.json").read_text(encoding="utf-8"))
    check("заключване: първият завършва", first.returncode == 0 and valid(final), out1.strip().splitlines()[-1])
    check("заключването е махнато", not lock.exists())

    # killed half way, then again: the finished chapters are kept
    shutil.rmtree(v / "build" / "seg")
    final.unlink()
    p = subprocess.Popen(RENDER + [str(v), "all"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    seg = v / "build" / "seg"
    for _ in range(600):
        if seg.exists() and len([f for f in seg.glob("*.mp4") if ".partial" not in f.name]) >= 2:
            break
        time.sleep(0.1)
    p.send_signal(signal.SIGKILL if hasattr(signal, "SIGKILL") else signal.SIGTERM)
    p.wait()
    done = len([f for f in seg.glob("*.mp4") if ".partial" not in f.name])
    check("прекъснат рендер: има готови глави", 2 <= done < 4, f"{done} от 4")
    code, out = run(RENDER + [str(v), "all"])
    check("продължение: остаряло заключване, продължава", code == 0 and "остаряло заключване" in out and
          "готови глави от преди: " in out, next((l for l in out.splitlines() if "готови глави" in l), out[-300:]))
    d, want = duration(final), tl[-1]["end"]
    check("продължение: дължина = timeline.json (±0,1 s)", abs(d - want) <= 0.1, f"{d:.2f} / {want:.2f} s")
    check("продължение: видеото е валидно", valid(final))

    # a damaged segment (cut short): made again on its own, the others are kept
    s02 = next(seg.glob("s02-*.mp4"))
    s02.write_bytes(s02.read_bytes()[: s02.stat().st_size // 3])
    code, out = run(RENDER + [str(v), "all"])
    check("повреден сегмент: прави се наново само той", code == 0 and "глава s02: сегментът е повреден" in out and
          "готови глави от преди: 3" in out and valid(final), next((l for l in out.splitlines() if "повреден" in l), out[-300:]))

    # only some chapters: a changed slide makes only its own segment again
    (v / "slides" / "s03b.html").write_text('<div class="lead" data-b="0">Продължение (ново)</div>'
                                            '<div class="lead" data-b="1">Още</div>', encoding="utf-8")
    code, out = run(RENDER + [str(v), "render", "--chapters", "s03b"])
    check("--chapters: само s03b", code == 0 and "глава s03b" in out and "глава s01" not in out, out.strip().splitlines()[-1])
    code, out = run(RENDER + [str(v), "all"])
    check("след --chapters: всичко друго е готово", code == 0 and "готови глави от преди: 4" in out)

    # a damaged silent video at the last step: a clear message, not ENOBUFS
    bad = v / "build" / "bad.mp4"
    good = (v / "build" / "video-silent.mp4").read_bytes()
    bad.write_bytes(good[:4096] + bytes(range(256)) * 20000)
    js = ("const r=require(process.argv[1]);const v=r.load(process.argv[2]);"
          "try{r.mux(v,process.argv[3]);console.log('NO ERROR')}catch(e){console.log(e.message);process.exit(1)}")
    code, out = run([NODE, "-e", js, str(SKILL / "deck" / "render.cjs"), str(v), str(bad)])
    check("повреден вход: ясно съобщение", code != 0 and "ffmpeg не можа да сглоби видеото" in out and "ENOBUFS" not in out,
          out.strip().splitlines()[0][:120] if out.strip() else "")
    check("повреден вход: няма .partial", not list((v / "final").glob("*.partial.mp4")))

    failed = [n for n, ok in results if not ok]
    print(f"\n{len(results) - len(failed)}/{len(results)} OK" + (f"; FAIL: {', '.join(failed)}" if failed else ""))
    if keep or failed:
        print(f"папка: {v}")
    else:
        shutil.rmtree(root.parent, ignore_errors=True)
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
