"""Project Control page and its read API."""

from fastapi import APIRouter, Request

from frontend.access import CONTEXT_HEADER, read
from frontend.catalog import Platform
from frontend.components import table

api = APIRouter(prefix="/api/v1/workspace", tags=["Project Control"])
CONTEXT_PARAMETER = {
    "parameters": [
        {
            "name": CONTEXT_HEADER,
            "in": "header",
            "required": True,
            "description": "Noncredential context from the current local workspace page.",
            "schema": {"type": "string", "pattern": "^[a-f0-9]{32}$"},
        }
    ]
}


@api.get("/control/observability", openapi_extra=CONTEXT_PARAMETER)
def observability(request: Request) -> dict:
    # Authorize first: the snapshot reads files and must not hold the database transaction.
    read(request, Platform.CONTROL, lambda _records, _binding: None)
    return request.app.state.observability.snapshot()


def _table(
    title: str, key: str, columns: tuple[str, ...], note: str = "", *, phone: str = ""
) -> str:
    """A table that observability.js fills; it reads the column names for the phone layout."""
    rows = table(title, columns, (), phone=phone, body=f' data-rows="{key}"')
    return f"""<section class="panel"><h2>{title}</h2>{f"<p>{note}</p>" if note else ""}{rows}</section>"""


def page() -> str:
    return f"""<link rel="stylesheet" href="/workspace-static/observability.css">
    <div data-observability aria-busy="true">
      <div class="obs-bar"><p role="status" data-obs-status>Loading measurements…</p>
        <div class="actions"><button class="button button--secondary" type="button" data-obs-refresh>Refresh now</button>
        <button class="button button--secondary" type="button" data-obs-pause>Pause updates</button></div></div>
      <div data-obs-body hidden>
        <section class="panel"><h2>Needs attention</h2><ul class="obs-attention" data-obs-attention></ul></section>
        <section class="section"><h2>Resources</h2>
          <p class="hint" data-obs-window></p>
          <div class="obs-charts" data-obs-charts></div></section>
        {_table("Services", "services", ("Service", "State", "Detail"))}
        {_table("Engines", "engines", ("Engine", "Runtime", "Detail", "Development"), "Runtime shows whether the packages an engine needs are installed at the pinned versions. It does not measure reconstruction quality.")}
        {_table("Response times", "routes", ("Route", "Requests", "Typical", "95% within", "Slowest", "Refused", "Failed"), "The slowest routes since start, from up to 256 recent responses each.", phone="compact")}
        <section class="panel"><h2>Reconstruction runs</h2><dl class="details-list" data-obs-runs></dl>
          <ul class="obs-attention" data-obs-failures></ul></section>
        {_table("Errors and causes", "errors", ("Code", "Count", "Last route", "Cause", "Next step"), "Refused and failed requests since start.")}
        {_table("Recent warnings", "log", ("Time", "Level", "Event", "Detail"), "The full log is <code>logs/menuar.jsonl</code> in the workspace folder. Search it with <code>python -m backend.diagnose</code>.")}
        {_table("Security", "security", ("Control", "State", "Detail"))}
        {_table("Storage", "storage", ("Area", "Size", "Files"), phone="compact")}
        {_table("Engine packages", "packages", ("Package", "State", "Version", "Detail"))}
      </div>
    </div>
    <script type="module" src="/workspace-static/observability.js"></script>"""
