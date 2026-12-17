# Kept – a project memory for Claude Code

An entry for the "Never say it twice" challenge of the Proxify Agentic Engineering hackathon (4–9 Dec 2026).

Claude Code forgets what you tell it when the session ends. Kept is a plugin that writes down what was agreed while you work, brings each rule back only where it belongs, notices when a rule is over, and stops the action when a rule keeps being broken.

**The rules live where Claude Code already reads them.** Every rule that applies is one small file in `.claude/rules/kept/` – Claude Code's own rules folder. Claude Code loads those files by itself: the ones for the whole project at the start, the ones for one folder when Claude works in that folder. So what was agreed keeps working when the plugin is switched off, missing on a colleague's machine, or broken. The plugin does what Claude Code cannot do alone: notice and write the rule down, end it, bring up rules for a moment, learn from failures, and stop what keeps being broken.

Each rule file says what was agreed, why, where it applies, and where it came from: who said it, when, and in their own words.

It makes no network calls and no model calls of its own. Claude, in your session, does the understanding; the plugin is two small Python scripts that tell Claude when to act and that keep the notes tidy.

## What it does

| Job | How |
|---|---|
| Remember what was agreed, and why | When you decide, correct or reject something, also in passing, Claude keeps one short note: the rule, why, where it applies, until when, and where it came from – who said it, when, and their own words. The note is a rule file Claude Code loads by itself in every later session. |
| Know when a rule stops applying | A note with an end date ends by itself when the date has passed, and so does a note that waited for a git tag once that tag exists; Claude says so in one line. When the latest commits clearly show that what another note waited for has happened, Claude ends it and says so; when it is not clear, it asks. A note that names a file or script that is gone is pointed out. So is a note kept more than 60 days ago in a place where nothing has been committed since. Claude proposes ending or correcting them; you say yes. An ended note leaves the rules folder, so Claude no longer reads it, and stays on record. |
| Apply a rule only where it belongs | A note for one folder carries that folder in its `paths:`, so Claude Code loads it only when Claude works there. The plugin adds what Claude Code does not cover: before a change to a file Claude has not read yet, the note is shown first and the change is held once; and it comes up when a shell command or your message is about that place. A note for one moment ("before committing") is not a rule file; the plugin brings it up when the moment comes: the first such command in a session is held once so the note is read first, and later ones get a one-line reminder. |
| Learn from what went wrong | When a command fails and another one works, Claude is asked to keep the working way as a lesson; a cause found while tracking down a problem you reported is kept the same way. The lesson comes up the next time someone is about to try the failing way. |
| Keep the instructions clean | `CLAUDE.md` and `.claude/rules/` are checked for lines that name things that are gone, repeated lines and length – at the start of a session and right after they are changed. The rules are not read out a second time at the start: Claude Code has loaded them already. A rule that is a line in `CLAUDE.md` is changed in that line, so it exists once. When a new note is kept, earlier notes and instruction lines on the same subject are shown to Claude to compare, so the old one is replaced and not contradicted. |
| Stop a rule being broken again | A note can stop changes in its place (`--no-edit`) or a shell command (a pattern). The action is denied with the reason. A rule that stops a command is always in view, so Claude does not recommend the command either. A block stops what you said and no more: when a block is changed, the plugin makes Claude say what is stopped now that was not before. Lifting a block for one action always asks you to confirm. |

Also:

- **Rejected ideas are remembered**, with the reason, so they are not proposed again.
- **A limit is kept as wide as you said it**, not wider; when the width is unclear, Claude keeps the narrowest reading and asks once in the same reply, so the rule is never lost while it waits.
- **A sentence that sounds like a rule is pointed out to Claude** ("only when I ask", "for changelogs only", "until v2 is tagged"), quoted with any secret cut out, so a smaller model keeps it too. Claude still decides whether it is a rule.
- **One line when something is kept** ("Kept: … – where – because …"), written by the plugin so it stays one line, so a wrong reading is caught at once.
- **Rules are followed quietly**: Claude is told not to recite them unless you ask.
- **"What do you remember?"** lists everything kept, in plain words (the `remembered` skill).
- **Helper agents get the notes** when they start.
- **After a long conversation is summarised**, the notes kept that day are given again.

## Install

You need Claude Code, git, and Python 3.9 or newer as `python3` (macOS and Linux have it; Windows is untested).

```
/plugin install never-say-it-twice --marketplace OWNER/REPO
```

`OWNER/REPO` is this repository on GitHub. To try it from a checkout without installing, with nothing of your own setup loaded:

```bash
./try-plugin ~/some-project
```

## What it writes, and where

| Where | What |
|---|---|
| `<project>/.claude/rules/kept/*.md` | The notes that apply now, one small readable file each. These are ordinary Claude Code rule files. Meant to be committed with the project, so the whole team gets them – with or without the plugin. |
| `<project>/.claude/rules/kept/_places.md` | A short list of the folders that have rules of their own, written by the plugin. Claude Code loads a folder rule only when Claude opens a file there with its Read tool; the list makes sure Claude also knows when it works through the shell. |
| `<project>/.claude/kept/moments/*.md` | Notes for one moment, which the plugin brings up. |
| `<project>/.claude/kept/ended/*.md` | Notes that no longer apply, with the date and the reason. Claude does not read them; `list --all` shows them. |
| `<project>/.claude/kept/config.json` | Only if you change how names are written (first name by default; full name or none on request). |
| The system temp folder, `never-say-it-twice-<user id>/` | Per session: which place-notes were already shown, and the last failed commands. Never in the project. Safe to delete. |
| `CLAUDE.md` and other instruction files | Nothing by itself. Claude proposes a change in one line and makes it when you agree. |

