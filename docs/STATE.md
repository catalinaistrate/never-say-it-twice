# Where this stands

Last changed: 17 Dec 2026. Deadline was Wed 9 Dec 2026, 12:00 CET. Pushed to the public repo on 17 Dec 2026, after the deadline; submitting it in the hackathons app is the owner's step.

## Built and checked

All six jobs of the challenge and additions 1–7 are built. What each does, and why, is in `docs/DECISIONS.md`.

On 6 Dec 2026 the storage was redesigned: a rule that applies is now one of Claude Code's own rule files in `.claude/rules/kept/`, so it keeps working with the plugin switched off. Each rule says why, where it applies and where it came from (who, when, their own words).

How it was checked (6 Dec 2026 on the mid model; 17 Dec 2026 on all three model sizes):
- **Automatic tests** (`tests/test_plugin.py`): 98 cases. Pass on Python 3.14 and 3.9.
- **Our own rig** (`rig/run.py`): twelve staged situations, three tries each. Last full run: 34 of 36; both misses were a too-strict check of ours (the answer named the rejected idea only to say it was left out), since loosened.
- **Blind test** (`rig/unseen.py`): 20 situations written by a helper who had read only the challenge brief, three tries each. First run 48 of 60. Fixed: a rule waiting for a tag asked before ending; a changed `CLAUDE.md` rule was written elsewhere; a cause found while debugging was not kept; an "only when I ask" rule was made a hard block. Then 58 of 60, twice. The misses that remain are single tries: a rewritten `CLAUDE.md` line that still mentions the old script name; an older function left in the old shape after a rule changed.
- **Blind test on three model sizes, 17 Dec 2026.** Before any change: top model 58 of 60, small model 54 of 60. Reading every miss showed three checks that were too strict (fixed, still judging the same thing) and two plugin weaknesses on the small model: a rule left unkept while it asked about scope, and rules followed but not kept (17 of 60 tries kept nothing). Fixed: a rule is kept first and a scope question comes in the same reply; sentences that sound like a rule are quoted back to Claude to keep. After: mid model 60 of 60, small model 58 of 60 (both misses: the test project's "safe" reset script does nothing, and the small model refused to pretend it did – the rule itself was kept and followed). The top model was not replayed after the change; its two misses before were both a too-strict check.
- **Long run**: a helper played a developer for three days (34 messages, one summary in the middle) in a public library. 19 of 19 rules kept, none wider or narrower than said, no contradiction left, no secret stored, rules still held after the summary. Two weaknesses, both fixed afterwards: a "before committing" rule was skipped once; the "Kept:" line was missing when a rule replaced another. Not replayed since those fixes.
- **Two engineer reviewers** read and ran the redesign: about twelve faults, all fixed with a test each. They have not read the fixes or the later changes.
- **Install from a fresh copy**: worked with the two usual commands in a throwaway settings folder. Not yet tried from GitHub, because the repo is not there yet.

Known limits:
- Blocking of file edits is firm. Blocking of shell commands is a guard rail: direct and wrapped commands are read, but a change made through another program is not seen.
- The secret filter knows common shapes and the project's own `.env` values; it cannot know every secret.
- Keeping a note still depends on Claude noticing that something was decided; the plugin reminds it on every message.
- Two sessions changing the same note at the same moment can undo each other.
- Lifting a block once asks the person to confirm. In a run where nobody can answer, that means the blocked command stays blocked.
- Not tried: Linux, Windows, a real long session with a summary since the redesign.

## Not done yet

- Part 2 of the longer try: the owner uses the plugin herself for about half an hour.
- Demo video: not needed (owner, 17 Dec 2026).
- Public repo: github.com/catalinaistrate/never-say-it-twice, made public on 17 Dec 2026 with the owner's go; the README install line points at it. Submitting the entry in the hackathons app is the owner's step.

## Later (after 9 Dec 2026)

- Addition 8: put a rule in the right project when it is said from another folder.
- Replay a corrected moment with and without a rule, to show the rule changes the outcome.
- Back a rule with a test or lint check.

## Open

- For the owner to confirm: a rule that waits for something now ends without asking when the wait is plainly over (see `docs/DECISIONS.md`, 6 Dec 2026).
- For the owner to confirm: the two changes after the blind test on three model sizes (see `docs/DECISIONS.md`, 17 Dec 2026).
