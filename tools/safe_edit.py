#!/usr/bin/env python3
"""Edit a text file that several sessions share, one writer at a time.

Two sessions can each read a file, change their own copy and write it back. The second write
then removes the first one's change, and no error appears anywhere. This tool closes that gap:

  1. A writer takes a lock and waits its turn, so it always starts from the newest text.
  2. Just before saving, it checks that the file is still the one it read. A program that does
     not use this tool may have saved in between. If so, the change is applied again to the
     newer text.
  3. The new text goes to a temporary file that replaces the old one in a single step, so a
     crash cannot leave half a file.

From a terminal:

    python tools/safe_edit.py append  FILE --text "a new line"
    python tools/safe_edit.py replace FILE --old "text that is there" --new "text you want"

Give "-" as the value of --text or --new to read it from standard input.

From Python:

    from safe_edit import edit
    edit("memory/priorities.md", lambda text: text.replace("old", "new"))
"""
import argparse
import hashlib
import os
import shutil
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LOCKS = ROOT / ".locks"     # beside the files, because the system temp folder can differ between sessions
LOCK_WAIT = 45.0            # seconds a writer waits for its turn

_held = threading.local()   # files this thread has locked, so an edit inside an edit does not wait for itself


class SafeEditError(Exception):
    """Nothing was written. The message says why."""


class FileBusy(SafeEditError):
    """Another writer held the file for the whole wait."""


class FileChanged(SafeEditError):
    """A program that does not take the lock kept changing the file."""


class StrayCharacter(SafeEditError):
    """The new text holds a control character that the old text did not."""


class TextNotFound(SafeEditError):
    """The text to replace is missing, or is there more than once."""


def _os_lock(handle, on):
    """An operating-system lock: if the program holding it crashes, the system releases it."""
    if os.name == "nt":
        import msvcrt
        handle.seek(0)
        msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK if on else msvcrt.LK_UNLCK, 1)
    else:
        import fcntl
        fcntl.flock(handle, (fcntl.LOCK_EX | fcntl.LOCK_NB) if on else fcntl.LOCK_UN)


class turn:
    """`with turn(path):` holds the file for one writer."""

    def __init__(self, path, wait=None):
        self.name = os.path.basename(str(path))
        self.key = os.path.normcase(os.path.realpath(str(path)))
        self.wait = wait
        self.handle = None

    def __enter__(self):
        mine = _held.__dict__.setdefault("files", set())
        if self.key in mine:
            return self
        LOCKS.mkdir(exist_ok=True)
        name = hashlib.sha256(self.key.encode("utf-8")).hexdigest()[:32] + ".lock"
        handle = open(LOCKS / name, "a+b")
        end = time.monotonic() + (LOCK_WAIT if self.wait is None else self.wait)
        while True:
            try:
                _os_lock(handle, True)
                break
            except (BlockingIOError, PermissionError):
                if time.monotonic() >= end:
                    handle.close()
                    raise FileBusy("%s is held by another writer. Nothing was written; run the edit again."
                                   % self.name) from None
                time.sleep(0.05)
            except BaseException:
                handle.close()
                raise
        self.handle = handle
        mine.add(self.key)
        return self

    def __exit__(self, *exc):
        if self.handle is None:
            return
        _held.files.discard(self.key)
        try:
            _os_lock(self.handle, False)
        finally:
            self.handle.close()
            self.handle = None


def _on_disk(path):
    try:
        return path.read_bytes()
    except FileNotFoundError:
        return None


def _check_characters(old, new):
    """Refuse control characters that this edit adds.

    They usually come from a Windows path in an ordinary Python string, where a backslash
    followed by a letter such as b or a turns into one invisible character. The text looks
    almost right afterwards, so nobody notices. A tab is a normal character and is allowed.
    """
    bad = {c for c in new if (ord(c) < 32 or 127 <= ord(c) < 160) and c not in "\n\t"}
    for c in sorted(bad):
        if new.count(c) > old.count(c):
            line = new[:new.index(c)].count("\n") + 1
            raise StrayCharacter("the new text holds the control character %r, first on line %d. "
                                 "Nothing was written. Check any backslashes in it." % (c, line))


def _swap(path, before, data):
    """Put `data` in place of the file. False if the file is no longer the one that was read."""
    temporary = path.with_name("%s.%d.tmp" % (path.name, os.getpid()))
    try:
        with open(temporary, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        if before is not None:
            shutil.copymode(path, temporary)
        for attempt in range(40):
            if _on_disk(path) != before:
                return False
            try:
                os.replace(temporary, path)
                return True
            except PermissionError:         # Windows: a reader has the file open for a moment
                if attempt == 39:
                    raise
                time.sleep(0.05)
    finally:
        if temporary.exists():
            temporary.unlink()


def edit(path, change, tries=5):
    """Replace the file's text with change(text). Returns True if the file was written.

    `change` must work from the text it is given, because it runs again on newer text when
    another program saved the file first. Text you read earlier and kept would undo that save.
    Lines reach `change` ending in a plain newline; the file keeps the line ending it had.
    """
    path = Path(os.path.realpath(str(path)))
    for _ in range(tries):
        with turn(path):
            before = _on_disk(path)
            raw = (before or b"").decode("utf-8")
            windows_lines = raw.count("\r\n") * 2 > raw.count("\n")
            text = raw.replace("\r\n", "\n")
            new = change(text).replace("\r\n", "\n")
            if new == text:
                return False
            _check_characters(text, new)
            if _swap(path, before, (new.replace("\n", "\r\n") if windows_lines else new).encode("utf-8")):
                return True
        time.sleep(0.1)
    raise FileChanged("%s kept changing while it was being edited. Nothing was written; run the edit again."
                      % path.name)


def append(path, text):
    """Add text at the end of the file, on a line of its own."""
    def change(old):
        return old + ("\n" if old and not old.endswith("\n") else "") + text.rstrip("\n") + "\n"
    return edit(path, change)


def replace(path, old, new):
    """Replace text that appears exactly once."""
    old = old.replace("\r\n", "\n")

    def change(text):
        found = text.count(old) if old else 0
        if found != 1:
            raise TextNotFound("the text to replace is in %s %d times; it must be there once. "
                               "Nothing was written." % (os.path.basename(str(path)), found))
        return text.replace(old, new)
    return edit(path, change)


def value_or_stdin(value):
    """The value itself, or standard input when the value is "-"."""
    return sys.stdin.buffer.read().decode("utf-8") if value == "-" else value


def main(argv=None):
    parser = argparse.ArgumentParser(description="Edit a shared text file, one writer at a time.")
    commands = parser.add_subparsers(dest="command", required=True)
    p = commands.add_parser("append", help="add a line at the end")
    p.add_argument("file")
    p.add_argument("--text", required=True)
    p = commands.add_parser("replace", help="replace text that appears exactly once")
    p.add_argument("file")
    p.add_argument("--old", required=True)
    p.add_argument("--new", required=True)
    a = parser.parse_args(argv)
    if not os.path.isfile(a.file):
        print("REFUSED: there is no file %s" % a.file, file=sys.stderr)
        return 2
    try:
        if a.command == "append":
            wrote = append(a.file, value_or_stdin(a.text))
        else:
            wrote = replace(a.file, a.old, value_or_stdin(a.new))
    except SafeEditError as error:
        print("REFUSED: %s" % error, file=sys.stderr)
        return 2
    print("written" if wrote else "no change")
    return 0


if __name__ == "__main__":
    sys.exit(main())
