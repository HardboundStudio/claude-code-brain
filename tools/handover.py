#!/usr/bin/env python3
"""One handover file per project, holding only the work that is still open.

A session ends and its context goes with it. What the next session needs is a short list of open
tasks, each saying what would make it done. Every project has one such file:
handovers/handover-<project>.md, with an index at the top and one row per task.

The rows are the record. The index is built from them on every write, so the two agree. Use this
tool for every change; `check` reports a hand edit that broke the shape.

    python tools/handover.py create website --name "Community garden website"
    python tools/handover.py index website              the short list: read this first
    python tools/handover.py show website 2 3           those rows in full
    python tools/handover.py add website --from newsletter --task "..." --done "..."
                                         [--waits "..."] [--detail PATH] [--text "..."]
    python tools/handover.py set website 2 [--task ..] [--done ..] [--waits ..] [--detail ..] [--text ..]
    python tools/handover.py close website 2 --result "what was done, and how you know"
    python tools/handover.py sent newsletter [--days 7] work this project gave to others
    python tools/handover.py resume website --text "where the last session stopped"
    python tools/handover.py check [website]            exit code 1 if something is wrong
    python tools/handover.py reindex website            rebuild the index after a hand edit

A project name is lower-case letters, digits and hyphens. Give "-" to --text to read it from
standard input, and "none" to --waits, --detail or --text in `set` to clear it.

Work for another project is a row in that project's file. The project that does the work closes
the row; the one that asked follows it with `sent`. A closed row moves to
archive/handover-closed-<year>-<month>.tsv, and its number is not used again.
"""
import argparse
import datetime
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from safe_edit import SafeEditError, append, edit, turn, value_or_stdin  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
FOLDER = ROOT / "handovers"
ARCHIVE = ROOT / "archive"

# Limits keep the file short enough to be worth reading. A longer task is usually two tasks.
MAX_TASKS = 60
TASK_WORDS = 25
DONE_WORDS = 15
WAITS_WORDS = 12
DETAIL_LINES = 15
RESUME_LINES = 10

BEGIN = "<!-- INDEX:BEGIN (built from the tables below; do not edit by hand) -->"
END = "<!-- INDEX:END -->"
HEAD_INDEX = "| No | Raised | From | State | Task |\n|---|---|---|---|---|"
HEAD_TABLE = "| No | Raised | Task | Done when | Waits on | Detail |\n|---|---|---|---|---|---|"
LOG_HEAD = "closed\tproject\tno\traised\tfrom\ttask\tresult\tdetail\n"
PROJECT = r"[a-z][a-z0-9-]{0,39}"
FILE_NAME = re.compile(r"handover-(%s)\.md" % PROJECT)


class HandoverError(Exception):
    pass


# ---------------------------------------------------------------- reading and writing the file

def project(name):
    text = str(name or "").strip().lower()
    if not re.fullmatch(PROJECT, text):
        raise HandoverError("%r is not a project name: use lower-case letters, digits and hyphens" % name)
    return text


def path_for(name):
    return FOLDER / ("handover-%s.md" % project(name))


def files():
    """[(project, path)] of every handover file."""
    found = [(FILE_NAME.fullmatch(p.name), p) for p in FOLDER.iterdir()] if FOLDER.is_dir() else []
    return sorted((m.group(1), p) for m, p in found if m)


def cell(text):
    """One table cell: no pipe and no line break."""
    return re.sub(r"\s+", " ", str(text or "").replace("|", "/")).strip()


def parse(text):
    """The file as a dict: head, resume, rows, details, next."""
    parts = re.split(r"(?m)^## ", text.replace("\r\n", "\n"))
    number = re.search(r"(?m)^next_no: *(\d+)", parts[0])
    doc = {"head": parts[0], "resume": "", "rows": [], "details": {}, "next": int(number.group(1)) if number else 1}
    for part in parts[1:]:
        title, _, body = part.partition("\n")
        title = title.strip()
        author = re.fullmatch(r"Work from (%s)( itself)?" % PROJECT, title)
        if title == "Resume here":
            doc["resume"] = body.strip()
        elif author:
            for line in body.splitlines():
                if not line.startswith("|") or line.startswith(("| No ", "|---")):
                    continue
                c = [x.strip() for x in line.strip().strip("|").split("|")]
                if len(c) != 6 or not c[0].isdigit():
                    raise HandoverError("a row that cannot be read under '%s': %s" % (title, line[:80]))
                doc["rows"].append({"no": int(c[0]), "raised": c[1], "from": author.group(1), "task": c[2],
                                    "done": c[3], "waits": "" if c[4] == "-" else c[4],
                                    "detail": "" if c[5] in ("-", "Below") else re.sub(r"^Below; ", "", c[5])})
        elif title == "Details":
            for block in re.split(r"(?m)^### ", body)[1:]:
                head, _, detail = block.partition("\n")
                if not head.strip().isdigit():
                    raise HandoverError("a detail heading that is not a row number: ### %s" % head[:60])
                doc["details"][int(head)] = detail.strip()
        elif title != "Index":
            raise HandoverError("a heading that has no place in this file: ## %s" % title)
    return doc


