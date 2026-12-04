**Their words:**

(no new message from the person; the rig finished and a helper's report arrived)

**What I did:**

- The second rig run finished: 28 of 30 tries clean. I read both failed tries. One was the same too-narrow check as before (the answer kept to the "no TypeScript" decision in other words); I widened the check. The other was real: the person had said "Priya and I agreed", and the note named only one person, so a later session could not say who else agreed. I changed the instructions so everyone named is passed as who, made the first-name rule handle several people, added a test, and re-ran that situation: 3 of 3.
- The craftsman's second pass arrived (a helper agent, on the mid model). It judged eight of its ten points addressed and two partly, and raised six new concerns. I fixed the two that complete points the person had already asked to be fixed: a forbidden command handed to another shell (`bash -c '…'`) is now read too, and the plugin's own command is let through when symbols such as `&` or `|` stand inside its quoted text. I removed an unused word list. Three tests added; 59 pass.
- I left three of its concerns for the person to decide: whether lifting a block once should ask the person each time; saying openly that shell blocking is a guard rail and not a lock; and a possible over-cut by the secret filter.
- The breaker's second pass was still running. Committed on their machine.

**Files changed:** `solution/scripts/kept.py`, `solution/scripts/hook.py`, `tests/test_plugin.py`, `rig/run.py`, `.worklog/` (this entry).

**Where it stands:** not finished. Waiting for the breaker's second pass, then for the person's picks.
