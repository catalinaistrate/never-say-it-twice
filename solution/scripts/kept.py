#!/usr/bin/env python3
"""kept: the note store of the plugin.

One small file per thing worth keeping. A note that applies now is one of Claude Code's own rule files,
so it is read by Claude Code itself, also when this plugin is switched off:

  <project>/.claude/rules/kept/<id>.md     applies everywhere, or in one place (the `paths:` at its top)
  <project>/.claude/kept/moments/<id>.md   for one moment ("before committing"): brought up by the plugin
  <project>/.claude/kept/ended/<id>.md     no longer applies: out of Claude's way, still on record

Each file is plain words for people and Claude, and ends with one hidden line the plugin reads.
Plain Python (3.9 or newer), standard library only, no network, no model calls.

  kept.py add    --kind rule --text "..." --why "..." [--said "their exact words"] [--who NAME]
                 [--where PLACE ...] [--when WORDS ...] [--source "where it came from"]
                 [--ends-on "9 Dec 2026"] [--ends-when "the redesign is merged"]
                 [--no-edit] [--watch-command REGEX] [--replaces ID]
  kept.py list   [--all]
  kept.py end    ID --reason "..."
  kept.py block  ID [--command REGEX] [--no-edit]     stop the action instead of reminding again
  kept.py allow-once ID                              let it through one time, when the person says so
  kept.py names  [first|full|none]                   how "who said it" is written here (default: first name)

Every command takes --project FOLDER before the command name; without it the project is found
from CLAUDE_PROJECT_DIR, or by walking up from the current folder.
"""
from __future__ import annotations

import argparse
import datetime as dt
import fnmatch
import glob as globbing
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

KINDS = ("rule", "decision", "rejected", "lesson")
LABELS = {"rule": "Rule", "decision": "Decision", "rejected": "Rejected", "lesson": "Learned"}
DATE_FORMAT = "%d %b %Y"
FIELDS = (
    "id", "kind", "status", "said_by", "said_on", "applies_to", "applies_when",
    "ends_on", "ends_when", "replaces", "ended_on", "ended_because",
    "watch_command", "no_edit", "allow_once", "said", "source",
)
HEADINGS = {"rule": "Rule", "decision": "Decision", "rejected": "Rejected – do not propose this again",
            "lesson": "Learned from what went wrong"}
SOURCES = {"lesson": "worked out in a Claude Code session, after something failed"}
DEFAULT_SOURCE = "said in a Claude Code session"
# The hidden line at the end of every note file: the note as the plugin reads it.
RECORD = re.compile(r"^<!-- kept (\{[^\n]*\}) -->[ \t]*\n?\Z", re.M)
NAME_STYLES = ("first", "full", "none")
ALLOW_ONCE_MINUTES = 30
# File systems that treat Pricing and pricing as the same folder.
FOLD_CASE = sys.platform in ("darwin", "win32")

# Folder names too common to tell one place from another.
COMMON_FOLDERS = set(
    "src lib app apps pages page components component utils util test tests spec docs doc scripts script "
    "public assets static index main packages package internal pkg cmd dist build config".split()
)
# Words that say nothing about the subject of a sentence.
STOP_WORDS = set(
    "a an the and or but if then of to in on at for from with without by is are be was were it this that "
    "these those we you i they he she do does did not no never always only use using used run runs "
    "should must can will may any all every each when until while as so than into out up".split()
)
# Left out of a note's file name – but "not", "no" and "never" stay, so the name does not say the opposite.
NAME_SKIP = STOP_WORDS - {"not", "no", "never", "without", "only", "always"}


# ---------------------------------------------------------------- secrets

# Shapes of well-known keys and tokens. Cut out wherever they appear.
SECRET_SHAPES = [
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----[\s\S]*?(?:-----END [A-Z ]*PRIVATE KEY-----|$)"),
    re.compile(r"sk-(?:ant-|proj-|test-|live-)?[A-Za-z0-9_-]{20,}"),
    re.compile(r"\b(?:sk|rk|pk)_(?:live|test)_[A-Za-z0-9]{10,}"),
    re.compile(r"\b(?:ghp|gho|ghs|ghu|ghr)_[A-Za-z0-9]{30,}"),
    re.compile(r"\bgithub_pat_[A-Za-z0-9_]{30,}"),
    re.compile(r"\bglpat-[A-Za-z0-9_-]{15,}"),
    re.compile(r"\bnpm_[A-Za-z0-9]{30,}"),
    re.compile(r"\bAIza[0-9A-Za-z_-]{30,}"),
    re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b"),
    re.compile(r"\bxox[abeprs]-[A-Za-z0-9-]{10,}"),
    re.compile(r"hooks\.slack\.com/services/[A-Za-z0-9/_-]+"),
    re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{5,}"),
    re.compile(r"(?i)\b(?:bearer|basic)\s+[A-Za-z0-9._~+/=-]{12,}"),
    # a long run of mixed capitals, small letters and digits: almost always a key
    re.compile(r"(?<![A-Za-z0-9/_.-])(?=[A-Za-z0-9]*\d)(?=[A-Za-z0-9]*[a-z])(?=[A-Za-z0-9]*[A-Z])[A-Za-z0-9]{24,}(?![A-Za-z0-9/_.-])"),
]
# exactly 40 characters of letters, digits, / and +: the shape of a cloud secret key
SECRET_SHAPES.append(re.compile(r"(?<![A-Za-z0-9/+_.-])(?=[A-Za-z0-9/+]*\d)(?=[A-Za-z0-9/+]*[a-z])(?=[A-Za-z0-9/+]*[A-Z])(?=[A-Za-z0-9/+]*[/+])[A-Za-z0-9/+]{40}(?![A-Za-z0-9/+_.=-])"))
# user:password@host in an address; the password may itself hold an @
URL_PASSWORD = re.compile(r"(://[^/\s:@]+:)[^\s/]+(@)")
# mysql -pSECRET and friends
COMMAND_PASSWORD = re.compile(r"(?i)(\b(?:mysql|mysqldump|mariadb|psql|redis-cli)\b[^\n|;&]*?\s(?:-p|--password=|-a\s+))(\S{4,})")
# NAME=value, "password: value", "the api key is value"
NAMED_SECRET = re.compile(
    r"(?i)\b([A-Z0-9_]*(?:password|passwd|pwd|passphrase|secret|token|api[ _-]?key|private[ _-]?key|access[ _-]?key|credentials?)[A-Z0-9_]*)"
    r"(\s*[=:]\s*|\s+(?:is|was)(?:\s*[:=])?\s+|\s+)"
    r"(\"[^\"]{4,}\"|'[^']{4,}'|\S{6,})"
)
# NAME_WITH_A_TELLING_WORD=value, the way .env files and shell exports are written
ENV_SECRET = re.compile(r"\b([A-Z][A-Z0-9_]*(?:PASS|PWD|SECRET|TOKEN|KEY|AUTH|CRED)[A-Z0-9_]*=)(\"[^\"]+\"|'[^']+'|\S+)")
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
ORDINARY_VALUES = {"development", "production", "localhost", "staging", "changeme", "example", "public", "private"}


