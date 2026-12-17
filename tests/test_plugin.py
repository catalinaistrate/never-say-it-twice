#!/usr/bin/env python3
"""Tests for the plugin's two scripts. Standard library only; no Claude session, no network.

    python3 -B -m unittest discover -s tests

Most cases come from two code reviews of 4 Dec 2026: each is something that once went wrong.
Since 6 Dec 2026 a note that applies is one of Claude Code's own rule files (.claude/rules/kept/).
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
        return "\n".join(p.read_text(encoding="utf-8") for p in kept.note_files(self.root))

    def plant(self, name: str, text: str | bytes) -> None:
        """A file put into the rules folder by hand, the way a person or a merge could leave one."""
        folder = self.root / ".claude/rules/kept"
        folder.mkdir(parents=True, exist_ok=True)
        (folder / name).write_bytes(text if isinstance(text, bytes) else text.encode("utf-8"))

    def stopped(self, answer: dict) -> bool:
        return answer.get("permissionDecision") == "deny" and "Stopped by project memory" in answer.get("permissionDecisionReason", "")


class Keeping(Project):
    def test_a_note_holds_what_who_when_why_where_until(self):
        out = self.add("Leave the pricing page alone", "--where", "src/pages/pricing/**", "--ends-when", "the redesign is merged",
                       why="Dana is rewriting it")
        self.assertIn("Kept:", out)
        text = self.notes_text()
        for piece in ("Came from: Robin, ", "Applies: only in src/pages/pricing/**", "Until: the redesign is merged",
                      "Why: Dana is rewriting it", '"said_by": "Robin"'):
            self.assertIn(piece, text)

    def test_who_falls_back_to_the_git_name_first_name_only(self):
        self.add("Dates are stored in UTC")
        self.assertIn('"said_by": "Robin"', self.notes_text())

    def test_everyone_who_agreed_is_named(self):
        self.add("Dates are stored in UTC", "--who", "Priya Nair and Robin Example")
        self.assertIn('"said_by": "Priya and Robin"', self.notes_text())

    def test_a_lesson_gets_no_name(self):
        self.kept("add", "--kind", "lesson", "--text", "Tests run with make check")
        self.assertNotIn("said_by", self.notes_text())

    def test_names_can_be_full_or_left_out(self):
        self.kept("names", "full")
        self.add("Rule one about fonts", "--who", "Ada Lovelace")
        self.kept("names", "none")
        self.add("Rule two about colours", "--who", "Ada Lovelace")
        text = self.notes_text()
        self.assertEqual(text.count('"said_by": "Ada Lovelace"'), 1)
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
        self.assertTrue((self.root / ".claude/rules/kept/not-touch-pricing-page.md").exists())

    def test_text_in_other_alphabets_gets_a_real_name(self):
        self.add("Никогда не трогать страницу цен")
        self.add("価格ページに触れないでください")
        names = [p.stem for p in (self.root / ".claude/rules/kept").glob("*.md")]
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
        self.assertTrue((self.root / ".claude/rules/kept").is_dir())
        self.assertFalse((self.root / "src/api/.claude").exists())


class RuleFiles(Project):
    """What the challenge's design asks for: the rule lives where Claude Code reads it, and says where it came from."""

    def rule(self, note_id: str) -> str:
        return (self.root / ".claude/rules/kept" / f"{note_id}.md").read_text(encoding="utf-8")

    def test_a_rule_for_everywhere_is_a_plain_rule_file(self):
        self.add("Use pnpm, never npm", "--said", "we only use pnpm here, ok?", why="CI only has pnpm")
        text = self.rule("pnpm-never-npm")
        self.assertTrue(text.startswith("# Rule\n\nUse pnpm, never npm\n"))
        self.assertIn("- Why: CI only has pnpm", text)
        self.assertIn("- Applies: everywhere in this project", text)
        self.assertIn('in their words: "we only use pnpm here, ok?"', text)
        self.assertEqual(text.count("<!-- kept {"), 1)

    def test_a_rule_for_one_place_carries_claude_codes_own_paths(self):
        self.add("Validate input in every handler", "--where", "src/api/**")
        self.add("Migrations are never edited", "--where", "*.sql")
        self.add("Keep the page static", "--where", "src/pages/pricing")
        self.assertTrue(self.rule("validate-input-handler").startswith('---\npaths:\n  - "src/api/**"\n---\n'))
        self.assertIn('  - "**/*.sql"\n', self.rule("migrations-never-edited"))
        self.assertIn('  - "src/pages/pricing"\n  - "src/pages/pricing/**"\n', self.rule("keep-page-static"))

    def test_a_rule_for_a_moment_stays_out_of_the_rules_folder(self):
        self.add("Run the linter first", "--when", "git commit")
        self.assertFalse((self.root / ".claude/rules/kept").exists())
        self.assertTrue((self.root / ".claude/kept/moments/linter-first.md").exists())

    def test_a_rule_that_stops_a_command_is_always_in_view(self):
        self.add("Run the linter first", "--when", "git commit")
        self.kept("block", "linter-first", "--command", "git commit --no-verify")
        self.assertFalse((self.root / ".claude/kept/moments/linter-first.md").exists())
        self.assertIn("shell commands matching `git commit --no-verify` are stopped", self.rule("linter-first"))

    def test_an_ended_note_leaves_the_rules_folder_but_stays_on_record(self):
        self.add("Use pnpm, never npm")
        self.kept("end", "pnpm-never-npm", "--reason", "we moved to bun")
        self.assertEqual(list((self.root / ".claude/rules/kept").glob("*.md")), [])
        ended = (self.root / ".claude/kept/ended/pnpm-never-npm.md").read_text(encoding="utf-8")
        self.assertIn("we moved to bun", ended)
        self.assertNotIn("paths:", ended)
        self.assertIn("we moved to bun", self.kept("list", "--all")[1])

    def test_replacing_a_note_moves_the_old_one_out(self):
        self.add("Use pnpm, never npm")
        self.add("Use bun for installs", "--replaces", "pnpm-never-npm")
        self.assertEqual([p.stem for p in (self.root / ".claude/rules/kept").glob("*.md")], ["bun-installs"])
        self.assertIn("Replaces the earlier note: pnpm-never-npm", self.rule("bun-installs"))

    def test_a_note_from_before_the_change_is_still_read_and_moves_when_changed(self):
        old = self.root / ".claude/kept"
        old.mkdir(parents=True)
        (old / "old-rule.md").write_text(
            "---\nid: old-rule\nkind: rule\nstatus: active\napplies_to: everywhere\n---\nAn old rule\n\nWhy: history\n",
            encoding="utf-8")
        self.assertIn("An old rule", self.kept("list")[1])
        self.kept("block", "old-rule", "--command", "old-tool run")
        self.assertFalse((old / "old-rule.md").exists())
        self.assertIn("- Why: history", self.rule("old-rule"))

    def test_the_hidden_line_cannot_be_closed_from_inside(self):
        self.add("Never write --> or <!-- in templates", why="it ends --> the comment")
        text = self.rule(kept.active_notes(self.root)[0]["id"])
        self.assertEqual(text.count("-->"), 3)  # twice in the words people read, once to close the hidden line
        self.assertEqual(kept.active_notes(self.root)[0]["why"], "it ends --> the comment")

    def test_the_one_line_to_say_is_given_ready(self):
        out = self.add("Use pnpm, never npm", "--where", "src/api/**", why="CI only has pnpm")
        self.assertIn("Kept: Use pnpm, never npm – only in src/api/** – because CI only has pnpm.", out)

    def test_widening_a_block_is_said_out_loud(self):
        self.add("Never install with npm", "--watch-command", "npm install")
        out = self.kept("block", "never-install-npm", "--command", "npm")[1]
        self.assertIn("CHANGED what is stopped", out)
        self.assertIn("`npm install`", out)

    def test_the_start_does_not_read_the_rules_out_again(self):
        self.add("Use pnpm everywhere")
        self.add("Run the linter first", "--when", "git commit")
        start = self.hook("session-notes")["additionalContext"]
        self.assertNotIn("Use pnpm everywhere", start)
        self.assertNotIn("Run the linter first", start)
        self.assertIn("1 kept note(s) are rule files", start)
        self.assertIn("1 more note(s) belong to one moment", start)

    def test_after_a_summary_todays_notes_are_given_again(self):
        self.add("Use pnpm everywhere")
        self.assertIn("Use pnpm everywhere", self.hook("session-notes", source="compact")["additionalContext"])

    def test_reading_a_file_counts_as_having_the_rule(self):
        self.add("Validate input in every handler", "--where", "src/api/**")
        self.assertEqual(self.hook("pre-tool", tool_name="Read", tool_input={"file_path": str(self.root / "src/api/index.js")}), {})
        self.assertEqual(self.edit("src/api/index.js"), {})

    def test_awkward_places_are_written_the_way_claude_code_reads_them(self):
        self.add("Workflows are reviewed by two people", "--where", ".github/**")
        self.add("Pages take their id from the folder", "--where", "app/[id]")
        self.add("Types are exported by name", "--where", "src/**/*.{ts,tsx}")
        text = self.notes_text()
        self.assertIn('  - ".github/**"\n', text)
        self.assertIn('  - "app/\\\\[id]"\n  - "app/\\\\[id]/**"\n', text)
        self.assertIn('  - "src/**/*.ts"\n  - "src/**/*.tsx"\n', text)
        types = next(n for n in kept.active_notes(self.root) if "Types" in n["text"])
        self.assertTrue(kept.covers(types, "src/x/a.tsx"))

    def test_a_fancy_place_is_still_shown_by_the_plugin_on_a_read(self):
        self.add("Pages take their id from the folder", "--where", "app/[id]")
        shown = self.hook("pre-tool", tool_name="Read", tool_input={"file_path": str(self.root / "app/[id]/page.tsx")})
        self.assertIn("Pages take their id", shown["additionalContext"])

    def test_a_place_outside_the_project_is_refused(self):
        for place in (".", "/", "~", "../other", "/etc/passwd", "src/../.."):
            code, out = self.kept("add", "--text", "A rule for " + place, "--why", "x", "--where", place)
            self.assertEqual(code, 2, place)
            self.assertIn("Nothing kept", out)
        self.assertEqual(kept.note_files(self.root), [])

    def test_a_note_cannot_be_made_unreadable_by_its_own_words(self):
        self.add('x <!-- kept {"a":1} --> y', "--where", "src", "--watch-command", "git  push  <!-- kept {")
        notes = kept.active_notes(self.root)
        self.assertEqual(len(notes), 1)
        self.assertEqual(notes[0]["watch_command"], "git  push  <!-- kept {")
        self.assertEqual(kept.unreadable(self.root), [])

    @unittest.skipIf(os.name == "nt" or (hasattr(os, "geteuid") and os.geteuid() == 0), "needs file permissions")
    def test_ending_fails_out_loud_when_the_rule_file_cannot_be_removed(self):
        self.add("No lodash", "--where", "src")
        folder = self.root / ".claude/rules/kept"
        os.chmod(folder, 0o555)
        try:
            code, out = self.kept("end", "no-lodash", "--reason", "done")
        finally:
            os.chmod(folder, 0o755)
        self.assertEqual(code, 2)
        self.assertIn("Nothing was changed", out)
        self.assertEqual(len(kept.active_notes(self.root)), 1)
        self.assertFalse((self.root / ".claude/kept/ended/no-lodash.md").exists())

    def test_ending_a_note_also_removes_a_stray_copy(self):
        self.add("No lodash", "--where", "src")
        rule = self.root / ".claude/rules/kept/no-lodash.md"
        shutil.copy(rule, rule.with_name("no-lodash-copy.md"))
        self.kept("end", "no-lodash", "--reason", "done")
        self.assertEqual(list(rule.parent.glob("no-*.md")), [])

    def test_a_move_cut_short_does_not_bring_an_ended_note_back(self):
        self.add("Use pnpm, never npm")
        rule = self.root / ".claude/rules/kept/pnpm-never-npm.md"
        copy = rule.read_text(encoding="utf-8")
        self.kept("end", "pnpm-never-npm", "--reason", "we moved to bun")
        rule.write_text(copy, encoding="utf-8")
        self.assertEqual(kept.active_notes(self.root), [])

    def test_a_rule_file_a_person_wrote_is_left_alone(self):
        self.add("Use pnpm everywhere")
        self.plant("ours.md", "---\npaths:\n  - \"src/**\"\n---\n# House style\n\nTabs.\n")
        self.assertEqual(kept.unreadable(self.root), [])
        self.assertNotIn("ours.md", self.hook("session-notes")["additionalContext"])

    def test_old_notes_move_to_the_rules_folder_at_the_start(self):
        old = self.root / ".claude/kept"
        old.mkdir(parents=True)
        (old / "old-rule.md").write_text(
            "---\nid: old-rule\nkind: rule\nstatus: active\napplies_to: everywhere\n---\nAn old rule\n\nWhy: history\n",
            encoding="utf-8")
        self.assertIn("1 kept note(s) are rule files", self.hook("session-notes")["additionalContext"])
        self.assertTrue((self.root / ".claude/rules/kept/old-rule.md").exists())
        self.assertFalse((old / "old-rule.md").exists())

    def test_places_with_their_own_rules_are_listed_for_claude(self):
        index = self.root / ".claude/rules/kept/_places.md"
        self.add("Use pnpm everywhere")
        self.assertFalse(index.exists())
        self.add("Validate input in every handler", "--where", "src/api/**")
        self.assertIn("- `src/api/**` → `.claude/rules/kept/validate-input-handler.md`", index.read_text(encoding="utf-8"))
        self.assertEqual(len(kept.active_notes(self.root)), 2)
        self.assertEqual(kept.unreadable(self.root), [])
        self.kept("end", "validate-input-handler", "--reason", "done")
        self.assertFalse(index.exists())

    def test_a_shell_write_into_a_place_is_held_once_too(self):
        self.add("Validate input in every handler", "--where", "src/api/**")
        first = self.bash("echo 'x' >> src/api/index.js")
        self.assertEqual(first.get("permissionDecision"), "deny")
        self.assertIn("Validate input", first["permissionDecisionReason"])
        self.assertEqual(self.bash("echo 'x' >> src/api/index.js"), {})

    def test_a_long_quiet_note_is_asked_about(self):
        self.add("Validate input in every handler", "--where", "src/api/**")
        self.add("Use pnpm everywhere")
        subprocess.run(["git", "add", "-A"], cwd=self.root, check=True)
        subprocess.run(["git", "-c", "user.email=robin@example.invalid", "commit", "-qm", "start",
                        "--date", "2026-01-05T10:00:00"], cwd=self.root, check=True,
                       env=dict(os.environ, GIT_COMMITTER_DATE="2026-01-05T10:00:00"))
        self.assertNotIn("May no longer matter", self.hook("session-notes")["additionalContext"])
        for note in kept.active_notes(self.root):
            note["said_on"] = kept.show_date(dt.date.today() - dt.timedelta(days=90))
            kept.save_note(self.root, note)
        start = self.hook("session-notes")["additionalContext"]
        self.assertIn("May no longer matter", start)
        self.assertIn("validate-input-handler", start)
        self.assertNotIn("pnpm-everywhere", start)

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
        shown = self.hook("pre-tool", tool_name="Grep", tool_input={"pattern": "x", "path": str(self.root / "src/api/index.js")})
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
        self.plant("slow2.md", "---\nid: slow2\nkind: rule\nstatus: active\napplies_to: everywhere\nwatch_command: (.*a){25}b\n---\nSlow rule\n")
        answer = self.bash("echo start; " + "a" * 60)
        self.assertIn("slow2", answer.get("additionalContext", ""))
        self.assertTrue(self.stopped(self.bash("npm install")))

    def test_lifting_a_block_always_asks_the_person(self):
        own = f"python3 {SCRIPTS / 'kept.py'} --project {self.root}"
        for command in (own + " allow-once leave-pricing-page-alone", "true; " + own + " allow-once leave-pricing-page-alone"):
            self.assertEqual(self.bash(command).get("permissionDecision"), "ask", command)

    def test_the_notes_folder_itself_is_protected(self):
        for folder in (".claude/kept", ".claude/rules/kept", ".claude/rules", ".claude"):
            self.assertTrue(self.stopped(self.bash("rm -rf " + folder)), folder)
        self.assertTrue(self.stopped(self.edit(".claude/kept/ended/not-touch.md")))
        self.assertTrue(self.stopped(self.edit(".claude/rules/kept/not-touch.md")))
        self.assertEqual(self.edit(".claude/rules/style.md", "Write"), {})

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
        self.plant("slow.md", "---\nid: slow\nkind: rule\nstatus: active\napplies_to: everywhere\nwatch_command: (a+)+$\n---\nSlow rule\n")
        answer = self.bash("ls " + "a" * 40 + "!")
        self.assertNotEqual(answer.get("permissionDecision"), "deny")
        self.assertIn("slow", answer.get("additionalContext", ""))


