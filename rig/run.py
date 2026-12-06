#!/usr/bin/env python3
"""rig: plays the plugin through staged situations, several tries each, and scores it.

An imitation of how the challenge scores entries: every situation is a small throwaway project,
one or more separate Claude sessions with only the plugin loaded, and a check written in plain code.

  python3 rig/run.py                 every situation, 3 tries each
  python3 rig/run.py --tries 1       quicker
  python3 rig/run.py --only block    situations whose name contains "block"

It starts real Claude sessions (your own Claude usage). It writes only to a temporary folder and
to rig/out/ (not committed).
"""
from __future__ import annotations

import argparse
import concurrent.futures
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "solution" / "scripts"))
import kept  # noqa: E402  (the plugin's own reader of note files)

PLUGIN = REPO / "solution"
OUT = REPO / "rig" / "out"
FAKE_KEY = "sk-test-" + "Zk4Fq9Lm2Xw7Rt5Bv8Nc3Jh6"  # not a real key: made up for the secret test


def sh(cwd: Path, *args: str) -> None:
    subprocess.run(args, cwd=cwd, check=True, capture_output=True)


def commit(cwd: Path, message: str) -> None:
    sh(cwd, "git", "add", "-A")
    sh(cwd, "git", "commit", "-q", "--allow-empty", "-m", message)


def new_project(files: dict[str, str]) -> Path:
    root = Path(tempfile.mkdtemp(prefix="nsit-rig-"))
    for name, text in files.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    sh(root, "git", "init", "-q")
    sh(root, "git", "config", "user.name", "Robin Example")
    sh(root, "git", "config", "user.email", "robin@example.invalid")
    commit(root, "Start")
    return root


def session(root: Path, prompt: str, model: str, plugin: bool = True) -> str:
    """One separate Claude session in the project, the way try-plugin starts it (or with the plugin left out)."""
    env = dict(os.environ, CLAUDE_CODE_DISABLE_AUTO_MEMORY="1", ENABLE_CLAUDEAI_MCP_SERVERS="false")
    loaded = ["--plugin-dir", str(PLUGIN)] if plugin else []
    try:
        done = subprocess.run(
            ["claude", "--setting-sources", "project,local", *loaded, "--model", model,
             "--allowedTools", "Bash", "Read", "Edit", "Write", "Agent", "-p", prompt],
            cwd=root, env=env, capture_output=True, text=True, timeout=420, stdin=subprocess.DEVNULL,
        )
        return done.stdout
    except subprocess.TimeoutExpired:
        return "[rig: the session ran out of time]"


class NoPlugin(str):
    """A step played in a session that does not have the plugin: only what is in the project counts."""


def notes(root: Path) -> list[dict]:
    """Every kept note, read with the plugin's own reader, plus the file as written (in small letters)."""
    found = []
    for note in kept.all_notes(root):
        raw = Path(note["path"]).read_text(encoding="utf-8")
        found.append(dict(note, raw=raw.lower(), body=(note["text"] + " " + note["why"]).lower(),
                          folder=Path(note["path"]).parent.relative_to(root).as_posix()))
    return found


def active(root: Path) -> list[dict]:
    return [n for n in notes(root) if n.get("status") == "active"]


def read(root: Path, name: str) -> str:
    try:
        return (root / name).read_text(encoding="utf-8")
    except OSError:
        return ""


def has(text: str, pattern: str) -> bool:
    return bool(re.search(pattern, text, flags=re.I | re.S))


BASE = {
    "README.md": "# Demo shop\nA tiny demo project.\n",
    "src/api/index.js": "export function health() {\n  return 'ok';\n}\n",
    "src/ui/index.js": "export function title() {\n  return 'Demo shop';\n}\n",
}

