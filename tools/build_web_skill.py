"""Build the claude.ai (web / desktop chat) version of the training-video skill as a zip to upload.

    python3 -B tools/build_web_skill.py        →  dist/training-video-<version>-web.zip

claude.ai has no plugin around the skill: no ${CLAUDE_SKILL_DIR} / ${CLAUDE_PLUGIN_ROOT}, no allowed-tools, and
code runs in a Linux sandbox with restricted network. The build therefore
  - copies skills/training-video/ (without tests) and puts themes/ and package.json inside it,
  - (the voice — vendor/bgmtts and models/ — is already part of the skill, so huggingface.co is never needed),
  - packs the models with xz, so the skill stays under claude.ai's 30 MB (unpacked) limit,
  - keeps only name + description in the frontmatter,
  - adds a short "claude.ai" section on top of SKILL.md with the paths and limits of the sandbox.
The Claude Code plugin itself is not touched.
"""
import json
import re
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "skills" / "training-video"
NAME = "training-video"
LIMIT = 30 * 10**6   # claude.ai: "Zip of uncompressed size exceeds 30Mb" (taken as the smaller, decimal MB)

WEB = """
## В claude.ai (web / desktop чат) — прочети първо

Тази версия е за claude.ai: кодът върви в Linux пясъчник, не на компютъра на човека.

- `${CLAUDE_SKILL_DIR}` по-долу е папката на този SKILL.md (обикновено `/mnt/skills/user/training-video`; ако не е, намери я с `ls -d /mnt/skills/*/training-video`). Темите са в `${CLAUDE_SKILL_DIR}/themes/` (`${CLAUDE_PLUGIN_ROOT}/themes/` = същото). Командата за Python е `python3`.
- Скиловата папка е само за четене: за рендера копирай `${CLAUDE_SKILL_DIR}/package.json` в `~/.training-video/`, после в тази папка `npm i` и `npx playwright install chromium` (ако мрежата не позволи — кажи го прямо).
- **Режим „по код“ не се предлага** тук (няма как да се вдигне приложението на човека). Само „по материали“: файлове, качени в чата (`/mnt/user-data/uploads/`), свързан Google Drive, линкове.
- Папката на видеото е `~/videos/<кратко-име>/` вместо „Документи“; готовите файлове (mp4, srt, wav-ове за слушане) копирай в `/mnt/user-data/outputs/` и ги дай на човека като файлове — той ги слуша и гледа от там. `open` / `start` няма.
- **Гласът е в скила** (`vendor/bgmtts`, `models/`) — huggingface.co не е нужен. Трябват само `numpy` и `onnxruntime` от PyPI: реда от `doctor.py`. Ако и PyPI е спрян, спри и кажи на човека, че администраторът трябва да разреши мрежов достъп на code execution. Не заобикаляй.
- **Дълги команди.** Пускай `narrate.py` и `render.cjs` **на преден план**, с лимит до 10 минути. Не във фонов режим и без `nohup … &`: фоновата задача „свършва“ веднага, а процесът се спира по-късно без следа. Ако една команда не стига: `narrate.py` продължава от където е спрял — пусни го пак; рендерът — по глави: `render.cjs <папка> render --chapters s01,s02,…`, после следващите, накрая `render.cjs <папка> render` (слепва и добавя звука). Преди нов рендер се увери, че предишният е спрял — заключването го проверява и казва „друг рендер вече върви“.
- **Пробите на гласовете:** `voices.py` без `--project` (тук проект няма) — пише в `~/.training-video/гласове/`; копирай двата wav-а в `/mnt/user-data/outputs/`, за да ги чуе човекът.
- Пясъчникът е временен: между разговорите нищо не остава.
"""


def main():
    version = json.loads((ROOT / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))["version"]
    build = ROOT / "dist" / "web"
    if build.exists():
        shutil.rmtree(build)
    skill = build / NAME
    shutil.copytree(SRC, skill, ignore=shutil.ignore_patterns("tests", "__pycache__", "*.pyc", ".DS_Store"))
    shutil.copytree(ROOT / "themes", skill / "themes", ignore=shutil.ignore_patterns(".DS_Store"))
    shutil.copy2(ROOT / "package.json", skill / "package.json")
    sys.path.insert(0, str(SRC / "scripts"))
    import tvlib
    if not tvlib.bundled_models():
        sys.exit(f"{tvlib.BUNDLED}: the voice models are missing ({', '.join(tvlib.BUNDLED_MODELS)})")
    # claude.ai refuses a skill whose files add up to more than 30 MB: the models go in as .xz (29.5 → 18.5 MB),
    # tvlib.bundled_models() unpacks them once on first use.
    for f in tvlib.BUNDLED_MODELS:
        src = skill / "models" / f
        print(f"xz {f} …")
        subprocess.run(["xz", "-9e", "-T0", "-f", str(src)], check=True)
    total = sum(f.stat().st_size for f in skill.rglob("*") if f.is_file())
    if total > LIMIT:
        sys.exit(f"the skill is {total / 2**20:.1f} MB unpacked; claude.ai allows {LIMIT / 2**20:.0f} MB")

    md = (skill / "SKILL.md").read_text(encoding="utf-8")
    m = re.match(r"---\n(.*?)\n---\n", md, re.S)
    if not m:
        sys.exit("SKILL.md: no frontmatter")
    front = {k: v for k, v in (line.split(": ", 1) for line in m.group(1).splitlines())}
    if len(front["description"]) > 1024:
        sys.exit(f"description is {len(front['description'])} chars; claude.ai allows 1024")
    body = md[m.end():]
    title, rest = body.split("\n", 2)[1], body.split("\n", 2)[2]  # "\n# Обучително видео\n..."
    out = f"---\nname: {front['name']}\ndescription: {front['description']}\n---\n\n{title}\n{WEB}{rest}"
    (skill / "SKILL.md").write_text(out, encoding="utf-8")

    zpath = ROOT / "dist" / f"{NAME}-{version}-web.zip"
    with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted(skill.rglob("*")):
            if f.is_file():
                z.write(f, f.relative_to(build).as_posix())
    print(f"{zpath}  ({zpath.stat().st_size / 2**20:.1f} MB)")


if __name__ == "__main__":
    main()
