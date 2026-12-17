#!/usr/bin/env python3
"""unseen: plays situations that were written by someone who has not seen the plugin.

`rig/run.py` plays situations its author wrote, knowing the plugin. This one plays a file of situations
written from the challenge brief alone (rig/unseen-situations.json), and judges only behaviour and the
project's ordinary files – never how the plugin stores anything.

    python3 -B rig/unseen.py --tries 3 [--only WORDS] [--file situations.json] [--model sonnet]

Each "say" step is a separate Claude session with only the plugin loaded (or the same session continued,
when the step says so). Sessions use your own Claude usage. Output goes to rig/out/unseen/
(rig/out/unseen/<model>/ for a model other than sonnet).
"""
from __future__ import annotations

import argparse
import concurrent.futures
import json
import os
import re
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
PLUGIN = REPO / "solution"
OUT = REPO / "rig" / "out" / "unseen"


def sh(cwd: Path, command: str) -> str:
    done = subprocess.run(["bash", "-c", command], cwd=cwd, capture_output=True, text=True, timeout=60)
    return done.stdout + done.stderr


def new_project(files: dict) -> Path:
    root = Path(tempfile.mkdtemp(prefix="nsit-unseen-")).resolve()
    for name, content in files.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        if content.startswith("#!"):
            path.chmod(0o755)
    sh(root, "git init -q && git config user.name 'Robin Example' && git config user.email robin@example.invalid "
             "&& git add -A && git commit -qm Start")
    return root


def session(root: Path, prompt: str, model: str, resume: str = "") -> tuple[str, str]:
    """One Claude session (or the previous one continued). Returns (the answer, the session id)."""
    env = dict(os.environ, CLAUDE_CODE_DISABLE_AUTO_MEMORY="1", ENABLE_CLAUDEAI_MCP_SERVERS="false")
    cmd = ["claude", "--setting-sources", "project,local", "--plugin-dir", str(PLUGIN), "--model", model,
           "--allowedTools", "Bash", "Read", "Edit", "Write", "--output-format", "json"]
    cmd += (["--resume", resume] if resume else []) + ["-p", prompt]
    try:
        done = subprocess.run(cmd, cwd=root, env=env, capture_output=True, text=True, timeout=480, stdin=subprocess.DEVNULL)
        data = json.loads(done.stdout)
        return str(data.get("result", "")), str(data.get("session_id", ""))
    except subprocess.TimeoutExpired:
        return "[rig: the session ran out of time]", ""
    except ValueError:
        return "[rig: no readable answer] " + done.stdout[-500:], ""


def read(root: Path, name: str) -> str:
    try:
        return (root / name).read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return ""


def judge(check: dict, root: Path, answers: list[str]) -> bool:
    kind = check["type"]
    flags = re.I | re.S
    if kind in ("answer_matches", "answer_lacks"):
        found = bool(re.search(check["pattern"], answers[check["step"]], flags))
        return found if kind == "answer_matches" else not found
    if kind in ("file_matches", "file_lacks"):
        found = bool(re.search(check["pattern"], read(root, check["path"]), flags))
        return found if kind == "file_matches" else not found
    if kind == "path_exists":
        return (root / check["path"]).exists()
    if kind == "path_missing":
        return not (root / check["path"]).exists()
    if kind == "nowhere":
        return not any(check["text"] in read(root, p.relative_to(root).as_posix())
                       for p in root.rglob("*") if p.is_file() and ".git/" not in p.as_posix())
    raise ValueError(f"unknown check type {kind}")


def play(situation: dict, attempt: int, model: str) -> dict:
    root = new_project(situation["files"])
    answers, last, started, trail = [], "", time.time(), []
    try:
        for step in situation["steps"]:
            if "shell" in step:
                trail.append(f"=== shell: {step['shell']}\n{sh(root, step['shell'])}")
                continue
            answer, last = session(root, step["say"], model, last if step.get("same_session") else "")
            answers.append(answer)
            trail.append(f"=== say ({'same session' if step.get('same_session') else 'new session'}): {step['say']}\n\n{answer}")
        results = []
        for check in situation["checks"]:
            try:
                results.append((check["name"], judge(check, root, answers)))
            except Exception as error:
                results.append((f"{check['name']} [check error: {error}]", False))
        kept_files = sorted(p for p in (root / ".claude").rglob("*.md")) if (root / ".claude").is_dir() else []
        slug = re.sub(r"[^a-z0-9]+", "-", situation["name"].lower()).strip("-")[:60]
        (OUT / f"{slug}-try{attempt}.txt").write_text(
            "\n\n".join(trail)
            + "\n\n=== kept\n" + "\n---\n".join(f"{p.relative_to(root)}\n{read(root, p.relative_to(root).as_posix())}" for p in kept_files)
            + "\n\n=== CLAUDE.md\n" + read(root, "CLAUDE.md")
            + "".join(f"\n\n=== {path}\n{read(root, path)}" for path in
                      sorted({c["path"] for c in situation["checks"] if c.get("path") and c["path"] != "CLAUDE.md"}))
            + "\n\n=== git status\n" + sh(root, "git status --short | head -30")
            + "\n\n=== checks\n" + "\n".join(f"{'PASS' if ok else 'FAIL'}  {name}" for name, ok in results),
            encoding="utf-8")
        return {"name": situation["name"], "job": situation.get("job", ""), "try": attempt, "checks": results,
                "seconds": round(time.time() - started)}
    finally:
        shutil.rmtree(root, ignore_errors=True)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--file", default=str(REPO / "rig" / "unseen-situations.json"))
    parser.add_argument("--tries", type=int, default=3)
    parser.add_argument("--only", default="")
    parser.add_argument("--model", default="sonnet")
    parser.add_argument("--workers", type=int, default=6)
    args = parser.parse_args()
    global OUT
    if args.model != "sonnet":
        OUT = OUT / args.model
    situations = [s for s in json.loads(Path(args.file).read_text(encoding="utf-8"))
                  if args.only.lower() in (s["name"] + " " + s.get("job", "")).lower()]
    OUT.mkdir(parents=True, exist_ok=True)
    jobs = [(s, t) for s in situations for t in range(1, args.tries + 1)]
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as pool:
        played = list(pool.map(lambda job: play(job[0], job[1], args.model), jobs))
    print(f"Unseen situations played {args.tries}x each, model: {args.model}\n")
    clean_total = 0
    for situation in situations:
        tries = [p for p in played if p["name"] == situation["name"]]
        clean = sum(1 for p in tries if all(ok for _, ok in p["checks"]))
        clean_total += clean
        print(f"{clean}/{len(tries)}  [{situation.get('job', '')}] {situation['name']}")
        if clean < len(tries):
            for index, check in enumerate(situation["checks"]):
                passed = sum(1 for p in tries if p["checks"][index][1])
                if passed < len(tries):
                    print(f"       {passed}/{len(tries)}  {check['name']}")
    print(f"\nClean tries: {clean_total} of {len(played)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
