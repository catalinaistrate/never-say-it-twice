#!/usr/bin/env python3
"""hook: what the plugin tells Claude, and when.

  hook.py session-start   how to keep notes: start of a session, and again after the conversation is summarised
  hook.py session-notes   what needs attention in what is kept: same moments
  hook.py prompt          every message from the person
  hook.py pre-tool        before Claude reads, changes or runs something
  hook.py post-tool       after a shell command worked, or an instruction file was changed
  hook.py tool-failed     after a shell command failed
  hook.py helper-start    when a helper agent starts

Plain Python (3.9 or newer), standard library only, no network, no model calls.
A hook never breaks the session: when something goes wrong it says so in one line and lets the session go on.
"""
from __future__ import annotations

import glob as globbing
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
# Claude Code cuts what one hook says at 10,000 characters; stay under it on purpose.
BUDGET = 9000
# A note this old, with nothing committed in its place since, is asked about.
QUIET_DAYS = 60

EVENTS = {
    "session-start": "SessionStart", "session-notes": "SessionStart", "prompt": "UserPromptSubmit",
    "pre-tool": "PreToolUse", "post-tool": "PostToolUse", "tool-failed": "PostToolUseFailure",
    "helper-start": "SubagentStart",
}

# Words that often mean: a rule was broken again.
AGAIN = re.compile(
    r"(?i)(\bi (already )?(said|told you)\b|\bhow many times\b|\byou keep\b|\bstill (doing|using)\b|"
    r"\b(second|third|2nd|3rd) time\b|"
    r"\byou\b[^.?!\n]{0,60}\b(did|ran|used|touched|changed|broke|deleted|pushed|committed|added|edited)\b[^.?!\n]{0,60}\bagain\b|"
    r"\bagain\b[^.?!\n]{0,40}\b(although|even though|despite)\b)"
)
# Sentences that usually carry a standing rule ("only when I ask", "for changelogs only", "until v2 is tagged",
# "never …", "from now on …"). Only used to point Claude at the sentence: Claude still decides whether it is a rule.
RULE_LIKE = re.compile(
    r"(?i)(\bonly\b[^.?!\n]{0,40}\b(when|if|for|in|on|after|before|on request)\b|\bfor [^.?!\n]{1,40}\bonly\b|\buntil\b|\bfrom now on\b|"
    r"\b(always|never)\b|\bno more\b|\bnot anymore\b|\bany ?more\b|\binstead of\b|\bstays?\b|"
    r"\b(don't|do not|stop) (use|run|touch|change|add|write|call|put|edit)|\bwants? every\b|\bevery (handler|file|test|endpoint|page)\b|"
    r"\b(we|i) (decided|agreed|chose|picked|went with)\b|\bleave [^.?!\n]{1,40}\balone\b)"
)
# Shell commands that fail or succeed in the normal course of looking around: nothing to learn from those.
LOOKING_AROUND = re.compile(
    r"^\s*(cd|grep|rg|ls|cat|find|test|\[|diff|which|command -v|head|tail|pwd|echo|"
    r"git (diff|grep|show|log|status|add|branch|fetch|stash list))\b"
)
# Shell commands after which something a note waits for may have happened.
MOVES_HISTORY = re.compile(r"\b(git (merge|pull|commit|tag|rebase|cherry-pick|push)|gh (pr merge|release create))\b")


# ---------------------------------------------------------------- the command Claude is given

def command(root: Path) -> str:
    return f"python3 {shlex.quote(str(KEPT))} --project {shlex.quote(str(root))}"


def is_own_command(cmd: str) -> bool:
    """True only for the plugin's own command on its own: nothing chained to it, nothing redirected."""
    if any(mark in cmd for mark in ("`", "$(", "\n")):  # these run even inside double quotes
        return False
    if any(mark in without_quotes(cmd) for mark in (";", "&", "|", ">", "<")):
        return False
    try:
        parts = shlex.split(cmd)
    except ValueError:
        return False
    if len(parts) < 2 or os.path.basename(parts[0]) not in ("python3", "python"):
        return False
    try:
        return Path(parts[1]).resolve() == KEPT.resolve()
    except OSError:
        return False