def looks_secret(value: str) -> bool:
    """A plain word ("required", "budget") is not a secret; a word with digits, symbols or odd capitals is."""
    if value[0] in "\"'":
        return True
    core = value.strip(".,;:!?)(")
    if len(core) < 6:
        return False
    return bool(re.search(r"\d", core) or re.search(r"[!@#$%^&*+=~]", core) or re.search(r"[a-z][A-Z]", core))


def env_values(root: Path | None) -> list[str]:
    """Values in the project's own .env files: never kept, whatever they look like."""
    values = set()
    if not root:
        return []
    try:
        files = [p for p in root.glob(".env*") if p.is_file() and not re.search(r"\.(example|sample|template)$", p.name)]
    except OSError:
        return []
    for path in files:
        try:
            if path.stat().st_size > 200_000:
                continue
            lines = path.read_text(encoding="utf-8", errors="ignore").splitlines()
        except OSError:
            continue
        for line in lines:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            value = line.split("=", 1)[1].strip().strip("'\"")
            if len(value) >= 6 and not value.isdigit() and value.lower() not in ORDINARY_VALUES | {"true", "false"}:
                values.add(value)
    return sorted(values, key=len, reverse=True)


def scrub(text: str, root: Path | None = None) -> tuple[str, bool]:
    """Return the text with secrets and email addresses cut out, and whether anything was cut."""
    before = text
    for value in env_values(root):
        text = text.replace(value, "[secret removed]")
    for shape in SECRET_SHAPES:
        text = shape.sub("[secret removed]", text)
    text = URL_PASSWORD.sub(r"\1[secret removed]\2", text)
    text = COMMAND_PASSWORD.sub(r"\1[secret removed]", text)

    def named(match: re.Match) -> str:
        name, joiner, value = match.group(1), match.group(2), match.group(3)
        env_style = "=" in joiner and name.upper() == name and "_" in name
        if "[secret removed]" in value or not (env_style or looks_secret(value)):
            return match.group(0)
        return f"{name}{joiner}[secret removed]"

    text = ENV_SECRET.sub(lambda m: m.group(0) if "[secret removed]" in m.group(2) else m.group(1) + "[secret removed]", text)
    text = NAMED_SECRET.sub(named, text)
    text = EMAIL.sub("[email removed]", text)
    return text, text != before


# ---------------------------------------------------------------- small helpers

def one_line(text: str) -> str:
    return " ".join((text or "").split())


def fold(text: str) -> str:
    return text.lower() if FOLD_CASE else text


def words_of(text: str) -> list[str]:
    return re.findall(r"[^\W_]+", text.lower())


def slug(text: str) -> str:
    words = [w for w in words_of(text) if w not in NAME_SKIP]
    return "-".join(words[:7])[:60].strip("-") or "note"


def key_words(text: str) -> set[str]:
    return {w for w in words_of(text) if len(w) >= 3 and w not in STOP_WORDS}


def parse_date(text: str) -> dt.date | None:
    text = one_line(text)
    for fmt in (DATE_FORMAT, "%d %B %Y", "%Y-%m-%d"):
        try:
            return dt.datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    return None


def show_date(day: dt.date) -> str:
    return f"{day.day} {day.strftime('%b %Y')}"


# ---------------------------------------------------------------- where the notes live

class NoProject(Exception):
    pass


def find_root(start: Path) -> Path:
    """The project a folder belongs to: the nearest folder upwards that has notes or is a git repo."""
    start = start.resolve()
    for folder in (start, *start.parents):
        claude = folder / ".claude"
        if (claude / "kept").is_dir() or (claude / "rules" / "kept").is_dir() or (folder / ".git").exists():
            return folder
    return start


def project_root(explicit: str | None = None) -> Path:
    if explicit:
        folder = Path(explicit).expanduser()
        if not folder.is_dir():
            raise NoProject(f"There is no folder '{explicit}'. Nothing was written.")
        return folder.resolve()
    env = os.environ.get("CLAUDE_PROJECT_DIR")
    if env and Path(env).is_dir():
        return Path(env).resolve()
    return find_root(Path.cwd())


def store(root: Path) -> Path:
    """The plugin's own folder: settings, notes for a moment, notes that ended."""
    return root / ".claude" / "kept"


def rules_folder(root: Path) -> Path:
    """Where Claude Code itself reads rule files from."""
    return root / ".claude" / "rules" / "kept"


def home(root: Path, note: dict) -> Path:
    """The folder a note belongs in, by what it is now."""
    if note.get("status") != "active":
        return store(root) / "ended"
    # A rule for a moment stays quiet until the moment comes – unless it stops a command:
    # a rule that can stop you must be known from the start.
    if phrases(note) and not places(note) and not note.get("watch_command"):
        return store(root) / "moments"
    return rules_folder(root)


def folders(root: Path) -> list[Path]:
    return [rules_folder(root), store(root) / "moments", store(root) / "ended", store(root)]


def name_style(root: Path) -> str:
    """How this project writes who said something. First name unless the project chose otherwise."""
    try:
        style = json.loads((store(root) / "config.json").read_text(encoding="utf-8")).get("names")
    except (OSError, ValueError, AttributeError):
        style = None
    return style if style in NAME_STYLES else "first"