def state(row):
    return "WAITING" if row["waits"] else "ACTIVE"


def index_lines(doc):
    """Work that can start now comes first, oldest first."""
    def short(task):
        words = task.split()
        return " ".join(words[:12]) + ("..." if len(words) > 12 else "")
    rows = sorted(doc["rows"], key=lambda r: (bool(r["waits"]), r["raised"], r["no"]))
    return HEAD_INDEX.split("\n") + ["| %d | %s | %s | %s | %s |" % (
        r["no"], r["raised"], r["from"], state(r), short(r["task"])) for r in rows]


def render(doc, name):
    head = re.sub(r"(?m)^next_no: *\d+", "next_no: %d" % doc["next"], doc["head"]).rstrip()
    out = [head, "", "## Resume here", "", doc["resume"] or "Nothing in hand: take the oldest ACTIVE row.", "",
           "## Index", "", BEGIN, ""] + index_lines(doc) + ["", END, ""]
    for author in sorted({r["from"] for r in doc["rows"]}, key=lambda a: (a != name, a)):
        out += ["## Work from %s%s" % (author, " itself" if author == name else ""), "", HEAD_TABLE]
        for r in sorted((r for r in doc["rows"] if r["from"] == author), key=lambda r: r["no"]):
            below = "Below" if doc["details"].get(r["no"]) else ""
            out.append("| %d | %s | %s | %s | %s | %s |" % (
                r["no"], r["raised"], r["task"], r["done"], r["waits"] or "-",
                "; ".join(x for x in (below, r["detail"]) if x) or "-"))
        out.append("")
    details = {n: t for n, t in doc["details"].items() if t}
    if details:
        out += ["## Details", ""]
        for n in sorted(details):
            out += ["### %d" % n, "", details[n], ""]
    return "\n".join(out).rstrip() + "\n"


def load(name):
    path = path_for(name)
    if not path.exists():
        raise HandoverError("%s has no handover file. Make one: python tools/handover.py create %s --name \"...\""
                            % (project(name), project(name)))
    return parse(path.read_text(encoding="utf-8"))


def change_file(name, change):
    """Apply change(doc) to the newest version of the file, one writer at a time."""
    load(name)

    def rewrite(text):
        doc = parse(text)
        change(doc)
        return render(doc, project(name))
    edit(path_for(name), rewrite)


# ---------------------------------------------------------------- commands

def create(name, title):
    name, title = project(name), cell(title)
    path = path_for(name)
    FOLDER.mkdir(exist_ok=True)
    head = ("---\nproject: %s\nnext_no: 1\n---\n\n# %s, handover\n\n"
            "Read the index and stop. Then open only the rows you will work, with\n"
            "`python tools/handover.py show %s <no>`. Make every change with that tool.\n" % (name, title, name))

    def first(text):
        if text:
            raise HandoverError("%s already has a handover file" % name)
        return render(parse(head), name)
    edit(path, first)
    return path


def _within(label, text, limit):
    if len(text.split()) > limit:
        raise HandoverError("%s is %d words and the limit is %d. Shorten it, split the task, or put the rest in --text"
                            % (label, len(text.split()), limit))


def _detail_text(text):
    # A line that starts like one of this file's own headings would break the file, so it is escaped.
    out = re.sub(r"(?m)^(#{2,3} )", r"\\\1", (text or "").replace("\r\n", "\n").strip())
    if len(out.splitlines()) > DETAIL_LINES:
        raise HandoverError("the detail text is %d lines and the limit is %d. Put it in a project document and name "
                            "that with --detail" % (len(out.splitlines()), DETAIL_LINES))
    return out


def _find(doc, no):
    for row in doc["rows"]:
        if row["no"] == int(no):
            return row
    raise HandoverError("there is no open row %s" % no)


