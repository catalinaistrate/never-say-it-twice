**Their words:** we need to finaliz this challange, run it on both

**What I did:**
- I gave the blind test script a separate log folder for each model, so the two runs do not overwrite each other, and wrote the decision into `docs/DECISIONS.md` (17 Dec 2026).
- I checked which model names work from the command line: the small one (Haiku), the top one (Fable) and Opus all answered.
- I started the 20 unseen situations, three tries each, on the small model and on the top model, in the background. They are still running.
- I ran the daily tracker health check from her setup: all five routines ran this morning and ended "REFRESH OK". A helper on the small model is reading the data dates and the backup date.

**Files changed:** `rig/unseen.py`, `docs/DECISIONS.md`

**Where it stands:** not finished – both test runs are still going; results and what they mean come in the next reply.