def styled_name(who: str, style: str) -> str:
    who = one_line(who)
    if style == "none" or not who:
        return ""
    if style == "full":
        return who
    people = [p.split()[0] for p in re.split(r"\s*(?:,|&|\band\b)\s*", who) if p.split()]
    return " and ".join(dict.fromkeys(people))


def git_name(root: Path) -> str:
    try:
        out = subprocess.run(["git", "-C", str(root), "config", "user.name"], capture_output=True, text=True, timeout=5)
        return one_line(out.stdout) if out.returncode == 0 else ""
    except (OSError, subprocess.SubprocessError):
        return ""


# ---------------------------------------------------------------- reading and writing notes

def read_note(path: Path) -> dict | None:
    """One note, or None when the file is not a readable note (a damaged file never stops the rest)."""
    try:
        raw = path.read_text(encoding="utf-8")
    except (OSError, ValueError):
        return None
    note = {field: "" for field in FIELDS + ("text", "why")}
    record = RECORD.search(raw)
    if record:
        try:
            data = json.loads(record.group(1))
        except ValueError:
            return None
        if not isinstance(data, dict):
            return None
        for field in note:
            value = str(data.get(field) or "")
            note[field] = value.strip() if field == "watch_command" else one_line(value)
    elif raw.startswith("---\n"):  # a note written before 6 Dec 2026: fields at the top, text below
        head, _, body = raw[4:].partition("\n---\n")
        for line in head.splitlines():
            name, sep, value = line.partition(":")
            if sep and name.strip() in note:
                note[name.strip()] = value.strip()
        text, _, why = body.strip().partition("\n\nWhy: ")
        note["text"], note["why"] = one_line(text), one_line(why)
    else:
        return None
    note["path"] = path
    if not note["id"] or not note["text"]:
        return None
    if note["kind"] not in KINDS:
        note["kind"] = "rule"
    if note["status"] != "ended":
        note["status"] = "active"
    return note


def native_paths(note: dict) -> list[str]:
    """A note's places, written the way Claude Code's rule files want them (`paths:`)."""
    found = []
    for place in places(note):
        place = re.sub(r"^(\./)+", "", place.strip()).lstrip("/")
        wild = bool(re.search(r"[*?]", place))
        place = place.replace("[", "\\[")  # a folder like app/[id] is meant as written, not as a pattern
        if wild and "/" not in place:
            found.append("**/" + place)  # *.sql: that kind of file, in any folder
        elif wild:
            found.append(place)
        else:
            found += [place.rstrip("/"), place.rstrip("/") + "/**"]  # the file itself, or all of the folder
    return list(dict.fromkeys(found))


def loads_by_itself(note: dict) -> bool:
    """True when it is safe to count on Claude Code bringing this place rule in when a file there is read.

    Only for plainly written places (a folder, a file, folder/**). For anything fancier the plugin's own
    reading of the place and Claude Code's may differ, so the plugin shows the note itself.
    """
    return bool(places(note)) and all(
        not re.search(r"[*?\[\]{}]", re.sub(r"/\*\*$", "", p)) and p == p.lower() for p in places(note))


def came_from(note: dict) -> str:
    """Where a note came from, in one line: who, when, how, and their own words when they were kept."""
    who = f"{note['said_by']}, " if note.get("said_by") else ""
    source = note.get("source") or SOURCES.get(note.get("kind", ""), DEFAULT_SOURCE)
    line = f"{who}{note.get('said_on', '')} – {source}".strip(" –")
    said = note.get("said", "")
    return line + (f' – in their words: "{said}"' if said else "")


def enforced(note: dict) -> str:
    parts = []
    if note.get("no_edit"):
        parts.append("changes to files in this place are stopped")
    if note.get("watch_command"):
        parts.append(f"shell commands matching `{note['watch_command']}` are stopped")
    return " and ".join(parts)


def render(note: dict) -> str:
    """The note as a file: plain words first, then the one hidden line the plugin reads."""
    lines = []
    paths = native_paths(note) if note.get("status") == "active" else []
    if paths:
        lines += ["---", "paths:"] + [f"  - {json.dumps(p)}" for p in paths] + ["---"]
    lines += [f"# {HEADINGS.get(note.get('kind', ''), 'Rule')}", "", one_line(note["text"]), ""]
    until = " / ".join(x for x in (note.get("ends_on"), note.get("ends_when")) if x)
    if until:
        lines.append(f"- Until: {until} (after that it no longer applies)")
    if note.get("why"):
        lines.append(f"- Why: {one_line(note['why'])}")
    where = "everywhere in this project" if not places(note) else "only in " + ", ".join(places(note))
    if phrases(note):
        where += " – when it is about: " + ", ".join(phrases(note))
    lines.append(f"- Applies: {where}")
    lines.append(f"- Came from: {came_from(note)}")
    if enforced(note):
        lines.append(f"- Enforced by the never-say-it-twice plugin: {enforced(note)}")
    if note.get("replaces"):
        lines.append(f"- Replaces the earlier note: {note['replaces']}")
    if note.get("status") == "ended":
        lines.append(f"- Ended {note.get('ended_on', '')}: {note.get('ended_because', '')}".rstrip(": "))
    record = {field: (str(note[field]).strip() if field == "watch_command" else one_line(str(note[field])))
              for field in FIELDS + ("text", "why") if note.get(field)}
    hidden = json.dumps(record, ensure_ascii=False).replace("<", "\\u003c").replace(">", "\\u003e")
    return "\n".join(lines) + f"\n\n<!-- kept {hidden} -->\n"


def save_note(root: Path, note: dict) -> Path:
    """Write a change to an existing note in one step, so a half-written file is never left behind.

    The note is written where it belongs now (a note that ended leaves Claude Code's rules folder),
    and only then is the file in its old place removed.
    """
    folder = home(root, note)
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{note['id']}.md"
    handle, temp = tempfile.mkstemp(dir=str(folder), prefix=".saving-", suffix=".tmp")
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as out:
            out.write(render(note))
        os.replace(temp, path)
    except OSError:
        try:
            os.unlink(temp)
        except OSError:
            pass
        raise
    # Any other file that holds this note (its old place, or a stray copy) goes, or the change did not happen.
    others = [p for p in note_files(root) if p != path and (read_note(p) or {}).get("id") == note["id"]]
    try:
        for other in others:
            other.unlink()
    except OSError:
        if path != note.get("path"):
            try:
                path.unlink()
            except OSError:
                pass
        raise
    note["path"] = path
    return path


