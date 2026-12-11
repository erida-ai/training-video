"""Shared ground for the training-video scripts: folders, the voice, projects.

The voice is Глас БГ / bgmtts (https://huggingface.co/monydochev/bgmtts) — Bulgarian, MIT, on this computer's
processor: no key, no account, no bill. Its code (vendor/bgmtts) and models (models/) ship with the skill; the Python
that runs every project needs only numpy and onnxruntime:  <the Python command> -m pip install numpy onnxruntime
Only Bulgarian: English narration is not offered (there used to be a Gemini backend; it is gone).
A project is the folder Claude Code works in (a product repo, a folder of documents), marked by
.training-video/project.json {id, name}; a video points at it with video.json "project" — only for the report.
"""
import contextlib
import datetime
import json
import os
import sys
from pathlib import Path

# Windows consoles and pipes default to a legacy code page: every Cyrillic print would fail.
for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass

SKILL = Path(__file__).resolve().parents[1]
PLUGIN = SKILL.parents[1]
# The claude.ai build carries the themes inside the skill folder (there is no plugin around it).
THEMES = SKILL / "themes" if (SKILL / "themes").is_dir() else PLUGIN / "themes"
# Persistent state (browser, caches). Not inside the plugin folder: that one is replaced on every update.
HOME = Path(os.environ.get("TV_HOME") or Path.home() / ".training-video")
PROJECT_FILE = Path(".training-video") / "project.json"
REGISTRY = HOME / "projects.json"     # project id → name, folder: the projects the videos were made for

TTS_MODEL = "bgmtts"
TTS_VERSION = "0.3.2"   # vendor/bgmtts is this wheel, unpacked: https://huggingface.co/monydochev/bgmtts (MIT)
TTS_WHEEL = f"https://huggingface.co/monydochev/bgmtts/resolve/main/bgmtts-{TTS_VERSION}-py3-none-any.whl"
# The skill carries the bgmtts code (vendor/) and the three models it needs (models/), so nothing is downloaded from
# huggingface.co and no extra site has to be allowed. Only its two libraries come from PyPI, once.
VENDOR = SKILL / "vendor"
BUNDLED = SKILL / "models"
BUNDLED_MODELS = ("text.int8.onnx", "decoder.int8.onnx", "stress_small.onnx")
TTS_DEPS = ("numpy", "onnxruntime>=1.17")
if (VENDOR / "bgmtts").is_dir() and str(VENDOR) not in sys.path:
    sys.path.insert(0, str(VENDOR))


def bundled_models():
    """The folder with every model bgmtts needs, from the skill; else None (download from the Hub).

    The claude.ai build carries them as .onnx.xz (claude.ai refuses a skill over 30 MB unpacked): they are unpacked
    once into HOME/models-<version>/, because the skill folder there is read-only."""
    if all((BUNDLED / f).is_file() for f in BUNDLED_MODELS):
        return BUNDLED
    if not all((BUNDLED / (f + ".xz")).is_file() for f in BUNDLED_MODELS):
        return None
    import lzma
    import shutil
    out = HOME / f"models-{TTS_VERSION}"
    for f in BUNDLED_MODELS:
        if not (out / f).is_file():
            out.mkdir(parents=True, exist_ok=True)
            tmp = out / (f + ".part")
            with lzma.open(BUNDLED / (f + ".xz")) as src, open(tmp, "wb") as dst:
                shutil.copyfileobj(src, dst, 1 << 20)
            tmp.replace(out / f)
    return out


def tts_install():
    """What to give `pip install`: the libraries of the vendored bgmtts, or the whole wheel if it is not vendored."""
    if (VENDOR / "bgmtts").is_dir():
        return " ".join(f'"{d}"' for d in TTS_DEPS)
    return f'"bgmtts @ {TTS_WHEEL}"'


# The voice is local and free: the video's cost is the time on this computer, nothing is paid per line.
PRICES_DATE = "11.12.2026"


def load_json(path, default=None):
    p = Path(path)
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else default


def language(code):
    """languages/<code>.json — the speed and the stress rules of one language. Only bg exists."""
    data = load_json(SKILL / "languages" / f"{code}.json")
    if data is None:
        known = ", ".join(sorted(p.stem for p in (SKILL / "languages").glob("*.json")))
        raise SystemExit(f"no languages/{code}.json (known: {known}); the voice speaks Bulgarian only")
    return data


