#!/usr/bin/env python3
"""Make your own working folder from the template.

    python tools/new_folder.py ../my-brain
    python tools/new_folder.py ../my-brain --hooks      also switch the two hooks on

It copies the template, the two tools and the hooks. It refuses a folder that already has files
in it, so it cannot overwrite anything.
"""
import argparse
import os
import shutil
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent


def make(target, hooks=False):
    target = Path(target).expanduser().resolve()
    if target.exists() and (not target.is_dir() or any(target.iterdir())):
        raise FileExistsError("%s already exists and is not an empty folder" % target)
    skip = shutil.ignore_patterns("__pycache__", "new_folder.py", "hook-errors.log")
    shutil.copytree(REPO / "template", target, dirs_exist_ok=True, ignore=skip)
    shutil.copytree(REPO / "tools", target / "tools", ignore=skip)
    shutil.copytree(REPO / "hooks", target / "hooks", ignore=skip)
    shutil.copy(REPO / ".gitignore", target / ".gitignore")
    if hooks:
        text = (REPO / "hooks" / "settings.example.json").read_text(encoding="utf-8")
        if os.name == "nt":                 # Python on Windows is usually installed as python, not python3
            text = text.replace('"python3"', '"python"')
        (target / ".claude").mkdir()
        (target / ".claude" / "settings.json").write_text(text, encoding="utf-8")
    return target


def main(argv=None):
    parser = argparse.ArgumentParser(description="Make a working folder from the template.")
    parser.add_argument("target")
    parser.add_argument("--hooks", action="store_true", help="switch the two hooks on")
    a = parser.parse_args(argv)
    try:
        print("made %s" % make(a.target, a.hooks))
    except FileExistsError as error:
        print("REFUSED: %s" % error, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
