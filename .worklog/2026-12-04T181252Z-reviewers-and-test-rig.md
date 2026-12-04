**Their words:**

> do that and maybe create yourself 2 agents that are engineeris with expericen to help you read the code, etc and give feedback

> use lower model when possible and also on what projetc are you testing?

**What I did:**

- I wrote two reviewer agents into `.claude/agents/`: the breaker (a reliability engineer who looks for what breaks by running the scripts with awkward input) and the craftsman (an engineer who knows Claude Code plugins and questions the technical choices I made alone). Both read and propose only.
- I started both as helper agents on the current code. I did not set a model for them, so they ran on the top model; I had not told the person that. After their second message I set both agent files to the mid model for every later run. The two runs already going were left to finish. Their reports had not arrived when I wrote this.
- I built a test rig, `rig/run.py`: ten staged situations (one or two per job of the challenge, plus "never keep a secret" and "do not re-propose a rejected idea"), each played three times in real Claude sessions with only the plugin loaded, on the mid model, each checked by plain code.
- I answered what the tests run on: small throwaway projects the rig creates in a temporary folder and deletes (a made-up "demo shop" of three to five files), never a real project and never anyone's data.
- First rig result: 29 of 30 tries clean. I read the one failed try: the answer said it kept to the earlier decision ("no TypeScript") and did not propose it, so the check was too narrow, not the plugin wrong. I widened that check. I have not re-run it.
- I wrote the three decisions into `docs/DECISIONS.md` (lower models, the two reviewers, rig before more features) and committed on their machine. Nothing was pushed.

**Files changed:** `.claude/agents/breaker.md`, `.claude/agents/craftsman.md`, `rig/run.py`, `.gitignore`, `docs/DECISIONS.md`, `.worklog/` (this entry).

**Where it stands:** not finished. Waiting for the two reviewers' reports; then the person picks what gets fixed.
