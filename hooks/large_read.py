#!/usr/bin/env python3
"""PreToolUse hook: stop the main session from reading a large file whole.

What the main session reads stays in its context until the session ends or is compacted. A
subagent can read the same file and return a few lines, so the size matters less there. This hook
refuses a whole read of a large text file in the main session and says what to do instead.

It allows:
  - any read inside a subagent (Claude Code sends `agent_id` only there);
  - any read with offset, limit or pages, because that read is already limited;
  - images, PDFs and other binary files, where the size on disk says little about the context.

If the input cannot be read, the hook allows the call and writes a line to hook-errors.log. A
hook that fails silently looks the same as one that works.

The limit is set in settings.json: large_read.py --limit-kb 25
"""
import json
import os
import re
import sys

LIMIT_KB = 25
HEADINGS = 40


def log_error(message):
    try:
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "hook-errors.log"), "a",
                  encoding="utf-8") as f:
            f.write("large_read: %s\n" % message)
    except OSError:
        pass


def limit_kb(argv):
    try:
        return int(argv[argv.index("--limit-kb") + 1])
    except (ValueError, IndexError):        # not given, or not a number
        return LIMIT_KB


def is_text(path):
    with open(path, "rb") as f:
        start = f.read(2048)
    return b"\0" not in start and not start.startswith(b"%PDF")


def outline(path):
    """The headings of a Markdown file with their line numbers, so the next read can be exact."""
    if not path.lower().endswith((".md", ".markdown")):
        return ""
    found, in_code = [], False
    with open(path, encoding="utf-8", errors="replace") as f:
        for number, line in enumerate(f, 1):
            if line.startswith("```"):
                in_code = not in_code
            elif not in_code and re.match(r"#{1,6} ", line):
                found.append("  line %d: %s" % (number, line.strip()[:100]))
    if not found:
        return ""
    more = "\n  and %d more" % (len(found) - HEADINGS) if len(found) > HEADINGS else ""
    return "\nIts headings:\n" + "\n".join(found[:HEADINGS]) + more


def decide(payload, limit):
    """The reason to refuse this call, or None to allow it."""
    if payload.get("tool_name") != "Read" or payload.get("agent_id"):
        return None
    wanted = payload.get("tool_input") or {}
    path = wanted.get("file_path")
    if not path or wanted.get("offset") or wanted.get("limit") or wanted.get("pages"):
        return None
    try:
        size = os.path.getsize(path)
        if size <= limit * 1024 or not is_text(path):
            return None
        headings = outline(path)
    except OSError:
        return None                         # a missing file is for the Read tool to report
    return ("%s is %d KB. The limit for a whole read in the main session is %d KB, because the text stays in this "
            "context for the rest of the session. Do one of these:\n"
            "1. Search the file for what you need, then Read that part with offset and limit.\n"
            "2. Send a subagent with the question and ask for the answer and its line numbers. This hook allows "
            "the whole read there.%s" % (os.path.basename(path), size // 1024, limit, headings))


def main():
    try:
        payload = json.loads(sys.stdin.buffer.read().decode("utf-8"))
        reason = decide(payload, limit_kb(sys.argv))
    except Exception as error:              # a broken hook must not stop the session's work
        log_error("allowed a call it could not judge (%r)" % error)
        return 0
    if reason:
        print(json.dumps({"hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "deny",
            "permissionDecisionReason": reason,
        }}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
