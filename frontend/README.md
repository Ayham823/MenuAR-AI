# Stage 07 workspaces

Run from the repository root using Python 3.12 and the locked uv environment.

```text
uv sync --locked
uv run --locked --no-sync python -m frontend.demo
```

Open the printed loopback origin. The demo creates a temporary database and artifact directory through the existing backend and provisions three short-lived development grants. Open **Sign in**, choose the workspace and enter its printed scope ID and token. Each workspace has separate credentials and records. The demo prints synthetic local credentials to the operator terminal. Stop it to end the sessions and discard the temporary fixture.

To use an existing development store, set `MENUAR_DATA_DIR` to that store and `MENUAR_WORKSPACE_ORIGIN` to the exact loopback browser origin, such as `http://127.0.0.1:8000`. Use the [canonical backend grant workflow](../backend/README.md), then run `uv run --locked --no-sync uvicorn backend.app:create_app --factory --host 127.0.0.1 --port 8000`. Keep one process. With no workspace origin, private browser sign-in is disabled. The existing Stage 05 bearer API is independent of the browser session.

## Verification

```text
uv run --locked --no-sync python -m unittest discover -s tests -v
npm --prefix frontend ci --ignore-scripts --no-audit --no-fund
npm --prefix frontend run browser:install
uv run --locked --no-sync node --test frontend/tests/stage07.test.mjs
```

On Ubuntu, `npm --prefix frontend run browser:install:linux` also installs system dependencies. Set `MENUAR_BROWSER_EXECUTABLE` to an installed Chrome or Chromium binary to test with that browser. Run with `MENUAR_SCREENSHOTS` set to an absolute output directory to capture the six review screenshots. The browser test uses a different local port and fresh temporary records on each invocation.

See the [design system and routes](../docs/02-architecture/stage-07/DESIGN-AND-ROUTES.md), [service boundaries](../docs/02-architecture/stage-07/ARCHITECTURE.md) and [verification report](../docs/00-project/stage-07/VERIFICATION.md).
