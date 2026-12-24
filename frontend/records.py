"""Panels that ``workspace.js`` fills with scoped records of the current workspace.

The markup here is the contract with that script: attributes and element ids stay as they are.
Nothing is read on the server, so a page never carries record contents in its HTML.
"""

from html import escape

from frontend.catalog import RECORD_LABELS
from frontend.components import panel

SCRIPT_NEEDED = (
    "<noscript><p>JavaScript is needed to load scoped records in this view.</p></noscript>"
)


def sessions(address: str, *, optional: bool = False) -> str:
    """Latest capture sessions. An optional panel stays hidden while there are none."""
    return panel(
        "Recent sessions",
        f"""<div data-sessions="{escape(address, quote=True)}" aria-busy="true" data-pending>
          <p class="load-message" role="status">Loading sessions…</p><ul class="record-list" hidden></ul>
          <button class="button button--secondary" type="button" data-retry hidden>Retry</button>
          {SCRIPT_NEEDED}
        </div>""",
        kind="panel--optional" if optional else "",
    )


def lookup(kind: str) -> str:
    label = escape(RECORD_LABELS[kind])
    return f"""<details class="panel advanced" data-advanced-lookup>
        <summary>Advanced: look up a {label.lower()} record by ID</summary>
        <p class="panel-kicker">For development records only. Links from recent records open this automatically.</p>
        <form class="lookup" data-lookup="{escape(kind)}" method="get">
          <div class="field"><label for="record-id">{label} ID</label><input id="record-id" name="record" required
             pattern="[a-f0-9]{{32}}" maxlength="32" autocomplete="off" spellcheck="false"
             aria-describedby="record-hint"><small id="record-hint">Enter the 32-character ID from your scope.</small></div>
          <button class="button" type="submit">Look up</button>
        </form><p class="load-message" role="status" data-lookup-status>Enter an ID to look up a development record.</p>
        <dl class="details-list" data-record-output hidden></dl>
        {SCRIPT_NEEDED}
        </details>"""


# The one registered synthetic run has a capture part and an evaluation part. Studio, Sessions,
# Research and Training show a whole part; every other page shows only the rows it is about.
INTEGRATION = {
    "/ai/studio": ("Synthetic capture and evidence", "capture", ()),
    "/ai/research": ("Synthetic training and evaluation", "evaluation", ()),
    "/ai/compare": (
        "Synthetic baseline comparison",
        "evaluation",
        ("Validation MAE", "Identity baseline MAE"),
    ),
    "/ai/evolution": (
        "Synthetic candidate review",
        "evaluation",
        ("Candidate", "Candidate artifact"),
    ),
    "/control/sessions": ("Synthetic capture and evidence", "capture", ()),
    "/control/training": ("Synthetic checkpoint and resume", "evaluation", ()),
    "/control/pipelines": ("Synthetic worker job", "capture", ("Worker job", "Adapter")),
    "/control/capture-scale": (
        "Synthetic capture geometry",
        "capture",
        ("Geometry", "Physical scale, final reconstruction and AR"),
    ),
    "/control/quality": ("Synthetic revision evidence", "capture", ("Preview result", "Geometry")),
    "/control/models": ("Synthetic model registration", "capture", ("Model registration",)),
    "/control/configurations": ("Synthetic configuration pin", "capture", ("Configuration",)),
    "/control/datasets": (
        "Synthetic dataset lineage",
        "evaluation",
        ("Dataset revision", "Training and validation", "Dataset artifact"),
    ),
    "/control/rdls": ("Synthetic learning targets", "evaluation", ("Training and validation",)),
    "/control/experiments": (
        "Synthetic evaluation report",
        "evaluation",
        ("Validation MAE", "Identity baseline MAE", "Experiment artifact"),
    ),
}


def integration(address: str) -> str:
    """Synthetic run evidence of one page; hidden while no synthetic run is registered."""
    title, part, rows = INTEGRATION[address]
    only = f' data-only="{escape("|".join(rows), quote=True)}"' if rows else ""
    return panel(
        title,
        f"""<div data-integration="{part}"{only} aria-busy="true" data-pending>
        <p role="status">Loading integration evidence…</p>
        <dl class="details-list" data-integration-details hidden></dl>
        <ul class="record-list" data-integration-images hidden></ul>
        <button class="button button--secondary" type="button" data-refresh hidden>Retry</button>
        </div>""",
        kind="panel--optional",
    )
