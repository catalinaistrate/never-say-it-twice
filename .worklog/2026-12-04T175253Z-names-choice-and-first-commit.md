**Their words:**

> 1.let each project choose, with first name as the default.
> 2. yes

**What I did:**

- I wrote both decisions into `docs/DECISIONS.md`: each project chooses how "who said it" is written, first name by default; and work is committed on their machine as we go, nothing to GitHub without a clear go.
- I built the names choice into the note store: first name by default, and a project can switch to full names or no names. I tested all three by hand, and that the session-start text mentions it.
- I ran `./check` (no secrets, nothing private in the work log) and made the first commit on their machine. Nothing was pushed.

**Files changed:** `solution/scripts/kept.py`, `solution/scripts/hook.py`, `docs/DECISIONS.md`, `docs/STATE.md`, `.worklog/` (this entry).

**Where it stands:** not finished. First slice is committed locally. Next: bring a rule up only where it belongs, then ending rules, learning from failures, blocking, and helper agents.