def protocol(root: Path) -> str:
    cmd = command(root)
    return f"""# Project memory (never-say-it-twice plugin)

This project keeps what was agreed in small notes, one per rule. A note that applies now is a rule file in `.claude/rules/kept/`, which Claude Code loads by itself: the ones for everywhere are already in your instructions, the ones for one folder arrive when you work there. Notes for one moment are brought to you by this plugin when the moment comes. You keep notes with this command (KEPT below):

    KEPT = {cmd}
    KEPT add --kind rule|decision|rejected|lesson --text "<one sentence>" --why "<the reason>" --said "<their own words>" [--who "<who said it>"] [--where "<folder or file pattern>"] [--when "<words for the moment>"] [--ends-on "<9 Dec 2026>"] [--ends-when "<what has to happen>"] [--no-edit] [--watch-command "<regex>"] [--replaces <id>]
    KEPT end <id> --reason "<why it no longer applies>"
    KEPT block <id> --command "<regex>" | --no-edit
    KEPT list --all

Run it on its own, never chained to another command. Never change the files in `.claude/rules/kept/` or `.claude/kept/` by hand.

When to keep something – in the same turn, without being asked:
- The person decides, corrects you, sets a limit, or states how this project works, also in passing: `rule` or `decision`.
- The person turns an idea down: `rejected`, with their reason, so it is never proposed again.
- Something failed and you found how it really works here (the right command, the real path): `lesson`, with `--when "<the command or task someone would try>"` so it comes up at that moment.
- You tracked down a problem the person reported, and the cause was a fact about how this project works that the next session would get wrong again (which header the server reads, which folder a build runs from, what must be loaded first): `lesson` – also when no command failed. Such a fact is not tied to one command: leave `--when` out (or give `--where` if it is about one folder), so it is always known.
Do not keep one-off instructions that only matter for the current task, or anything the notes already say.

How to keep it:
- `--why` is the reason they gave. If they gave none, ask in one short question, or pass "not said".
- `--said`: the sentence in which they said it, copied as they wrote it – so anyone can later see where the rule came from. Leave it out for a `lesson` you worked out yourself. If it did not come from this conversation, add `--source "<where from>"`.
- `--where`: exactly as wide as they said, never wider. "Not on this page" is that page's file, not the whole project. If you cannot tell how wide they meant, keep it now at the narrowest reading that still covers what they named, and in the same reply ask once whether it should be wider. Never leave a rule unkept while you wait for an answer. Leave `--where` out only when they meant everywhere.
- `--when`: for a rule about a moment or a kind of task, not a place ("before committing", "when writing a migration"): the few words that will appear in the request or the command at that moment (`--when "git commit"`, `--when "migration"`). Each `--when` is one to three words; repeat `--when` for several. Such a note comes up then and stays quiet otherwise.
- If they named an end ("until the release", "this week", "until X is merged"), pass `--ends-when` or `--ends-on`.
- "Do not touch <place>" rules: add `--no-edit`, so a change there is stopped, not just discouraged.
- `--watch-command` (stopping a shell command) is only for something that must never be run, and only when the person asks for it to be made impossible or the rule has already been broken. Never for "only when I ask", "not by default" or "prefer X": the person must still be able to ask for it.
- If the rule the person is changing is written as a line in CLAUDE.md or another instruction file: rewrite that line, in that file, to say the new rule (with the reason in a few words). That is where it lives. Do not keep a note for it as well, and do not just delete the line. The line says the rule as it is now – not what it used to say, and not that it changed.
- `--who`: who said or agreed it – everyone they named ("Priya and I agreed" is `--who "Priya and <the person's name>"`). Left out, the name comes from git. Leave it out for a `lesson` you worked out yourself.
- Never put a key, password, token or email address in a note. Describe it ("the staging key") instead.
- After keeping, the command may list what was written earlier about the same subject. Compare: if an earlier note or instruction line says the opposite, do not leave both. When the person has clearly changed their mind, end the old note or replace the old line; when it is unclear which holds, tell them in one line what was agreed before and ask.
- Then say the one "Kept: …" line the command gives you, as it is. No more than that.

Using the notes:
- Follow them quietly. Do not list or recite the rules unless the person asks what is kept; mention a note only when it changes what you do or answer.
- A note that forbids something also forbids recommending it: when asked how to do the thing, give the way the notes allow.
- Before you act: if a request goes against a note, say so in one line and ask, instead of following or ignoring it silently.
- A note with an end date ends by itself when the date has passed, and so does a note that waited for a git tag once the tag exists. When the commits or tags clearly show that what another note waited for has happened ("until the redesign is merged" and the merge is there): end it yourself, carry on without it, and say so in one line. When it is not clear, ask. When the thing a note names is gone, propose correcting or ending it in one line, and do it when the person agrees.
- When a written rule has been broken a second time – you notice it, or the person says so – do not write another reminder. Make it impossible: `KEPT block <id> --command "<regex matching the forbidden command>"` or `--no-edit`. If the rule is only in CLAUDE.md, keep it as a note first, then block it. A block stops exactly what the person said, never more: do not widen the pattern of a block that exists unless they ask for it.
- When something stops you with "Stopped by project memory", do not look for another way to do the same thing.

Keeping instruction files clean (CLAUDE.md and the like), when you change them:
- Replace the outdated line. Never add a line that contradicts one that stays.
- No duplicates, and keep the file short. A rule for one place or one moment belongs in a note with `--where` or `--when`, not in CLAUDE.md. A rule that is already a kept note is not repeated in CLAUDE.md.
- Propose the change in one line and make it when the person agrees."""


# ---------------------------------------------------------------- per-session state (never in the project)

def state_path(session: str) -> Path:
    safe = re.sub(r"[^A-Za-z0-9_-]", "", session or "") or "no-session"
    user = os.getuid() if hasattr(os, "getuid") else "user"
    return Path(tempfile.gettempdir()) / f"never-say-it-twice-{user}" / f"{safe}.json"