def create_note(root: Path, note: dict) -> Path:
    """Write a new note under a name nobody else has, also when two are saved at the same moment."""
    folder = home(root, note)
    folder.mkdir(parents=True, exist_ok=True)
    base = slug(note["text"])
    for number in range(1, 1000):
        note["id"] = base if number == 1 else f"{base}-{number}"
        if any((other / f"{note['id']}.md").exists() for other in folders(root) if other != folder):
            continue
        path = folder / f"{note['id']}.md"
        try:
            with open(path, "x", encoding="utf-8") as out:
                out.write(render(note))
            note["path"] = path
            return path
        except FileExistsError:
            continue
    raise OSError("could not find a free name for the note")


INDEX = "_places.md"
INDEX_HEAD = (
    "# Rules for single places\n\n"
    "Some rules of this project apply in one place only. Claude Code loads such a rule when a file there is "
    "opened with the Read tool. Before working in one of these places in any other way (a shell command, a new "
    "file), read its rule file first:\n\n"
)


def write_index(root: Path) -> None:
    """One short, always-loaded list of the places that have rules of their own.

    Claude Code brings a place rule in only when a file there is read with its Read tool. Work done
    through the shell would miss the rule; this list makes sure Claude knows it exists, plugin or not.
    """
    path = rules_folder(root) / INDEX
    try:
        local = [n for n in active_notes(root) if places(n) and home(root, n) == rules_folder(root)]
        if not local:
            if path.exists():
                path.unlink()
            return
        lines = [f"- `{', '.join(places(n))}` → `.claude/rules/kept/{n['id']}.md`" for n in local]
        text = INDEX_HEAD + "\n".join(lines) + "\n"
        if not path.exists() or path.read_text(encoding="utf-8") != text:
            path.write_text(text, encoding="utf-8")
    except (OSError, ValueError):
        pass  # the list is a help, never a reason to fail keeping a note


def note_files(root: Path) -> list[Path]:
    found = []
    for folder in folders(root):
        try:
            found += sorted(p for p in folder.glob("*.md") if p.is_file() and p.name != INDEX) if folder.is_dir() else []
        except OSError:
            continue
    return found


def all_notes(root: Path) -> list[dict]:
    """Every readable note, each id once (a note caught half-way between two folders counts where it applies)."""
    notes = {}
    for path in note_files(root):
        note = read_note(path)
        # The same id twice means a move was cut short: the copy that says "ended" is the later one.
        if note and (note["id"] not in notes or note["status"] == "ended"):
            notes[note["id"]] = note
    return sorted(notes.values(), key=lambda n: n["id"])


def unreadable(root: Path) -> list[str]:
    """Files in the notes folders that could not be read as a note."""
    found = []
    for path in note_files(root):
        if read_note(path) is not None:
            continue
        try:
            raw = path.read_text(encoding="utf-8")
        except (OSError, ValueError):
            raw = "<!-- kept"  # cannot be read at all: worth a word
        ours = "<!-- kept" in raw or (raw.startswith("---\n") and re.search(r"^id:", raw.partition("\n---\n")[0], flags=re.M))
        if ours:  # a rule file a person wrote here themselves is theirs, not a damaged note
            found.append(path.relative_to(root).as_posix())
    return found


def settle(root: Path) -> None:
    """Put every note in the folder it belongs in (notes kept before 6 Dec 2026 lived in one folder)."""
    moved = False
    for path in note_files(root):
        note = read_note(path)
        if note and path.parent != home(root, note):
            twin = home(root, note) / path.name
            if twin.exists():
                continue
            try:
                save_note(root, note)
                moved = True
            except OSError:
                pass
    if moved:
        write_index(root)


def active_notes(root: Path) -> list[dict]:
    return [n for n in all_notes(root) if n["status"] == "active"]


def is_due(note: dict, today: dt.date | None = None) -> bool:
    day = parse_date(note.get("ends_on", ""))
    return bool(day and day < (today or dt.date.today()))


def tag_it_waited_for(note: dict, tags: list[str]) -> str:
    """The git tag a note was waiting for, when its 'until' names a tag that now exists ('' otherwise).

    "Until v2.0.0 is tagged" and a tag v2.0.0: nothing to judge, the wait is over.
    """
    until = note.get("ends_when", "")
    if not until:
        return ""
    for tag in tags:
        bare = tag.lstrip("vV")
        names = [tag] + ([bare] if re.search(r"\d", bare) and len(bare) >= 3 else [])
        if any(re.search(r"(?<![\w.-])v?" + re.escape(name) + r"(?![\w-]|\.\d)", until, flags=re.I) for name in names):
            return tag
    return ""


def allow_is_open(note: dict, now: dt.datetime | None = None) -> bool:
    """A one-time permission counts only for a short while after the person gave it."""
    try:
        given = dt.datetime.fromisoformat(note.get("allow_once", ""))
    except ValueError:
        return False
    age = (now or dt.datetime.now()) - given
    return dt.timedelta(0) <= age <= dt.timedelta(minutes=ALLOW_ONCE_MINUTES)


# ---------------------------------------------------------------- places and moments

def places(note: dict) -> list[str]:
    value = note.get("applies_to", "").strip()
    if not value or value == "everywhere":
        return []
    found = []
    for piece in re.split(r",(?![^{}]*\})", value):  # a comma inside {ts,tsx} does not separate two places
        found += unbraced(piece.strip())
    return [p for p in dict.fromkeys(found) if p]


def unbraced(place: str) -> list[str]:
    """src/*.{ts,tsx} written out as src/*.ts and src/*.tsx."""
    found = re.search(r"\{([^{}]*)\}", place)
    if not found:
        return [place]
    out = []
    for choice in found.group(1).split(","):
        out += unbraced(place[:found.start()] + choice.strip() + place[found.end():])
    return out


