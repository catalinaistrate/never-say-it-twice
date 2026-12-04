# Kept – a project memory for Claude Code

An entry for the "Never say it twice" challenge of the Proxify Agentic Engineering hackathon (4–9 Dec 2026).

Claude Code forgets what you tell it when the session ends. Kept is a plugin that writes down what was agreed while you work, brings each rule back only where it belongs, notices when a rule is over, and stops the action when a rule keeps being broken.

It makes no network calls and no model calls of its own. Claude, in your session, does the understanding; the plugin is two small Python scripts that tell Claude when to act and that keep the notes tidy.

## What it does

| Job | How |
|---|---|
| Remember what was agreed, and why | When you decide, correct or reject something, also in passing, Claude keeps one short note: the rule, who said it, when, why, where it applies and until when. The next session starts with the notes. |
| Know when a rule stops applying | A note past its date, a note whose awaited event shows in the latest commits or tags, and a note that names a file or script that is gone are pointed out. Claude proposes ending or correcting them; you say yes. |
| Apply a rule only where it belongs | A note for one folder or one moment is not shown at the start. It comes up when Claude reads or is about to change a file there, runs a command about it, or your message is about it. Before a change, the note is shown first and the change is held once. |
| Learn from what went wrong | When a command fails and another one works, Claude is asked to keep the working way as a lesson. The lesson comes up the next time someone is about to try the failing way. |
| Keep the instructions clean | `CLAUDE.md` and `.claude/rules/` are checked for lines that name things that are gone, repeated lines and length – at the start of a session and right after they are changed. When a new note is kept, earlier notes and instruction lines on the same subject are shown to Claude to compare, so the old one is replaced and not contradicted. |
| Stop a rule being broken again | A note can stop changes in its place (`--no-edit`) or a shell command (a pattern). The action is denied with the reason. Lifting a block for one action always asks you to confirm. |

Also:

- **Rejected ideas are remembered**, with the reason, so they are not proposed again.
- **A limit is kept as wide as you said it**, not wider; when the width is unclear, Claude asks once.
- **One line when something is kept** ("Kept: … – where – because …"), so a wrong reading is caught at once.
- **"What do you remember?"** lists everything kept, in plain words (the `remembered` skill).
- **Helper agents get the notes** when they start.
- **After a long conversation is summarised**, the notes are given again.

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
| `<project>/.claude/kept/*.md` | The notes, one small readable file each. Meant to be committed with the project, so the whole team gets them. |
| `<project>/.claude/kept/config.json` | Only if you change how names are written (first name by default; full name or none on request). |
| The system temp folder, `never-say-it-twice-<user id>/` | Per session: which place-notes were already shown, and the last failed commands. Never in the project. Safe to delete. |
| `CLAUDE.md` and other instruction files | Nothing by itself. Claude proposes a change in one line and makes it when you agree. |

A note looks like this:

```
---
id: not-touch-pricing-page-until-redesign-merged
kind: rule
status: active
said_by: Dana
said_on: 4 Dec 2026
applies_to: src/pages/pricing/**
ends_when: the redesign is merged
no_edit: yes
---
Do not touch the pricing page until the redesign is merged.

Why: the page is being rewritten
```

Notes are changed through the plugin's command (`end`, `block`, `add --replaces`), not by hand; Claude is stopped from editing or deleting the folder.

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
- Text at the start of a session is kept under Claude Code's size limit: with many notes, older ones are shortened to one line, then counted. `list` shows everything.
- Tried on macOS. Not tried on Linux or Windows.

## The command

Claude runs it; you can too.

```bash
python3 solution/scripts/kept.py --project <project folder> list --all
python3 solution/scripts/kept.py --project <project folder> add --text "Use pnpm, never npm" --why "CI only has pnpm"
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
tests/test_plugin.py      66 automatic tests, standard library only
rig/run.py                plays ten staged situations in real sessions, three tries each, and scores them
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
```

## How it was built

By one person who is not an engineer, working with Claude Code, in one evening and the days after. The design came from months of writing such rules by hand. Two reviewer agents, written for this repo, read and ran the code twice; their findings and what was done about each are in the work log and in `docs/STATE.md`. No code from before kick-off was used.

## Licence

MIT – see `LICENSE`.
