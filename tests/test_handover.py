"""handover.py: numbering, closing, the index, the limits and parallel writers."""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "tools"))
import handover as H  # noqa: E402

ADDER = ("import sys, pathlib; sys.path.insert(0, sys.argv[1]); import handover as H\n"
         "H.FOLDER = pathlib.Path(sys.argv[2])\n"
         "for i in range(10): H.add('website', sys.argv[3], 'Task %d' % i, 'it works')")


class Handover(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.addCleanup(lambda old: (setattr(H, "FOLDER", old[0]), setattr(H, "ARCHIVE", old[1])),
                        (H.FOLDER, H.ARCHIVE))
        H.FOLDER, H.ARCHIVE = Path(folder.name) / "handovers", Path(folder.name) / "archive"
        H.create("website", "Garden website")

    def text(self):
        return H.path_for("website").read_text(encoding="utf-8")

    def test_a_new_file_is_sound_and_is_not_made_twice(self):
        self.assertEqual(H.check(), [])
        with self.assertRaises(H.HandoverError):
            H.create("website", "Again")

    def test_rows_are_grouped_by_project_and_ready_work_comes_first(self):
        H.add("website", "newsletter", "Add a | link", "it opens", waits="the address")
        H.add("website", "website", "Fix the footer", "it shows")
        text = self.text()
        self.assertLess(text.index("## Work from website itself"), text.index("## Work from newsletter"))
        index = text.split(H.END)[0]
        self.assertLess(index.index("Fix the footer"), index.index("Add a / link"))
        self.assertEqual(H.check(), [])

    def test_the_same_task_is_added_once(self):
        first = H.add("website", "newsletter", "Add the link.", "it opens")
        self.assertEqual(H.add("website", "newsletter", "add the link", "it opens"), first)
        self.assertNotEqual(H.add("website", "shop", "add the link", "it opens"), first)

    def test_closing_records_the_row_and_its_number_is_not_used_again(self):
        H.add("website", "website", "One", "a")
        H.add("website", "website", "Two", "a", text="run this")
        log = H.close("website", 2, "live page shows it")
        self.assertIn("Two\tlive page shows it\trun this", log.read_text(encoding="utf-8"))
        self.assertNotIn("run this", self.text())
        self.assertEqual(H.add("website", "website", "Three", "a"), 3)
        with self.assertRaises(H.HandoverError):
            H.close("website", 2, "live page shows it")
        self.assertEqual(len(log.read_text(encoding="utf-8").splitlines()), 2)
        self.assertEqual(H.check(), [])

    def test_refusals(self):
        for bad in (dict(task="w " * 26, done="a"), dict(task="A", done=""), dict(task="A", done="b", text="l\n" * 16)):
            with self.assertRaises(H.HandoverError):
                H.add("website", "website", **bad)
        H.add("website", "website", "A", "b")
        with self.assertRaises(H.HandoverError):
            H.close("website", 1, "done")
        with self.assertRaises(H.HandoverError):
            H.set_resume("website", "a\n" * 11)
        with self.assertRaises(H.HandoverError):
            H.index_lines(H.load("../elsewhere"))

    def test_set_changes_a_row_and_none_clears(self):
        H.add("website", "website", "A", "b", waits="a reply", detail="notes.md")
        H.update("website", 1, task="B", waits="none", detail="none", text="## like a heading\nline")
        row = H.load("website")["rows"][0]
        self.assertEqual((row["task"], row["waits"], row["detail"]), ("B", "", ""))
        self.assertIn("like a heading", H.show("website", [1]))
        self.assertEqual(H.check(), [])

    def test_a_hand_edit_that_breaks_the_file_is_reported(self):
        H.add("website", "website", "Alpha", "b")
        text = self.text()
        for broken in (text.replace("Alpha", "Beta", 1), text + "\n## Notes\n\nfree text\n",
                       text.replace("| 1 | 2", "| x | 2")):
            self.assertTrue(H.problems("website", broken))
        (H.FOLDER / "old-notes.md").write_text("x", encoding="utf-8")
        self.assertEqual(H.check(), ["old-notes.md does not belong in handovers/"])

    def test_sent_follows_one_job_given_to_two_projects(self):
        H.create("shop", "Seed shop")
        H.add("website", "newsletter", "Update the link", "it opens")
        H.add("shop", "newsletter", "Update the link", "it opens")
        H.close("website", 1, "link opens on the live page")
        still_open, closed = H.sent("newsletter")
        self.assertEqual([r["project"] for r in still_open], ["shop"])
        self.assertEqual([r["project"] for r in closed], ["website"])

    def test_writing_twice_changes_nothing(self):
        H.add("website", "website", "Alpha", "b", text="x\n\ny", detail="notes.md")
        text = self.text()
        self.assertEqual(H.render(H.parse(text), "website"), text)

    def test_four_sessions_adding_at_once_get_their_own_numbers(self):
        adders = [subprocess.Popen([sys.executable, "-c", ADDER, str(REPO / "tools"), str(H.FOLDER), name],
                                   stderr=subprocess.PIPE) for name in ("one", "two", "three", "four")]
        errors = [a.communicate()[1].decode("utf-8", "replace") for a in adders]
        self.assertEqual([a.returncode for a in adders], [0] * 4, errors)
        self.assertEqual(sorted(r["no"] for r in H.load("website")["rows"]), list(range(1, 41)))
        self.assertEqual(H.check(), [])


if __name__ == "__main__":
    unittest.main()
