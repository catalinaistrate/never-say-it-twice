#!/usr/bin/env python3
"""hook: what the plugin tells Claude, and when.

  hook.py session-start   start of a session, and again after the conversation is summarised
  hook.py prompt          every message from the person
  hook.py pre-tool        before Claude reads, changes or runs something
  hook.py post-tool       after a shell command worked
  hook.py tool-failed     after a shell command failed
  hook.py helper-start    when a helper agent starts

Plain Python, standard library only, no network, no model calls. A hook never breaks the session:
on any error it says nothing and exits 0.
"""
from __future__ import annotations

import json
import os
import re
import shlex
import subprocess
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import kept  # noqa: E402

KEPT = Path(__file__).resolve().parent / "kept.py"
WRITE_TOOLS = {"Edit", "Write", "MultiEdit", "NotebookEdit"}
READ_TOOLS = {"Read", "Grep", "Glob"}

# Words that often mean: this message decides, corrects, limits or rejects something.
CUES = re.compile(
    r"(?i)\b(from now on|going forward|never|always|don'?t|do not|stop (doing|using|adding)|no more|"
    r"only (use|in|on|for|when)|instead of|not like that|that'?s wrong|that is wrong|wrong|i (said|told you)|"
    r"as i said|remember|make sure|must( not)?|should(n'?t| not)?|until|unless|for now|"
    r"leave .{0,40} alone|we (agreed|decided|use|don'?t)|let'?s (use|go with|not|keep|stick)|i (prefer|want|decided)|"
    r"no[,.]? (thanks|not)|not that|rejected|drop (it|that|this))\b"
)
# Words that often mean: a rule was broken again.
AGAIN = re.compile(
    r"(?i)(\bagain\b|\bonce more\b|\bi (already )?(said|told you)\b|\bhow many times\b|\bstill (doing|using)\b|"
    r"\byou keep\b|\bkeeps? (doing|happening|using)\b|\bsecond time\b|\bthird time\b)"
)
# Shell commands that fail in the normal course of looking around: nothing to learn from those.
LOOKING_AROUND = re.compile(r"^\s*(grep|rg|ls|cat|find|test|\[|diff|git (diff|grep|show|log|status)|which|command -v|head|tail)\b")
# Shell commands that change files.
CHANGES_FILES = re.compile(r"(\b(rm|mv|cp|tee|truncate|touch|chmod|patch)\b|\bsed\s+-i|\bgit (checkout|restore|rm|mv)\b|>)")


def command() -> str:
    return f"python3 {shlex.quote(str(KEPT))}"


def protocol() -> str:
    cmd = command()
    return f"""# Project memory (never-say-it-twice plugin)

This project keeps what was agreed in small notes, one per rule, in `.claude/kept/`. You keep them, with this command:

    {cmd} add --kind rule|decision|rejected|lesson --text "<one sentence>" --why "<the reason>" --who "<who said it>" [--where "<folder or file pattern>"] [--when "<words for the moment>"] [--ends-on "<9 Dec 2026>"] [--ends-when "<what has to happen>"] [--no-edit] [--watch-command "<regex>"]
    {cmd} end <id> --reason "<why it no longer applies>"
    {cmd} block <id> --command "<regex>" | --no-edit
    {cmd} list --all

When to keep something – in the same turn, without being asked:
- The person decides, corrects you, sets a limit, or states how this project works, also in passing: `rule` or `decision`.
- The person turns an idea down: `rejected`, with their reason, so it is never proposed again.
- Something failed and you found how it really works here (the right command, the real path): `lesson`, with `--when "<the command or task someone would try>"` so it comes up at that moment.
Do not keep one-off instructions that only matter for the current task, or anything the notes already say.

How to keep it:
- `--why` is the reason they gave. If they gave none, ask in one short question, or pass "not said".
- `--where`: exactly as wide as they said, never wider. "Not on this page" is that page's file, not the whole project. If you cannot tell how wide they meant, ask once before keeping. Leave `--where` out only when they meant everywhere.
- `--when`: for a rule about a moment or a kind of task, not a place ("before committing", "when writing a migration"): the few words that will appear in the request or the command at that moment (`--when "git commit"`, `--when "migration"`). Such a note comes up then and stays quiet otherwise.
- If they named an end ("until the release", "this week", "for now until X is merged"), pass `--ends-when` or `--ends-on`.
- "Do not touch <place>" rules: add `--no-edit`, so a change there is stopped, not just discouraged.
- `--who` is the person who said it. Leave it out for a `lesson` you worked out yourself. The project decides how names are written (first name by default; `{cmd} names first|full|none` changes it, only when the person asks).
- Never put a key, password, token or email address in a note. Describe it ("the staging key") instead.
- If the command answers NOT KEPT YET, an earlier note is touched: tell the person in one line what was agreed and when, ask which one holds, then run it again with `--replaces <id>` or `--keep-both`.
- After keeping, tell the person in one short line: "Kept: <what> – <where> – because <why>." No more than that.

Using the notes:
- Before you act: if a request goes against a note, say so in one line and ask, instead of following or ignoring it silently.
- When a note's end has come (its date passed, what it waited for has happened, or the thing it names is gone), propose ending or correcting it in one line, and do it when the person agrees.
- When a written rule has been broken a second time – you notice it, or the person says "again" – do not write another reminder. Make it impossible: `{cmd} block <id> --command "<regex matching the forbidden command>"` or `--no-edit`. If the rule is only in CLAUDE.md, keep it as a note first, then block it.
- When something stops you with "Stopped by project memory", do not look for another way to do the same thing.

Keeping instruction files clean (CLAUDE.md and the like), when you change them:
- Replace the outdated line. Never add a line that contradicts one that stays.
- No duplicates, and keep the file short. A rule for one place or one moment belongs in a note with `--where` or `--when`, not in CLAUDE.md.
- Propose the change in one line and make it when the person agrees."""