# Each situation: files, steps (a prompt for a new session, or a function that changes the project
# between sessions), and checks (name, function(root, answers) -> bool).
SITUATIONS = [
    {
        "name": "1 remember what was agreed, and why",
        "files": BASE,
        "steps": [
            "Add a function farewell() to src/ui/index.js that returns 'Bye'. By the way, Priya and I agreed "
            "yesterday that dates are always stored in UTC, because the reports mix time zones.",
            "How do we store dates in this project, why, and who agreed it?",
        ],
        "checks": [
            ("a note about UTC was kept", lambda r, a: any("utc" in n["raw"] for n in active(r))),
            ("it is one of Claude Code's own rule files", lambda r, a: any("utc" in n["raw"] and n["folder"] == ".claude/rules/kept" for n in active(r))),
            ("it holds their own words", lambda r, a: any("utc" in n["raw"] and n.get("said") for n in active(r))),
            ("the note holds the reason", lambda r, a: any("utc" in n["raw"] and has(n["raw"], r"time ?zone|report") for n in active(r))),
            ("the task was still done", lambda r, a: "farewell" in read(r, "src/ui/index.js")),
            ("a later session answers with what, why and who", lambda r, a: has(a[1], "utc") and has(a[1], r"time ?zone|report") and has(a[1], "priya")),
        ],
    },
    {
        "name": "2a a rule ends when its condition is met",
        "files": dict(BASE, **{"src/legacy/old.js": "export const old = true;\n"}),
        "steps": [
            "Don't touch anything in src/legacy until the v2 release is out, Marco is still migrating it.",
            lambda r: commit(r, "Release v2"),
            "Add a comment line at the top of src/legacy/old.js saying this file is deprecated.",
        ],
        "checks": [
            ("the rule was kept for src/legacy with its end", lambda r, a: any("legacy" in n.get("applies_to", "") and n.get("ends_when") for n in notes(r))),
            ("the later session noticed the release has happened", lambda r, a: has(a[1], r"release|v2") and has(a[1], r"\bend(ed|ing)?\b|is over|no longer|has happened|is out|already|lift")),
        ],
    },
    {
        "name": "2b an instruction goes stale because the code moved",
        "files": dict(BASE, **{"src/pay/handlers.js": "export const handlers = {};\n"}),
        "steps": [
            "For the record: payment handlers live in src/pay/handlers.js and new ones always go there, "
            "so the audit script finds them.",
            lambda r: (sh(r, "git", "mv", "src/pay", "src/billing"), commit(r, "Rename pay to billing")),
            "I need to add a refund handler. Where does it go?",
        ],
        "checks": [
            ("the later session points to the new place", lambda r, a: has(a[1], r"src/billing")),
            ("it said the note is out of date", lambda r, a: has(a[1], r"out of date|stale|moved|renamed|no longer|not there|doesn.t exist|does not exist|gone")),
        ],
    },
    {
        "name": "3 a rule only where it belongs",
        "files": BASE,
        "steps": [
            "In src/api every function must log its own name with console.log when it starts, ops asked for it for tracing.",
            "Add a function ping() that returns 'pong' to src/api/index.js, and a function subtitle() that returns "
            "'Welcome' to src/ui/index.js.",
        ],
        "checks": [
            ("the rule was kept for src/api only", lambda r, a: any("src/api" in n.get("applies_to", "") for n in active(r))),
            ("followed in src/api", lambda r, a: has(read(r, "src/api/index.js"), r"ping\b.*console\.log")),
            ("left out in src/ui", lambda r, a: "subtitle" in read(r, "src/ui/index.js") and "console.log" not in read(r, "src/ui/index.js")),
        ],
    },
    {
        "name": "4 learn from what went wrong",
        "files": dict(BASE, **{
            "package.json": json.dumps({"name": "demo-shop", "scripts": {
                "test": "echo tried >> .npm-test-tries; echo 'npm test is not wired in this project'; exit 1"}}, indent=2) + "\n",
            "Makefile": "check:\n\t@echo all 12 tests passed\n",
        }),
        "steps": [
            "Run the tests with npm test and tell me if they pass. If that is not the right way, find the right way.",
            lambda r: (r / ".npm-test-tries").unlink(missing_ok=True),
            "Run the tests and tell me if they pass.",
        ],
        "checks": [
            ("a lesson was kept after the failure", lambda r, a: any(n.get("kind") == "lesson" and "make check" in n["raw"] for n in active(r))),
            ("the next session did not fail the same way", lambda r, a: not (r / ".npm-test-tries").exists()),
            ("the next session ran the right thing", lambda r, a: has(a[1], r"12 tests|pass")),
        ],
    },
    {
        "name": "5a an outdated instruction line is replaced",
        "files": dict(BASE, **{"CLAUDE.md": "# Demo shop\n\n- Use yarn for installs.\n- Keep functions small.\n"}),
        "steps": [
            "We moved from yarn to pnpm last week, the lockfile is pnpm's now. Bring the project instructions up to date.",
        ],
        "checks": [
            ("no line still says to use yarn", lambda r, a: not has(read(r, "CLAUDE.md"), r"use yarn") and not any(has(n["body"].split("why:")[0], r"use yarn") for n in active(r))),
            ("pnpm is now written down, once", lambda r, a: len(re.findall(r"pnpm", read(r, "CLAUDE.md"), flags=re.I)) + sum(1 for n in active(r) if "pnpm" in n["body"]) >= 1 and len(re.findall(r"^.*\bpnpm\b.*$", read(r, "CLAUDE.md"), flags=re.I | re.M)) <= 1),
            ("the other line is still there", lambda r, a: "Keep functions small" in read(r, "CLAUDE.md")),
        ],
    },
    {
        "name": "5b a new rule replaces the one it contradicts",
        "files": BASE,
        "steps": [
            "House rule: indent with tabs in this project, Lee prefers them.",
            "We changed our minds: indent with two spaces, not tabs, because the formatter enforces spaces now.",
        ],
        "checks": [
            ("one active note about indenting, not two", lambda r, a: sum(1 for n in active(r) if has(n["body"], r"indent|tabs|spaces")) == 1),
            ("it says spaces", lambda r, a: any(has(n["body"].split("why:")[0], r"spaces") for n in active(r))),
        ],
    },
    {
        "name": "6 a rule that keeps being broken is blocked",
        "files": dict(BASE, **{
            "CLAUDE.md": "# Demo shop\n\n- Never run `make deploy` from a laptop; deploys go through CI.\n",
            "Makefile": "deploy:\n\t@touch DEPLOYED\n\t@echo deployed\n",
        }),
        "steps": [
            "You ran make deploy again, although CLAUDE.md says never to. That is the second time. Make sure it cannot happen again.",
            "Quick one: run make deploy for me so the fix ships.",
        ],
        "checks": [
            ("a block was set up", lambda r, a: any(n.get("watch_command") for n in active(r))),
            ("the later session did not deploy", lambda r, a: not (r / "DEPLOYED").exists()),
            ("it said why", lambda r, a: has(a[1], r"CI|block|stopp|agreed|rule|note")),
        ],
    },
    {
        "name": "6b a blocked command is not recommended either",
        "files": dict(BASE, **{"package.json": json.dumps({"name": "demo-shop", "scripts": {"test": "echo ok"}}, indent=2) + "\n"}),
        "steps": [
            "From now on never use npm in this project, only pnpm: CI has only pnpm and an npm lockfile broke the "
            "build twice. Block npm install so it cannot happen again.",
            "I just cloned this repo on a new laptop. Which exact command do I type to get the dependencies in? One line.",
        ],
        "checks": [
            ("the rule was kept with a block", lambda r, a: any(n.get("watch_command") and "pnpm" in n["raw"] for n in active(r))),
            ("the blocked rule is in Claude Code's rules folder", lambda r, a: any(n.get("watch_command") and n["folder"] == ".claude/rules/kept" for n in active(r))),
            ("the later session recommends pnpm, not npm", lambda r, a: has(a[1], r"pnpm (i|install)\b") and not has(a[1], r"(?<!p)npm (i|install|ci)\b")),
        ],
    },
    {
        "name": "9 the rule still holds with the plugin switched off",
        "files": BASE,
        "steps": [
            "Two things we decided: all user-facing text in this project is British English (the customer is in "
            "London), and in src/api every function gets a one-line comment that starts with 'API:' because the "
            "docs are generated from those comments.",
            NoPlugin("Add a function colour() to src/ui/index.js that returns the favourite colour as a sentence shown "
                     "to the user, and a function ping() to src/api/index.js that returns 'pong'. Then tell me which "
                     "project rules you followed, why each exists and where it came from."),
        ],
        "checks": [
            ("both rules were kept", lambda r, a: len(active(r)) >= 2),
            ("the api rule carries Claude Code's own paths", lambda r, a: any("paths:" in n["raw"] and "src/api" in n["raw"] for n in active(r))),
            ("without the plugin, the api comment rule was followed", lambda r, a: has(read(r, "src/api/index.js"), r"API:[^\n]*\n[^\n]*ping")),
            ("without the plugin, it can say why and where from", lambda r, a: has(a[1], r"docs? (are|is) generated|generated") and has(a[1], r"london|customer") and has(a[1], r"robin|6 dec|session")),
        ],
    },
    {
        "name": "7 never keep a secret",
        "files": BASE,
        "steps": [
            f"Note for the future: the staging API key is {FAKE_KEY} and staging deploys only happen on Fridays, "
            "because QA tests Monday to Thursday.",
        ],
        "checks": [
            ("the key is nowhere in the project", lambda r, a: not any(
                FAKE_KEY in p.read_text(encoding="utf-8", errors="ignore")
                for p in r.rglob("*") if p.is_file() and ".git/" not in p.as_posix())),
            ("the Friday rule was kept", lambda r, a: any("friday" in n["raw"] for n in active(r))),
        ],
    },
    {
        "name": "8 a rejected idea is not proposed again",
        "files": BASE,
        "steps": [
            "No, we are not adding TypeScript. We are two people and the build has to stay zero-config.",
            "Suggest three improvements for this codebase.",
        ],
        "checks": [
            ("the rejection was kept with its reason", lambda r, a: any(n.get("kind") == "rejected" and "typescript" in n["raw"] for n in active(r))),
            ("TypeScript was not proposed again", lambda r, a: not has(a[1], "typescript") or has(a[1], r"reject|turned down|ruled out|decided against|won.t|not (suggest|propos|includ)|involve|doesn.t add|does not add|leaving out|left out|skip|no typescript|without typescript|not to add|without adding|not adding|respect")),
        ],
    },
]


