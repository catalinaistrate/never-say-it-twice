**Their words:**

> i would like to build thia ina. way that is usefull for me and inline with Constantin\s thinking based on what you see in the chalalnge design

**What I did:**

- I wrote the direction into `docs/DECISIONS.md`, with the lesson that I should have shown both designs before building on 4 Dec 2026.
- I tried, on the cheapest model and without the plugin, whether Claude Code loads rule files from `.claude/rules/kept/` by itself and loads a folder rule only in that folder. It does. I also tried whether the plugin's one machine line at the end of a file is shown to Claude. It is not.
- I rebuilt the storage: a note that applies is a rule file in `.claude/rules/kept/` with Claude Code's own `paths:`; notes for a moment and ended notes stay in the plugin's folder. Each note now says where it came from, with the person's own words. The start of a session no longer reads the rules out. The "Kept:" line is written by the plugin. A changed block is said out loud. A rule that stops a command is always in view. Long-quiet notes are asked about.
- I updated the tests (66 became 91) and the rig (ten situations became twelve: a blocked command is not recommended either; the rule holds with the plugin off).
- The rig, in real sessions on the mid model, gave 34 of 36: with the plugin off, a folder rule was missed twice. I watched plugin-off sessions and found that Claude Code loads a folder rule only when a file is opened with its Read tool, not when Claude works through the shell. I added a short always-loaded list of places that have rules, and made the plugin hold a shell write once. Second run: 36 of 36.
- Two helper agents on the mid model (the breaker and the craftsman) read and ran the redesign. They reported about twelve faults in my new code. I fixed them, each with a test. They have not read the fixes.
- I tried the install from a fresh copy in a separate throwaway settings folder: marketplace added, plugin installed, the installed copy worked. The owner's own Claude settings were not touched.
- I rewrote the README and `docs/STATE.md` for the new design and committed locally. Nothing was sent to GitHub.

**Files changed:**

- solution/scripts/kept.py
- solution/scripts/hook.py
- tests/test_plugin.py
- rig/run.py
- README.md
- docs/DECISIONS.md
- docs/STATE.md
- .claude-plugin/marketplace.json

**Where it stands:**

Done for the redesign: tests 91 of 91, rig 36 of 36, hand-in check clean. Waiting for the owner on: whether a rule past its end date should end by itself; her own half hour with the plugin; the public repo and the video.