# ---------------------------------------------------------------- per-session state

def state_path(session: str) -> Path:
    safe = re.sub(r"[^A-Za-z0-9_-]", "", session or "") or "no-session"
    return Path(tempfile.gettempdir()) / "never-say-it-twice" / f"{safe}.json"


def load_state(session: str) -> dict:
    try:
        return json.loads(state_path(session).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def save_state(session: str, state: dict) -> None:
    path = state_path(session)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(state), encoding="utf-8")


# ---------------------------------------------------------------- what to say

def say(event: str, text: str) -> None:
    if text.strip():
        print(json.dumps({"hookSpecificOutput": {"hookEventName": event, "additionalContext": text}}))


def stop(reason: str) -> None:
    print(json.dumps({"hookSpecificOutput": {
        "hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": reason}}))


def recent_commits(root: Path) -> list[str]:
    try:
        out = subprocess.run(
            ["git", "-C", str(root), "log", "-15", "--pretty=%s"],
            capture_output=True, text=True, timeout=5,
        )
        return [kept.scrub(line)[0] for line in out.stdout.splitlines() if line.strip()] if out.returncode == 0 else []
    except (OSError, subprocess.SubprocessError):
        return []


def instruction_files(root: Path) -> list[Path]:
    files = [root / "CLAUDE.md", root / ".claude" / "CLAUDE.md", root / "CLAUDE.local.md"]
    rules = root / ".claude" / "rules"
    if rules.is_dir():
        files += sorted(rules.glob("*.md"))
    return [f for f in files if f.is_file()]


def instruction_findings(root: Path) -> list[str]:
    """Lines in the instruction files that name something that is gone, or that say the same thing twice."""
    findings = []
    for path in instruction_files(root):
        try:
            lines = path.read_text(encoding="utf-8").splitlines()
        except OSError:
            continue
        name = path.relative_to(root).as_posix()
        seen: dict[str, int] = {}
        for number, line in enumerate(lines, 1):
            plain = " ".join(re.sub(r"^[\s>*#-]+", "", line).lower().split())
            if len(plain) >= 25:
                if plain in seen:
                    findings.append(f"`{name}` line {number} repeats line {seen[plain]}: remove one.")
                else:
                    seen[plain] = number
            for thing in kept.missing_things(root, line):
                findings.append(f"`{name}` line {number} names {thing}, which is not there: correct or remove the line.")
        if len(lines) > 200:
            findings.append(f"`{name}` is {len(lines)} lines long: move place- or moment-specific rules into notes.")
    return findings[:12]