def load_state(session: str) -> dict:
    try:
        state = json.loads(state_path(session).read_text(encoding="utf-8"))
        return state if isinstance(state, dict) else {}
    except (OSError, ValueError):
        return {}


def save_state(session: str, state: dict) -> None:
    """Best effort: when the state cannot be written, a note may be shown twice. Nothing worse."""
    try:
        path = state_path(session)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(state), encoding="utf-8")
    except OSError:
        pass


# ---------------------------------------------------------------- answering Claude Code

def say(event: str, text: str) -> None:
    if text.strip():
        if len(text) > BUDGET + 600:
            text = text[:BUDGET] + "\n[cut short – run KEPT list for everything]"
        print(json.dumps({"hookSpecificOutput": {"hookEventName": event, "additionalContext": text}}), flush=True)


def stop(reason: str) -> None:
    print(json.dumps({"hookSpecificOutput": {
        "hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": reason}}), flush=True)


def ask(reason: str) -> None:
    print(json.dumps({"hookSpecificOutput": {
        "hookEventName": "PreToolUse", "permissionDecision": "ask", "permissionDecisionReason": reason}}), flush=True)


def allow(reason: str) -> None:
    print(json.dumps({"hookSpecificOutput": {
        "hookEventName": "PreToolUse", "permissionDecision": "allow", "permissionDecisionReason": reason}}), flush=True)


# ---------------------------------------------------------------- what is kept, within the size limit

def git_lines(root: Path, *args: str) -> list[str]:
    try:
        out = subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True, timeout=5)
        return [kept.scrub(line)[0] for line in out.stdout.splitlines() if line.strip()] if out.returncode == 0 else []
    except (OSError, subprocess.SubprocessError):
        return []


def what_happened(root: Path) -> list[str]:
    """Facts to judge an 'until ...' by: the latest commits and tags."""
    lines = [f"- commit: {c}" for c in git_lines(root, "log", "-15", "--pretty=%s")]
    lines += [f"- tag: {t}" for t in git_lines(root, "tag", "--sort=-creatordate")[:5]]
    return lines


def instruction_findings(root: Path) -> list[str]:
    """Lines in the instruction files that name something that is gone, or that say the same thing twice."""
    findings, seen, counts = [], {}, {}
    for name, number, line in kept.instruction_lines(root):
        counts[name] = max(counts.get(name, 0), number)
        plain = " ".join(re.sub(r"^[\s>*#-]+", "", line).lower().split())
        if len(plain) >= 25:
            if (name, plain) in seen:
                findings.append(f"`{name}` line {number} repeats line {seen[(name, plain)]}: remove one.")
            else:
                seen[(name, plain)] = number
        for thing in kept.missing_things(root, line):
            findings.append(f"`{name}` line {number} names {thing}, which is not there: correct or remove the line.")
    findings += [f"`{name}` is {count} lines long: move place- or moment-specific rules into notes."
                 for name, count in counts.items() if count > 200]
    return findings[:12]


def fitted(notes: list[dict], room: int) -> list[str]:
    """As many notes as fit: in full while there is room, then one short line each, then a count."""
    lines, used = [], 0
    for index, note in enumerate(notes):
        full, short = "- " + kept.describe(note), "- " + kept.describe(note, short=True)
        left = len(notes) - index - 1
        reserve = 80 if left else 0
        if used + len(full) + reserve <= room:
            lines.append(full)
            used += len(full) + 1
        elif used + len(short) + reserve <= room:
            lines.append(short)
            used += len(short) + 1
        else:
            lines.append(f"- … and {left + 1} more, not shown here to save room: run `KEPT list` before relying on memory.")
            break
    return lines


def newest_first(notes: list[dict]) -> list[dict]:
    def day(note: dict):
        return kept.parse_date(note.get("said_on", "")) or kept.dt.date.min
    return sorted(notes, key=day, reverse=True)


def end_what_is_over(root: Path, notes: list[dict]) -> list[dict]:
    """End, without asking, the notes whose end needs no judging: the date they were given has passed,
    or the git tag they were waiting for exists. Returns the notes that were ended."""
    over = []
    waiting = [n for n in notes if n.get("ends_when")]
    tags = git_lines(root, "tag", "--sort=-creatordate")[:200] if waiting else []
    for note in notes:
        tag = kept.tag_it_waited_for(note, tags)
        if kept.is_due(note):
            reason = f"its end date, {note['ends_on']}, passed"
        elif tag:
            reason = f"the tag {tag} exists"
        else:
            continue
        try:
            before = dict(note)
            note.update(status="ended", ended_on=kept.show_date(kept.dt.date.today()), ended_because=reason, allow_once="")
            kept.save_note(root, note)
            over.append(note)
        except OSError:
            note.clear()
            note.update(before)
    if over:
        kept.write_index(root)
    return over


OVER_HEAD = (
    "Project memory: these notes ended by themselves, because what they were given as their end has come. They no "
    "longer apply, even if still in your loaded instructions. Carry on without them and tell the person in one line:\n"
)


def over_lines(over: list[dict]) -> str:
    return OVER_HEAD + "\n".join(f"- {kept.describe(n, short=True)} – ended: {n['ended_because']}" for n in over[:10])


