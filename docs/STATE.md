# Where this stands

Last changed: 6 Dec 2026. Deadline: Wed 9 Dec 2026, 09:00 CET.

## Built and checked

All six jobs of the challenge and additions 1–7 are built. What each does, and why, is in `docs/DECISIONS.md`.

On 6 Dec 2026 the storage was redesigned: a rule that applies is now one of Claude Code's own rule files in `.claude/rules/kept/`, so it keeps working with the plugin switched off. Each rule says why, where it applies and where it came from (who, when, their own words).

How it was checked on 6 Dec 2026, after the redesign:
- **Automatic tests** (`tests/test_plugin.py`): 91 cases. Pass on Python 3.14 and 3.9.
- **Test rig** (`rig/run.py`): twelve staged situations, three tries each, real sessions on the mid model. First run after the redesign: 34 of 36 – a rule for one folder was missed twice with the plugin left out, because Claude Code loads such a rule only when a file there is opened with its Read tool. A short always-loaded list of the places that have rules was added. Second run: 36 of 36. The situations are our own, so easier than unseen ones.
- **Two engineer reviewers** (`.claude/agents/`, mid model) read and ran the redesign. Between them about twelve faults in the new code; fixed with a test each: ending a note could report success while the rule stayed; a note could be made unreadable by its own words; folders starting with a dot, with square brackets or with `{a,b}` were written wrongly; places outside the project were accepted; a pattern for a blocked command was changed when saved; notes from before the redesign were not moved; a person's own rule file was called damaged.
- **Install from a fresh copy**: the marketplace was added and the plugin installed with the two usual commands in a separate, throwaway settings folder; the installed copy kept a note and answered at session start. Not yet tried from GitHub, because the repo is not there yet.
- The reviewers have not read the fixes made after their review.

Known limits:
- Blocking of file edits is firm. Blocking of shell commands is a guard rail: direct and wrapped commands are read, but a change made through another program is not seen.
- The secret filter knows common shapes and the project's own `.env` values; it cannot know every secret.
- Keeping a note still depends on Claude noticing that something was decided; the plugin reminds it on every message.
- A rule with an end date that has passed stays loaded (its file says until when) until someone agrees to end it.
- Two sessions changing the same note at the same moment can undo each other.
- Not tried: Linux, Windows, a real long session with a summary since the redesign.

## Not done yet

- Part 2 of the longer try: the owner uses the plugin herself for about half an hour.
- Demo video (up to 3 minutes) and our own public repo – both need a go. The install line in the README still has the placeholder `OWNER/REPO`.

## Later (after 9 Dec 2026)

- Addition 8: put a rule in the right project when it is said from another folder.
- Replay a corrected moment with and without a rule, to show the rule changes the outcome.
- Back a rule with a test or lint check.

## Open

- Whether a rule whose end date has passed should end by itself, without asking.