def phrases(note: dict) -> list[str]:
    """The moments a note is for: words that, when they come up, bring the note up."""
    return [p.strip().lower() for p in re.split(r"[,|]", note.get("applies_when", "")) if p.strip()]


def is_scoped(note: dict) -> bool:
    return bool(places(note) or phrases(note))


def anchor(place: str) -> str:
    """The fixed folder or file a place starts from: 'src/pages/pricing/**' -> 'src/pages/pricing'.

    Square brackets are kept as written (folders like app/[id] exist); only * and ? are wildcards here.
    """
    plain = re.sub(r"/\*+$", "", place.strip()).rstrip("/")
    if not re.search(r"[*?]", plain):
        return plain
    head = re.split(r"[*?]", plain, maxsplit=1)[0]
    return head.rsplit("/", 1)[0] if "/" in head else ""


def relative(root: Path, path: str, base: str = "") -> str | None:
    """A path as written, turned into a path relative to the project (None when it is outside)."""
    if not path:
        return None
    path = os.path.expanduser(path)
    full = Path(path) if os.path.isabs(path) else root / base / path
    try:
        rel = os.path.relpath(os.path.realpath(full), os.path.realpath(root)).replace(os.sep, "/")
    except ValueError:
        return None
    return None if rel.startswith("..") else rel


def covers(note: dict, rel: str | None) -> bool:
    """Does this note's place cover this file (path relative to the project)?"""
    if not rel or rel.startswith(".."):
        return False
    rel = fold(rel)
    for place in places(note):
        place = fold(place)
        plain = re.sub(r"/\*+$", "", place).rstrip("/")
        if plain and (rel == plain or rel.startswith(plain + "/")):
            return True
        if fnmatch.fnmatchcase(rel, place) or fnmatch.fnmatchcase(rel, plain + "/*"):
            return True
        if "/" not in place and fnmatch.fnmatchcase(rel.rsplit("/", 1)[-1], place):
            return True
    return False


def holds(note: dict, rel: str | None) -> bool:
    """Is the note's place inside this folder? (Removing a folder removes what is in it.)"""
    if rel is None:
        return False
    rel = fold(rel)
    for place in places(note):
        start = fold(anchor(place))
        if start and (rel == "." or start.startswith(rel + "/")):
            return True
    return False


def as_piece(text: str) -> str:
    """A pattern that finds this text only as a whole word or whole path piece."""
    return r"(?<![\w.-])" + re.escape(text) + r"(?![\w-])"


def mentioned_in(note: dict, text: str) -> bool:
    """Does free text (a message, a shell command) talk about this note's place or moment?"""
    low = text.lower()
    if any(re.search(r"(?<![\w.-])" + re.escape(p) + r"(?:s|es|ing|ed)?(?![\w-])", low) for p in phrases(note)):
        return True
    for place in places(note):
        start = anchor(place).lower()
        if len(start) >= 3 and re.search(as_piece(start), low):
            return True
        words = [w for w in re.split(r"[/._\[\]-]+", start) if len(w) >= 4 and w not in COMMON_FOLDERS]
        if any(re.search(rf"\b{re.escape(w)}\b", low) for w in words):
            return True
    return False


def places_touch(first: dict, second: dict) -> bool:
    """Could two notes apply to the same file? Everywhere touches everything."""
    a, b = places(first), places(second)
    if not a or not b:
        return True
    for one in a:
        for other in b:
            x, y = fold(anchor(one)), fold(anchor(other))
            if not x or not y or x == y or x.startswith(y + "/") or y.startswith(x + "/"):
                return True
    return False


def place_exists(root: Path, place: str) -> bool:
    start = anchor(place)
    if not start:
        return True  # a pattern like *.sql: no single spot to look in
    if (root / start).exists():
        return True
    return bool(globbing.glob(str(root / globbing.escape(start))) or globbing.glob(str(root / place), recursive=True))


# ---------------------------------------------------------------- things that are gone

BACKTICKED = re.compile(r"`([^`\n]+)`")
PATH_LIKE = re.compile(r"(?<![\w@:/.-])(?:\.{1,2}/)?[\w.\[\]-]+(?:/[\w.\[\]-]+)+/?(?![\w/])")
RUN_SCRIPT = re.compile(r"\b(?:npm|pnpm|yarn|bun) run ([\w:.-]+)")
MAKE_TARGET = re.compile(r"^\s*make ([a-z][\w.-]*)")
FILE_ENDING = re.compile(r"\.[A-Za-z][A-Za-z0-9]{0,4}$")


def missing_things(root: Path, text: str) -> list[str]:
    """Files, folders and scripts a line of instructions names that are not there (any more).

    Careful on purpose: a word with a slash counts as a path only when its first folder exists in
    the project, or when it is written in backticks and ends like a file name.
    """
    missing = []
    quoted = BACKTICKED.findall(text)
    for token in PATH_LIKE.findall(text):
        clean = token.strip("/").rstrip(".")
        if clean.startswith(("http", "node_modules", "~")):
            continue
        first, last = clean.split("/")[0], clean.split("/")[-1]
        if re.match(r"^v?\d+(\.\d+)*$", last):
            continue  # release/1.2, api/v2: a version, not a file
        in_backticks = any(clean in q for q in quoted)
        if not (root / first).exists() and not (in_backticks and FILE_ENDING.search(last)):
            continue
        if not (root / clean).exists():
            missing.append(clean)
    scripts = None
    try:
        scripts = json.loads((root / "package.json").read_text(encoding="utf-8")).get("scripts", {})
    except (OSError, ValueError, AttributeError):
        pass
    if scripts is not None:
        missing += [f"the script '{name}'" for name in RUN_SCRIPT.findall(text) if name not in scripts]
    try:
        makefile = (root / "Makefile").read_text(encoding="utf-8")
        targets = set(re.findall(r"^([\w.-]+)\s*:", makefile, flags=re.M))
        for command in quoted:  # only `make x` written as a command, never the word "make" in a sentence
            found = MAKE_TARGET.match(command)
            if found and found.group(1) not in targets:
                missing.append(f"the make target '{found.group(1)}'")
    except (OSError, ValueError):
        pass
    return list(dict.fromkeys(missing))


