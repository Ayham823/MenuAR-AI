# Unified log

Writes version 1 JSON lines to `<state>/logs/menuar.jsonl` (2 MiB per file, five files) for the `menuar`, `backend` and `uvicorn.error` loggers, and keeps the latest 100 warnings in memory. Tokens, long opaque strings and the home path are redacted. Exceptions keep their type and code locations, not their message. If the file cannot be written, the server continues and the dashboard reports it.
