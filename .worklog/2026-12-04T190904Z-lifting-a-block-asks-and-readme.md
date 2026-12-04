**Their words:**

> yes

**What I did:**

- I took "yes" as yes to both points I had asked about, and wrote both decisions into `docs/DECISIONS.md`.
- Lifting a block: the plugin now makes Claude Code show a confirmation whenever the one-time permission command is run, whatever permissions are set. One test added (66 pass). I tried it in a real session on a throwaway project with full shell permission and nobody there to confirm: the block was not lifted and the file was unchanged.
- I replaced the challenge brief in `README.md` with our own: what the plugin does, how to install it, what it writes and where, how secrets are handled, and – as decided – what a block can and cannot stop ("a guard rail, not a lock"). The brief stays in the git history. The install line still has a placeholder for the repository, because there is no public repo yet.
- `./check` now has no FAIL. I committed on their machine. Nothing was pushed.

**Files changed:** `solution/scripts/hook.py`, `tests/test_plugin.py`, `README.md`, `docs/DECISIONS.md`, `docs/STATE.md`, `.worklog/` (this entry).

**Where it stands:** not finished. Waiting for the person on author name and licence. Then a longer try on a real public project, the demo video, and the public repo (the last two wait for their go).
