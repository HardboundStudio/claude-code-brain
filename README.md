# Claude Code brain: a small AI operating system (AI OS)

People call a setup like this a second brain or an AI operating system (AI OS). It is a folder of plain files that gives Claude Code a memory of who you are, what you are working on, what you decided and what is still open. Several Claude Code sessions can use the folder at the same time, because its tools make each writer wait its turn.

It is for people who run Claude Code on more than one project, or in more than one window, and are tired of explaining the same things to each new session. You need Claude Code and Python 3.9 or later. There is nothing else to install.

## Quick start

On macOS and Linux, type `python3` where these steps say `python`.

1. Download or clone this repository and open a terminal in it.
2. Make your own folder: `python tools/new_folder.py ../my-brain --hooks`. Leave out `--hooks` if you want to add the hooks later.
3. In the new folder, replace the example lines in `memory/identity.md` and `memory/priorities.md` with your own, and put your projects in the table in `CLAUDE.md`.
4. In the new folder, make a handover file for each project: `python tools/handover.py create my-project --name "My project"`. Then delete the example, `handovers/handover-website.md`.
5. Start Claude Code in the new folder and ask "What is open on my-project?"

To check the tools on your computer first, run `python -m unittest discover tests` in this repository.

## What is in your folder

```
my-brain/
  CLAUDE.md              loads in every session and says where everything is
  memory/
    identity.md          who you are and how you want to be answered; loads with CLAUDE.md
    MEMORY.md            one line per lesson learned; loads with CLAUDE.md
    <lesson>.md          one lesson in full, opened when its line fits the work
    priorities.md        what matters this week
    decisions.md         what was decided and why, newest at the end
  handovers/
    handover-<project>.md   the open work of one project
  archive/               finished work, made when you close your first row
  tools/
    handover.py          adds, shows, changes and closes open work
    safe_edit.py         changes any other shared file
  hooks/                 two checks that keep long files out of the context
  .claude/settings.json  switches the hooks on
```

`CLAUDE.md` is short on purpose. Each line in it takes up context in every session, whether the session needs it or not. It holds a table of where to look, and the facts stay in the files it names.

Each fact has one home. The other files give its path and do not repeat it, so an old copy cannot disagree with the new one.

## How work passes between sessions

A session's context is gone when it ends. The handover file keeps what the next one needs, which is the list of open tasks and what would make each one done.

```
python tools/handover.py index website
python tools/handover.py show website 1
python tools/handover.py add website --from newsletter --task "Add a sign-up link to the footer" --done "the link opens the sign-up page"
python tools/handover.py close website 1 --result "all six dates show on the live page"
python tools/handover.py sent newsletter
```

A session reads the index, then only the rows it will work. When one project needs something from another, it adds a row to the other project's file. The project that does the work closes the row, and `sent` shows the asking project what is still open. A closed row moves to `archive/` with its result.

The tool sets limits, such as 25 words for a task and 60 open rows for a project. They are at the top of `tools/handover.py` if you want to change them.

## How several sessions share the files

Two sessions can each read a file, change their own copy and save it. The second save removes the first one's change, and no error appears. `safe_edit.py` prevents that:

1. A writer takes a lock and waits up to 45 seconds for its turn. If a session crashes, the operating system releases the lock.
2. Before saving, the tool checks that the file is still the one it read. If another program saved in between, it applies the change again to the newer text.
3. The new text replaces the old file in one step, so a crash does not leave half a file.

`handover.py` saves through the same code. The template's `CLAUDE.md` tells Claude to use these tools for shared files:

```
python tools/safe_edit.py append memory/decisions.md --text "..."
python tools/safe_edit.py replace memory/priorities.md --old "..." --new "..."
```

## The hooks

A hook is a program that Claude Code runs before it uses a tool. These two run before a file is read, and they refuse the read with an explanation that Claude can act on.

- `large_read.py` refuses a whole read of a text file over 25 KB in the main session. For a Markdown file it lists the headings and their line numbers, so Claude can read the right part. Subagents may read the whole file. Change `--limit-kb` in the settings to move the limit.
- `duplicate_read.py` refuses a second whole read of a file that has not changed since the first one.

If you left out `--hooks`, copy `hooks/settings.example.json` to `.claude/settings.json` in your folder. On Windows, change `python3` to `python` in it. In Claude Code, `/hooks` lists the hooks that are on. The format is described in the [Claude Code hooks documentation](https://code.claude.com/docs/en/hooks).

## Limits

- The lock works between programs that use these tools. An editor, or Claude's own Edit tool, does not wait for it. An editor that has an old copy open can still save over newer text.
- The lock works on one computer. If a sync service copies the folder to a second computer, use it from one at a time.
- `CLAUDE.md` is guidance. Claude normally follows it, but only the hooks are enforced.
- The hooks and `CLAUDE.md` load when you start Claude Code in this folder.
- `duplicate_read.py` reads the session transcript, and its layout is not a documented interface. If a Claude Code update changes the layout, the hook stops refusing and lets reads through.
- If Python is not found under the name in the settings, the hooks do not run and reads go through as usual.
- These files are plain text that anyone with access to the folder can read. If you put the folder in a repository, make it a private one.
- Claude Code also has its own [auto memory](https://code.claude.com/docs/en/memory), kept in a separate place. The two work side by side.

## Licence

MIT. See [LICENSE](LICENSE).

Made by [Hardbound Studio](https://hardboundstudio.com/?utm_source=github&utm_medium=readme&utm_campaign=claude-code-brain-ai-os), private apps bought once.
