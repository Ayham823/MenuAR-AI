# Execution queue reader

Reads the rows of the single execution queue in `NEXT_WORK.md` (ID, work, state, dependency and the first sentence of the entry condition) for the Control overview. An unreadable file gives an empty list.

Uses the same section and optional closing pipe rules as `scripts.resume.parse_queue`. The reader formats dependencies and blocker descriptions for display. It performs no network calls.

See the [workspace runbook](README.md) for verification commands.
