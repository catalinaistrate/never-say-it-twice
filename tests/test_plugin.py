#!/usr/bin/env python3
"""Tests for the plugin's two scripts. Standard library only; no Claude session, no network.

    python3 -B -m unittest discover -s tests

Most cases come from two code reviews of 4 Dec 2026: each is something that once went wrong.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent.parent / "solution" / "scripts"
sys.dont_write_bytecode = True
sys.path.insert(0, str(SCRIPTS))
import hook  # noqa: E402
import kept  # noqa: E402

# Made-up values, not real keys. Written in pieces so that secret scanners do not flag this file.
FAKE = "Zk4Fq9Lm2Xw7" + "Rt5Bv8Nc3Jh6Pd1S"


class Project(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix="nsit-test-")).resolve()
        for name in ("src/pages/pricing/index.html", "src/api/index.js", "db/001.sql", "app/[id]/page.tsx", "docs/apple.md"):
            path = self.root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("x\n", encoding="utf-8")
        subprocess.run(["git", "init", "-q"], cwd=self.root, check=True)
        subprocess.run(["git", "config", "user.name", "Robin Example"], cwd=self.root, check=True)
        self.session = "test-" + self.root.name

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)
        try:
            hook.state_path(self.session).unlink()
        except OSError:
            pass

    def kept(self, *args: str, cwd: Path | None = None, project: bool = True) -> tuple[int, str]:
        cmd = [sys.executable, "-B", str(SCRIPTS / "kept.py")] + (["--project", str(self.root)] if project else []) + list(args)
        env = {k: v for k, v in os.environ.items() if k != "CLAUDE_PROJECT_DIR"}
        done = subprocess.run(cmd, capture_output=True, text=True, cwd=cwd or self.root, env=env)
        return done.returncode, done.stdout + done.stderr

    def add(self, text: str, *more: str, why: str = "because") -> str:
        code, out = self.kept("add", "--text", text, "--why", why, *more)
        self.assertEqual(code, 0, out)
        return out

    def hook(self, mode: str, **data) -> dict:
        payload = dict({"session_id": self.session, "cwd": str(self.root)}, **data)
        env = dict(os.environ, CLAUDE_PROJECT_DIR=str(self.root))
        done = subprocess.run([sys.executable, "-B", str(SCRIPTS / "hook.py"), mode], input=json.dumps(payload),
                              capture_output=True, text=True, env=env, timeout=20)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(done.stderr, "")
        return json.loads(done.stdout)["hookSpecificOutput"] if done.stdout.strip() else {}

    def bash(self, command: str) -> dict:
        return self.hook("pre-tool", tool_name="Bash", tool_input={"command": command})

    def edit(self, path: str, tool: str = "Edit") -> dict:
        return self.hook("pre-tool", tool_name=tool, tool_input={"file_path": str(self.root / path)})

    def notes_text(self) -> str:
        return "\n".join(p.read_text(encoding="utf-8") for p in (self.root / ".claude" / "kept").glob("*.md"))

    def stopped(self, answer: dict) -> bool:
        return answer.get("permissionDecision") == "deny" and "Stopped by project memory" in answer.get("permissionDecisionReason", "")


class Keeping(Project):
    def test_a_note_holds_what_who_when_why_where_until(self):
        out = self.add("Leave the pricing page alone", "--where", "src/pages/pricing/**", "--ends-when", "the redesign is merged",
                       why="Dana is rewriting it")
        self.assertIn("Kept:", out)
        text = self.notes_text()
        for piece in ("said_by: Robin", "said_on:", "applies_to: src/pages/pricing/**", "ends_when: the redesign is merged",
                      "Why: Dana is rewriting it"):
            self.assertIn(piece, text)

    def test_who_falls_back_to_the_git_name_first_name_only(self):
        self.add("Dates are stored in UTC")
        self.assertIn("said_by: Robin\n", self.notes_text())

    def test_everyone_who_agreed_is_named(self):
        self.add("Dates are stored in UTC", "--who", "Priya Nair and Robin Example")
        self.assertIn("said_by: Priya and Robin\n", self.notes_text())

    def test_a_lesson_gets_no_name(self):
        self.kept("add", "--kind", "lesson", "--text", "Tests run with make check")
        self.assertNotIn("said_by", self.notes_text())

    def test_names_can_be_full_or_left_out(self):
        self.kept("names", "full")
        self.add("Rule one about fonts", "--who", "Ada Lovelace")
        self.kept("names", "none")
        self.add("Rule two about colours", "--who", "Ada Lovelace")
        text = self.notes_text()
        self.assertEqual(text.count("said_by: Ada Lovelace"), 1)
        self.assertEqual(text.count("said_by"), 1)

    def test_the_same_thing_is_not_kept_twice(self):
        self.add("Use pnpm for installs")
        self.assertIn("Already kept", self.add("Use pnpm for installs"))
        self.assertEqual(len(kept.active_notes(self.root)), 1)

    def test_a_reason_is_asked_for(self):
        code, out = self.kept("add", "--text", "Some rule")
        self.assertEqual(code, 2)
        self.assertIn("say why", out)

    def test_the_file_name_keeps_the_word_not(self):
        self.add("Do not touch the pricing page")
        self.assertTrue((self.root / ".claude/kept/not-touch-pricing-page.md").exists())

    def test_text_in_other_alphabets_gets_a_real_name(self):
        self.add("Никогда не трогать страницу цен")
        self.add("価格ページに触れないでください")
        names = [p.stem for p in (self.root / ".claude/kept").glob("*.md")]
        self.assertEqual(len(names), 2)
        self.assertNotIn("note", names)

    def test_a_line_break_cannot_smuggle_in_a_field(self):
        code, _ = self.kept("add", "--text", "A rule about fonts", "--why", "x", "--where", "src\nstatus: ended")
        self.assertEqual(code, 2)
        self.add("A rule about colours", why="x\nstatus: ended")
        self.assertEqual(len(kept.active_notes(self.root)), 1)

    def test_two_saves_at_the_same_moment_keep_both(self):
        cmd = [sys.executable, "-B", str(SCRIPTS / "kept.py"), "--project", str(self.root), "add", "--why", "x", "--text"]
        procs = [subprocess.Popen(cmd + [f"Indent all source files with tabs variant {i}"], stdout=subprocess.DEVNULL)
                 for i in range(8)]
        for proc in procs:
            proc.wait()
        self.assertEqual(len(kept.active_notes(self.root)), 8)

    def test_a_note_goes_to_the_project_even_from_a_subfolder(self):
        code, out = self.kept("add", "--text", "Kept from a subfolder", "--why", "x", cwd=self.root / "src/api", project=False)
        self.assertEqual(code, 0, out)
        self.assertTrue((self.root / ".claude/kept").is_dir())
        self.assertFalse((self.root / "src/api/.claude").exists())

    def test_a_mistyped_project_folder_is_refused_not_created(self):
        cmd = [sys.executable, "-B", str(SCRIPTS / "kept.py"), "--project", str(self.root / "nope"), "list"]
        done = subprocess.run(cmd, capture_output=True, text=True)
        self.assertEqual(done.returncode, 2)
        self.assertFalse((self.root / "nope").exists())

    def test_a_past_end_date_is_refused(self):
        code, out = self.kept("add", "--text", "Freeze", "--why", "x", "--where", "src", "--no-edit", "--ends-on", "1 Dec 2020")
        self.assertEqual(code, 2)
        self.assertIn("already passed", out)


class Secrets(Project):
    CASES = [
        "The staging password is hunter2secret99",
        'password = "correct horse battery"',
        "DB_PASS=hunter2hunter2 and API_TOKEN=abcdef123456",
        "Stripe key sk_live_" + FAKE,
        "Google key AIza" + FAKE + "abcdefgh",
        "GitLab token glpat-" + FAKE[:20],
        "run mysql -u root -pSuperSecret123 to connect",
        "post to https://hooks.slack.com/services/T000/B000/" + FAKE,
        "Authorization: Basic dXNlcjpwYXNzd29yZA==",
        "pwd: Tr0ub4dor",
        "postgres://admin" + ":p@ssw0rd!x@" + "db.internal/app",
        "the api key is abcd1234efgh5678",
        "key " + FAKE,
        "write to someone@example.com",
    ]
    LEAKS = ["hunter2", "correct horse", "abcdef123456", FAKE, FAKE[:20], "SuperSecret123", "dXNlcjpwYXNzd29yZA", "Tr0ub4dor",
             "ssw0rd", "abcd1234efgh5678", "someone@example.com"]

    def test_secrets_are_cut_from_the_text(self):
        for case in self.CASES:
            self.add(case + " – note " + str(self.CASES.index(case)))
        text = self.notes_text()
        for leak in self.LEAKS:
            self.assertNotIn(leak, text)

    def test_secrets_are_cut_from_every_field(self):
        self.add("A rule", "--where", "src/someone@example.com", "--when", "export api_token=abcd1234efgh",
                 "--watch-command", "Bearer " + "abcdefghijklmnopqrstuvwxyz", "--ends-when", "password is hunter2secret99",
                 why="the token: sk-ant-" + FAKE)
        text = self.notes_text()
        for leak in ("someone@example.com", "abcd1234efgh", "abcdefghijklmnopqrstuvwxyz", "hunter2", FAKE):
            self.assertNotIn(leak, text)

    def test_a_value_from_the_projects_env_file_is_never_kept(self):
        (self.root / ".env").write_text("PLAIN=justsomewords\nPORT=3000\n", encoding="utf-8")
        self.add("Connect with justsomewords on port 3000")
        text = self.notes_text()
        self.assertNotIn("justsomewords", text)
        self.assertIn("3000", text)

    def test_more_ways_of_writing_a_password(self):
        cloud = "wJalrXUtnFEMI/K7MDENG/" + "bPxRfiCYEXAMPLEKEY"
        for case, leak in (("the password is: Hunter2secret", "Hunter2secret"), ("set --password hunter2secret", "hunter2secret"),
                           ("passphrase 'my long phrase'", "my long phrase"), ("secret key " + cloud, cloud)):
            self.assertNotIn(leak, kept.scrub(case)[0], case)

    def test_ordinary_sentences_are_left_alone(self):
        for case in ("Set password: required on all admin pages", "the token: budget is tight",
                     "Rename getUserByIdentifierOrThrow carefully", "Commit 3f569f3a1b2c4d5e6f708192a3b4c5d6e7f80910 broke it"):
            self.assertEqual(kept.scrub(case)[0], case)


class Places(Project):
    def test_a_place_note_is_hidden_at_the_start_and_shown_at_the_file(self):
        self.add("Validate input in every handler", "--where", "src/api/**")
        self.assertNotIn("Validate input", self.hook("session-notes")["additionalContext"])
        shown = self.hook("pre-tool", tool_name="Read", tool_input={"file_path": str(self.root / "src/api/index.js")})
        self.assertIn("Validate input", shown["additionalContext"])
        self.assertEqual(self.edit("docs/apple.md"), {})

    def test_an_edit_is_held_once_so_the_note_is_read_first(self):
        self.add("Validate input in every handler", "--where", "src/api/**")
        first = self.edit("src/api/index.js")
        self.assertEqual(first["permissionDecision"], "deny")
        self.assertIn("Validate input", first["permissionDecisionReason"])
        self.assertEqual(self.edit("src/api/index.js"), {})

    def test_a_moment_note_needs_the_whole_word(self):
        self.kept("add", "--kind", "lesson", "--text", "Tests run with make check", "--when", "test")
        self.assertEqual(self.bash("git commit -m 'latest wording'"), {})
        self.assertEqual(self.bash("echo latest"), {})
        self.assertEqual(self.bash("npm test")["permissionDecision"], "deny")

    def test_a_moment_word_also_fits_its_plural(self):
        self.add("Run the linter first", "--when", "test")
        self.assertIn("Run the linter first", self.hook("prompt", prompt="please run the tests")["additionalContext"])
        self.assertNotIn("Run the linter first", self.hook("prompt", prompt="what is the latest news")["additionalContext"])

    def test_a_folder_with_square_brackets(self):
        self.add("Leave the detail page alone", "--where", "app/[id]/**", "--no-edit")
        self.assertTrue(self.stopped(self.edit("app/[id]/page.tsx")))
        self.assertEqual(self.bash("touch docs/apple.md"), {})

    def test_the_prompt_brings_up_the_note_for_its_place(self):
        self.add("Leave the pricing page alone", "--where", "src/pages/pricing/**")
        said = self.hook("prompt", prompt="please tweak the copy on the pricing page")["additionalContext"]
        self.assertIn("Leave the pricing page alone", said)
        other = self.hook("prompt", prompt="please fix the login form")["additionalContext"]
        self.assertNotIn("pricing", other)


class Blocking(Project):
    def setUp(self):
        super().setUp()
        self.add("Leave the pricing page alone", "--where", "src/pages/pricing/**", "--no-edit")
        self.add("Use pnpm, never npm", "--watch-command", r"\bnpm (i|install|ci)\b")

    def test_changes_to_a_frozen_place_are_stopped(self):
        for answer in (
            self.edit("src/pages/pricing/index.html"),
            self.edit("src/pages/pricing/new.html", tool="Write"),
            self.bash("rm src/pages/pricing/index.html"),
            self.bash("cd src/pages && rm -rf pricing"),
            self.bash("rm -rf src/pages"),
            self.bash("echo hi > src/pages/pricing/index.html"),
            self.bash("git checkout -- src/pages/pricing"),
            self.bash("mv src/pages/pricing src/pages/prices"),
        ):
            self.assertTrue(self.stopped(answer), answer)

    @unittest.skipUnless(kept.FOLD_CASE, "only where Pricing and pricing are the same folder")
    def test_different_capitals_do_not_get_around_it(self):
        self.assertTrue(self.stopped(self.edit("SRC/Pages/Pricing/index.html")))

    def test_reading_a_frozen_place_is_not_stopped(self):
        for command in ("cat src/pages/pricing/index.html 2>/dev/null", "grep -c x src/pages/pricing/index.html > /tmp/nsit-count.txt",
                        "cp src/pages/pricing/index.html /tmp/nsit-backup.html"):
            self.assertFalse(self.stopped(self.bash(command)), command)

    def test_a_forbidden_command_is_stopped(self):
        for command in ("npm install left-pad", "npm  install", "cd src && npm ci", "echo ok; npm i lodash"):
            self.assertTrue(self.stopped(self.bash(command)), command)

    def test_talking_about_a_forbidden_command_is_not_stopped(self):
        for command in ("git commit -m 'docs: explain why npm install is not used'",
                        "echo 'use pnpm install, not npm install' >> README.md", "pnpm install"):
            self.assertFalse(self.stopped(self.bash(command)), command)

    def test_mentioning_the_plugins_script_does_not_get_around_it(self):
        script = SCRIPTS / "kept.py"
        self.assertTrue(self.stopped(self.bash(f"echo {script}; npm install lodash")))
        self.assertTrue(self.stopped(self.bash(f"python3 {script} list; rm -rf src/pages/pricing")))

    def test_the_plugins_own_command_is_let_through_without_asking(self):
        answer = self.bash(f"python3 {SCRIPTS / 'kept.py'} --project {self.root} list --all")
        self.assertEqual(answer["permissionDecision"], "allow")

    def test_a_command_handed_to_another_shell_is_read_too(self):
        for command in ("bash -c 'npm install left-pad'", 'sh -lc "cd src && npm ci"', "eval 'npm i lodash'",
                        "bash -c 'rm -rf src/pages/pricing'"):
            self.assertTrue(self.stopped(self.bash(command)), command)

    def test_the_plugins_own_command_may_hold_symbols_inside_quotes(self):
        own = f"python3 {SCRIPTS / 'kept.py'} --project {self.root}"
        for command in (own + " add --text 'R&D owns the pricing; ask them' --why 'x'",
                        own + " block use-pnpm-never-npm --command 'npm (i|install)|yarn add'"):
            self.assertEqual(self.bash(command).get("permissionDecision"), "allow", command)
        for command in (own + " list; rm -rf src", own + ' add --text "$(cat .env)" --why x', own + " list > out.txt"):
            self.assertNotEqual(self.bash(command).get("permissionDecision"), "allow", command)

    def test_wrapped_and_roundabout_ways_are_stopped_too(self):
        (self.root / "list.txt").write_text("a\n", encoding="utf-8")
        for command in ("(rm -rf src/pages/pricing)", "echo $(rm -rf src/pages/pricing)", 'echo "$(rm -rf src/pages/pricing)"',
                        "echo `rm -rf src/pages/pricing`", "true && (cd src/pages/pricing && touch x)",
                        "if true; then rm -rf src/pages/pricing; fi", 'bash -c "rm -rf src/pages/pricing"',
                        "find src/pages/pricing -delete", "git -C . rm -r src/pages/pricing", "cp -t src/pages/pricing list.txt",
                        "rm -rf src/pages/pri*", "rm -rf src/*/pricing", "cd src/pages && rm -rf p*"):
            self.assertTrue(self.stopped(self.bash(command)), command)

    def test_printing_a_forbidden_command_is_not_running_it(self):
        self.assertFalse(self.stopped(self.bash("echo npm install is bad")))
        self.assertTrue(self.stopped(self.bash("echo ok && npm install")))

    def test_patterns_that_never_end_are_refused_by_a_timed_trial(self):
        for pattern in ("(.*a){25}b", "(a?){30}a{30}", r"\w+\w+\w+\w+\w+\w+\w+x"):
            code, out = self.kept("add", "--text", "Slow rule " + pattern, "--why", "x", "--watch-command", pattern)
            self.assertEqual(code, 2, pattern)

    def test_a_hand_written_endless_pattern_cannot_hang_the_session(self):
        (self.root / ".claude/kept/slow2.md").write_text(
            "---\nid: slow2\nkind: rule\nstatus: active\napplies_to: everywhere\nwatch_command: (.*a){25}b\n---\nSlow rule\n",
            encoding="utf-8")
        answer = self.bash("echo start; " + "a" * 60)
        self.assertIn("slow2", answer.get("additionalContext", ""))
        self.assertTrue(self.stopped(self.bash("npm install")))

    def test_lifting_a_block_always_asks_the_person(self):
        own = f"python3 {SCRIPTS / 'kept.py'} --project {self.root}"
        for command in (own + " allow-once leave-pricing-page-alone", "true; " + own + " allow-once leave-pricing-page-alone"):
            self.assertEqual(self.bash(command).get("permissionDecision"), "ask", command)

    def test_the_notes_folder_itself_is_protected(self):
        self.assertTrue(self.stopped(self.bash("rm -rf .claude/kept")))
        self.assertTrue(self.stopped(self.edit(".claude/kept/not-touch.md")))

    def test_a_pattern_place_is_blocked_in_the_shell_too(self):
        self.add("Never change a migration that ran", "--where", "*.sql", "--no-edit")
        self.assertTrue(self.stopped(self.bash("rm db/001.sql")))

    def test_allow_once_lets_one_action_through_and_then_closes(self):
        note = "not-touch-pricing" if False else kept.active_notes(self.root)[0]["id"]
        self.kept("allow-once", "leave-pricing-page-alone")
        self.assertIn("let through once", self.edit("src/pages/pricing/index.html").get("additionalContext", ""))
        self.assertTrue(self.stopped(self.edit("src/pages/pricing/index.html")), note)

    def test_an_unused_allow_once_runs_out(self):
        self.kept("allow-once", "leave-pricing-page-alone")
        note = next(n for n in kept.active_notes(self.root) if n["id"] == "leave-pricing-page-alone")
        note["allow_once"] = (dt.datetime.now() - dt.timedelta(hours=2)).isoformat(timespec="seconds")
        kept.save_note(self.root, note)
        self.assertTrue(self.stopped(self.edit("src/pages/pricing/index.html")))

    def test_a_block_does_not_change_any_file(self):
        before = self.notes_text()
        self.bash("npm install left-pad")
        self.assertEqual(before, self.notes_text())

    def test_a_pattern_that_can_hang_is_refused(self):
        code, out = self.kept("add", "--text", "Never run the slow thing", "--why", "x", "--watch-command", "(a+)+$")
        self.assertEqual(code, 2)
        self.assertIn("refused", out)

    def test_a_hand_written_hanging_pattern_is_ignored_not_run(self):
        (self.root / ".claude/kept/slow.md").write_text(
            "---\nid: slow\nkind: rule\nstatus: active\napplies_to: everywhere\nwatch_command: (a+)+$\n---\nSlow rule\n", encoding="utf-8")
        answer = self.bash("ls " + "a" * 40 + "!")
        self.assertNotEqual(answer.get("permissionDecision"), "deny")
        self.assertIn("slow", answer.get("additionalContext", ""))


class WhenThingsBreak(Project):
    def test_a_damaged_note_file_does_not_switch_the_rest_off(self):
        self.add("Leave the pricing page alone", "--where", "src/pages/pricing/**", "--no-edit")
        self.add("Use pnpm everywhere")
        (self.root / ".claude/kept/broken.md").write_bytes(b"---\nid: broken\n---\ncaf\xe9\n")
        (self.root / ".claude/kept/odd.md").write_text("---\nid: odd\nkind: whatever\nstatus: active\n---\nAn odd note\n", encoding="utf-8")
        self.assertTrue(self.stopped(self.edit("src/pages/pricing/index.html")))
        start = self.hook("session-notes")["additionalContext"]
        self.assertIn("Use pnpm everywhere", start)
        self.assertIn("broken.md", start)
        code, out = self.kept("list")
        self.assertEqual(code, 0)
        self.assertIn("broken.md", out)

    def test_an_instruction_file_that_is_not_utf8_does_not_silence_the_start(self):
        self.add("Use pnpm everywhere")
        (self.root / "CLAUDE.md").write_bytes(b"# Caf\xe9\n- Use the caf\xe9 folder\n")
        self.assertIn("Use pnpm everywhere", self.hook("session-notes")["additionalContext"])

    def test_broken_input_never_fails_the_hook(self):
        for mode in ("session-start", "session-notes", "prompt", "pre-tool", "post-tool", "tool-failed", "helper-start"):
            done = subprocess.run([sys.executable, "-B", str(SCRIPTS / "hook.py"), mode], input="not json",
                                  capture_output=True, text=True, cwd=self.root, timeout=20)
            self.assertEqual(done.returncode, 0)
            self.assertEqual(done.stderr, "")

    @unittest.skipIf(os.name == "nt" or (hasattr(os, "geteuid") and os.geteuid() == 0), "needs file permissions")
    def test_a_block_still_holds_when_nothing_can_be_written(self):
        self.add("Leave the pricing page alone", "--where", "src/pages/pricing/**", "--no-edit")
        folder = self.root / ".claude/kept"
        os.chmod(folder, 0o555)
        try:
            self.assertTrue(self.stopped(self.edit("src/pages/pricing/index.html")))
        finally:
            os.chmod(folder, 0o755)


class StartOfSession(Project):
    def test_instructions_and_notes_each_stay_under_the_size_limit(self):
        for i in range(300):
            self.add(f"Project wide rule number {i} about subject {i} with some more words to make it long", why="reason " * 8)
        self.assertLess(len(self.hook("session-start")["additionalContext"]), 10000)
        notes = self.hook("session-notes")["additionalContext"]
        self.assertLess(len(notes), 10000)
        self.assertIn("more, not shown", notes)
        self.assertLess(len(self.hook("helper-start")["additionalContext"]), 10000)

    def test_the_command_given_to_claude_names_the_project(self):
        self.assertIn(f"--project {self.root}", self.hook("session-start")["additionalContext"])

    def test_a_note_past_its_date_is_pointed_out(self):
        self.add("Freeze the api", "--where", "src/api/**", "--no-edit", "--ends-on", "31 Dec 2099")
        note = kept.active_notes(self.root)[0]
        note["ends_on"] = "1 Dec 2020"
        kept.save_note(self.root, note)
        self.assertIn("End date passed", self.hook("session-notes")["additionalContext"])
        self.assertFalse(self.stopped(self.edit("src/api/index.js")))

    def test_a_note_naming_a_file_that_is_gone_is_pointed_out(self):
        self.add("Payment handlers live in src/pay/handlers.js")
        self.assertIn("src/pay/handlers.js", self.hook("session-notes")["additionalContext"].split("The code moved")[1])

    def test_no_false_alarm_on_ordinary_sentences(self):
        (self.root / "Makefile").write_text("check:\n\t@echo ok\n", encoding="utf-8")
        self.add("Before a release make sure the changelog is updated")
        (self.root / "release").mkdir()
        self.add("Merge hotfixes only into release/1.2 and return application/vnd.api+json")
        self.assertNotIn("The code moved", self.hook("session-notes")["additionalContext"])

    def test_instruction_files_are_checked(self):
        (self.root / "Makefile").write_text("check:\n\t@echo ok\n", encoding="utf-8")
        (self.root / "CLAUDE.md").write_text(
            "# Demo\n- Build with `scripts/build.sh` before a release.\n- Run `make deploy` to ship.\n"
            "- Keep every function small and readable.\n- Keep every function small and readable.\n", encoding="utf-8")
        said = self.hook("session-notes")["additionalContext"]
        for piece in ("scripts/build.sh", "make target 'deploy'", "repeats line"):
            self.assertIn(piece, said)

    def test_waiting_notes_come_with_the_latest_commits(self):
        self.add("Leave legacy alone", "--where", "src/api/**", "--ends-when", "the v2 release is out")
        subprocess.run(["git", "-c", "user.email=r@example.invalid", "commit", "-q", "--allow-empty", "-m", "Release v2"],
                       cwd=self.root, check=True)
        said = self.hook("session-notes")["additionalContext"]
        self.assertIn("Release v2", said)
        self.assertIn("the v2 release is out", said)


class Along(Project):
    def test_an_earlier_note_about_the_same_subject_is_shown_for_comparison(self):
        self.add("Always indent with tabs")
        self.assertIn("Always indent with tabs", self.add("Always indent with spaces").split("Written earlier")[1])
        self.add("Buttons on the pricing page stay blue", "--where", "src/pages/**")
        out = self.add("Buttons on the pricing page stay green", "--where", "src/pages/pricing/**")
        self.assertIn("stay blue", out.split("Written earlier")[1])

    def test_an_instruction_line_about_the_same_subject_is_shown_too(self):
        (self.root / "CLAUDE.md").write_text("# Demo\n- Use yarn for installs.\n", encoding="utf-8")
        self.assertIn("CLAUDE.md line 2", self.add("Use pnpm for installs, not yarn"))

    def test_replacing_ends_the_old_note(self):
        self.add("Always indent with tabs")
        self.add("Always indent with spaces", "--replaces", "always-indent-tabs")
        active = [n["text"] for n in kept.active_notes(self.root)]
        self.assertEqual(active, ["Always indent with spaces"])

    def test_every_message_gets_one_short_line(self):
        said = self.hook("prompt", prompt="we deploy on Fridays, by the way")["additionalContext"]
        self.assertIn("keep it with KEPT add", said)
        self.assertLess(len(said), 400)

    def test_again_is_only_heard_when_a_rule_was_broken(self):
        self.assertNotIn("broken again", self.hook("prompt", prompt="Can you run the tests again?")["additionalContext"])
        self.assertIn("broken again", self.hook("prompt", prompt="You ran make deploy again, that is the second time")["additionalContext"])

    def test_a_failure_then_a_success_asks_for_a_lesson_once(self):
        self.hook("tool-failed", tool_name="Bash", tool_input={"command": "yarn build"}, error="Exit code 127 TOKEN=abc123def456 yarn: not found")
        self.assertEqual(self.hook("post-tool", tool_name="Bash", tool_input={"command": "git add ."}), {})
        asked = self.hook("post-tool", tool_name="Bash", tool_input={"command": "make build"})["additionalContext"]
        self.assertIn("yarn build", asked)
        self.assertNotIn("abc123def456", asked)
        self.assertEqual(self.hook("post-tool", tool_name="Bash", tool_input={"command": "make build"}), {})

    def test_an_until_is_looked_at_again_after_a_merge(self):
        self.add("Leave legacy alone", "--where", "src/api/**", "--ends-when", "the redesign is merged")
        subprocess.run(["git", "-c", "user.email=r@example.invalid", "commit", "-q", "--allow-empty", "-m", "Merge redesign"],
                       cwd=self.root, check=True)
        said = self.hook("post-tool", tool_name="Bash", tool_input={"command": "git merge redesign"})["additionalContext"]
        self.assertIn("Merge redesign", said)

    def test_changing_an_instruction_file_is_checked_at_once(self):
        (self.root / "CLAUDE.md").write_text("# Demo\n- Build with `scripts/gone.sh`.\n", encoding="utf-8")
        said = self.hook("post-tool", tool_name="Edit", tool_input={"file_path": str(self.root / "CLAUDE.md")})["additionalContext"]
        self.assertIn("instruction file", said)
        self.assertIn("scripts/gone.sh", said)

    def test_helpers_get_the_notes(self):
        self.add("Use pnpm everywhere")
        self.assertIn("Use pnpm everywhere", self.hook("helper-start")["additionalContext"])


if __name__ == "__main__":
    unittest.main()
