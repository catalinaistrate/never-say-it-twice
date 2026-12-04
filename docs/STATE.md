# Where this stands

Last changed: 4 Dec 2026. Deadline: Wed 9 Dec 2026, 09:00 CET.

## Built and tried (4 Dec 2026)

- The note store: one small file per rule, decision, rejected idea or lesson, in the project's `.claude/kept/`. A new note that touches an older one is held back until the person says which holds; replacing ends the old one. Secrets and email addresses are cut out before saving.
- Listening: at the start of a session, and again after a long conversation is summarised, Claude gets the notes and the instructions for keeping new ones. A message that sounds like a decision or correction gets an extra nudge.
- "What do you remember": lists everything kept.
- Tried in three separate sessions on a throwaway project, with only the plugin loaded: three remarks made in passing were kept with who, when, why, where and until when; a later session refused to change the frozen page and asked first, used the right install command, and did not re-propose the rejected idea.

## Not built yet

- Bring a rule up only where it belongs (today every active note is shown at session start, with its place named).
- End a rule when its condition is met or the code it names has moved.
- Learn from a failed command without being told.
- Block a rule broken twice.
- Pass the rules to helper agents.
- Our own README (the hand-in check fails until it replaces the brief), demo video, own public repo.

## Open

- None right now; see `docs/DECISIONS.md`.