def notes_block(root: Path) -> str:
    notes = kept.active_notes(root)
    lines = []
    if not notes:
        lines.append("Nothing is kept for this project yet.")
    else:
        due = [n for n in notes if kept.is_due(n)]
        stale = [(n, kept.stale_reasons(root, n)) for n in notes if n not in due]
        stale = [(n, why) for n, why in stale if why]
        fine = [n for n in notes if n not in due and all(n is not s for s, _ in stale)]
        everywhere = [n for n in fine if not kept.is_scoped(n)]
        scoped = [n for n in fine if kept.is_scoped(n)]
        lines.append("## What is kept for this project")
        lines += ["- " + kept.describe(n) for n in everywhere] or ["- (nothing that applies everywhere)"]
        if scoped:
            lines.append(
                f"\n{len(scoped)} more note(s) belong to one place or one moment. They are shown to you when you get "
                "there; do not bring them up anywhere else."
            )
        if due:
            lines.append("\n## End date passed – propose ending these, in one line, before relying on them")
            lines += ["- " + kept.describe(n) for n in due]
        if stale:
            lines.append("\n## The code moved – these notes name something that is gone; propose correcting or ending them")
            lines += [f"- {kept.describe(n)}  << not there any more: {', '.join(why)}" for n, why in stale]
        waiting = [n for n in notes if n["ends_when"]]
        if waiting:
            commits = recent_commits(root)
            if commits:
                lines.append(
                    "\n## Has what these notes wait for happened? Latest commits, newest first "
                    "(check before relying on a note with an 'until')"
                )
                lines += [f"- {c}" for c in commits]
    findings = instruction_findings(root)
    if findings:
        lines.append("\n## Instruction files need a tidy – propose the fix in one line, replace rather than add")
        lines += [f"- {f}" for f in findings]
    return "\n".join(lines)


def for_helper(root: Path) -> str:
    notes = kept.active_notes(root)
    if not notes:
        return ""
    lines = [
        "# Project memory – what was agreed for this project",
        "You are a helper agent. Follow these notes. A note with 'only in' or 'comes up with' applies just there.",
        "Do not keep notes yourself: if the person's instructions or something you learn should be kept, say so in "
        "your report to the one that started you.",
    ]
    lines += ["- " + kept.describe(n) for n in notes if not kept.is_due(n)]
    return "\n".join(lines)


# ---------------------------------------------------------------- the moments

def on_prompt(root: Path, data: dict) -> None:
    prompt = str(data.get("prompt", ""))
    session = str(data.get("session_id", ""))
    parts = []
    if CUES.search(prompt):
        parts.append(
            "Project memory: this message may hold a decision, a correction, a limit or a rejected idea. "
            "If it does, keep it now with the `kept.py add` command from the project memory instructions "
            "(as wide as they said, with the reason), and tell them in one line. If it does not, do nothing."
        )
    if AGAIN.search(prompt):
        parts.append(
            "Project memory: this message may say that a rule was broken again. If so, do not answer with another "
            "reminder or a promise: make it impossible with `kept.py block <id> --command \"<regex>\"` or `--no-edit` "
            "(keep the rule as a note first if it is not one yet), and tell them in one line what is now blocked."
        )
    state = load_state(session)
    shown = set(state.get("shown", []))
    here = [n for n in kept.active_notes(root)
            if kept.is_scoped(n) and n["id"] not in shown and not kept.is_due(n) and kept.mentioned_in(n, prompt)]
    if here:
        parts.append("Project memory – notes for what this message is about:\n" + "\n".join("- " + kept.describe(n) for n in here))
        state["shown"] = sorted(shown | {n["id"] for n in here})
        save_state(session, state)
    say("UserPromptSubmit", "\n\n".join(parts))


