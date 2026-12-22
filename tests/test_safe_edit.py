"""safe_edit.py: several writers on one file, and the text it refuses."""
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

TOOLS = Path(__file__).resolve().parent.parent / "tools"
sys.path.insert(0, str(TOOLS))
import safe_edit as S  # noqa: E402

WRITER = ("import sys; sys.path.insert(0, sys.argv[1]); from safe_edit import edit\n"
          "for i in range(25): edit(sys.argv[2], lambda t: t + '%s %d\\n' % (sys.argv[3], i))")
HOLDER = ("import sys; sys.path.insert(0, sys.argv[1]); from safe_edit import turn\n"
          "with turn(sys.argv[2]):\n print('held', flush=True); sys.stdin.read()")


class SafeEdit(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.file = Path(self.folder.name) / "shared.md"
        self.file.write_bytes(b"first\n")

    def text(self):
        return self.file.read_bytes().decode("utf-8")

    def test_four_writers_at_once_lose_nothing(self):
        writers = [subprocess.Popen([sys.executable, "-c", WRITER, str(TOOLS), str(self.file), w],
                                    stderr=subprocess.PIPE) for w in "ABCD"]
        errors = [w.communicate()[1].decode("utf-8", "replace") for w in writers]
        self.assertEqual([w.returncode for w in writers], [0] * 4, errors)
        self.assertEqual(sorted(self.text().splitlines()[1:]),
                         sorted("%s %d" % (w, i) for w in "ABCD" for i in range(25)))
        self.assertEqual(os.listdir(self.folder.name), ["shared.md"])     # no temporary file left

    def test_a_held_file_is_refused_then_free_when_the_holder_dies(self):
        holder = subprocess.Popen([sys.executable, "-c", HOLDER, str(TOOLS), str(self.file)],
                                  stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        self.assertEqual(holder.stdout.readline().strip(), b"held")
        wait, S.LOCK_WAIT = S.LOCK_WAIT, 0.3
        try:
            with self.assertRaises(S.FileBusy):
                S.append(self.file, "late")
            self.assertEqual(self.text(), "first\n")
        finally:
            S.LOCK_WAIT = wait
            holder.kill()
            holder.communicate()
        S.append(self.file, "after")
        self.assertEqual(self.text(), "first\nafter\n")

    def test_an_edit_inside_an_edit_does_not_wait_for_itself(self):
        with S.turn(self.file, wait=0.3):
            S.append(self.file, "inside")
        self.assertEqual(self.text(), "first\ninside\n")

    def test_a_save_by_another_program_is_kept(self):
        calls = []

        def change(text):
            calls.append(text)
            if len(calls) == 1:             # an editor saves while this change is being worked out
                self.file.write_bytes(b"first\nfrom the editor\n")
            return text.replace("first", "FIRST")
        S.edit(self.file, change)
        self.assertEqual(self.text(), "FIRST\nfrom the editor\n")
        self.assertEqual(len(calls), 2)

    def test_line_endings_are_kept(self):
        self.file.write_bytes(b"one\r\ntwo\r\n")
        S.append(self.file, "three")
        self.assertEqual(self.file.read_bytes(), b"one\r\ntwo\r\nthree\r\n")

    def test_new_control_characters_are_refused_and_old_ones_are_not(self):
        with self.assertRaises(S.StrayCharacter):
            S.append(self.file, "notes" + chr(8) + "ackup")
        self.file.write_bytes(b"first\x0c\n")
        S.append(self.file, "a\ttab is fine")
        self.assertEqual(self.text(), "first\x0c\na\ttab is fine\n")

    def test_replace_wants_exactly_one_match(self):
        S.replace(self.file, "first", "same same")
        for missing in ("absent", "same", ""):
            with self.assertRaises(S.TextNotFound):
                S.replace(self.file, missing, "x")
        self.assertEqual(self.text(), "same same\n")

    @unittest.skipIf(os.name == "nt", "Windows has no such permission bits")
    def test_permissions_are_kept(self):
        self.file.chmod(0o640)
        S.append(self.file, "x")
        self.assertEqual(self.file.stat().st_mode & 0o777, 0o640)

    def test_command_line(self):
        def run(*args, **kw):
            return subprocess.run([sys.executable, str(TOOLS / "safe_edit.py")] + list(args),
                                  stdout=subprocess.PIPE, stderr=subprocess.PIPE, **kw).returncode
        self.assertEqual(run("append", str(self.file), "--text", "- a list item"), 0)
        self.assertEqual(run("append", str(self.file), "--text", "-", input="caf\u00e9".encode("utf-8")), 0)
        self.assertEqual(run("replace", str(self.file), "--old", "first", "--new", "second"), 0)
        self.assertEqual(run("replace", str(self.file), "--old", "absent", "--new", "x"), 2)
        self.assertEqual(run("append", str(self.file) + ".missing", "--text", "x"), 2)
        self.assertEqual(self.text(), "second\n- a list item\ncaf\u00e9\n")


if __name__ == "__main__":
    unittest.main()
