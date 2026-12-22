"""new_folder.py: the folder it makes works on its own, and it does not overwrite one."""
import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent


class NewFolder(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.target = Path(folder.name) / "my brain"            # a space in the path, on purpose

    def run_tool(self, *args):
        return subprocess.run([sys.executable] + [str(a) for a in args], stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE)

    def test_the_new_folder_works(self):
        made = self.run_tool(REPO / "tools" / "new_folder.py", self.target, "--hooks")
        self.assertEqual(made.returncode, 0, made.stderr)
        tool = self.target / "tools" / "handover.py"
        self.assertEqual(self.run_tool(tool, "check").returncode, 0)
        added = self.run_tool(tool, "add", "website", "--from", "website", "--task", "Try it", "--done", "it closes")
        self.assertEqual(added.stdout.decode("utf-8").strip(), "website row 4")
        closed = self.run_tool(tool, "close", "website", "4", "--result", "closed in a test")
        self.assertEqual(closed.returncode, 0, closed.stderr)
        self.assertEqual(self.run_tool(tool, "check").returncode, 0)
        settings = json.loads((self.target / ".claude" / "settings.json").read_text(encoding="utf-8"))
        self.assertIn("PreToolUse", settings["hooks"])

    def test_a_folder_with_files_is_refused(self):
        self.target.mkdir()
        (self.target / "CLAUDE.md").write_text("mine", encoding="utf-8")
        made = self.run_tool(REPO / "tools" / "new_folder.py", self.target)
        self.assertEqual(made.returncode, 2)
        self.assertEqual((self.target / "CLAUDE.md").read_text(encoding="utf-8"), "mine")

    def test_every_file_the_template_names_exists(self):
        template = REPO / "template"
        text = (template / "CLAUDE.md").read_text(encoding="utf-8")
        for name in re.findall(r"memory/[\w-]+\.md", text):
            self.assertTrue((template / name).is_file(), name)
        index = (template / "memory" / "MEMORY.md").read_text(encoding="utf-8")
        for name in re.findall(r"\]\(([\w-]+\.md)\)", index):
            self.assertTrue((template / "memory" / name).is_file(), name)


if __name__ == "__main__":
    unittest.main()
