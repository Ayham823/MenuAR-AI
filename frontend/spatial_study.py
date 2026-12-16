"""Private Research & AI view for before and after sparse reconstruction."""

from html import escape


def render(context, receipt):
    study = escape(receipt["study_id"], quote=True)
    context = escape(context, quote=True)
    revisions = receipt["revisions"]
    before, after = revisions[0]["revision"], revisions[-1]["revision"]
    label = (
        "Authored engineering fixture"
        if receipt["classification"] == "authored_synthetic"
        else "Released calibrated food development capture"
    )
    if receipt.get("study_mode") == "calibrated_pair_preview":
        label += " · Calibrated pair preview"
    panels = []
    for side, revision in (("Before", before), ("After", after)):
        panels.append(f'''<section class="panel">
        <h2 id="p03-{side.lower()}-title">{side} · Revision {revision}</h2>
        <canvas id="p03-{side.lower()}" width="480" height="360" hidden tabindex="0"
          class="cloud-view" aria-describedby="p03-help"
          aria-label="{side} point cloud and camera positions"></canvas>
        <p id="p03-{side.lower()}-metrics"></p>
        </section>''')
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
      <meta name="viewport" content="width=device-width, initial-scale=1">
      <title>MenuAR AI · Sparse reconstruction</title>
      <link rel="stylesheet" href="/workspace-static/workspace.css"></head>
      <body><main class="content" id="p03-study" data-study="{study}" data-context="{context}"
        data-before="{before}" data-after="{after}">
      <p><a href="/ai/studio">Research &amp; AI Platform · AI Studio</a></p>
      <h1>Incremental sparse reconstruction</h1>
      <p>{label}. Image measurements are observed, sparse positions are inferred, and
        unobserved surfaces and physical scale are unknown.</p>
      <p role="status" id="p03-status">Checking the research workspace.</p>
      <div id="p03-views" hidden>
        <p>{len(receipt["captures"])} captured images, {len(receipt["rejected_views"])} rejected views.</p>
        <label for="p03-revision">Accepted revision to compare with the initial pair</label>
        <select id="p03-revision"></select>
        <p id="p03-selection" role="status"></p>
        <fieldset class="viewer-controls"><legend>3D inspector</legend>
          <label for="p03-colour">Colour points by</label>
          <select id="p03-colour">
            <option value="latest">Support from the newest view</option>
            <option value="error">Reprojection error (fit confidence)</option>
            <option value="views">Number of supporting views</option>
          </select>
          <label><input type="checkbox" id="p03-cameras" checked> Cameras</label>
          <label><input type="checkbox" id="p03-box" checked> Point extent box</label>
          <button class="button button--secondary" type="button" id="p03-rotate">Rotate both clouds</button>
          <button class="button button--secondary" type="button" id="p03-zoom-in">Zoom in</button>
          <button class="button button--secondary" type="button" id="p03-zoom-out">Zoom out</button>
          <button class="button button--secondary" type="button" id="p03-reset">Reset view</button>
          <p id="p03-help">Drag a cloud to orbit, scroll to zoom, or focus a cloud and use the arrow
          keys and + or −. Both clouds share one view.</p>
        </fieldset>
        <p id="p03-legend" role="status"></p>
        <div class="dashboard-grid">{"".join(panels)}</div>
        <p>Purple markers and lines show estimated camera positions and forward directions.
        The box spans the inferred points; its sides are in reconstruction units because physical
        scale is unknown. This study produces sparse points and cameras only: no mesh, texture,
        material or metric dimension is shown because none was measured.</p>
        <p>Reprojection error compares fitted tracks with their image observations in pixels.</p>
        <h2>Capture attempts</h2><ol id="p03-attempts"></ol>
        <h2>Source images</h2><div id="p03-originals"></div>
        <h2>Next-view candidates</h2>
        <p id="p03-guidance" role="status"></p>
        <p>Prioritizes angular coverage and weak tracks with sufficient projected overlap.
          Surface coverage, registration success and full FA-MONBV utility are unknown.</p>
        <ol id="p03-candidates"></ol>
      </div>
      <script type="module" src="/workspace-static/spatial-study.js"></script>
      </main></body></html>"""