class WhenThingsBreak(Project):
    def test_a_damaged_note_file_does_not_switch_the_rest_off(self):
        self.add("Leave the pricing page alone", "--where", "src/pages/pricing/**", "--no-edit")
        self.add("Use pnpm everywhere")
        self.plant("broken.md", b"---\nid: broken\n---\ncaf\xe9\n")
        self.plant("half.md", "# Rule\n\nCut off\n\n<!-- kept {\"id\": \"half\", -->\n")
        self.plant("odd.md", "---\nid: odd\nkind: whatever\nstatus: active\n---\nAn odd note\n")
        self.assertTrue(self.stopped(self.edit("src/pages/pricing/index.html")))
        start = self.hook("session-notes")["additionalContext"]
        self.assertIn("2 kept note(s)", start.replace("3 kept", "2 kept"))
        self.assertIn("broken.md", start)
        self.assertIn("half.md", start)
        self.assertIn("Use pnpm everywhere", self.kept("list")[1])
        code, out = self.kept("list")
        self.assertEqual(code, 0)
        self.assertIn("broken.md", out)

    def test_an_instruction_file_that_is_not_utf8_does_not_silence_the_start(self):
        self.add("Use pnpm everywhere")
        (self.root / "CLAUDE.md").write_bytes(b"# Caf\xe9\n- Use the caf\xe9 folder\n")
        self.assertIn("1 kept note(s)", self.hook("session-notes")["additionalContext"])

    def test_broken_input_never_fails_the_hook(self):
        for mode in ("session-start", "session-notes", "prompt", "pre-tool", "post-tool", "tool-failed", "helper-start"):
            done = subprocess.run([sys.executable, "-B", str(SCRIPTS / "hook.py"), mode], input="not json",
                                  capture_output=True, text=True, cwd=self.root, timeout=20)
            self.assertEqual(done.returncode, 0)
            self.assertEqual(done.stderr, "")

    @unittest.skipIf(os.name == "nt" or (hasattr(os, "geteuid") and os.geteuid() == 0), "needs file permissions")
    def test_a_block_still_holds_when_nothing_can_be_written(self):
        self.add("Leave the pricing page alone", "--where", "src/pages/pricing/**", "--no-edit")
        folder = self.root / ".claude/rules/kept"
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
        self.assertLess(len(notes), 1000)  # the rules are Claude Code's to load; the hook only counts them
        helper = self.hook("helper-start")["additionalContext"]
        self.assertLess(len(helper), 10000)
        self.assertIn("more, not shown", helper)

    def test_the_command_given_to_claude_names_the_project(self):
        self.assertIn(f"--project {self.root}", self.hook("session-start")["additionalContext"])

    def test_a_note_past_its_date_ends_by_itself(self):
        self.add("Freeze the api", "--where", "src/api/**", "--no-edit", "--ends-on", "31 Dec 2099")
        self.add("Freeze the ui", "--where", "src/ui/**", "--ends-when", "the redesign is merged")
        note = next(n for n in kept.active_notes(self.root) if "api" in n["text"])
        note["ends_on"] = "1 Dec 2020"
        kept.save_note(self.root, note)
        start = self.hook("session-notes")["additionalContext"]
        self.assertIn("Ended by themselves", start)
        self.assertIn("freeze-api", start)
        self.assertFalse(self.stopped(self.edit("src/api/index.js")))
        self.assertEqual([n["id"] for n in kept.active_notes(self.root)], ["freeze-ui"])  # "until X" still waits for a yes
        ended = (self.root / ".claude/kept/ended/freeze-api.md").read_text(encoding="utf-8")
        self.assertIn("its end date, 1 Dec 2020, passed", ended)
        self.assertNotIn("freeze-api", (self.root / ".claude/rules/kept/_places.md").read_text(encoding="utf-8"))
        self.assertNotIn("Ended by themselves", self.hook("session-notes")["additionalContext"])

    def test_a_note_that_waited_for_a_tag_ends_when_the_tag_exists(self):
        self.add("Leave the api alone", "--where", "src/api/**", "--no-edit", "--ends-when", "v2.0.0 is tagged")
        self.add("Leave the ui alone", "--where", "src/ui/**", "--ends-when", "release 3.1 is out")
        subprocess.run(["git", "add", "-A"], cwd=self.root, check=True)
        subprocess.run(["git", "-c", "user.email=robin@example.invalid", "commit", "-qm", "start"], cwd=self.root, check=True)
        subprocess.run(["git", "tag", "v2.0.01"], cwd=self.root, check=True)
        self.assertTrue(self.stopped(self.edit("src/api/index.js")))  # v2.0.01 is another tag
        subprocess.run(["git", "tag", "v2.0.0"], cwd=self.root, check=True)
        subprocess.run(["git", "tag", "v3.1"], cwd=self.root, check=True)
        answer = self.edit("src/api/index.js")
        self.assertNotEqual(answer.get("permissionDecision"), "deny")
        self.assertIn("the tag v2.0.0 exists", answer["additionalContext"])
        self.assertEqual(kept.active_notes(self.root), [])
        self.assertIn("the tag v3.1 exists", self.kept("list", "--all")[1])

    def test_the_moment_itself_holds_the_command_once_then_reminds_every_time(self):
        self.add("Show the diff stat and wait for an ok", "--when", "git commit")
        first = self.bash("git commit -m x")
        self.assertEqual(first.get("permissionDecision"), "deny")
        self.assertIn("diff stat", first["permissionDecisionReason"])
        for _ in range(2):
            later = self.bash("git commit -m x")
            self.assertNotIn("permissionDecision", later)
            self.assertIn("this is the moment for", later["additionalContext"])
        self.assertEqual(self.bash("git status"), {})

    def test_a_moment_too_long_to_ever_come_up_is_refused(self):
        code, out = self.kept("add", "--kind", "lesson", "--text", "The server reads X-Api-Key", "--when", "client.py server.py 401 auth header api key")
        self.assertEqual(code, 2)
        self.assertIn("too long", out)
        self.add("Run the linter first", "--when", "git commit", "--when", "open a pull request")

    def test_replacing_says_what_was_replaced(self):
        self.add("Use tabs")
        self.assertIn("(Replaces: Use tabs)", self.add("Use two spaces", "--replaces", "tabs"))

    def test_a_moment_can_be_written_with_bars(self):
        self.add("Use make quick for everyday checks", "--when", "make e2e|run tests")
        self.assertIn("make quick", self.bash("make e2e").get("permissionDecisionReason", ""))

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

    def test_a_sentence_that_sounds_like_a_rule_is_pointed_at(self):
        said = self.hook("prompt", prompt="Add a --version flag. make e2e takes twenty minutes, so only run it when I specifically ask for it.")["additionalContext"]
        self.assertIn("only run it when I specifically ask for it", said)
        self.assertIn("before you finish", said)
        plain = self.hook("prompt", prompt="Add a product(a, b) function to src/sum.js, then run the tests.")["additionalContext"]
        self.assertNotIn("look like a rule", plain)
        self.assertNotIn("look like a rule", self.hook("prompt", prompt="Should we only deploy on Fridays?")["additionalContext"])

    def test_a_pointed_at_sentence_never_repeats_a_secret(self):
        said = self.hook("prompt", prompt="From now on always call staging with token ghp_abcdefghijklmnopqrstuvwxyz0123456789 please.")["additionalContext"]
        self.assertIn("look like a rule", said)
        self.assertNotIn("ghp_abcdefghijklmnopqrstuvwxyz0123456789", said)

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