def stale_reasons(root: Path, note: dict) -> list[str]:
    gone = [f"its place '{p}'" for p in places(note) if not place_exists(root, p)]
    return gone + missing_things(root, note["text"])


def instruction_files(root: Path) -> list[Path]:
    files = [root / "CLAUDE.md", root / ".claude" / "CLAUDE.md", root / "CLAUDE.local.md"]
    rules = root / ".claude" / "rules"
    try:
        if rules.is_dir():  # the kept notes are compared as notes, not as instruction lines
            files += sorted(p for p in rules.rglob("*.md") if rules_folder(root) not in p.parents)
        return [f for f in files if f.is_file()]
    except OSError:
        return []


def instruction_lines(root: Path) -> list[tuple[str, int, str]]:
    """Every non-empty line of the project's instruction files: (file, line number, text)."""
    found = []
    for path in instruction_files(root):
        try:
            lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError:
            continue
        name = path.relative_to(root).as_posix()
        found += [(name, number, line) for number, line in enumerate(lines, 1) if line.strip()]
    return found


# ---------------------------------------------------------------- saying what a note is

def describe(note: dict, short: bool = False) -> str:
    """One plain line about a note: what, where, who, when, why, until when."""
    label = LABELS.get(note.get("kind", ""), "Note")
    where = "everywhere" if not places(note) else "only in " + ", ".join(places(note))
    if short:
        return f"[{note['id']}] {label}: {note['text']}" + ("" if not places(note) else f" – {where}")
    parts = [f"{label}: {note['text']}", f"where: {where}"]
    if phrases(note):
        parts.append("comes up with: " + ", ".join(phrases(note)))
    if note["said_by"] or note["said_on"]:
        by = f" by {note['said_by']}" if note["said_by"] else ""
        on = f" on {note['said_on']}" if note["said_on"] else ""
        parts.append(f"said{by}{on}")
    if note.get("said"):
        parts.append('their words: "' + note["said"] + '"')
    if note["why"]:
        parts.append(f"why: {note['why']}")
    if note["ends_on"]:
        parts.append(f"until {note['ends_on']}")
    if note["ends_when"]:
        parts.append(f"until: {note['ends_when']}")
    if enforced(note):
        parts.append(f"enforced: {enforced(note)}")
    if note["status"] == "ended":
        parts.append(f"ended {note['ended_on']}: {note['ended_because']}".rstrip(": "))
    return f"[{note['id']}] " + " – ".join(parts)


def related(root: Path, new: dict, notes: list[dict]) -> list[str]:
    """Earlier notes and instruction lines about the same subject, for Claude to compare.

    Code does not judge whether two sentences contradict each other; it makes sure the candidates are seen.
    """
    words = key_words(new["text"])
    ranked = []
    for old in notes:
        if old["id"] == new.get("id") or not places_touch(new, old):
            continue
        shared = len(words & key_words(old["text"]))
        same_place = bool(places(new)) and places(new) == places(old)
        if shared or same_place or not words:
            ranked.append((shared + (1 if same_place else 0), describe(old)))
    ranked.sort(key=lambda pair: -pair[0])
    lines = [text for _, text in ranked[:6]]
    hits = []
    for name, number, line in instruction_lines(root):
        shared = len(words & key_words(line))
        if shared >= 2 or (shared == 1 and len(words) <= 3):
            hits.append((shared, f"{name} line {number}: {one_line(line)[:160]}  << if what you just kept replaces "
                                 f"this line: rewrite the line in {name} to say the new rule, and end the note you "
                                 "just kept (reason: \"written in " + name + "\"), so the rule exists once, where it "
                                 "already lived"))
    hits.sort(key=lambda pair: -pair[0])
    return lines + [text for _, text in hits[:4]]


# ---------------------------------------------------------------- patterns for blocks

RISKY_PATTERN = re.compile(r"\((?:[^()\\]|\\.)*(?:[+*|]|\{\d+,)(?:[^()\\]|\\.)*\)\s*(?:[+*]|\{\d+,)")


TRIAL_TEXTS = ["a" * 3000 + "!", "a " * 1500, "ab" * 1500 + "!", "word_1 " * 400, "x" * 60 + " " + "a" * 60 + "!"]
MATCHER = (
    "import json,re,sys\n"
    "job=json.load(sys.stdin)\n"
    "print(json.dumps([i for i,p in enumerate(job['patterns']) if any(re.search(p,t) for t in job['texts'])]))\n"
)


def timed_match(patterns: list[str], texts: list[str], seconds: float) -> list[int] | None:
    """Which patterns match any of the texts – run in a separate process that is stopped when it takes too long.

    A pattern match cannot be interrupted from inside Python, so a pattern that never ends would hang the hook.
    Returns None when the time ran out.
    """
    try:
        done = subprocess.run(
            [sys.executable, "-B", "-S", "-c", MATCHER], input=json.dumps({"patterns": patterns, "texts": texts}),
            capture_output=True, text=True, timeout=seconds,
        )
        return json.loads(done.stdout) if done.returncode == 0 else []
    except subprocess.TimeoutExpired:
        return None
    except (OSError, ValueError):
        return []


# Any group that is repeated a number of times or without end. Plain "(...)?": fine.
REPEATED_GROUP = re.compile(r"\)\s*(?:[+*]|\{\d+(?:,\d*)?\})")


def pattern_problem(pattern: str, trial: bool = False) -> str:
    """Why a block pattern is refused, or '' when it is fine. With trial, also time it on awkward text."""
    if len(pattern) > 200:
        return "it is longer than 200 characters"
    try:
        re.compile(pattern)
    except re.error as error:
        return f"it is not a valid pattern ({error})"
    if RISKY_PATTERN.search(pattern) or REPEATED_GROUP.search(pattern):
        return "it repeats a group in brackets, which can make every command hang (write the words out instead)"
    if trial and timed_match([pattern], TRIAL_TEXTS, 1.5) is None:
        return "it took too long on a trial text, so it could make every command hang"
    return ""


# ---------------------------------------------------------------- commands

def find_active(root: Path, note_id: str) -> dict | None:
    for note in active_notes(root):
        if note["id"] == note_id:
            return note
    print(f"No active note with the id '{note_id}'. `list` shows the ids.")
    return None