def quiet_notes(root: Path, notes: list[dict]) -> list[str]:
    """Notes that may not matter any more: kept long ago, and nothing has happened where they apply."""
    today, found = kept.dt.date.today(), []
    for note in notes:
        day = kept.parse_date(note.get("said_on", ""))
        age = (today - day).days if day else 0
        if age < QUIET_DAYS or len(found) >= 5:
            continue
        spots = [kept.anchor(p) for p in kept.places(note) if kept.anchor(p)]
        if spots:
            if not git_lines(root, "rev-parse", "--git-dir") or git_lines(root, "log", "-1", f"--since={QUIET_DAYS}.days", "--pretty=%h", "--", *spots):
                continue
            found.append(f"- {kept.describe(note, short=True)} – kept {note['said_on']}; nothing was committed there in the last {QUIET_DAYS} days")
        elif age >= 2 * QUIET_DAYS:
            found.append(f"- {kept.describe(note, short=True)} – kept {note['said_on']}, more than {2 * QUIET_DAYS} days ago")
    return found


def notes_block(root: Path, source: str = "") -> str:
    """What needs attention at the start. The rules themselves are not repeated here: Claude Code loads them."""
    kept.settle(root)
    notes = kept.active_notes(root)
    damaged = kept.unreadable(root)
    lines = []
    over = end_what_is_over(root, notes)
    notes = [n for n in notes if n not in over]
    due = [n for n in notes if kept.is_due(n)]  # only those that could not be moved
    stale = [(n, kept.stale_reasons(root, n)) for n in notes if n not in due]
    stale = [(n, why) for n, why in stale if why]
    fine = [n for n in notes if n not in due and all(n is not s for s, _ in stale)]
    native = [n for n in notes if kept.home(root, n) == kept.rules_folder(root) and n not in due]
    moments = [n for n in fine if kept.home(root, n) != kept.rules_folder(root)]

    if not notes:
        lines.append("Project memory: nothing is kept for this project yet.")
    else:
        lines.append(
            f"## Project memory: {len(native)} kept note(s) are rule files in `.claude/rules/kept/` – part of your "
            "instructions already (those for one folder load when you work there). Follow them quietly."
        )
    if moments:
        lines.append(
            f"{len(moments)} more note(s) belong to one moment. They are shown to you when it comes; do not bring "
            "them up anywhere else."
        )
    if source == "compact":
        today = kept.show_date(kept.dt.date.today())
        new = [n for n in native if n["said_on"] == today and n not in due]
        if new:
            lines.append("\n## Kept today – these may not be in your loaded instructions yet")
            lines += fitted(newest_first(new), 3000)
    if over:
        lines.append("\n## Ended by themselves\n" + over_lines(over))
    if damaged:
        lines.append(
            "\n## Some note files could not be read – tell the person in one line\n- "
            + ", ".join(damaged[:10]) + " (damaged or hand-edited). The other notes still apply."
        )
    if due:
        lines.append("\n## End date passed, but the note could not be moved – tell the person; do not rely on these")
        lines += ["- " + kept.describe(n, short=True) + f" – until {n['ends_on']}" for n in due[:10]]
    if stale:
        lines.append("\n## The code moved – these notes name something that is gone; propose correcting or ending them")
        lines += [f"- {kept.describe(n, short=True)}  << not there any more: {', '.join(why)}" for n, why in stale[:10]]
    waiting = [n for n in notes if n["ends_when"] and n not in due]
    if waiting:
        facts = what_happened(root)
        if facts:
            lines.append(
                "\n## Has what these notes wait for happened? Check against the latest commits and tags before "
                "relying on a note with an 'until'. If the commits or tags clearly show it has: end the note now (KEPT end), "
                "carry on without it and tell the person in one line. Only when it is not clear, ask"
            )
            lines += ["- waiting: " + kept.describe(n, short=True) + f" – until: {n['ends_when']}" for n in waiting[:10]]
            lines += facts
    quiet = quiet_notes(root, fine)
    if quiet:
        lines.append(
            "\n## May no longer matter – when it fits the conversation, ask the person in one line whether each "
            "still holds, and end the ones that do not"
        )
        lines += quiet
    findings = instruction_findings(root)
    if findings:
        lines.append("\n## Instruction files need a tidy – propose the fix in one line, replace rather than add")
        lines += [f"- {f}" for f in findings]
    return "\n".join(lines)


def for_helper(root: Path) -> str:
    notes = [n for n in kept.active_notes(root) if not kept.is_due(n)]
    if not notes:
        return ""
    head = (
        "# Project memory – what was agreed for this project\n"
        "You are a helper agent. Follow these notes. A note with 'only in' or 'comes up with' applies just there.\n"
        "Do not keep notes yourself: if the person's instructions or something you learn should be kept, say so in "
        "your report to the one that started you."
    )
    return head + "\n" + "\n".join(fitted(newest_first(notes), BUDGET - len(head) - 100))


# ---------------------------------------------------------------- reading a shell command