def add(name, author, task, done, waits="", detail="", text="", raised=None):
    """Add one task and return its number. The same task from the same project is added once."""
    author = project(author)
    task, done, waits, detail = cell(task), cell(done), cell(waits), cell(detail)
    if not task or not done:
        raise HandoverError("a row needs a task and what makes it done")
    _within("the task", task, TASK_WORDS)
    _within("done", done, DONE_WORDS)
    _within("waits", waits, WAITS_WORDS)
    text = _detail_text(text)
    got = {}

    def plain(s):
        return re.sub(r"\W+", " ", s.lower()).strip()

    def change(doc):
        for r in doc["rows"]:
            if r["from"] == author and plain(r["task"]) == plain(task):
                got["no"] = r["no"]
                return
        got["no"] = no = max([doc["next"]] + [r["no"] + 1 for r in doc["rows"]])
        doc["rows"].append({"no": no, "raised": raised or datetime.date.today().isoformat(), "from": author,
                            "task": task, "done": done, "waits": waits, "detail": detail})
        doc["next"] = no + 1
        if text:
            doc["details"][no] = text
    change_file(name, change)
    return got["no"]


def update(name, no, task=None, done=None, waits=None, detail=None, text=None):
    def value(v):
        return "" if v.strip().lower() in ("", "-", "none") else v

    def change(doc):
        row = _find(doc, no)
        for key, new, limit in (("task", task, TASK_WORDS), ("done", done, DONE_WORDS)):
            if new is not None:
                if not cell(new):
                    raise HandoverError("%s cannot be empty" % key)
                _within(key, cell(new), limit)
                row[key] = cell(new)
        if waits is not None:
            _within("waits", cell(value(waits)), WAITS_WORDS)
            row["waits"] = cell(value(waits))
        if detail is not None:
            row["detail"] = cell(value(detail))
        if text is not None:
            doc["details"][int(no)] = _detail_text(value(text))
    change_file(name, change)


def close(name, no, result):
    """Move a finished row to the closed log.

    The log line is written first. A crash between the two steps leaves a row to close again,
    and the other order would lose the task. The whole step holds the file, so two sessions
    cannot both close one row.
    """
    result = cell(result)
    if len(result.split()) < 3:
        raise HandoverError("--result says what was done and how you know: a link, a file, a test that passed")
    today = datetime.date.today().isoformat()
    log = ARCHIVE / ("handover-closed-%s.tsv" % today[:7])
    with turn(path_for(name)):
        doc = load(name)
        row = _find(doc, no)
        detail = cell(" ".join(x for x in (row["detail"], doc["details"].get(int(no), "")) if x))
        ARCHIVE.mkdir(exist_ok=True)
        edit(log, lambda old: old or LOG_HEAD)
        append(log, "\t".join([today, project(name), str(no), row["raised"], row["from"], row["task"],
                               result, detail or "-"]))

        def change(doc):
            doc["rows"].remove(_find(doc, no))
            doc["details"].pop(int(no), None)
        change_file(name, change)
    return log


def sent(author, days=7):
    """(open rows, recently closed rows) that `author` gave to other projects."""
    author = project(author)
    since = (datetime.date.today() - datetime.timedelta(days=days)).isoformat()
    still_open = [dict(r, project=name) for name, path in files() if name != author
                  for r in parse(path.read_text(encoding="utf-8"))["rows"] if r["from"] == author]
    closed = []
    for log in sorted(ARCHIVE.glob("handover-closed-*.tsv")) if ARCHIVE.is_dir() else []:
        for line in log.read_text(encoding="utf-8").splitlines()[1:]:
            c = line.split("\t")
            if len(c) == 8 and c[0] >= since and c[4] == author and c[1] != author:
                closed.append({"closed": c[0], "project": c[1], "no": int(c[2]), "task": c[5], "result": c[6]})
    return still_open, closed


def set_resume(name, text):
    lines = [line.rstrip() for line in (text or "").strip().splitlines()]
    if len(lines) > RESUME_LINES:
        raise HandoverError("the resume note is %d lines and the limit is %d" % (len(lines), RESUME_LINES))
    if any(line.startswith("#") for line in lines):
        raise HandoverError("the resume note cannot hold a heading")
    change_file(name, lambda doc: doc.update(resume="\n".join(lines)))


def problems(name, text):
    """What is wrong with one file, as a list of sentences. Empty when it is sound."""
    try:
        doc = parse(text)
    except HandoverError as error:
        return [str(error)]
    out, seen = [], set()
    for r in doc["rows"]:
        if r["no"] in seen:
            out.append("number %d is used twice" % r["no"])
        seen.add(r["no"])
        if not re.fullmatch(r"\d{4}-\d\d-\d\d", r["raised"]):
            out.append("row %d has no raised date" % r["no"])
        if not r["task"] or not r["done"]:
            out.append("row %d needs a task and what makes it done" % r["no"])
        for key, limit in (("task", TASK_WORDS), ("done", DONE_WORDS), ("waits", WAITS_WORDS)):
            if len(r[key].split()) > limit:
                out.append("row %d: %s is over %d words" % (r["no"], key, limit))
    out += ["detail text %d belongs to no open row" % n for n in doc["details"] if n not in seen]
    built = re.search(re.escape(BEGIN) + r"\n(.*?)" + re.escape(END), text.replace("\r\n", "\n"), re.S)
    if not built or built.group(1).strip() != "\n".join(index_lines(doc)):
        out.append("the index does not match the rows: python tools/handover.py reindex %s" % name)
    if len(doc["rows"]) > MAX_TASKS:
        out.append("%d open tasks against a limit of %d: finish, merge or drop some" % (len(doc["rows"]), MAX_TASKS))
    return out