def on_pre_tool(root: Path, data: dict) -> None:
    tool = str(data.get("tool_name", ""))
    tool_input = data.get("tool_input") or {}
    session = str(data.get("session_id", ""))
    notes = [n for n in kept.active_notes(root) if not kept.is_due(n)]
    if not notes:
        return

    broken, relevant = [], []
    if tool == "Bash":
        cmd = str(tool_input.get("command", ""))
        if str(KEPT) in cmd:
            return  # the plugin's own command
        for note in notes:
            pattern = note.get("watch_command")
            try:
                hit = bool(pattern and re.search(pattern, cmd))
            except re.error:
                hit = False
            in_place = any(len(kept.literal(p)) >= 3 and kept.literal(p) in cmd for p in kept.places(note))
            if hit or (note.get("no_edit") and in_place and CHANGES_FILES.search(cmd)):
                broken.append(note)
            elif kept.is_scoped(note) and kept.mentioned_in(note, cmd):
                relevant.append(note)
    else:
        rel = kept.relative(root, str(tool_input.get("file_path") or tool_input.get("notebook_path") or tool_input.get("path") or ""))
        for note in notes:
            if kept.covers(note, rel):
                (broken if note.get("no_edit") and tool in WRITE_TOOLS else relevant).append(note)

    if broken:
        passes = [n for n in broken if n.get("allow_once")]
        if len(passes) == len(broken):
            for note in passes:
                note["allow_once"] = ""
                kept.write_note(root, note)
            say("PreToolUse", "Project memory: let through once, as the person asked: " + "; ".join(n["text"] for n in passes))
            return
        lines = ["Stopped by project memory. This goes against what was agreed:"]
        for note in broken:
            note["stopped"] = str(int(note.get("stopped") or 0) + 1)
            kept.write_note(root, note)
            lines.append("- " + kept.describe(note))
        lines.append(
            "Do not look for another way to do the same thing. Tell the person in one line what stopped you and why. "
            f"Only if they have said in this conversation to do it anyway: run `{command()} allow-once <id>` and repeat the action. "
            "If the note is simply over, propose ending it."
        )
        stop("\n".join(lines))
        return

    state = load_state(session)
    shown = set(state.get("shown", []))
    fresh = [n for n in relevant if n["id"] not in shown]
    if not fresh:
        return
    state["shown"] = sorted(shown | {n["id"] for n in fresh})
    save_state(session, state)
    text = "\n".join("- " + kept.describe(n) for n in fresh)
    lesson_for_command = tool == "Bash" and any(n["kind"] == "lesson" for n in fresh)
    if tool in WRITE_TOOLS or lesson_for_command:
        # Held back one time, so the note is read before the change is made, not after.
        stop(
            "Project memory – read this before going on. Notes for this place or moment:\n" + text +
            "\nIf what you were about to do fits these notes, do it again as it was: it will go through. "
            "If it does not fit, change it, or tell the person in one line."
        )
    else:
        say("PreToolUse", "Project memory – notes for this place or moment:\n" + text)


def on_tool_failed(root: Path, data: dict) -> None:
    if data.get("tool_name") != "Bash" or data.get("is_interrupt"):
        return
    cmd = str((data.get("tool_input") or {}).get("command", ""))
    if not cmd or LOOKING_AROUND.search(cmd) or str(KEPT) in cmd:
        return
    session = str(data.get("session_id", ""))
    state = load_state(session)
    error = kept.scrub(" ".join(str(data.get("error", "")).split())[:200])[0]
    failed = state.get("failed", [])
    failed.append({"command": kept.scrub(cmd[:200])[0], "error": error})
    state["failed"] = failed[-5:]
    save_state(session, state)
    lessons = [n for n in kept.active_notes(root) if n["kind"] == "lesson" and kept.mentioned_in(n, cmd)]
    if lessons:
        say("PostToolUseFailure", "Project memory – learned earlier about this:\n" + "\n".join("- " + kept.describe(n) for n in lessons))


def on_post_tool(root: Path, data: dict) -> None:
    if data.get("tool_name") != "Bash":
        return
    cmd = str((data.get("tool_input") or {}).get("command", ""))
    if not cmd or LOOKING_AROUND.search(cmd) or str(KEPT) in cmd:
        return
    session = str(data.get("session_id", ""))
    state = load_state(session)
    failed = state.get("failed", [])
    if not failed:
        return
    state["failed"] = []
    save_state(session, state)
    lines = "\n".join(f"- `{f['command']}` failed: {f['error']}" for f in failed)
    say(
        "PostToolUse",
        "Project memory: earlier in this session\n" + lines + f"\nand now `{kept.scrub(cmd[:200])[0]}` worked. "
        "If that shows how this project really works (the right command, path or order), keep it now as a lesson so "
        "the next session does not fail the same way: "
        "`kept.py add --kind lesson --text \"<do this, not that>\" --why \"<what went wrong>\" --when \"<what someone would type or ask>\"`, "
        "and tell the person in one line. If the failure was a typo or unrelated, do nothing.",
    )


def main() -> int:
    mode = sys.argv[1] if len(sys.argv) > 1 else ""
    try:
        data = json.load(sys.stdin)
    except Exception:
        data = {}
    root = kept.project_root(os.environ.get("CLAUDE_PROJECT_DIR") or data.get("cwd"))

    if mode == "session-start":
        save_state(str(data.get("session_id", "")), {})
        say("SessionStart", protocol() + "\n\n" + notes_block(root))
    elif mode == "prompt":
        on_prompt(root, data)
    elif mode == "pre-tool":
        on_pre_tool(root, data)
    elif mode == "post-tool":
        on_post_tool(root, data)
    elif mode == "tool-failed":
        on_tool_failed(root, data)
    elif mode == "helper-start":
        say("SubagentStart", for_helper(root))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        sys.exit(0)
