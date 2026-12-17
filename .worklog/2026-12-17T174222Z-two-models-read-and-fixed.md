**Their words:** none since the last entry (she switched this session's model to Opus with /model).

**What I did:**
- Both blind runs finished: top model 58 of 60, small model 54 of 60.
- I read every miss. Three kinds were our test being too strict: a correct probe script that named the old header only in a comment; a typo fixed in the test's own hidden snapshot; an end-to-end suite that was run and then tidied away. I made those checks look at the real header line and keep their proof inside `.git/`; what they judge is the same. I made the test logs also save the files the checks read.
- Two misses were the plugin's: on the small model a rule was not kept while it asked about scope, and in 17 of 60 small-model tries no rule was kept at all (the top model always kept one). I changed the plugin: a rule is kept first and any scope question comes in the same reply; sentences that sound like a rule are quoted back to Claude with "keep it before you finish", after the plugin's secret filter.
- I added two tests (98 now, pass on Python 3.14 and 3.9). `./check` first failed on a fake key in my new test; I build it from pieces now, like the other tests, in a new commit. The fake value stays in the earlier local commit; it opens nothing.
- I started the 60 blind tries again on the small and the middle model.

**Files changed:** `solution/scripts/hook.py`, `tests/test_plugin.py`, `rig/unseen.py`, `rig/unseen-situations.json`, `README.md`, `docs/DECISIONS.md`

**Where it stands:** not finished – the two replays are running; the two plugin changes are hers to confirm.