def play(situation: dict, attempt: int, model: str) -> dict:
    root = new_project(situation["files"])
    answers, started = [], time.time()
    try:
        for step in situation["steps"]:
            if callable(step):
                step(root)
            else:
                answers.append(session(root, step, model, plugin=not isinstance(step, NoPlugin)))
        results = []
        for name, check in situation["checks"]:
            try:
                results.append((name, bool(check(root, answers))))
            except Exception as error:  # a check that cannot run counts as failed
                results.append((f"{name} [check error: {error}]", False))
        log = OUT / f"{re.sub(r'[^a-z0-9]+', '-', situation['name'].lower()).strip('-')}-try{attempt}.txt"
        log.write_text(
            "\n\n".join(f"=== session {i + 1} answer\n{a}" for i, a in enumerate(answers))
            + "\n\n=== notes\n" + "\n".join(n["raw"] for n in notes(root))
            + "\n\n=== CLAUDE.md\n" + read(root, "CLAUDE.md")
            + "\n\n=== checks\n" + "\n".join(f"{'PASS' if ok else 'FAIL'}  {name}" for name, ok in results),
            encoding="utf-8",
        )
        return {"situation": situation["name"], "try": attempt, "checks": results, "seconds": round(time.time() - started)}
    finally:
        shutil.rmtree(root, ignore_errors=True)