def _shown(pairs: list) -> str:
    return ", ".join(w for w, _ in pairs)


def cmd_add(args) -> int:
    root = project_root(args.project)

    def clean(value: str) -> tuple[str, bool]:
        return scrub(one_line(value), root)

    (text, cut1), (why, cut2), (ends_when, cut3) = clean(args.text), clean(args.why), clean(args.ends_when)
    (said, cut5), (source, cut6) = clean(args.said.strip().strip('"“”')), clean(args.source)
    cleaned_where = [clean(w) for w in (args.where or [])]
    cleaned_when = [clean(w) for w in (args.when or [])]
    watch, cut4 = scrub(args.watch_command.strip(), root)
    was_cut = any([cut1, cut2, cut3, cut4, cut5, cut6] + [c for _, c in cleaned_where + cleaned_when])
    where = []
    for w, _ in cleaned_where:
        w = re.sub(r",(?![^{}]*\})", " ", w)  # a comma separates places, except inside {ts,tsx}
        if not w or w == "everywhere":
            continue
        if os.path.isabs(os.path.expanduser(w)) and not re.search(r"[*?{]", w):
            w = relative(root, w) or ""
        w = re.sub(r"^(\./)+", "", w)
        if w in ("", ".", "/", "~") or w.startswith(("/", "~")) or ".." in w.split("/"):
            print(f"Nothing kept: '{_shown(cleaned_where)}' is not a place inside this project. Name a folder or "
                  "file in it, or leave --where out when it applies everywhere.")
            return 2
        where.append(w)
    when = [w.lower().replace(",", " ") for w, _ in cleaned_when if w]

    if any("\n" in w or "\r" in w for w in (args.where or []) + (args.when or [])):
        print("Nothing kept: --where and --when must each be one line.")
        return 2
    if not text:
        print("Nothing kept: the text is empty.")
        return 2
    long_moments = [w for w in re.split(r"[,|]", ",".join(when)) if len(w.split()) > 4]
    if long_moments:
        print(f"Nothing kept: --when \"{long_moments[0].strip()}\" is too long to ever come up as written. Give each "
              "moment as its own short --when of one to three words (--when \"git commit\" --when \"deploy\"), "
              "or leave --when out when this should always be known.")
        return 2
    if not why and args.kind != "lesson":
        print("Nothing kept: say why. Ask the person if the reason was not given, or pass --why \"not said\".")
        return 2
    ends_on = ""
    if args.ends_on:
        day = parse_date(args.ends_on)
        if not day:
            print(f"Nothing kept: could not read the date '{args.ends_on}'. Write it like 9 Dec 2026.")
            return 2
        if day < dt.date.today():
            print(f"Nothing kept: {show_date(day)} has already passed, so this would never apply. Ask the person which date they meant.")
            return 2
        ends_on = show_date(day)
    if args.no_edit and not where:
        print("Nothing kept: --no-edit needs --where, the place that must not be changed.")
        return 2
    if watch:
        problem = pattern_problem(watch, trial=True)
        if problem:
            print(f"Nothing kept: the --watch-command pattern was refused because {problem}. Write a simpler one.")
            return 2

    who = args.who or ("" if args.kind == "lesson" else git_name(root))
    who = scrub(styled_name(who, name_style(root)), root)[0]
    note = {
        "id": "", "kind": args.kind, "status": "active", "said_by": who,
        "said_on": show_date(dt.date.today()), "applies_to": ", ".join(where) or "everywhere",
        "applies_when": ", ".join(when), "ends_on": ends_on, "ends_when": ends_when, "replaces": "",
        "watch_command": watch, "no_edit": "yes" if args.no_edit else "", "text": text, "why": why,
        "said": said[:300], "source": source[:120],
    }

    existing = active_notes(root)
    replaced = None
    if args.replaces:
        replaced = next((n for n in existing if n["id"] == args.replaces), None)
        if not replaced:
            print(f"Nothing kept: there is no active note with the id '{args.replaces}'.")
            return 2
    else:
        for old in existing:
            if old["text"].lower() == text.lower() and old["applies_to"] == note["applies_to"]:
                print(f"Already kept, nothing added: {describe(old)}")
                return 0

    if replaced:
        note["replaces"] = replaced["id"]
    create_note(root, note)
    if replaced:
        replaced.update(status="ended", ended_on=note["said_on"], ended_because=f"replaced by {note['id']}")
        save_note(root, replaced)

    print("Kept: " + describe(note))
    if replaced:
        print(f"Ended the note it replaces: [{replaced['id']}] {replaced['text']}")
    if was_cut:
        print("A secret or an email address was cut out before saving; the note holds [secret removed] instead.")
    earlier = related(root, note, [n for n in existing if n is not replaced])
    if earlier:
        print("\nWritten earlier about the same subject – compare them with what you just kept:")
        for line in earlier:
            print("  " + line)
        print(
            "If one of them says the OPPOSITE: tell the person in one line what was agreed before. When they have "
            "clearly changed their mind, end the old note (`end <id> --reason \"replaced by " + note["id"] + "\"`) "
            "or replace that line in the instruction file; when it is not clear which one holds, ask them. "
            "Do not end this turn with two notes that disagree. If none says the opposite, do not mention them."
        )
    place = "everywhere" if not where else "only in " + ", ".join(where)
    reason = "" if not why or why.lower() == "not said" else f" – because {why}"
    print(
        "\nNow say this one line to the person, as it is, and nothing more about the note:\n"
        f"Kept: {text} – {place}{reason}." + (f" (Replaces: {replaced['text']})" if replaced else "")
    )
    return 0


