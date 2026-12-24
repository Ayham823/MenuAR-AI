"""AI Studio: capture photos, check their overlap, and the same check on a page of its own.

Element ids of the workbench are the contract with ``capture-pair.js``; the layout around them is
free. Photos stay in the browser: the local server receives reduced grayscale pixels only.
"""

from collections.abc import Sequence
from html import escape

from frontend import records
from frontend.components import (
    ASSETS,
    button,
    level_links,
    more,
    panel,
    state,
    status,
)
from frontend.evolution import VIEWER, model_address, preview, saved_levels
from frontend.library import model_badges, ranked
from frontend.shell import icon

STEPS = (
    ("Capture", "available"),
    ("Overlap analysis", "available"),
    ("Next-view guidance", "heuristic"),
    ("Progressive reconstruction", "prototype"),
    ("Mesh, materials and scale", "unavailable"),
)


def steps() -> str:
    """How far the workflow goes today, with one honest state per step."""
    items = "".join(
        f'<li class="mini-step"><span class="step-number">{number}</span>'
        f"<span>{escape(name)}</span>{status(value)}</li>"
        for number, (name, value) in enumerate(STEPS, 1)
    )
    return f'<ol class="mini-steps" aria-label="AI Studio workflow">{items}</ol>'


def latest_model(saved: Sequence) -> str:
    """Latest saved reconstruction beside the capture; this session's photos are not rebuilt here."""
    if not saved:
        return state(
            "empty",
            "No saved 3D model yet",
            "A model appears here once a reconstruction is packaged and the workspace is started "
            "with <code>--models</code>.",
        )
    item = ranked(saved)[0]
    return f"""{preview(item)}<p><strong>{escape(item.title)}</strong> {model_badges(item.manifest or {})}</p>
      <p class="hint">Latest saved reconstruction. Photos checked here are not reconstructed in the
      browser; that needs a calibrated study.</p>
      <p class="actions">{button(model_address(item.ident), "Open in 3D", "cube")}</p>{VIEWER}"""


