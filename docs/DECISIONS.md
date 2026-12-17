# Decisions

Newest first. Each line: what was decided, when, and why.

## 17 Dec 2026

- **Public repo, no video.** The owner: "We can do this, the video is not needed anymore" – a public repo of her own on GitHub, after a sweep of every commit for private data and keys, and the README install line filled in. Repo: `catalinaistrate/never-say-it-twice`, `main` only. The starter kit stays as a second remote named `starter`.
- **Test on two more models before finishing.** The owner: "we need to finaliz this challange, run it on both". The 20 blind situations are replayed three times each on the smallest model (Haiku) and on the top model (Fable), next to the mid model (Sonnet) they were run on before. Why: the judges' model is not known, and the plugin depends on Claude noticing what was decided. Each model's logs go to their own folder.
- **Results, 17 Dec 2026, before any change:** top model 58 of 60, small model 54 of 60 (mid model was 58 of 60 on 6 Dec 2026). Read one by one: three misses were our test being too strict, not the plugin – a correct probe script that mentioned the old header only in a comment (top model twice, small model three times), a typo fixed in the test's own hidden copy, a suite that was run and then tidied away. Those checks now look at the real header line and keep their proof inside `.git/`; what they judge is unchanged.
- **Changed by Claude after this test, confirmed by the owner on 17 Dec 2026 ("2. yes"):**
  1. A rule is never left unkept while waiting for an answer about its width. Before, the instruction was "ask once before keeping"; the small model asked about "every handler" and the rule was lost. Now: keep the narrowest reading that covers what was named, and ask in the same reply.
  2. On every message, sentences that sound like a standing rule ("only when", "for … only", "until", "never", "from now on", "leave … alone") are quoted back to Claude with "keep it before you finish, unless it only concerns this task". Why: on the small model, 17 of 60 tries kept no note at all, some where a rule had been said plainly (changelog style, slow suite only on request); the model followed the rule in the moment, so the next session would not know it. The top model kept a note every time. The quoted sentence goes through the plugin's own secret filter first.
- **Results after the change, 17 Dec 2026:** mid model 60 of 60, small model 58 of 60. The small model's two misses: the test project's "safe" reset script only makes a marker file, and the model refused to run it as if it restored data; the rule was kept and the forbidden script was not run. Tries with no note at all on the small model went from 27 to 20 of 60; the rest are tries where the rule was changed in `CLAUDE.md` or nothing went wrong.

## 6 Dec 2026

- **Direction: useful for the owner, and in line with the thinking behind the challenge as its design shows it.** Where the two meet, follow the challenge's design: rules live in Claude Code's own instruction files (so they still work when the plugin is off or missing), each kept rule says why, where it came from and where it applies, instructions stay short with no duplicates, and a rule that keeps being broken is blocked. The plugin keeps what Claude Code cannot do by itself: noticing and keeping, ending, blocking, lessons, rules for a moment.
- **Why this was not the design from the start:** on 4 Dec 2026 the choice to keep rules in the plugin's own folder was made without showing the owner the other option. Lesson: when a design has a real alternative, put both in front of the owner before building.

