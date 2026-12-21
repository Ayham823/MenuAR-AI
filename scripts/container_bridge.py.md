# Container browser bridge

The host bridge binds only IPv4 loopback. A bounded number of Docker exec processes carry raw
browser bytes to the container's own IPv4 loopback. HTTP headers and the requested origin are
preserved. The container has no published network port. Docker operator access is required.

## Local Docker workflow (DEV-02, Q12)

Use Python 3.12 on the host and Docker Compose v2+ with BuildKit and Linux amd64 containers.
From the repository root, use a stable Compose project name and data directory. On Windows
use the same WSL checkout and Docker Desktop integration across starts.

```sh
python -m scripts.container_bridge --start
```

This builds only the workspace, creates the local delivery and runs directories if needed,
waits for health, verifies the running image ID and records it under the ignored
`.local/docker/<project>.id`. Leave the relay open and visit http://127.0.0.1:8765/ai/studio
or http://127.0.0.1:8765/control. Ctrl+C closes the relay. Use `docker compose down`
to stop and remove the container while keeping the named volume. Never add `--volumes`
to a real workspace. To reopen without downloading or building:

```sh
python -m scripts.container_bridge --offline
```

This requires the recorded local image, the delivery directory, existing named volume and the same Docker context.
It checks the image ID before start and after readiness. A local image ID identifies the
prepared build, not a published registry manifest. Changes in the checkout require a new
`--start`. A missing or replaced image requires rebuilding. Running without flags connects
the relay to an already running workspace.

| Location | Purpose |
| --- | --- |
| workspace-data at /data | Per-device SQLite, launcher identity and local state |
| MENUAR_DATA at /deliveries | Read-only restored packages and registry |
| Image | Application, queue, level ledger, pinned delivery metadata and six reviewed source reports |
| [engines profile](engines.py.md) | On-demand processing with a separate writable runs directory |

Offline mode serves the catalog and locally prepared packages. It does not download originals,
synchronize live databases or restore an absent volume. Check the selected project and
`docker compose config --volumes` before switching directories or Docker contexts.
Back up private state independently. An image rebuild cannot recover a deleted volume.

CI uses a disposable project for cold build, HTTP probes, restart and recreation with no pull.
It verifies the identity file and prior SQLite grants by comparing a digest without printing
credentials. Windows tests cover host command construction and filesystem behavior.
