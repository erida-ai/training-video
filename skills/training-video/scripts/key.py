#!/usr/bin/env python3
"""The project mark of a video — the small file the skill leaves in the folder it works in.

A project is the folder Claude Code works in (a product repo, a folder of documents). It is marked by
<project>/.training-video/project.json {id, name} — no secrets, fine in git, so the whole team shares the id.
The voice needs no key (Глас БГ runs on this computer), so this file only tells which folder a video belongs to.

Usage: key.py check <project>          — exit 0 when the folder is a project, 2 when it is not (the skill offers to make it)
       key.py note <project> [--name ИМЕ]
                                        — makes the project mark when missing (the name of the folder by default)
       key.py list                     — projects on this computer (from ~/.training-video/projects.json)
"""
import argparse
import json
import sys
import uuid
from pathlib import Path

import tvlib


def registry():
    return tvlib.load_json(tvlib.REGISTRY, {}) or {}


def register(p):
    reg = registry()
    reg[p["id"]] = {"name": p["name"], "path": p["path"]}
    tvlib.HOME.mkdir(parents=True, exist_ok=True)
    tvlib.REGISTRY.write_text(json.dumps(reg, ensure_ascii=False, indent=1), encoding="utf-8")


def make_project(folder, name):
    folder = Path(folder).resolve()
    if not folder.is_dir():
        raise SystemExit(f"{folder}: няма такава папка")
    f = folder / tvlib.PROJECT_FILE
    f.parent.mkdir(exist_ok=True)
    f.write_text(json.dumps({"id": str(uuid.uuid4()), "name": name or folder.name}, ensure_ascii=False, indent=1) + "\n",
                 encoding="utf-8")
    print(f"създаден {f} (без тайни; може да влезе в git, за да има проектът един id за целия екип)")
    return tvlib.read_project(folder)


def check(folder):
    p = tvlib.read_project(folder)
    if not p:
        print(f"НЯМА ПРОЕКТ: {Path(folder).resolve()} още не е проект (няма .training-video/project.json)")
        return 2
    print(f"OK: проект „{p['name']}“ ({p['path']}) — гласът работи на този компютър и не иска ключ")
    return 0


def note(folder, name=None):
    p = tvlib.read_project(folder) or make_project(folder, name)
    register(p)
    print(f"OK: проект „{p['name']}“ — {p['path']}")


def main():
    ap = argparse.ArgumentParser(usage=__doc__)
    ap.add_argument("cmd", choices=["check", "note", "list"])
    ap.add_argument("project", nargs="?")
    ap.add_argument("--name")
    a = ap.parse_args()
    if a.cmd != "list" and not a.project:
        raise SystemExit("кажете папката на проекта: key.py " + a.cmd + " <папка>")
    if a.cmd == "check":
        sys.exit(check(a.project))
    if a.cmd == "note":
        note(a.project, a.name)
    elif a.cmd == "list":
        rows = registry()
        for pid, r in rows.items():
            print(f"{r['name']}  {r['path']}  ({pid})")
        if not rows:
            print("няма проекти на този компютър")


if __name__ == "__main__":
    main()