def cmd_block(args) -> int:
    root = project_root(args.project)
    note = find_active(root, args.id)
    if not note:
        return 2
    if not args.command and not args.no_edit:
        print("Say what to stop: --command REGEX (a shell command) and/or --no-edit (changes in the note's place).")
        return 2
    if args.command:
        pattern = scrub(args.command.strip(), root)[0]
        problem = pattern_problem(pattern, trial=True)
        if problem:
            print(f"Nothing changed: the pattern was refused because {problem}. Write a simpler one.")
            return 2
        before = note.get("watch_command", "")
        note["watch_command"] = pattern
    if args.no_edit:
        if not places(note):
            print("This note applies everywhere, so --no-edit would stop every change. Use --command instead.")
            return 2
        note["no_edit"] = "yes"
    save_note(root, note)
    print("From now on the action is stopped, not just reminded: " + describe(note))
    if args.command and before and before != note["watch_command"]:
        print(
            f"This CHANGED what is stopped: before `{before}`, now `{note['watch_command']}`. Tell the person "
            "exactly what is stopped now that was not before. If they did not ask for it to be wider, put the "
            "old pattern back."
        )
    print(
        "A block stops exactly what the person said, never more. Tell them in ONE short line what is now "
        "stopped, and that ending the note lifts it."
    )
    return 0


def cmd_allow_once(args) -> int:
    root = project_root(args.project)
    note = find_active(root, args.id)
    if not note:
        return 2
    note["allow_once"] = dt.datetime.now().isoformat(timespec="seconds")
    save_note(root, note)
    print(
        f"The next action this note would stop goes through, once, within {ALLOW_ONCE_MINUTES} minutes: "
        f"[{note['id']}] {note['text']}"
    )
    return 0


def cmd_end(args) -> int:
    root = project_root(args.project)
    note = find_active(root, args.id)
    if not note:
        return 2
    reason = scrub(one_line(args.reason), root)[0]
    note.update(status="ended", ended_on=show_date(dt.date.today()), ended_because=reason, allow_once="")
    save_note(root, note)
    print(f"Ended: [{note['id']}] {note['text']} – {reason}")
    return 0


def cmd_names(args) -> int:
    root = project_root(args.project)
    if args.style:
        folder = store(root)
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "config.json").write_text(json.dumps({"names": args.style}, indent=2) + "\n", encoding="utf-8")
    meaning = {"first": "first name only", "full": "full name", "none": "no name"}[name_style(root)]
    print(f"Who said it is written in new notes as: {meaning}. Notes already kept are not changed.")
    return 0


def cmd_list(args) -> int:
    root = project_root(args.project)
    notes = all_notes(root) if args.all else active_notes(root)
    damaged = unreadable(root)
    if not notes and not damaged:
        print("Nothing is kept for this project yet.")
        return 0
    titles = [("rule", "Rules"), ("decision", "Decisions"), ("rejected", "Rejected – not to be proposed again"),
              ("lesson", "Learned from what went wrong")]
    for kind, title in titles:
        group = [n for n in notes if n["kind"] == kind and n["status"] == "active"]
        if group:
            print(f"{title}:")
            for note in group:
                flags = ["its end date has passed"] if is_due(note) else []
                flags += [f"{thing} is not there any more" for thing in stale_reasons(root, note)]
                print("  " + describe(note) + ("  << " + "; ".join(flags) if flags else ""))
    ended = [n for n in notes if n["status"] != "active"]
    if ended:
        print("No longer applies:")
        for note in ended:
            print("  " + describe(note))
    if damaged:
        print("Could not be read as notes (damaged or hand-edited?): " + ", ".join(damaged))
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="kept", description="Keep, list and end the project's notes.")
    parser.add_argument("--project", help="project folder (default: the project Claude is working in)")
    sub = parser.add_subparsers(dest="command", required=True)

    add = sub.add_parser("add", help="keep one thing")
    add.add_argument("--kind", choices=KINDS, default="rule")
    add.add_argument("--text", required=True, help="the rule, decision, rejected idea or lesson, in one sentence")
    add.add_argument("--why", default="", help="the reason behind it")
    add.add_argument("--said", default="", help="the person's own words, copied as they wrote them (one sentence)")
    add.add_argument("--source", default="", help="where it came from, if not this conversation (a review, a failed command, a ticket)")
    add.add_argument("--who", default="", help="who said it (default: the name git has for this project's user)")
    add.add_argument("--where", action="append", help="a folder or file pattern it applies to; leave out for everywhere")
    add.add_argument("--when", action="append", help="a moment it is for: words that bring it up, like 'git commit' or 'migration'")
    add.add_argument("--watch-command", default="", help="a pattern for a shell command this rule forbids; a match is stopped")
    add.add_argument("--no-edit", action="store_true", help="files in --where must not be changed; a change is stopped")
    add.add_argument("--ends-on", default="", help="a date it ends on, like 9 Dec 2026")
    add.add_argument("--ends-when", default="", help="what has to happen for it to end")
    add.add_argument("--replaces", default="", help="id of the earlier note this one replaces")
    add.add_argument("--keep-both", action="store_true", help=argparse.SUPPRESS)  # accepted, no longer needed
    add.set_defaults(run=cmd_add)

    end = sub.add_parser("end", help="mark a note as no longer applying")
    end.add_argument("id")
    end.add_argument("--reason", required=True)
    end.set_defaults(run=cmd_end)

    block = sub.add_parser("block", help="stop the action a note forbids, instead of reminding again")
    block.add_argument("id")
    block.add_argument("--command", default="", help="a pattern for the shell command to stop")
    block.add_argument("--no-edit", action="store_true", help="stop changes to files in the note's place")
    block.set_defaults(run=cmd_block)

    allow = sub.add_parser("allow-once", help="let the next stopped action through, once")
    allow.add_argument("id")
    allow.set_defaults(run=cmd_allow_once)

    listing = sub.add_parser("list", help="show what is kept")
    listing.add_argument("--all", action="store_true", help="also show what no longer applies")
    listing.set_defaults(run=cmd_list)

    names = sub.add_parser("names", help="how 'who said it' is written in this project")
    names.add_argument("style", nargs="?", choices=NAME_STYLES)
    names.set_defaults(run=cmd_names)

    args = parser.parse_args(argv)
    try:
        code = args.run(args)
        if args.command in ("add", "end", "block"):
            write_index(project_root(args.project))
        return code
    except NoProject as problem:
        print(problem)
        return 2
    except OSError as problem:
        print(f"Nothing was changed: the notes folder could not be written ({problem}). Tell the person.")
        return 2


if __name__ == "__main__":
    sys.exit(main())
