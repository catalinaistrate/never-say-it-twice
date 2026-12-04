# Where this stands

Last changed: 4 Dec 2026. Deadline: Wed 9 Dec 2026, 09:00 CET.

## Built and checked (4 Dec 2026)

All six jobs of the challenge and additions 1–7 are built. What each does is in `docs/DECISIONS.md`.

How it was checked:
- **Two engineer reviewers** (`.claude/agents/`: the breaker and the craftsman) read and ran the code twice. First pass: 17 findings, all fixed. Second pass: 14 more of the same kinds; 11 fixed, 3 wait for the owner (see Open).
- **Automatic tests** (`tests/test_plugin.py`): 65 cases, most of them the reviewers' own failing inputs. Run with `python3 -B -m unittest discover -s tests`. Pass on Python 3.14 and 3.9.
- **Test rig** (`rig/run.py`): ten staged situations, three tries each, real sessions with only the plugin loaded. Third run, after all fixes: 30 of 30 clean. The situations are our own, so easier than unseen ones.
- The reviewers have not been sent a third time.

Known limits:
- Blocking of file edits is firm. Blocking of shell commands is a guard rail: direct and wrapped commands are read, but a change made through another program (a script, an interpreter) is not seen.
- The secret filter knows common shapes and the project's own `.env` values; it cannot know every secret.
- Keeping a note still depends on Claude noticing that something was decided; the plugin reminds it on every message.
- Not tried: Linux, Windows, a real long session with a summary, an install from the marketplace.

## Not done yet

- Our own README (the hand-in check fails until it replaces the brief).
- A longer try on a real public project, working as on a normal day; fix what that shows.
- Demo video (up to 3 minutes) and our own public repo – both need a go.
- Author name and licence in the plugin's description file (the validator warns).

## Later (after 9 Dec 2026)

- Addition 8: put a rule in the right project when it is said from another folder.

## Open

- Should lifting a block once ask the owner each time (today Claude can do it when it judges the owner said so)?
- Say in the README that a shell block is a guard rail, not a lock?
- Author name, licence and marketplace owner name for the plugin's description files.
