**Their words:**

> go

**What I did:**

- I first ran a small experiment with a throwaway probe plugin to see which signals Claude Code gives a plugin: before a tool runs, after a shell command fails, after one works, and when a helper agent starts. All four arrive, and text given at each of them reaches Claude (or the helper).
- I extended the note store (`kept.py`): notes for one place (`--where`) or one moment (`--when`), notes that stop an action (`--no-edit`, `--watch-command`, `block`, `allow-once`), and checks for notes and instruction lines that name files or scripts that are gone.
- I rewrote the hooks (`hook.py`, `hooks.json`): place- and moment-notes are held back at the start and shown when Claude gets there; a change is held once so the note is read before it; forbidden actions are stopped with the reason; a failed command followed by a working one asks for a lesson; helper agents get the notes; instruction files are checked for stale and repeated lines; the latest commits are shown next to notes that wait for something.
- I tested every moment by hand, fixed one check that missed a deleted script folder, then tried it in four real Claude sessions on a throwaway project with only the plugin loaded. Result: three rules kept from one message (one frozen place, one folder rule, one forbidden command); the next session followed the folder rule, was stopped on the frozen page and on the forbidden command and said why; after a merge commit it proposed ending the frozen-page note; a failing test command became a kept lesson; a wrong line in the instruction file was replaced; a helper agent listed the notes it was given.
- I wrote the current state into `docs/STATE.md` and committed on their machine. Nothing was pushed.

**Files changed:** `solution/scripts/kept.py`, `solution/scripts/hook.py`, `solution/hooks/hooks.json`, `docs/STATE.md`, `.worklog/` (this entry).

**Where it stands:** not finished. All six jobs work in short tries. Still to do: our own README, a longer try on a real public project, the demo video and the public repo (both wait for their go).
