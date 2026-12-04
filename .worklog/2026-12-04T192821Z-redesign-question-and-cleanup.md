**Their words:**

> what would take to redisgin with the "correct"1 and why did we not do it form the beginning? 
>
> One of the test sessions ran the library's own tool, which downloaded its test packages from the internet into the temporary folder. It happened before any rule existed, in the throwaway copy only. = can you delete it

**What I did:**

- Deleting: I looked first, then deleted the downloaded packages from the throwaway copy of the library (its `.venv` folder, 155 MB, and its test cache). I found that the same tool also keeps copies in a shared download cache in the person's home folder, which has existed since June 2026 and holds their older files too; about 6,700 of its files are from today. I did not touch that cache and asked whether to clear today's part, because it is shared with their other work.
- Why not from the beginning: I answered plainly. On the first evening I chose to keep the rules in the plugin's own folder and did not put the other way – Claude Code's own rule files – in front of the person as an option. My reasons were control over when a rule shows, room for who/when/why/until, and blocking; I had not checked how far the built-in way goes. Neither reviewer questioned it. I also said that "correct" is my reading of the challenge, not something its author said.
- What a redesign takes: I described it (each rule becomes a file Claude Code loads by itself; the plugin keeps the capturing, ending, blocking, lessons and moments), named what must be checked first, and estimated about a day including re-testing, against half a day for the copy approach, which leaves every rule in two places. I recommended a short experiment before deciding.
- I changed no plugin code.

**Files changed:** `.worklog/` (this entry only). Outside this repo: deleted `.venv` and `.pytest_cache` in the temporary copy of the test library.

**Where it stands:** waiting for the person: the experiment, the shared cache, and the picks from the two lists.