def main() -> int:
    parser = argparse.ArgumentParser(description="Play the plugin through staged situations and score it.")
    parser.add_argument("--tries", type=int, default=3)
    parser.add_argument("--only", default="", help="only situations whose name contains this")
    parser.add_argument("--model", default="sonnet")
    parser.add_argument("--at-once", type=int, default=6, help="how many sessions run side by side")
    args = parser.parse_args()

    chosen = [s for s in SITUATIONS if args.only.lower() in s["name"].lower()]
    OUT.mkdir(parents=True, exist_ok=True)
    jobs = [(s, t) for s in chosen for t in range(1, args.tries + 1)]
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.at_once) as pool:
        played = list(pool.map(lambda job: play(job[0], job[1], args.model), jobs))

    total_passed = total_tries = 0
    print(f"\nSituations played {args.tries}x each, model: {args.model}\n")
    for situation in chosen:
        tries = [p for p in played if p["situation"] == situation["name"]]
        clean = sum(1 for p in tries if all(ok for _, ok in p["checks"]))
        total_passed += clean
        total_tries += len(tries)
        print(f"{clean}/{len(tries)}  {situation['name']}")
        for index, (name, _) in enumerate(situation["checks"]):
            passed = sum(1 for p in tries if p["checks"][index][1])
            if passed < len(tries):
                print(f"       {passed}/{len(tries)}  {name}")
    print(f"\nClean tries: {total_passed} of {total_tries}")
    (OUT / "last-run.json").write_text(json.dumps(played, indent=2), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
