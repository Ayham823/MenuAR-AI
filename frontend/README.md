# MenuAR AI local workspaces

Run the explicitly enabled synthetic preview from the repository root with the locked Python environment.

```text
uv sync --locked
uv run --locked --no-sync python -m frontend.demo
```

Open the printed loopback URL in the browser. The preview creates two separate synthetic read scopes in a temporary canonical store. One menu leads to every page; each page still reads through the grant of its own platform. Add `--authored-model --authored-trials` to fill the 3D library and AI Playground with authored examples. The fixture prints the URL only. Its grants stay in the server, and its temporary data is discarded when it exits.

## Use a local development store

Provision a separate canonical `reader` grant for each workspace with the [backend operator workflow](../backend/README.md). The Research grant must be `research/development`. The Control grant must be `control/administration`. To list existing sessions, assign the read grant to the identity that owns those sessions. Configure the local process with these environment variables.

| Setting | Value |
| --- | --- |
| `MENUAR_DATA_DIR` | Existing development store |
| `MENUAR_WORKSPACE_ORIGIN` | Exact loopback origin, for example `http://127.0.0.1:8000` |
| `MENUAR_WORKSPACE_RESEARCH_SCOPE`, `MENUAR_WORKSPACE_RESEARCH_TOKEN` | Server-owned research read grant |
| `MENUAR_WORKSPACE_CONTROL_SCOPE`, `MENUAR_WORKSPACE_CONTROL_TOKEN` | Server-owned control read grant |

```text
uv run --locked --no-sync uvicorn backend.app:create_app --factory --host 127.0.0.1 --port 8000 --no-proxy-headers --no-access-log
```

Run a single process and open its configured address directly. The workspace requires both valid read grants and the exact loopback origin. The transport checks both socket addresses, the listener port, scheme and request headers. Reverse proxies, tunnels and middleware that rewrites connection metadata are unsupported for the preview. Local processes that can connect to the configured loopback interface are within its trust boundary. The canonical Stage 05 bearer API keeps its own authorization.

## Verification

```text
uv run --locked --no-sync python -m unittest discover -s tests -v
npm --prefix frontend ci --ignore-scripts --no-audit --no-fund
npm --prefix frontend run browser:install
uv run --locked --no-sync npm --prefix frontend test
```

The npm command runs the Stage 07, Stage 09 and spatial study checks serially. The CI command uses the same suites and order. Set `MENUAR_TEST_PYTHON` to an absolute locked Python executable if PATH is ambiguous. The fixture prints phase timings and resource counters to stderr. Capture them on failure and keep the failing exit code.

On Ubuntu, `npm --prefix frontend run browser:install:linux` installs browser system dependencies. `MENUAR_BROWSER_EXECUTABLE` can point to an existing Chromium binary. Set `MENUAR_SCREENSHOTS` to an absolute output directory to capture the main pages, the stale-context recovery view and Monitoring at desktop and mobile sizes.

[Design and routes](../docs/02-architecture/stage-07/DESIGN-AND-ROUTES.md) · [Architecture and read API](../docs/02-architecture/stage-07/ARCHITECTURE.md) · [Verification report](../docs/00-project/stage-07/VERIFICATION.md)

[Stage 08 operations and restore](../docs/02-architecture/stage-08/OPERATIONS.md)