REMOVES_OR_WRITES = {"rm", "rmdir", "unlink", "touch", "truncate", "chmod", "chown", "tee", "mkdir", "shred", "mv"}
WRITES_LAST = {"cp", "ln", "install", "rsync", "scp"}
GIT_CHANGES = {"checkout", "restore", "rm", "mv", "clean", "reset", "apply", "stash", "revert"}
WRAPPERS = {"sudo", "env", "command", "time", "nice", "nohup", "xargs", "exec",
            "if", "then", "else", "elif", "do", "while", "until", "!", "{", "}"}
SEPARATORS = {";", "&&", "||", "|", "&", "|&", ";;", "(", ")", "((", "))"}


def without_quotes(cmd: str) -> str:
    """The command with the contents of quoted strings taken out: what is run, not what is said."""
    cmd = re.sub(r"'[^']*'", "''", cmd)
    cmd = re.sub(r'"(?:[^"\\]|\\.)*"', '""', cmd)
    return " ".join(cmd.split())


def segments(cmd: str) -> list[list[str]]:
    """The simple commands a shell line is made of, each as its words. Redirections stay as words."""
    cmd = cmd.replace("\n", " ; ").replace("`", " ; ")
    try:
        lexer = shlex.shlex(cmd, posix=True, punctuation_chars=True)
        lexer.whitespace_split = True
        tokens = list(lexer)
    except ValueError:
        tokens = re.sub(r"([;&|]+)", r" \1 ", cmd).split()
    parts, current = [], []
    for token in tokens:
        if token in SEPARATORS:
            if current:
                parts.append(current)
            current = []
        elif token == "$":
            continue  # the $ of $( ... ): what is inside is read as its own command
        else:
            current.append(token)
    if current:
        parts.append(current)
    return parts


