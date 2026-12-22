#!/usr/bin/env python3
"""PreToolUse hook: stop a session from reading a whole file it has already read.

The second copy adds nothing and takes up context. The hook looks through the session's
transcript for an earlier whole read of the same file. A second read is still right in these
cases, and the hook allows them:

  1. The file changed on disk after the earlier read, or this session edited it.
  2. The conversation was compacted since, so the earlier copy is no longer in context.
  3. The earlier read failed, or has no result yet. The call being judged may already be in the
     transcript when the hook runs, and counting it would refuse the first read of a file.
  4. The read asks for part of the file, with offset, limit or pages.
  5. A subagent is reading. It has its own context, so only its own transcript counts.

If something cannot be read or understood, the hook allows the call and writes a line to
hook-errors.log.

The layout of the transcript is not a documented interface, so a Claude Code update may change
it. The hook would then find no earlier read and allow every call.
"""
import datetime
import json
import os
import sys

WRITERS = ("Write", "Edit", "MultiEdit", "NotebookEdit")


def log_error(message):
    try:
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "hook-errors.log"), "a",
                  encoding="utf-8") as f:
            f.write("duplicate_read: %s\n" % message)
    except OSError:
        pass


def same_file(a, b):
    return os.path.normcase(os.path.abspath(a)) == os.path.normcase(os.path.abspath(b))


def is_part(wanted):
    return bool(wanted.get("offset") or wanted.get("limit") or wanted.get("pages"))


def earlier_read(transcript, path):
    """The time of the last whole read of `path` that is still in context, or None."""
    when, waiting = None, {}                # waiting: read id -> time, until its result appears
    name = json.dumps(os.path.basename(path), ensure_ascii=False)[1:-1]
    escaped = json.dumps(os.path.basename(path))[1:-1]
    with open(transcript, encoding="utf-8", errors="replace") as f:
        for line in f:
            # Most lines are irrelevant and can be long, so look for a word before parsing.
            compacted = "compact_boundary" in line or "isCompactSummary" in line
            if not (compacted or name in line or escaped in line or (waiting and "tool_use_id" in line)):
                continue
            try:
                record = json.loads(line)
            except ValueError:
                continue                    # the last line may still be being written
            if not isinstance(record, dict):
                continue
            if record.get("subtype") == "compact_boundary" or record.get("isCompactSummary"):
                when, waiting = None, {}
                continue
            message = record.get("message")
            content = message.get("content") if isinstance(message, dict) else None
            for block in content if isinstance(content, list) else []:
                if not isinstance(block, dict):
                    continue
                if block.get("type") == "tool_result" and block.get("tool_use_id") in waiting:
                    read_at = waiting.pop(block["tool_use_id"])
                    if not block.get("is_error"):
                        when = read_at or when      # a repeated record may carry no time
                elif block.get("type") == "tool_use":
                    wanted = block.get("input") or {}
                    target = wanted.get("file_path") or wanted.get("notebook_path")
                    if not isinstance(target, str) or not same_file(target, path):
                        continue
                    if block.get("name") in WRITERS:
                        when, waiting = None, {}
                    elif block.get("name") == "Read" and not is_part(wanted):
                        waiting[block.get("id")] = record.get("timestamp")
    return when


def decide(payload):
    """The reason to refuse this call, or None to allow it."""
    wanted = payload.get("tool_input") or {}
    path, transcript = wanted.get("file_path"), payload.get("transcript_path")
    if payload.get("tool_name") != "Read" or not path or not transcript or is_part(wanted):
        return None
    if payload.get("agent_id"):             # transcript_path names the main session's file even here
        transcript = os.path.join(os.path.splitext(transcript)[0], "subagents",
                                  "agent-%s.jsonl" % payload["agent_id"])
    if not os.path.exists(transcript) or not os.path.exists(path):
        return None
    when = earlier_read(transcript, path)
    if not when:
        return None
    read_at = datetime.datetime.fromisoformat(when.replace("Z", "+00:00")).timestamp()
    if os.path.getmtime(path) > read_at:
        return None
    return ("%s is already in this context: you read it earlier and it has not changed since. Use that copy. "
            "If you can no longer see it, or need one part again, Read it with offset and limit; this hook allows "
            "that." % os.path.basename(path))


def main():
    try:
        reason = decide(json.loads(sys.stdin.buffer.read().decode("utf-8")))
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