A note looks like this:

```
---
paths:
  - "src/pages/pricing/**"
---
# Rule

Do not touch the pricing page until the redesign is merged.

- Until: the redesign is merged (after that it no longer applies)
- Why: the page is being rewritten
- Applies: only in src/pages/pricing/**
- Came from: Dana, 4 Dec 2026 – said in a Claude Code session – in their words: "hands off pricing till the redesign lands"
- Enforced by the never-say-it-twice plugin: changes to files in this place are stopped

<!-- kept {"id": "not-touch-pricing-page-until-redesign-merged", …} -->
```

The top (`paths:`) is Claude Code's own way of saying where a rule applies. The last line is not shown to Claude by Claude Code (tried on 6 Dec 2026; the documentation promises this for `CLAUDE.md` only) and is what the plugin reads; the words above it are written from it. So notes are changed through the plugin's command (`end`, `block`, `add --replaces`), not by hand; Claude is stopped from editing or deleting the folders.

**Without the plugin** the rule files still load and say why, where and from whom. Tried in real sessions with the plugin left out: a rule for the whole project held every time; a rule for one folder holds when Claude opens a file there with its Read tool or looks at the list of places first. What is lost: nothing new is kept, nothing is ended or flagged, moment notes stay silent, and "enforced" rules are followed but no longer stopped.

## Secrets

A kept secret would be worse than a forgotten rule, so everything is filtered before it is written, in every field:

- well-known key and token shapes (API keys, access tokens, private keys, passwords in addresses and commands);
- `NAME=value` where the name says password, secret, token or key, and "the password is …" in a sentence;
- any value found in the project's own `.env` files;
- email addresses.

What is cut is replaced by `[secret removed]`. The filter knows common shapes; it cannot know every secret. Claude is also told to describe a secret ("the staging key") and never write it.

## What a block can and cannot stop

- **Changes made with Claude's editing tools are stopped firmly**: the plugin sees the exact file.
- **Shell commands are stopped as far as they can be read.** The command is read word by word: `cd`, redirections, wildcards, brackets, `$(…)`, `bash -c '…'`, `find … -delete` and the usual tools that write or remove files. A change made *inside* another program (a script, `python -c`, a build tool) is not seen.

So a block reliably stops Claude from doing the thing by habit or by accident, which is the problem it is for. It is a guard rail, not a lock.

## Limits

- Keeping a note depends on Claude noticing that something was decided. The plugin reminds it on every message; it does not read your messages itself.
- Whether "until the redesign is merged" has happened is judged by Claude from the latest commits and tags.
- A rule kept in the middle of a session is loaded by Claude Code from the next session on; in the session where it was kept, Claude knows it because it just wrote it.
- Rules for the whole project are all loaded at the start by Claude Code, so many of them cost room. Give a rule a place or a moment when it has one, and end what no longer holds.
- A place written with wildcards in the middle, square brackets or capitals may be read slightly differently by Claude Code than by the plugin; for those the plugin shows the note itself as well.
- A rule file you write yourself in `.claude/rules/kept/` is left alone and not managed by the plugin.
- "May no longer matter" is a plain guess from dates and commits; Claude asks you before anything is ended.
- Tried on macOS. Not tried on Linux or Windows.

## The command

Claude runs it; you can too.

```bash
python3 solution/scripts/kept.py --project <project folder> list --all
python3 solution/scripts/kept.py --project <project folder> add --text "Use pnpm, never npm" --why "CI only has pnpm" --said "we only use pnpm here"
python3 solution/scripts/kept.py --project <project folder> end <id> --reason "no longer true"
python3 solution/scripts/kept.py --project <project folder> block <id> --command "\bnpm (i|install|ci)\b"
python3 solution/scripts/kept.py --project <project folder> names first|full|none
```

## In this repo

```
solution/                 the plugin
  scripts/kept.py         the note store: add, list, end, block, allow-once, names
  scripts/hook.py         what Claude is told, and when; what is stopped
  hooks/hooks.json        which moments the plugin listens to
  skills/remembered/      "what do you remember?"
tests/test_plugin.py      98 automatic tests, standard library only
rig/run.py                plays twelve staged situations in real sessions, three tries each, and scores them
rig/unseen.py             plays 20 situations written by a helper who had read only the challenge brief
rig/unseen-situations.json  those situations
.claude/agents/           the two reviewer agents used while building (the breaker, the craftsman)
docs/DECISIONS.md         what was decided while building, and why
docs/STATE.md             what is done, how it was checked, what is open
.worklog/                 the work log, kept by Claude after every reply
```

Run the tests (no Claude session, no network):

```bash
python3 -B -m unittest discover -s tests
```

Run the rig (starts real Claude sessions on throwaway projects it creates and deletes; uses your own Claude usage):

```bash
python3 rig/run.py --tries 3
python3 rig/unseen.py --tries 3
```

## How it was built

By one person who is not an engineer, working with Claude Code, in one evening and the days after. The design came from months of writing such rules by hand. On 6 Dec 2026 the storage was redesigned so that the rules are Claude Code's own rule files; why is in `docs/DECISIONS.md`. Two reviewer agents, written for this repo, read and ran the code twice; their findings and what was done about each are in the work log and in `docs/STATE.md`. No code from before kick-off was used.

## Licence

MIT – see `LICENSE`.
