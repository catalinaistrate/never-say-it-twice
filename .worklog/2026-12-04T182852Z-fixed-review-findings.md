**Their words:**

> Fix all of it

**What I did:**

- I wrote the decision into `docs/DECISIONS.md` (fix everything both reviewers found, in the order I had proposed).
- I rewrote `solution/scripts/kept.py` and `solution/scripts/hook.py` to fix the findings: no more failing without a word; a wider secret filter on every field, including values from the project's own `.env` files; the plugin's own command exempt only when it stands alone; shell commands read word by word instead of by substring; case ignored on macOS; the notes folder protected; hanging patterns refused; a one-time permission that runs out after 30 minutes; a past end date refused; session-start text split in two messages, each under the size limit; earlier notes on the same subject shown for comparison instead of counting shared words; notes written to the project from any subfolder; "who" falling back to git's name; one short line on every message; an "until" looked at again after a merge; instruction files checked when changed; fewer false "this is gone" alarms; safe and unique writes.
- I did not use a timer to interrupt a slow pattern, as the breaker suggested: Python cannot interrupt a pattern match that way. Instead risky patterns are refused when saved and skipped when found in a hand-edited note.
- I dropped the "stopped N times" counter, because writing it changed a note file on every stop.
- I wrote `tests/test_plugin.py`: 56 cases, most of them the reviewers' own failing inputs. One failed on the first run (a plain `DB_PASS=…` line was still kept); I fixed that shape. All 56 pass on Python 3.14 and on the system Python 3.9.
- I tried two fixes in real sessions on a throwaway project: a note was kept without any shell permission given, and a new session on the smallest model answered from it.
- I committed on their machine, then started three things that were still running when I wrote this: the test rig again (three tries per situation), and both reviewers again as helper agents on the mid model, to confirm the fixes by running them.

**Files changed:** `solution/scripts/kept.py`, `solution/scripts/hook.py`, `solution/hooks/hooks.json`, `tests/test_plugin.py`, `docs/DECISIONS.md`, `.worklog/` (this entry).

**Where it stands:** not finished. Waiting for the rig and the two second-pass reviews. Not yet done from the reviewers' lists: our own README, author, licence, and a try on Linux.
