# Workspace HTTP entry points

Serves semantic pages and typed workspace reads. Browser scopes come from authenticated grants, and server policies apply before page and API reads.

The Research Studio thumbnail endpoint is scoped to the current authored integration session. Its successful responses use `Cache-Control: no-store`.

See the [workspace runbook](README.md) for verification commands.
