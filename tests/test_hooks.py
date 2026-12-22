"""The two hooks, run as Claude Code runs them: JSON on standard input, a decision on standard output."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HOOKS = Path(__file__).resolve().parent.parent / "hooks"


class Hooks(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.file = self.folder / "notes.md"
        self.file.write_text("# Title\n\ntext\n\n## Part two\n", encoding="utf-8")
        os.utime(self.file, (1000000000, 1000000000))       # changed long before any read below
        self.transcript = self.folder / "session.jsonl"

    def refused(self, hook, args=(), agent=None, tool="Read", **wanted):
        """The refusal text, or "" when the call is allowed."""
        payload = {"hook_event_name": "PreToolUse", "tool_name": tool, "transcript_path": str(self.transcript),
                   "tool_input": dict({"file_path": str(self.file)}, **wanted)}
        if agent:
            payload["agent_id"] = agent
        run = subprocess.run([sys.executable, str(HOOKS / hook)] + list(args), input=json.dumps(payload).encode("utf-8"),
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        self.assertEqual((run.returncode, run.stderr), (0, b""))
        if not run.stdout:
            return ""
        out = json.loads(run.stdout.decode("utf-8"))["hookSpecificOutput"]
        self.assertEqual((out["hookEventName"], out["permissionDecision"]), ("PreToolUse", "deny"))
        return out["permissionDecisionReason"]

    # large_read.py

    def test_large_read(self):
        self.assertEqual(self.refused("large_read.py"), "")
        self.file.write_text("# Title\n" + "text\n" * 10000 + "## Part two\n", encoding="utf-8")
        said = self.refused("large_read.py")
        self.assertIn("notes.md is", said)
        self.assertIn("line 10002: ## Part two", said)
        self.assertEqual(self.refused("large_read.py", offset=10, limit=20), "")
        self.assertEqual(self.refused("large_read.py", agent="a1"), "")
        self.assertEqual(self.refused("large_read.py", tool="Edit"), "")
        self.assertEqual(self.refused("large_read.py", args=("--limit-kb", "900")), "")

    def test_large_read_leaves_binary_files_alone(self):
        self.file.write_bytes(b"\x89PNG\r\n\x1a\n\0\0" + b"x" * 90000)
        self.assertEqual(self.refused("large_read.py"), "")

    # duplicate_read.py

    def write(self, *records, to=None):
        path = to or self.transcript
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("".join(json.dumps(r) + "\n" for r in records), encoding="utf-8")

    def call(self, number="r1", name="Read", **wanted):
        return {"timestamp": "2024-01-15T10:00:00.000Z", "message": {"role": "assistant", "content": [
            {"type": "tool_use", "id": number, "name": name, "input": dict({"file_path": str(self.file)}, **wanted)}]}}

    def result(self, number="r1", error=False):
        return {"message": {"role": "user", "content": [
            {"type": "tool_result", "tool_use_id": number, "is_error": error, "content": "text"}]}}

    def test_second_whole_read_is_refused(self):
        self.assertEqual(self.refused("duplicate_read.py"), "")         # no transcript yet
        self.write(self.call(), self.result())
        self.assertIn("already in this context", self.refused("duplicate_read.py"))
        self.assertEqual(self.refused("duplicate_read.py", offset=1), "")

    def test_reads_that_did_not_put_the_file_in_context(self):
        for records in ([self.call()],                                  # the call being judged
                        [self.call(), self.result(error=True)],
                        [self.call(limit=5), self.result()],
                        [self.call(), self.result(), {"type": "system", "subtype": "compact_boundary"}],
                        [self.call(), self.result(), self.call("w1", "Edit")]):
            self.write(*records)
            self.assertEqual(self.refused("duplicate_read.py"), "", records)

    def test_a_result_that_only_mentions_compaction_changes_nothing(self):
        quoted = self.result("other")
        quoted["message"]["content"][0]["content"] = "compact_boundary"
        self.write(self.call(), self.result(), quoted)
        self.assertTrue(self.refused("duplicate_read.py"))

    def test_a_record_without_a_time(self):
        untimed = self.call()
        del untimed["timestamp"]
        self.write(untimed, self.result())
        self.assertEqual(self.refused("duplicate_read.py"), "")         # it cannot tell if the file changed
        self.write(self.call(), self.result(), untimed, self.result())
        self.assertTrue(self.refused("duplicate_read.py"))

    def test_a_changed_file_may_be_read_again(self):
        self.write(self.call(), self.result())
        os.utime(self.file)
        self.assertEqual(self.refused("duplicate_read.py"), "")

    def test_a_subagent_is_judged_by_its_own_transcript(self):
        self.write(self.call(), self.result())
        self.assertEqual(self.refused("duplicate_read.py", agent="a1"), "")
        self.write(self.call(), self.result(), to=self.folder / "session" / "subagents" / "agent-a1.jsonl")
        self.assertTrue(self.refused("duplicate_read.py", agent="a1"))

    # both

    def test_input_that_is_not_json_is_allowed_and_logged(self):
        log = HOOKS / "hook-errors.log"
        before = log.read_bytes() if log.exists() else None
        try:
            for hook in ("large_read.py", "duplicate_read.py"):
                run = subprocess.run([sys.executable, str(HOOKS / hook)], input=b"not json", stdout=subprocess.PIPE)
                self.assertEqual((run.returncode, run.stdout), (0, b""))
                self.assertIn(hook[:-3], log.read_text(encoding="utf-8"))
        finally:
            if before is None:
                log.unlink()
            else:
                log.write_bytes(before)

    def test_the_example_settings_name_hooks_that_exist(self):
        settings = json.loads((HOOKS / "settings.example.json").read_text(encoding="utf-8"))
        for hook in settings["hooks"]["PreToolUse"][0]["hooks"]:
            self.assertTrue((HOOKS / hook["args"][0].rsplit("/", 1)[1]).is_file())


if __name__ == "__main__":
    unittest.main()