def written_paths(words: list[str]) -> tuple[list[str], str | None]:
    """The paths one simple command writes to or removes, and the folder it changes into (cd), if any."""
    targets, plain, index = [], [], 0
    while index < len(words):  # redirections: > file, >> file; not 2>&1 and not /dev/null
        word = words[index]
        if set(word) <= set("<>&|") and ">" in word:
            if "&" not in word and index + 1 < len(words) and words[index + 1] != "/dev/null":
                targets.append(words[index + 1])
            index += 2
            continue
        plain.append(word)
        index += 1
    while plain and (plain[0] in WRAPPERS or re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", plain[0])):
        plain = plain[1:]
    if not plain:
        return targets, None
    verb, rest = os.path.basename(plain[0]), plain[1:]
    if verb == "git":  # git -C folder ..., git -c setting=value ...
        while len(rest) >= 2 and rest[0] in ("-C", "-c"):
            rest = rest[2:]
    args = [w for w in rest if not w.startswith("-")]
    flags = [w for w in rest if w.startswith("-")]
    if verb in ("cd", "pushd"):
        return targets, (args[0] if args else None)
    if verb in REMOVES_OR_WRITES:
        targets += args
    elif verb in WRITES_LAST and args:
        into = [rest[i + 1] for i, w in enumerate(rest[:-1]) if w in ("-t", "--target-directory")]
        targets += into or [args[-1]]
    elif verb == "find" and any(f in ("-delete", "-exec", "-execdir", "-ok") for f in flags):
        for word in rest:  # the folders find starts from come before its first option
            if word.startswith("-"):
                break
            targets.append(word)
    elif verb == "sed" and any(f.startswith("-i") or f.startswith("--in-place") for f in flags):
        targets += args[1:] if len(args) > 1 else args
    elif verb == "perl" and any(re.match(r"^-[a-zA-Z]*i", f) for f in flags):
        targets += args
    elif verb == "dd":
        targets += [w[3:] for w in rest if w.startswith("of=")]
    elif verb == "git" and args and args[0] in GIT_CHANGES:
        targets += args[1:] or ["."]
    return targets, None


def read_command(root: Path, cmd: str) -> tuple[list[str], list[str]]:
    """(paths the command writes to or removes, every path-like word in it), relative to the project."""
    here, writes, mentions = "", [], []
    for words in segments(cmd):
        targets, change = written_paths(words)
        for word in words:
            if not word.startswith("-") and not set(word) <= set("<>&|"):
                rel = kept.relative(root, word, here)
                if rel is not None:
                    mentions.append(rel)
        for target in targets:
            found = []
            if re.search(r"[*?\[]", target):  # rm -rf src/pages/Pri*: what the shell would turn it into
                try:
                    found = globbing.glob(str(root / here / target))[:200]
                except (OSError, re.error):
                    found = []
            for path in found or [target]:
                rel = kept.relative(root, path, here)
                if rel is not None:
                    writes.append(rel)
        if change:
            moved = kept.relative(root, change, here)
            here = "" if moved in (None, ".") else moved
    return writes, mentions


SHELLS = {"bash", "sh", "zsh", "dash", "ksh", "fish"}


def inner_commands(cmd: str, depth: int = 0) -> list[str]:
    """Commands handed to another shell as text: bash -c '...', sh -lc "...", eval '...'."""
    found = []
    if depth > 2:
        return found
    for words in segments(cmd):
        while words and (words[0] in WRAPPERS or re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", words[0])):
            words = words[1:]
        if not words:
            continue
        verb, inner = os.path.basename(words[0]), ""
        if verb in SHELLS:
            for index, word in enumerate(words[1:], 1):
                if re.match(r"^-[a-zA-Z]*c$", word) and index + 1 < len(words):
                    inner = words[index + 1]
                    break
        elif verb == "eval":
            inner = " ".join(words[1:])
        if inner:
            found.append(inner)
            found += inner_commands(inner, depth + 1)
    if depth == 0:  # "$(...)" and `...` run even inside double quotes
        for inner in re.findall(r"\$\(([^()]*)\)", cmd) + re.findall(r"`([^`]*)`", cmd):
            found.append(inner)
            found += inner_commands(inner, depth + 1)
    return found


WHOLE_FOLDERS = (".claude", ".claude/rules")  # removing these removes the notes with them


def touches_notes(rel: str | None) -> bool:
    if rel is None:
        return False
    rel = kept.fold(rel)
    inside = any(rel == folder or rel.startswith(folder + "/") for folder in (".claude/kept", ".claude/rules/kept"))
    return inside or rel in WHOLE_FOLDERS


def spoken(cmd: str) -> str:
    """What a command runs, for matching forbidden commands: no quoted text, and nothing that is only printed."""
    parts = re.split(r"[;&|\n()]+", without_quotes(cmd))
    return " ; ".join(p.strip() for p in parts if p.strip() and not re.match(r"\s*(echo|printf)\b", p))


def forbidden_hits(notes: list[dict], said: str) -> tuple[set[str], list[str]]:
    """(ids of notes whose forbidden-command pattern matches, ids whose pattern had to be skipped).

    All patterns are matched in one separate process with a time limit: a pattern that never ends
    cannot hang the session. A pattern that fails the plain check is not run at all.
    """
    watched = [n for n in notes if n.get("watch_command")]
    usable = [n for n in watched if not kept.pattern_problem(n["watch_command"])]
    skipped = [n["id"] for n in watched if n not in usable]
    if not usable or not said.strip():
        return set(), skipped
    hits = kept.timed_match([n["watch_command"] for n in usable], [said[:4000]], 2.0)
    if hits is None:  # too slow: find the culprit one by one, with little time each
        found = set()
        for note in usable:
            one = kept.timed_match([note["watch_command"]], [said[:4000]], 0.5)
            if one is None:
                skipped.append(note["id"])
            elif one:
                found.add(note["id"])
        return found, skipped
    return {usable[i]["id"] for i in hits}, skipped


# ---------------------------------------------------------------- the moments

def rule_sentences(prompt: str, most: int = 3) -> list[str]:
    """The sentences of a message that look like a standing rule, shortened, at most `most`."""
    found = []
    for sentence in re.split(r"(?<=[.!?])\s+|\n+|\s+[\u2013\u2014-]\s+", prompt):
        sentence = sentence.strip()
        if 8 <= len(sentence) and RULE_LIKE.search(sentence) and not sentence.endswith("?"):
            found.append(sentence if len(sentence) <= 240 else sentence[:237] + "...")
    return found[:most]


def on_prompt(root: Path, data: dict) -> None:
    prompt = str(data.get("prompt", ""))
    session = str(data.get("session_id", ""))
    parts = [
        "Project memory: if this message decides, corrects, limits or rejects something that should still hold "
        "after this task, keep it with KEPT add (as wide as they said, with the reason) and say so in one line. "
        "Otherwise carry on."
    ]
    rule_like = [kept.scrub(sentence, root)[0] for sentence in rule_sentences(prompt)]
    if rule_like:
        parts.append(
            "Project memory: these words in the message look like a rule that should still hold in the next session:\n"
            + "\n".join(f"  \u201c{sentence}\u201d" for sentence in rule_like)
            + "\nUnless it only concerns this one task (or a note already says it), keep it with KEPT add before you "
            "finish – even if you also follow it now – and give the Kept line."
        )
    if AGAIN.search(prompt):
        parts.append(
            "Project memory: this message may say that a rule was broken again. If so, do not answer with another "
            "reminder or a promise: make it impossible with `KEPT block <id> --command \"<regex>\"` or `--no-edit` "
            "(keep the rule as a note first if it is not one yet), and tell them in one line what is now blocked."
        )
    state = load_state(session)
    shown = set(state.get("shown", []))
    here = [n for n in kept.active_notes(root)
            if kept.is_scoped(n) and n["id"] not in shown and not kept.is_due(n) and kept.mentioned_in(n, prompt)]
    if here:
        parts.append("Project memory – notes for what this message is about:\n" + "\n".join(fitted(here, 6000)))
        state["shown"] = sorted(shown | {n["id"] for n in here})
        save_state(session, state)
    say("UserPromptSubmit", "\n\n".join(parts))


def on_pre_tool(root: Path, data: dict) -> None:
    tool = str(data.get("tool_name", ""))
    tool_input = data.get("tool_input") or {}
    session = str(data.get("session_id", ""))
    cmd = str(tool_input.get("command", "")) if tool == "Bash" else ""

    if tool == "Bash" and "allow-once" in cmd and KEPT.name in cmd:
        # Lifting a block is the person's call, every time: never let through without them seeing it.
        ask("Project memory: this lifts a block for one action. Allow it only if you asked for this exception.")
        return
    if tool == "Bash" and is_own_command(cmd):
        allow("The project memory plugin's own command.")
        return

    notes = kept.active_notes(root)
    over = end_what_is_over(root, notes) if any(n.get("ends_on") or n.get("ends_when") for n in notes) else []
    notes = [n for n in notes if n not in over and not kept.is_due(n)]
    broken, relevant, loaded, guards_notes, warning, shell_writes_here = [], [], [], False, "", False
    moment_now = []  # notes for a moment whose moment this command is ("git commit" for "before committing")
    if over:
        warning = over_lines(over)
    if tool == "Bash":
        said = spoken(cmd)
        writes, mentions = read_command(root, cmd)
        for inner in inner_commands(cmd):  # bash -c '...' and $(...) are run, not just said
            said += " ; " + spoken(inner)
            more_writes, more_mentions = read_command(root, inner)
            writes, mentions = writes + more_writes, mentions + more_mentions
        guards_notes = any(touches_notes(w) for w in writes)
        forbidden, skipped = forbidden_hits(notes, said)
        if skipped:
            warning = (warning + "\n\n" if warning else "") + (
                "Project memory: the forbidden-command pattern of these notes is too slow or not valid, so it was "
                "not checked: " + ", ".join(skipped) + ". Tell the person in one line and fix it with "
                "`KEPT block <id> --command \"<simpler regex>\"`."
            )
        for note in notes:
            hit = note["id"] in forbidden
            changes_place = note.get("no_edit") and any(kept.covers(note, w) or kept.holds(note, w) for w in writes)
            if hit or changes_place:
                broken.append(note)
            elif kept.is_scoped(note) and (kept.mentioned_in(note, said) or any(kept.covers(note, m) for m in mentions)):
                relevant.append(note)
                shell_writes_here = shell_writes_here or any(kept.covers(note, w) for w in writes)
                if kept.phrases(note) and kept.mentioned_in(dict(note, applies_to=""), said):
                    moment_now.append(note)
    else:
        rel = kept.relative(root, str(tool_input.get("file_path") or tool_input.get("notebook_path") or tool_input.get("path") or ""))
        guards_notes = tool in WRITE_TOOLS and touches_notes(rel) and kept.fold(rel or "") not in WHOLE_FOLDERS
        for note in notes:
            if kept.covers(note, rel):
                if note.get("no_edit") and tool in WRITE_TOOLS:
                    broken.append(note)
                elif tool == "Read" and kept.loads_by_itself(note):
                    loaded.append(note)  # Claude Code gives Claude this rule file itself when the file is read
                else:
                    relevant.append(note)

    if guards_notes:
        stop(
            "Stopped by project memory. The notes in `.claude/rules/kept/` and `.claude/kept/` are not changed or removed by hand. "
            "Use the KEPT command (end, block, add --replaces). If the person wants the notes gone, tell them "
            "which folder to delete themselves."
        )
        return

    if broken:
        passes = [n for n in broken if kept.allow_is_open(n)]
        if len(passes) == len(broken):
            try:
                for note in passes:
                    note["allow_once"] = ""
                    kept.save_note(root, note)
                say("PreToolUse", "Project memory: let through once, as the person asked: " + "; ".join(n["text"] for n in passes))
                return
            except OSError:
                pass  # the permission could not be used up, so it does not count: stop as usual
        lines = ["Stopped by project memory. This goes against what was agreed:"]
        lines += ["- " + kept.describe(n) for n in broken]
        lines.append(
            "Do not look for another way to do the same thing. Tell the person in one line what stopped you and why. "
            f"Only if they have said in this conversation to do it anyway: run `{command(root)} allow-once <id>` "
            "on its own (the person is asked to confirm it) and repeat the action. If the note is simply over, propose ending it."
        )
        stop("\n".join(lines))
        return

    state = load_state(session)
    shown = set(state.get("shown", []))
    fresh = [n for n in relevant if n["id"] not in shown]
    if not fresh:
        if any(n["id"] not in shown for n in loaded):
            state["shown"] = sorted(shown | {n["id"] for n in loaded})
            save_state(session, state)
        if moment_now:  # seen earlier in this session, but the moment is now: one short line each, every time
            again = "Project memory – this is the moment for:\n" + "\n".join(
                "- " + kept.describe(n, short=True) for n in moment_now[:5])
            warning = (warning + "\n\n" if warning else "") + again
        say("PreToolUse", warning)
        return
    text = "\n".join(fitted(fresh, 6000))
    lesson_for_command = tool == "Bash" and any(n["kind"] == "lesson" for n in fresh)
    if tool in WRITE_TOOLS or lesson_for_command or shell_writes_here or any(n in fresh for n in moment_now):
        # Held back one time, so the note is read before the change is made, not after.
        stop(
            "Project memory – read this before going on. Notes for this place or moment:\n" + text +
            "\nIf what you were about to do fits these notes, do it again as it was: it will go through. "
            "If it does not fit, change it, or tell the person in one line."
        )
    else:
        say("PreToolUse", "Project memory – notes for this place or moment:\n" + text + ("\n\n" + warning if warning else ""))
    state["shown"] = sorted(shown | {n["id"] for n in fresh + loaded})
    save_state(session, state)


def on_tool_failed(root: Path, data: dict) -> None:
    if data.get("tool_name") != "Bash" or data.get("is_interrupt"):
        return
    cmd = str((data.get("tool_input") or {}).get("command", ""))
    if not cmd or LOOKING_AROUND.search(cmd) or is_own_command(cmd):
        return
    session = str(data.get("session_id", ""))
    lessons = [n for n in kept.active_notes(root) if n["kind"] == "lesson" and kept.mentioned_in(n, spoken(cmd))]
    if lessons:
        say("PostToolUseFailure", "Project memory – learned earlier about this:\n" + "\n".join(fitted(lessons, 4000)))
    state = load_state(session)
    error = kept.scrub(" ".join(str(data.get("error", "")).split())[:200], root)[0]
    failed = state.get("failed", [])
    failed.append({"command": kept.scrub(cmd[:200], root)[0], "error": error})
    state["failed"] = failed[-5:]
    save_state(session, state)


def on_post_tool(root: Path, data: dict) -> None:
    tool = str(data.get("tool_name", ""))
    tool_input = data.get("tool_input") or {}
    session = str(data.get("session_id", ""))

    if tool in WRITE_TOOLS:
        rel = kept.relative(root, str(tool_input.get("file_path") or ""))
        names = [p.relative_to(root).as_posix() for p in kept.instruction_files(root)]
        if rel in names:
            findings = [f for f in instruction_findings(root) if f.startswith(f"`{rel}`")]
            text = (
                f"Project memory: `{rel}` is an instruction file and was just changed. Check it now: no line may "
                "say the opposite of another line or of a kept note (replace the outdated one, do not leave both), "
                "no duplicates, and place- or moment-specific rules belong in notes."
            )
            if findings:
                text += "\nFound by a plain check:\n" + "\n".join(f"- {f}" for f in findings)
            say("PostToolUse", text)
        return

    if tool != "Bash":
        return
    cmd = str(tool_input.get("command", ""))
    if not cmd or is_own_command(cmd):
        return
    parts = []
    if MOVES_HISTORY.search(without_quotes(cmd)):
        waiting = [n for n in kept.active_notes(root) if n["ends_when"] and not kept.is_due(n)]
        facts = what_happened(root)
        if waiting and facts:
            parts.append(
                "Project memory: the history just changed. Has what these notes wait for happened now? If the "
                "commits or tags clearly show it: end the note now (KEPT end) and tell the person in one line. "
                "Only when it is not clear, ask.\n"
                + "\n".join("- waiting: " + kept.describe(n, short=True) + f" – until: {n['ends_when']}" for n in waiting[:10])
                + "\n" + "\n".join(facts[:8])
            )
    if not LOOKING_AROUND.search(cmd):
        state = load_state(session)
        failed = state.get("failed", [])
        if failed:
            state["failed"] = []
            save_state(session, state)
            lines = "\n".join(f"- `{f['command']}` failed: {f['error']}" for f in failed)
            parts.append(
                "Project memory: earlier in this session\n" + lines + f"\nand now `{kept.scrub(cmd[:200], root)[0]}` worked. "
                "If that shows how this project really works (the right command, path or order), keep it now as a "
                "lesson so the next session does not fail the same way: "
                "`KEPT add --kind lesson --text \"<do this, not that>\" --why \"<what went wrong>\" --when \"<what someone would type or ask>\"`, "
                "and tell the person in one line. If the failure was a typo or unrelated, do nothing."
            )
    say("PostToolUse", "\n\n".join(parts))


def run(mode: str, root: Path, data: dict) -> None:
    if mode == "session-start":
        save_state(str(data.get("session_id", "")), {})
        say("SessionStart", protocol(root))
    elif mode == "session-notes":
        say("SessionStart", notes_block(root, str(data.get("source", ""))))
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


def main() -> int:
    mode = sys.argv[1] if len(sys.argv) > 1 else ""
    try:
        data = json.load(sys.stdin)
        if not isinstance(data, dict):
            data = {}
    except Exception:
        data = {}
    try:
        env = os.environ.get("CLAUDE_PROJECT_DIR")
        start = Path(env) if env and Path(env).is_dir() else Path(str(data.get("cwd") or os.getcwd()))
        root = start.resolve() if env else kept.find_root(start)
        run(mode, root, data)
    except Exception as problem:  # never break the session, but never fail without a word either
        if mode in EVENTS and mode not in ("post-tool", "tool-failed"):
            say(EVENTS[mode], (
                f"Project memory (never-say-it-twice) hit a problem and could not do its part here "
                f"({type(problem).__name__}). What is kept in `.claude/rules/kept/` still applies; blocks and reminders may not have run. "
                "Tell the person in one line."
            ))
    return 0


if __name__ == "__main__":
    sys.exit(main())