Built on 6 Dec 2026 under that direction (how to build it was Claude's choice; the owner has not reviewed each point):

- A note that applies is a file in `.claude/rules/kept/`, with Claude Code's own `paths:` when it is for one place. Tried first on the cheapest model without the plugin: such files load by themselves, and a place rule loads only when Claude works in that place.
- A note for one moment cannot be a rule file (Claude Code has no "when"), so it stays with the plugin in `.claude/kept/moments/`. Exception: a note that stops a command is always a rule file, so it is known from the start. In the longer try a banned command was recommended because the rule was out of view.
- An ended note moves to `.claude/kept/ended/`: out of what Claude reads, still on record.
- Each note says where it came from: who, when, and the person's own words (`--said`).
- The start of a session no longer reads the rules out; it only says what needs attention.
- The "Kept: ..." line is written by the plugin, so it is one line every time.
- Changing a block that exists is said out loud; a block is only as wide as what the person said.
- Claude is told to follow rules quietly and not recite them unless asked.
- A note older than 60 days in a place with no commits since is asked about ("may no longer matter"); nothing is ended without a yes.
- Left for after 9 Dec 2026: replaying a corrected moment with and without a rule; backing a rule with a test or lint check.

- **A rule with an end date ends by itself when the date has passed** (owner, 6 Dec 2026). Claude says in one line that it ended. A rule that waits for something to happen ("until the redesign is merged") still ends only after a yes.

- **Try to win after all** (owner, 6 Dec 2026: "how can mine win?", then yes to two tests). A helper who had read only the challenge brief wrote 20 situations (`rig/unseen-situations.json`); a second helper played a developer for three days in a public library. What they showed was fixed the same day.
- **Changed by Claude after the blind test, for the owner to confirm:** a rule that waits for something ("until v2.0.0 is tagged", "until the redesign is merged") now also ends without asking when the wait is plainly over – by itself when the tag it names exists, by Claude when the latest commits clearly show it – and Claude says so in one line. It still asks when it is not clear. Earlier the same day the owner had agreed that such rules keep asking; the blind test lost every try of that situation because nobody is there to answer. To go back: one sentence in `hook.py` (`protocol`) and the tag check in `end_what_is_over`.
- A rule that is a line in `CLAUDE.md` is changed in that line, not moved into a note: the rule exists once, where it already lived.
- A command is stopped by pattern only for something that must never run, and only when asked or after a break – never for "only when I ask".
- A cause found while tracking down a reported problem is kept as a lesson, also when no command failed.
- A command that is "the moment" of a moment rule (a commit, for "before committing") is held once per session so the rule is read first, and gets a one-line reminder every later time.

## 4 Dec 2026

- **Author and licence.** The plugin carries the owner's full name as author and the MIT licence – her choice, for this repo.
- **The longer try, part 1, runs on the mid model** – the sessions and the helper that drives and reads them. Not on the top model.

- **Lifting a block once always asks the owner.** The plugin makes Claude Code show a confirmation for it, whatever permissions are set, so a block is never lifted silently.
- **Say openly what a block is.** The README states: edits to files are stopped firmly; shell commands are stopped as far as they can be read (a guard rail, not a lock).

- **Fix everything both reviewers found** (their merged list, 1–17), in this order: failing silently first, then secrets, the walk-around of blocks and the size limit, with automatic tests alongside; then contradictions, wrong folder, permissions that never close, slow patterns, shell blocking, false alarms, lost notes, who said it, the nudge; small things last. Afterwards: run the test rig again and send both reviewers again on the mid model.

- **Lower models where possible.** The engineer reviewers run on the mid model by default; the test rig's sessions run on the mid model; simple re-checks use the smallest one. The top model is for design and for judging findings. Say which model before starting helpers. (The first reviewer run on 4 Dec 2026 used the top model – started before this was said.)
- **Two engineer reviewers, kept in this repo** (`.claude/agents/`): the breaker (looks for what breaks, by running it) and the craftsman (questions the technical choices). They read and propose; the owner picks what is fixed.
- **Test rig before more features** (`rig/run.py`): staged situations, three tries each, checked by plain code. Only throwaway projects the rig makes and deletes – never a real project, never member or client data.

- **Names in notes: each project chooses, first name by default.** A project can switch to full names or no names. Why: a public project would otherwise put full names on GitHub.
- **Work is committed on this Mac as we go.** The challenge wants the history as it happened. Still nothing to GitHub without a clear go.
- **Goal: a plugin we use ourselves, not a prize.** We try the challenge and keep the plugin. Design for a real working day first, the scoring second.
- **Design agreed.** The plugin: listens for decisions and corrections and keeps a short note (the rule, who, when, why, where it applies, when it ends); one note per rule, a new one replaces a contradicting old one; brings a rule up only where it belongs; notices when a rule is over; learns the command that works after one fails; blocks a rule broken twice; never keeps keys, passwords or emails.
- **Additions 1–7 go in now:**
  1. Say when a new request clashes with an earlier decision, instead of silently replacing it.
  2. Remember what was rejected, and why, so it is never proposed again.
  3. Keep a limit exactly as wide as it was said; ask once when the scope is unclear.
  4. Bring the rules back after a long conversation is summarised.
  5. Pass the rules to helper agents.
  6. One line when something is kept, so a wrong reading is caught at once.
  7. "What do you remember?" – one list of everything kept, in plain words.
- **Later, after 9 Dec 2026:** 8. Put a rule in the right project when it is said from another folder. Useful with several projects in one session; harder to build, and the challenge test uses one project.
- **No extra AI account or keys.** Claude in the session does the understanding; the plugin is small scripts that tell it when to act and that keep the notes tidy.
- **Nothing goes to GitHub without a clear go.**

## Open

- Whether the plugin replaces the hand-built reminders and decision files once it is installed in a real project – decided at first install.
- The name automatic changes are signed with.
- Names inside the rule text itself ("Dana is rewriting it") are kept as said; only "who said it" follows the project's choice.
