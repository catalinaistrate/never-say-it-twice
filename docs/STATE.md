# Where this stands

Last changed: 4 Dec 2026. Deadline: Wed 9 Dec 2026, 09:00 CET.

## Built and tried (4 Dec 2026)

All six jobs of the challenge and additions 1–7 exist and were tried in real Claude sessions on a throwaway project, with only the plugin loaded.

- **Remember what was agreed, and why.** Remarks made in passing are kept as one small note each (who, when, why, where, until when) in the project's `.claude/kept/`, and come back in later sessions. Secrets and email addresses are cut out before saving. Names: first name by default, each project can choose.
- **Know when a rule stops applying.** A note past its date, a note whose awaited event shows in the latest commits, and a note that names a file or script that is gone are each pointed out, and Claude proposes ending or correcting them. Tried: "until the redesign is merged" was proposed for ending once the merge commit existed.
- **Apply a rule only where it belongs.** Notes for one place or one moment are not shown at the start; they come up when Claude reads or is about to change a file there, runs a command about it, or the person's message is about it. Tried: the rule for one folder was followed there and not mentioned elsewhere.
- **Learn from what went wrong.** After a command fails and another works, Claude is asked to keep the working way as a lesson that comes up at that moment. Tried: the failing test command led to a kept lesson, used by the next session.
- **Keep the instructions clean.** Instruction files are checked for lines naming things that are gone, repeated lines and length; Claude proposes replacing the line. Tried: a wrong build line was replaced, not added to.
- **Stop a rule being broken again.** A note can stop a shell command or changes in its place. Tried: a change to the frozen page and a forbidden install command were both stopped, with the reason. The person can let one action through.
- Additions: says when a request contradicts a note (1), remembers rejected ideas (2), keeps limits as wide as said (3), notes come back after a summary (4, built, not yet seen in a real long session), helpers get the notes (5, tried), one line when something is kept (6), "what do you remember" (7).

## Not done yet

- Our own README (the hand-in check fails until it replaces the brief).
- A longer try on a real public project, working as on a normal day; fix what that shows.
- Demo video (up to 3 minutes) and our own public repo – both need a go.
- Author name and licence in the plugin's description file (the validator warns).

## Later (after 9 Dec 2026)

- Addition 8: put a rule in the right project when it is said from another folder.

## Open

- None right now; see `docs/DECISIONS.md`.
