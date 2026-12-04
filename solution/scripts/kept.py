#!/usr/bin/env python3
"""kept: the note store of the plugin.

One small file per thing worth keeping, in <project>/.claude/kept/.
Plain Python, standard library only, no network, no model calls.

  kept.py add    --kind rule --text "..." --why "..." [--who NAME] [--where GLOB ...]
                 [--ends-on "9 Dec 2026"] [--ends-when "the redesign is merged"]
                 [--replaces ID] [--keep-both]
  kept.py list   [--all]
  kept.py end    ID --reason "..."
  kept.py names  [first|full|none]     how "who said it" is written in this project (default: first name)
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import sys
from pathlib import Path

KINDS = ("rule", "decision", "rejected", "lesson")
DATE_FORMAT = "%d %b %Y"
FIELDS = (
    "id", "kind", "status", "said_by", "said_on", "applies_to",
    "ends_on", "ends_when", "replaces", "ended_on", "ended_because",
)

# Anything that looks like a secret is cut out before a note is written.
SECRET_PATTERNS = [
    re.compile(r"sk-(?:ant-)?[A-Za-z0-9_-]{20,}"),
    re.compile(r"(?:ghp|gho|ghs|ghu|ghr)_[A-Za-z0-9]{30,}"),
    re.compile(r"github_pat_[A-Za-z0-9_]{30,}"),
    re.compile(r"npm_[A-Za-z0-9]{30,}"),
    re.compile(r"AKIA[0-9A-Z]{16}"),
    re.compile(r"xox[abprs]-[A-Za-z0-9-]{10,}"),
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----[\s\S]*?(?:-----END [A-Z ]*PRIVATE KEY-----|$)"),
    re.compile(r"(?<=://)[^/\s:@]+:[^/\s@]+(?=@)"),
    re.compile(r"[Bb]earer\s+[A-Za-z0-9._~+/-]{20,}"),
    re.compile(r"eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{5,}"),
    re.compile(
        r"(?i)\b([A-Z0-9_]*(?:password|passwd|secret|token|api[_-]?key|private[_-]?key)[A-Z0-9_]*)"
        r"(\s*[=:]\s*)(['\"]?)[^\s'\"]{6,}\3"
    ),
]
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")

STOP_WORDS = set(
    "a an the and or but if then of to in on at for from with without by is are be was were it this that "
    "these those we you i they he she do does did not no never always only use using used run runs "
    "should must can will may any all every each when until while as so than into out up".split()
)


def project_root(explicit: str | None = None) -> Path:
    return Path(explicit or os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd()).resolve()


def store(root: Path) -> Path:
    return root / ".claude" / "kept"


NAME_STYLES = ("first", "full", "none")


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
    return who if style == "full" else who.split()[0]


def scrub(text: str) -> tuple[str, bool]:
    """Return the text with secrets and emails cut out, and whether anything was cut."""
    cut = False
    for pattern in SECRET_PATTERNS:
        if pattern.groups >= 2:
            text, n = pattern.subn(lambda m: f"{m.group(1)}{m.group(2)}[secret removed]", text)
        else:
            text, n = pattern.subn("[secret removed]", text)
        cut = cut or n > 0
    text, n = EMAIL.subn("[email removed]", text)
    return text, cut or n > 0


def one_line(text: str) -> str:
    return " ".join((text or "").split())


def slug(text: str) -> str:
    words = [w for w in re.findall(r"[a-z0-9]+", text.lower()) if w not in STOP_WORDS]
    return "-".join(words[:6])[:60] or "note"


def key_words(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9]{3,}", text.lower()) if w not in STOP_WORDS}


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


def read_note(path: Path) -> dict | None:
    try:
        raw = path.read_text(encoding="utf-8")
    except OSError:
        return None
    if not raw.startswith("---\n"):
        return None
    head, _, body = raw[4:].partition("\n---\n")
    note = {field: "" for field in FIELDS}
    for line in head.splitlines():
        name, sep, value = line.partition(":")
        if sep and name.strip() in note:
            note[name.strip()] = value.strip()
    text, _, why = body.strip().partition("\n\nWhy: ")
    note["text"], note["why"], note["path"] = one_line(text), one_line(why), path
    return note if note["id"] else None


def write_note(root: Path, note: dict) -> Path:
    folder = store(root)
    folder.mkdir(parents=True, exist_ok=True)
    head = "\n".join(f"{field}: {note.get(field, '')}".rstrip() for field in FIELDS if note.get(field))
    body = note["text"] + (f"\n\nWhy: {note['why']}" if note.get("why") else "")
    path = folder / f"{note['id']}.md"
    path.write_text(f"---\n{head}\n---\n{body}\n", encoding="utf-8")
    return path


def all_notes(root: Path) -> list[dict]:
    folder = store(root)
    if not folder.is_dir():
        return []
    notes = [read_note(p) for p in sorted(folder.glob("*.md"))]
    return [n for n in notes if n]


def active_notes(root: Path) -> list[dict]:
    return [n for n in all_notes(root) if n["status"] == "active"]


def is_due(note: dict, today: dt.date | None = None) -> bool:
    day = parse_date(note.get("ends_on", ""))
    return bool(day and day < (today or dt.date.today()))


def places(note: dict) -> list[str]:
    value = note.get("applies_to", "").strip()
    if not value or value == "everywhere":
        return []
    return [p.strip() for p in value.split(",") if p.strip()]


def describe(note: dict) -> str:
    """One plain line about a note: what, where, who, when, why, until when."""
    label = {"rule": "Rule", "decision": "Decision", "rejected": "Rejected", "lesson": "Learned"}[note["kind"]]
    where = "everywhere" if not places(note) else "only in " + ", ".join(places(note))
    parts = [f"{label}: {note['text']}", f"where: {where}"]
    if note["said_by"] or note["said_on"]:
        by = f" by {note['said_by']}" if note["said_by"] else ""
        on = f" on {note['said_on']}" if note["said_on"] else ""
        parts.append(f"said{by}{on}")
    if note["why"]:
        parts.append(f"why: {note['why']}")
    if note["ends_on"]:
        parts.append(f"until {note['ends_on']}")
    if note["ends_when"]:
        parts.append(f"until: {note['ends_when']}")
    if note["status"] == "ended":
        parts.append(f"ended {note['ended_on']}: {note['ended_because']}".rstrip(": "))
    return f"[{note['id']}] " + " – ".join(parts)


def look_alikes(new: dict, notes: list[dict]) -> list[dict]:
    """Earlier notes that talk about the same thing in an overlapping place."""
    words = key_words(new["text"])
    found = []
    for old in notes:
        old_places, new_places = set(places(old)), set(places(new))
        if old_places and new_places and not (old_places & new_places):
            continue
        shared = words & key_words(old["text"])
        smaller = min(len(words), len(key_words(old["text"]))) or 1
        if len(shared) >= 2 and len(shared) / smaller >= 0.5:
            found.append(old)
    return found


def cmd_add(args) -> int:
    root = project_root(args.project)
    text, cut_text = scrub(one_line(args.text))
    why, cut_why = scrub(one_line(args.why))
    ends_when, cut_when = scrub(one_line(args.ends_when))
    who, _ = scrub(styled_name(args.who, name_style(root)))
    if not text:
        print("Nothing kept: the text is empty.")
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
        ends_on = show_date(day)

    where = [w.strip() for w in (args.where or []) if w.strip() and w.strip() != "everywhere"]
    note = {
        "id": "", "kind": args.kind, "status": "active", "said_by": who,
        "said_on": show_date(dt.date.today()), "applies_to": ", ".join(where) or "everywhere",
        "ends_on": ends_on, "ends_when": ends_when, "replaces": "", "text": text, "why": why,
    }

    existing = active_notes(root)
    by_id = {n["id"]: n for n in existing}
    replaced = None
    if args.replaces:
        replaced = by_id.get(args.replaces)
        if not replaced:
            print(f"Nothing kept: there is no active note with the id '{args.replaces}'.")
            return 2
    else:
        for old in existing:
            if old["text"].lower() == text.lower() and old["applies_to"] == note["applies_to"]:
                print(f"Already kept, nothing added: {describe(old)}")
                return 0
        clashes = look_alikes(note, existing)
        if clashes and not args.keep_both:
            print("NOT KEPT YET – this looks like it touches something agreed earlier:")
            for old in clashes:
                print("  " + describe(old))
            print(
                "Tell the person in one line what was agreed earlier and ask whether the new one replaces it.\n"
                "Then run the same command again with --replaces ID (the old note ends), "
                "or with --keep-both if both are true."
            )
            return 3

    base = slug(text)
    note["id"] = base
    taken = {n["id"] for n in all_notes(root)}
    number = 2
    while note["id"] in taken:
        note["id"] = f"{base}-{number}"
        number += 1

    if replaced:
        note["replaces"] = replaced["id"]
        replaced.update(status="ended", ended_on=note["said_on"], ended_because=f"replaced by {note['id']}")
        write_note(root, replaced)
    write_note(root, note)

    print("Kept: " + describe(note))
    if replaced:
        print(f"Ended the note it replaces: [{replaced['id']}] {replaced['text']}")
    if cut_text or cut_why or cut_when:
        print("A secret or an email address was cut out before saving; the note holds [secret removed] instead.")
    print("Now tell the person in ONE short line what you kept, where it applies and why.")
    return 0


def cmd_end(args) -> int:
    root = project_root(args.project)
    for note in active_notes(root):
        if note["id"] == args.id:
            reason, _ = scrub(one_line(args.reason))
            note.update(status="ended", ended_on=show_date(dt.date.today()), ended_because=reason)
            write_note(root, note)
            print(f"Ended: [{note['id']}] {note['text']} – {reason}")
            return 0
    print(f"No active note with the id '{args.id}'.")
    return 2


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
    if not notes:
        print("Nothing is kept for this project yet.")
        return 0
    titles = [("rule", "Rules"), ("decision", "Decisions"), ("rejected", "Rejected – not to be proposed again"),
              ("lesson", "Learned from what went wrong")]
    for kind, title in titles:
        group = [n for n in notes if n["kind"] == kind and n["status"] == "active"]
        if group:
            print(f"{title}:")
            for note in group:
                print("  " + describe(note) + ("  << its end date has passed" if is_due(note) else ""))
    ended = [n for n in notes if n["status"] != "active"]
    if ended:
        print("No longer applies:")
        for note in ended:
            print("  " + describe(note))
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="kept", description="Keep, list and end the project's notes.")
    parser.add_argument("--project", help="project folder (default: the project Claude is working in)")
    sub = parser.add_subparsers(dest="command", required=True)

    add = sub.add_parser("add", help="keep one thing")
    add.add_argument("--kind", choices=KINDS, default="rule")
    add.add_argument("--text", required=True, help="the rule, decision, rejected idea or lesson, in one sentence")
    add.add_argument("--why", default="", help="the reason behind it")
    add.add_argument("--who", default="", help="who said it")
    add.add_argument("--where", action="append", help="a folder or file pattern it applies to; leave out for everywhere")
    add.add_argument("--ends-on", default="", help="a date it ends on, like 9 Dec 2026")
    add.add_argument("--ends-when", default="", help="what has to happen for it to end")
    add.add_argument("--replaces", default="", help="id of the earlier note this one replaces")
    add.add_argument("--keep-both", action="store_true", help="keep it next to a look-alike earlier note")
    add.set_defaults(run=cmd_add)

    end = sub.add_parser("end", help="mark a note as no longer applying")
    end.add_argument("id")
    end.add_argument("--reason", required=True)
    end.set_defaults(run=cmd_end)

    listing = sub.add_parser("list", help="show what is kept")
    listing.add_argument("--all", action="store_true", help="also show what no longer applies")
    listing.set_defaults(run=cmd_list)

    names = sub.add_parser("names", help="how 'who said it' is written in this project")
    names.add_argument("style", nargs="?", choices=NAME_STYLES)
    names.set_defaults(run=cmd_names)

    args = parser.parse_args(argv)
    return args.run(args)


if __name__ == "__main__":
    sys.exit(main())
