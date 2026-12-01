# Disposable fixture server

Starts the canonical backend on a temporary loopback port. Seeds separate Research and Control scopes with labelled synthetic sessions and keeps their read grants server-side. The fixture prints only the origin. Run from the repository root with `uv run --locked --no-sync python -m frontend.demo`.

See the [workspace runbook](README.md) for verification commands.