def capture_workbench(model: str = "", steps: str = "") -> str:
    """Studio board: photos, analysis, next-view guidance and the 3D pane on one screen.

    Element ids are the contract with capture-pair.js; the layout around them is free.
    """
    model_pane = (
        f'<section class="studio-pane studio-model" aria-labelledby="model-pane-title">'
        f'<h2 id="model-pane-title">{icon("cube")} 3D model</h2>{model}</section>'
        if model
        else ""
    )
    return f"""<div class="studio-board">
    <section class="studio-pane studio-photos" aria-labelledby="photos-title">
      <h2 id="photos-title">{icon("camera")} Photos</h2>
      <div class="dropzone pair-controls">
        <label for="food-photo">Choose the first two JPEGs in capture order</label>
        <input id="food-photo" type="file" accept="image/jpeg,.jpg,.jpeg" multiple
          aria-describedby="pair-limit">
        <p id="pair-limit" class="hint">Up to 8 MiB and 16 megapixels per photo. Originals stay in
        the browser; the local server receives reduced grayscale pixels.</p>
        <p class="actions"><button type="button" id="pair-run" class="button">Check overlap</button>
        <button type="button" id="pair-export" class="button button--secondary" hidden>Save session</button></p>
        <p role="status" id="pair-status">Choose two views to start.</p>
      </div>
      <section id="session-panel" hidden aria-labelledby="session-title">
        <h3 id="session-title">Capture session</h3>
        <p role="status" id="session-coverage"></p>
        <ol id="session-views" class="session-views"></ol>
        <div class="table-scroll" tabindex="0" role="region" aria-label="Overlap between kept photos"><table class="levels" id="session-matrix"></table></div>
        <details class="more"><summary>What linked photos mean</summary><p>Each new photo is
        checked against every kept photo. Linked photos share supported correspondences; this
        shows overlap, not a reconstruction, surface coverage or scale.</p></details>
      </section>
    </section>
    <section class="studio-pane studio-analysis" aria-labelledby="analysis-title">
      <h2 id="analysis-title">{icon("scan")} Analysis</h2>
      <div id="pair-evidence" hidden>
        <div class="pair-grid" aria-label="Compared photos">
          <figure class="pair-figure"><figcaption><h3 id="pair-label-1">Previous photo</h3></figcaption>
            <canvas id="pair-view-1" aria-label="Previous photo and tentative matches"></canvas>
            <p id="pair-metrics-1" class="hint"></p></figure>
          <figure class="pair-figure"><figcaption><h3 id="pair-label-2">New photo</h3></figcaption>
            <canvas id="pair-view-2" aria-label="New photo and tentative matches"></canvas>
            <p id="pair-metrics-2" class="hint"></p></figure>
        </div>
        <details class="more"><summary>Checked pairs and how to read the marks</summary>
          <p>Teal marks meet the provisional epipolar check. Amber marks are tentative. Surface
          coverage and scale remain unknown until calibrated reconstruction.</p>
          <ol id="pair-history"></ol></details>
      </div>
      <p class="pane-empty">Overlap between your photos appears here after the first check.</p>
    </section>
    <aside class="studio-pane studio-guide" aria-labelledby="guide-title">
      <h2 id="guide-title">{icon("flag")} Next view</h2>
      <p id="pair-result" class="guide-result"></p><p id="pair-action" class="guide-action"></p>
      <p id="session-request" class="guide-request"></p>
      <p class="guide-empty">Photograph the same still food from two nearby angles, then check overlap.</p>
      {steps}
    </aside>
    {model_pane}
    </div>
    <details class="panel advanced pair-controls" id="saved-session">
      <summary>Open a saved capture session</summary>
      <label for="pair-summary-file">Approved session or summary JSON</label>
      <input id="pair-summary-file" type="file" accept="application/json,.json">
      <label for="pair-summary-digest">SHA-256 received separately</label>
      <input id="pair-summary-digest" type="text" maxlength="64" autocomplete="off" spellcheck="false">
      <p class="actions"><button type="button" id="pair-import" class="button button--secondary">Open session</button></p>
      <p role="status" id="pair-summary-status"></p><ol id="pair-summary-rows"></ol>
    </details>
"""


def page(context: str, saved: Sequence = ()) -> str:
    known = [ident for ident in saved_levels() if ident[:3] in ("L05", "L06")]
    results = f"<p>Saved results of earlier studies: {level_links(known)}.</p>" if known else ""
    study = more(
        "Progressive reconstruction from a calibrated study",
        "<p>Prepare a calibrated study from a saved capture session, then open its before and after "
        "revisions in the interactive 3D inspector. Run locally:</p>"
        "<p><code>uv run --locked --no-sync python -m scripts.review_viewer study</code></p>"
        + results,
        kind="panel advanced",
    )
    diagnostics = panel(
        "Local image diagnostics",
        """<div data-capture-diagnostics hidden>
            <p id="capture-png-limits">Choose a PNG up to 2 MiB and 1024 × 1024 pixels.
            Analysis stays in this browser tab. Dark pixels have luma below 35,
            and bright pixels have luma above 225, on a 0–255 scale.</p>
            <label for="capture-png">PNG image</label>
            <input id="capture-png" type="file" accept="image/png,.png"
              aria-describedby="capture-png-limits" disabled>
            <p role="status" data-capture-result></p>
            </div>""",
    )
    return f"""<div id="food-pair" class="studio-workbench" data-context="{escape(context, quote=True)}">
    {capture_workbench(latest_model(saved), steps())}
    </div>
    <script type="module" src="{ASSETS}/capture-pair.js"></script>
    {study}{records.integration("/ai/studio")}{diagnostics}
    {records.sessions("/ai/studio", optional=True)}{records.lookup("session")}"""


def pair_check(context: str) -> str:
    """The capture check without the rest of AI Studio."""
    return f"""<div id="food-pair" data-context="{escape(context, quote=True)}">{capture_workbench()}</div>
    <script type="module" src="{ASSETS}/capture-pair.js"></script>"""
