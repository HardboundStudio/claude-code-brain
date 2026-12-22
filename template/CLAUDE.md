# Start here

This file tells you where things are. The facts live in the files it names. Keep it under 100
lines: when something needs more than a line, give it a file and add a row below.

@memory/identity.md
@memory/MEMORY.md

## At the start of a session

1. Find the project the user named in the table below.
2. Run `python tools/handover.py index <project>` and read the result. (Use `python3` if `python`
   is not found.) Then open only the rows you will work, with `show <project> <no>`.
3. Search for a fact before you open files to look for it.

## Projects

| Project | What it is | Its files |
|---|---|---|
| website | The community garden's website (example, replace it) | `../garden-website` |

## Where things are

| You want | Go to |
|---|---|
| Who the user is and how to answer them | `memory/identity.md` (already loaded above) |
| What matters this week | `memory/priorities.md` |
| Why something was decided | `memory/decisions.md`: search it, do not read it whole |
| Lessons that change how you work | `memory/MEMORY.md` (already loaded above), then the file its line names |
| Open work for a project | `python tools/handover.py index <project>` |
| Finished work | `archive/handover-closed-<year>-<month>.tsv` |

## Rules

1. One fact has one home. Other files point to it by path and do not repeat it.
2. Other sessions may be writing here now. Change files in `memory/` and this file with
   `python tools/safe_edit.py`, and read the part you will change just before you change it.
   `handovers/` is written only by `python tools/handover.py`.
3. Before you delete, overwrite, send or publish anything, say what you will do and wait for a yes.
4. Work for another project is a row in that project's handover file. If you find something that
   is not your project's, add a row there and carry on.
5. When a decision is made, add it to the end of `memory/decisions.md` with the date and the reason.
6. When you finish a task, close its row with the proof. Before a session ends, add a row for
   whatever is still open and set the resume note.
7. Send a subagent when a question means reading many files, and ask it for the answer only.
   Subagents do not write shared files. They report, and you write.