def video_config(video_dir):
    """video.json of a video folder: name, lang, voice, subtitles, theme, speed. Missing keys get defaults."""
    cfg = load_json(Path(video_dir) / "video.json", {}) or {}
    if cfg.get("project"):
        use_project(Path(video_dir) / cfg["project"])     # relative to the video folder, or absolute
    cfg.setdefault("lang", "bg")
    cfg.setdefault("subtitles", [cfg["lang"]])
    cfg.setdefault("theme", "neutral")
    cfg.setdefault("voice", language(cfg["lang"])["voice"])
    cfg.setdefault("speed", 1.0)
    return cfg


# ---------- one process per video folder ----------

def pid_alive(pid):
    """Is the process still running? (os.kill(pid, 0) on Windows would send Ctrl+C, so ask the system there.)"""
    if os.name == "nt":
        import ctypes
        k = ctypes.windll.kernel32
        h = k.OpenProcess(0x1000, False, int(pid))   # PROCESS_QUERY_LIMITED_INFORMATION
        if not h:
            return False
        code = ctypes.c_ulong()
        ok = k.GetExitCodeProcess(h, ctypes.byref(code))
        k.CloseHandle(h)
        return bool(ok) and code.value == 259     # STILL_ACTIVE
    try:
        os.kill(int(pid), 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


@contextlib.contextmanager
def lock(path, what="тази стъпка"):
    """A lock file with this process's id: a second run in the same folder stops with a clear message instead of
    writing over the first (an agent that starts a command again while the first one still runs). A lock left by a
    process that is gone is stale: said in one line and taken over."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    for _ in range(2):
        try:
            fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            held = load_json_safe(path)
            if held.get("pid") and held["pid"] != os.getpid() and pid_alive(held["pid"]):
                raise SystemExit(f"{what} вече върви в тази папка (PID {held['pid']}, от {held.get('started', '?')}) — "
                                 "изчакайте я да свърши; не пускайте втора")
            print(f"остаряло заключване (PID {held.get('pid', '?')} вече не работи) — продължавам", flush=True)
            path.unlink(missing_ok=True)
            continue
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump({"pid": os.getpid(), "started": datetime.datetime.now().isoformat(timespec="seconds")}, f)
        try:
            yield
        finally:
            if load_json_safe(path).get("pid") == os.getpid():
                path.unlink(missing_ok=True)
        return
    raise SystemExit(f"не можах да заключа {path}")


def load_json_safe(path):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8")) or {}
    except (OSError, ValueError):
        return {}


# ---------- projects ----------

_project = {}


def read_project(folder):
    """{id, name, path} of the project in this folder, or None."""
    folder = Path(folder).resolve()
    data = load_json(folder / PROJECT_FILE)
    return {**data, "path": str(folder)} if data and data.get("id") else None


def use_project(folder):
    """The project of the video: names the video's folder in the report. Children (tts.py from narrate.py) inherit
    it via TV_PROJECT."""
    p = read_project(folder)
    if not p:
        raise SystemExit(f"{folder}: няма .training-video/project.json — пуснете key.py note {folder}")
    _project.clear()
    _project.update(p)
    os.environ["TV_PROJECT"] = p["path"]
    return p


def project():
    if not _project and os.environ.get("TV_PROJECT"):
        use_project(os.environ["TV_PROJECT"])
    return _project or None


# ---------- the voice ----------

_engine = {}


def tts_engine():
    """The loaded bgmtts model, from the skill's models/ (else downloaded once from the Hub); ~2 s for the first line."""
    # never send an account token: the models are public, and the cache is shared with other TTS users
    os.environ.setdefault("HF_HUB_DISABLE_IMPLICIT_TOKEN", "1")
    if "tts" not in _engine:
        try:
            from bgmtts import TTS
        except ImportError:
            raise SystemExit(f"на гласа му липсват библиотеки за този Python ({sys.executable}) — "
                             f"{Path(sys.executable).stem} -m pip install {tts_install()}")
        _engine["tts"] = TTS(model_dir=bundled_models())
    return _engine["tts"]


def speak(text, voice, speed=1.0):
    """One narration line from bgmtts. Returns (float32 mono samples at 24000 Hz, {} — nothing is billed)."""
    return tts_engine().synth(text, voice=voice, speed=speed), {}


