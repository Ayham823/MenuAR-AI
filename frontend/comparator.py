"""Render the authorized research comparator without exposing workspace credentials."""

from html import escape

from frontend import views
from frontend.catalog import Platform, pages


def render(context: str, receipt: dict) -> str:
    job = escape(receipt["job_id"], quote=True)
    context = escape(context, quote=True)
    if receipt["status"] == "succeeded":
        metrics = receipt["metrics"]
        body = f'''<p>{metrics["vertices"]:,} vertices, {metrics["triangles"]:,} triangles.
          {metrics["elapsed_s"]:.2f} s inference, {metrics["peak_rss_bytes"] / 1024**2:.1f} MiB peak RSS.</p>
          <div id="p02-inspection" data-job="{job}" data-context="{context}">
            <h2>Original released image</h2>
            <img id="p02-input" alt="Original real-food development input" width="360">
            <h2>Reconstruction</h2>
            <canvas id="p02-mesh" width="660" height="480" tabindex="0"
              aria-label="Rotatable comparator mesh. Use arrow keys to rotate."></canvas>
            <p>Drag or use the arrow keys to rotate. Preview uses unscaled model coordinates.</p>
            <p id="p02-viewer-status" role="status">Loading validated artifacts.</p>
          </div>
          <script type="module" src="/workspace-static/comparator.js"></script>'''
    elif receipt["status"] == "running":
        body = (
            '<p role="status">The comparator release has been consumed. An attempt is pending.</p>'
        )
    elif receipt["status"] == "recovery_required":
        body = '<p role="status">The comparator attempt has no terminal receipt. Operator recovery is required.</p>'
    else:
        body = f'<p role="status">The comparator attempt failed. {escape(receipt["reason"])}.</p>'
    return views.framed(
        pages(Platform.RESEARCH)["studio"],
        f'<section class="panel">{body}</section>',
        title="TripoSR comparator",
        summary="Pretrained single-view development comparison. Physical scale and multiview "
        "support are unavailable.",
    )
