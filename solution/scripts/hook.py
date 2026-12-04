#!/usr/bin/env python3
"""hook: what the plugin tells Claude, and when.

  hook.py session-start   at the start of a session, and again after the conversation is summarised
  hook.py prompt          on every message from the person

Plain Python, standard library only, no network, no model calls. A hook never stops the session:
on any error it says nothing and exits 0.
"""
from __future__ import annotations

import json
import os
import re
import shlex
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import kept  # noqa: E402

KEPT = Path(__file__).resolve().parent / "kept.py"

# Words that often mean: this message decides, corrects, limits or rejects something.
CUES = re.compile(
    r"(?i)\b(from now on|going forward|never|always|don'?t|do not|stop (doing|using|adding)|no more|"
    r"only (use|in|on|for|when)|instead of|not like that|that'?s wrong|that is wrong|wrong|i (said|told you)|"
    r"again\?|as i said|remember|make sure|must( not)?|should(n'?t| not)?|until|unless|for now|"
    r"leave .{0,40} alone|we (agreed|decided|use|don'?t)|let'?s (use|go with|not|keep|stick)|i (prefer|want|decided)|"
    r"no[,.]? (thanks|not)|not that|rejected|drop (it|that|this))\b"
)


def command() -> str:
    return f"python3 {shlex.quote(str(KEPT))}"


def protocol() -> str:
    cmd = command()
    return f"""# Project memory (never-say-it-twice plugin)

This project keeps what was agreed in small notes, one per rule, in `.claude/kept/`. You keep them, with this command:

    {cmd} add --kind rule|decision|rejected|lesson --text "<one sentence>" --why "<the reason>" --who "<who said it>" [--where "<folder or file pattern>"] [--ends-on "<9 Dec 2026>"] [--ends-when "<what has to happen>"]
    {cmd} end <id> --reason "<why it no longer applies>"
    {cmd} list --all

When to keep something – in the same turn, without being asked:
- The person decides, corrects you, sets a limit, or states how this project works, also in passing: `rule` or `decision`.
- The person turns an idea down: `rejected`, with their reason, so it is never proposed again.
- Something failed and you found how it really works here (the right command, the real path): `lesson`.
Do not keep one-off instructions that only matter for the current task, or anything the notes already say.

How to keep it:
- `--why` is the reason they gave. If they gave none, ask in one short question, or pass "not said".
- `--where`: exactly as wide as they said, never wider. "Not on this page" is that page's file, not the whole project. If you cannot tell how wide they meant, ask once before keeping. Leave `--where` out only when they meant everywhere.
- If they named an end ("until the release", "this week", "for now until X is merged"), pass `--ends-when` or `--ends-on`.
- `--who` is the person who said it. The project decides how names are written (first name by default; `{cmd} names first|full|none` changes it, only when the person asks).
- Never put a key, password, token or email address in a note. Describe it ("the staging key") instead.
- If the command answers NOT KEPT YET, an earlier note is touched: tell the person in one line what was agreed and when, ask which one holds, then run it again with `--replaces <id>` or `--keep-both`.
- After keeping, tell the person in one short line: "Kept: <what> – <where> – because <why>." No more than that.

Before you act: if a request goes against a note below, say so in one line and ask, instead of following or ignoring it silently.
When a note's end has clearly come (its date passed, or what it waited for has happened), propose ending it in one line, and run `end` when the person agrees."""


def notes_block(root: Path) -> str:
    notes = kept.active_notes(root)
    if not notes:
        return "Nothing is kept for this project yet."
    lines = ["## What is kept for this project"]
    due = [n for n in notes if kept.is_due(n)]
    for note in notes:
        if note not in due:
            lines.append("- " + kept.describe(note))
    if due:
        lines.append("")
        lines.append("## End date passed – propose ending these, in one line, before relying on them")
        lines.extend("- " + kept.describe(n) for n in due)
    return "\n".join(lines)


def say(event: str, text: str) -> None:
    print(json.dumps({"hookSpecificOutput": {"hookEventName": event, "additionalContext": text}}))


def main() -> int:
    mode = sys.argv[1] if len(sys.argv) > 1 else ""
    try:
        data = json.load(sys.stdin)
    except Exception:
        data = {}
    root = kept.project_root(os.environ.get("CLAUDE_PROJECT_DIR") or data.get("cwd"))

    if mode == "session-start":
        say("SessionStart", protocol() + "\n\n" + notes_block(root))
    elif mode == "prompt":
        prompt = str(data.get("prompt", ""))
        if CUES.search(prompt):
            say(
                "UserPromptSubmit",
                "Project memory: this message may hold a decision, a correction, a limit or a rejected idea. "
                "If it does, keep it now with the `kept.py add` command from the project memory instructions "
                "(as wide as they said, with the reason), and tell them in one line. If it does not, do nothing.",
            )
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        sys.exit(0)