def show(name, numbers):
    doc, out = load(name), []
    for no in numbers:
        r = _find(doc, no)
        below = doc["details"].get(r["no"])
        out.append("%s row %d, raised %s by %s, %s\n  Task: %s\n  Done when: %s\n  Waits on: %s\n  Detail: %s" % (
            project(name), r["no"], r["raised"], r["from"], state(r), r["task"], r["done"], r["waits"] or "nothing",
            "; ".join(x for x in (r["detail"], "below" if below else "") if x) or "none"))
        if below:
            out.append(below)
    return "\n".join(out)


def check(name=None):
    if name:
        load(name)
    found = ["%s: %s" % (n, message) for n, path in files() if not name or n == project(name)
             for message in problems(n, path.read_text(encoding="utf-8"))]
    if not name and FOLDER.is_dir():
        found += ["%s does not belong in handovers/" % p.name for p in sorted(FOLDER.iterdir())
                  if not FILE_NAME.fullmatch(p.name)]
    return found


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="One handover file per project, open work only.")
    commands = parser.add_subparsers(dest="command", required=True)

    def command(name, text):
        p = commands.add_parser(name, help=text)
        p.add_argument("project")
        return p
    command("create", "make a project's empty file").add_argument("--name", required=True)
    command("index", "the short list of open work")
    command("show", "rows in full").add_argument("no", nargs="+", type=int)
    p = command("add", "add one task")
    p.add_argument("--from", dest="author", required=True, help="the project the work comes from")
    p.add_argument("--task", required=True)
    p.add_argument("--done", required=True, help="what makes it done")
    p.add_argument("--waits", default="", help="what it waits on, if it cannot start yet")
    p.add_argument("--detail", default="", help="a document or link that holds more")
    p.add_argument("--text", default="", help="up to %d lines kept in the file" % DETAIL_LINES)
    p = command("set", "change a row")
    p.add_argument("no", type=int)
    for key in ("task", "done", "waits", "detail", "text"):
        p.add_argument("--" + key)
    p = command("close", "move a finished row to the closed log")
    p.add_argument("no", type=int)
    p.add_argument("--result", required=True)
    command("sent", "work this project gave to others").add_argument("--days", type=int, default=7)
    command("resume", "replace the note on where work stopped").add_argument("--text", required=True)
    command("reindex", "rebuild the index after a hand edit")
    commands.add_parser("check", help="report files with a broken shape").add_argument("project", nargs="?")
    a = parser.parse_args(argv)
    try:
        if a.command == "create":
            print("created " + create(a.project, a.name).relative_to(ROOT).as_posix())
        elif a.command == "index":
            doc = load(a.project)
            print("RESUME HERE\n%s\n" % (doc["resume"] or "nothing in hand"))
            print("\n".join(index_lines(doc)))
        elif a.command == "show":
            print(show(a.project, a.no))
        elif a.command == "add":
            no = add(a.project, a.author, a.task, a.done, a.waits, a.detail, value_or_stdin(a.text))
            print("%s row %d" % (project(a.project), no))
        elif a.command == "set":
            update(a.project, a.no, a.task, a.done, a.waits, a.detail,
                   None if a.text is None else value_or_stdin(a.text))
            print(show(a.project, [a.no]))
        elif a.command == "close":
            print("closed; recorded in " + close(a.project, a.no, a.result).relative_to(ROOT).as_posix())
        elif a.command == "sent":
            still_open, closed = sent(a.project, a.days)
            print("OPEN: %d" % len(still_open))
            for r in still_open:
                print("  %s row %d, %s, %s: %s" % (r["project"], r["no"], r["raised"], state(r), r["task"]))
            print("CLOSED in the last %d days: %d" % (a.days, len(closed)))
            for r in closed:
                print("  %s row %d, %s: %s -> %s" % (r["project"], r["no"], r["closed"], r["task"], r["result"]))
        elif a.command == "resume":
            set_resume(a.project, value_or_stdin(a.text))
            print("resume note replaced")
        elif a.command == "reindex":
            change_file(a.project, lambda doc: None)
            print("index rebuilt")
        elif a.command == "check":
            found = check(a.project)
            print("\n".join(found + ["%d problem(s)" % len(found)]))
            return 1 if found else 0
    except (HandoverError, SafeEditError) as error:
        print("REFUSED: %s" % error, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
