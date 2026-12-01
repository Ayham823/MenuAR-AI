"""Semantic HTML components for the three Stage 07 workspaces."""

from html import escape

from backend.access import Principal
from frontend.catalog import (
    CATALOG,
    PLANNED_FIELDS,
    PLATFORM_LABELS,
    RECORD_LABELS,
    Page,
    Platform,
    State,
    platform_root,
)

ASSETS = "/workspace-static"
REPOSITORY = "https://github.com/Ayham823/MenuAR-AI"


def badge(label: str, tone: str = "neutral") -> str:
    return f'<span class="badge badge--{escape(tone)}">{escape(label)}</span>'


def _navigation(platform: Platform, root: str, active: str, principal: Principal | None) -> str:
    groups = []
    for label, group in CATALOG[platform]:
        links = []
        for page in group:
            if page.administrator and (principal is None or principal.role != "administrator"):
                continue
            path = f"{root}/{page.slug}".rstrip("/")
            current = ' aria-current="page"' if page.slug == active else ""
            links.append(f'<li><a href="{escape(path)}"{current}>{escape(page.title)}</a></li>')
        if links:
            groups.append(f"<li><p>{escape(label)}</p><ul>{''.join(links)}</ul></li>")
    return f'<nav id="workspace-nav" aria-label="Workspace"><ul>{"".join(groups)}</ul></nav>'


def _layout(
    title: str,
    content: str,
    platform: Platform | None = None,
    *,
    root: str = "/ai",
    active: str = "-",
    principal: Principal | None = None,
    context: str | None = None,
    navigation: bool = True,
) -> str:
    product = PLATFORM_LABELS[platform] if platform else "MenuAR AI"
    brand = '<span class="brand-mark" aria-hidden="true"></span><span>MenuAR <b>AI</b></span>'
    nav = _navigation(platform, root, active, principal) if platform and navigation else ""
    toggle = (
        '<button type="button" class="nav-toggle" aria-controls="workspace-nav" aria-expanded="true" hidden>Menu</button>'
        if nav
        else ""
    )
    account = (
        '<button class="account-link" type="button" data-sign-out>Sign out</button>'
        if principal
        else '<a class="account-link" href="/workspace/sign-in">Sign in</a>'
    )
    context_tag = f'<meta name="workspace-context" content="{escape(context)}">' if context else ""
    return f'''<!doctype html>
<html lang="en" dir="ltr">
<head>
  <meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
  <meta name="color-scheme" content="light">
  {context_tag}
  <title>{escape(title)} | MenuAR AI</title>
  <link rel="stylesheet" href="{ASSETS}/workspace.css">
  <script type="module" src="{ASSETS}/workspace.js"></script>
</head>
<body data-platform="{platform.value if platform else ""}" class="{"with-sidebar" if nav else "without-sidebar"}">
  <a class="skip-link" href="#main-content">Skip to content</a>
  <aside class="sidebar" aria-label="Navigation and workspaces">
    <div class="sidebar-head"><a class="brand" href="/ai">{brand}</a>{toggle}</div>
    {nav}
    <div class="sidebar-footer"><a href="/workspace/sign-in">Switch workspace <span aria-hidden="true">↗</span></a></div>
  </aside>
  <div class="workspace">
    <header class="topbar"><div class="location"><span>{escape(product)}</span><span class="location-divider" aria-hidden="true">/</span><b>{escape(title)}</b></div>
      <div class="top-actions">{badge("Development")} {account}</div></header>
    <p role="status" data-account-status></p>
    <main id="main-content" tabindex="-1">{content}</main>
    <footer class="workspace-footer"><span>MenuAR AI</span><a href="{REPOSITORY}/issues/163">Stage 07 scope</a></footer>
  </div>
</body>
</html>'''


def _link(title: str, description: str, url: str, icon: str) -> str:
    return f'''<a class="quick-link" href="{escape(url)}">
      <span class="quick-icon" aria-hidden="true">{escape(icon)}</span>
      <span><strong>{escape(title)}</strong><span>{escape(description)}</span></span>
      <span class="quick-arrow" aria-hidden="true">↗</span></a>'''


def _panel(title: str, content: str, kicker: str = "") -> str:
    detail = f'<p class="panel-kicker">{escape(kicker)}</p>' if kicker else ""
    return f'<section class="panel"><h2>{escape(title)}</h2>{detail}{content}</section>'


def _sessions(root: str, slug: str) -> str:
    path = escape(f"{root}/{slug}")
    return _panel(
        "Recent sessions",
        f'''<div data-sessions="{path}" aria-busy="true">
          <p class="load-message" role="status">Loading sessions…</p><ul class="record-list" hidden></ul>
          <button class="button button--secondary" type="button" data-retry hidden>Retry</button>
          <noscript><p>JavaScript is needed to load scoped records in this view.</p></noscript>
        </div>''',
        "Scoped development records",
    )


def _research_priorities() -> str:
    return _panel(
        "Research priorities",
        """<ul class="priority-list">
        <li><span aria-hidden="true">T4</span><div><strong>Food-aware next-best-view</strong><p>Five gains and one capture-cost objective.</p></div></li>
        <li><span aria-hidden="true">T5</span><div><strong>Learned metric scale</strong><p>Metric dimensions and uncertainty against independent references.</p></div></li>
        </ul>""",
    )


def _dashboard(platform: Platform, root: str, principal: Principal | None) -> str:
    if platform is Platform.CONTROL:
        title = "Project Overview"
        lead = "Inspect development records, review research boundaries and track the project’s next decisions."
        action = ("Browse sessions", f"{root}/sessions")
        links = (
            ("Sessions", "Capture and processing status", "sessions", "▤"),
            ("Model Registry", "Scoped model versions", "models", "◇"),
            ("RDLS Learning Center", "Reference and learning boundaries", "rdls", "↻"),
        )
        side = _research_priorities()
        lower = _sessions(root, "sessions")
    elif platform is Platform.RESTAURANT:
        title = "Restaurant Dashboard"
        lead = (
            "Find your restaurant’s capture records and see which publishing tools are available."
        )
        action = ("Open capture", f"{root}/capture")
        links = (
            ("Menu and Dishes", "Plan menus and dish details", "menus", "▤"),
            ("Capture", "Read capture intake status", "capture", "◇"),
            ("Digital Menu and QR", "See publishing availability", "publications", "↗"),
        )
        side = _panel(
            "Customer experience",
            "<p>Digital menus, QR release, ordering and customer AR are unavailable.</p>",
        )
        lower = _sessions(root, "capture")
    else:
        title = "Research & AI Platform"
        lead = "Researching food-aware capture, metric reconstruction and true-scale AR."
        action = ("Explore the research", f"{root}/research")
        links = (
            ("AI Studio", "Open an authorized capture record", "studio", "▤"),
            ("AI Evolution", "Review the model-version foundation", "evolution", "◇"),
            ("Model Comparison", "See planned comparison inputs", "compare", "⇄"),
        )
        side = _panel(
            "3D and AR availability",
            "<p>Interactive reconstruction, 3D inspection and true-scale AR are unavailable.</p>",
        )
        lower = _research_priorities()
    if platform is Platform.RESEARCH and principal:
        lower += _sessions(root, "studio")
    shortcuts = "".join(
        _link(label, detail, f"{root}/{slug}", symbol) for label, detail, slug, symbol in links
    )
    return f'''<section class="hero">
      <div class="hero-copy"><p class="eyebrow"><span></span>Stage 07 · Design foundation</p>
        <h1>{escape(title)}</h1><p class="hero-summary">{escape(lead)}</p>
        <a class="button button--hero" href="{escape(action[1])}">{escape(action[0])} <span aria-hidden="true">→</span></a>
      </div><div class="hero-art" aria-hidden="true"><div class="art-grid"></div><div class="art-rings"></div><div class="art-cube"></div></div>
    </section>
    <section class="shortcuts" aria-label="Quick access">{shortcuts}</section>
    <div class="dashboard-grid">{lower}{side}</div>'''


def _lookup(kind: str) -> str:
    label = escape(RECORD_LABELS[kind])
    return _panel(
        f"{label} lookup",
        f'''<form class="lookup" data-lookup="{escape(kind)}" method="get">
          <div class="field"><label for="record-id">{label} ID</label><input id="record-id" name="record" required
             pattern="[a-f0-9]{{32}}" maxlength="32" autocomplete="off" spellcheck="false"
             aria-describedby="record-hint"><small id="record-hint">Enter the 32-character ID from your scope.</small></div>
          <button class="button" type="submit">Look up</button>
        </form><p class="load-message" role="status" data-lookup-status>Enter an ID to look up a development record.</p>
        <dl class="details-list" data-record-output hidden></dl>
        <noscript><p>JavaScript is needed to look up scoped records in this view.</p></noscript>''',
        "Scoped development records",
    )


def render_page(
    platform: Platform,
    page: Page,
    root: str,
    principal: Principal | None,
    *,
    context: str | None = None,
    customer: bool = False,
) -> str:
    if not page.slug and not customer:
        content = _dashboard(platform, root, principal)
    else:
        tone = {State.AVAILABLE: "good", State.UNAVAILABLE: "warn", State.FOUNDATION: "neutral"}[
            page.state
        ]
        content = f'<div class="page-intro">{badge(page.state, tone)}<h1>{escape(page.title)}</h1><p>{escape(page.summary)}</p></div>'
        if page.record:
            if page.record == "session":
                content += _sessions(root, page.slug)
            content += _lookup(page.record)
        if platform is Platform.CONTROL and page.slug in ("infrastructure", "monitoring"):
            content += _panel(
                "Local readiness",
                '<div data-readiness aria-busy="true"><p role="status">Checking readiness…</p><button class="button button--secondary" type="button" data-retry hidden>Retry</button></div>',
            )
        if platform is Platform.CONTROL and page.slug == "admin" and principal:
            content += _panel(
                "Current access",
                f'<dl class="details-list"><dt>Audience</dt><dd>Control</dd><dt>Purpose</dt><dd>Administration</dd><dt>Role</dt><dd>{escape(principal.role)}</dd></dl>',
            )
        if platform is Platform.CONTROL and page.slug == "docs":
            content += _panel(
                "Governing records",
                '<ul class="doc-list">'
                f'<li><a href="{REPOSITORY}/blob/main/docs/00-project/stage-01/01.02-REQUIREMENTS.md">Stage 01 requirements</a></li>'
                f'<li><a href="{REPOSITORY}/blob/main/docs/02-architecture/stage-04/PLATFORM-ROUTES.md">Platform access and routes</a></li>'
                f'<li><a href="{REPOSITORY}/blob/main/docs/00-project/stage-06/VERIFICATION.md">Stage 06 verification</a></li>'
                f'<li><a href="{REPOSITORY}/issues/163">Stage 07 authorization</a></li></ul>',
            )
        if platform is Platform.RESEARCH and page.slug == "research":
            content += _research_priorities()
            content += _panel(
                "Model development objective",
                "<p>Develop a project-owned specialized food reconstruction model or integrated trained system. Compare candidates under the research protocol before choosing models and architecture at Stage 16 and Gate 01.</p>",
            )
        if not customer and platform is not Platform.RESTAURANT and page.slug in PLANNED_FIELDS:
            fields = "".join(f"<li>{escape(field)}</li>" for field in PLANNED_FIELDS[page.slug])
            content += _panel(
                "Planned record fields",
                f'<p>These fields describe the future read view.</p><ul class="field-list">{fields}</ul>',
            )
    return _layout(
        page.title,
        content,
        platform,
        root=root,
        active=page.slug,
        principal=principal,
        context=context,
        navigation=not customer,
    )


def sign_in(platform: Platform | None, *, enabled: bool) -> str:
    options = '<option value="">Choose a workspace</option>' + "".join(
        f'<option value="{item.value}"{" selected" if item is platform else ""}>{escape(label)}</option>'
        for item, label in PLATFORM_LABELS.items()
    )
    form = (
        f"""<form class="sign-in-form" method="post" action="/api/v1/workspace/session" data-sign-in>
      <div class="field"><label for="platform">Workspace</label><select id="platform" name="platform" required>{options}</select></div>
      <div class="field"><label for="scope">Scope ID</label><input id="scope" name="scope" required pattern="[a-f0-9]{{32}}" maxlength="32" autocomplete="off" spellcheck="false"></div>
      <div class="field"><label for="token">Development access token</label><input type="password" id="token" name="token" required minlength="32" maxlength="128" autocomplete="current-password"></div>
      <button class="button" type="submit">Sign in</button><p role="status" data-sign-in-status></p>
      <noscript><p>JavaScript is needed to sign in.</p></noscript>
    </form>"""
        if enabled
        else "<p>Local workspace sign-in is unavailable on this server.</p>"
    )
    content = f'<div class="page-intro"><h1>Sign in</h1><p>Use the development credentials for the workspace you need.</p></div>{_panel("Workspace access", form)}'
    return _layout("Sign in", content, navigation=False)


def denied(platform: Platform, status: int) -> str:
    title = {
        401: "Workspace sign-in required",
        403: "Workspace access denied",
        404: "Page unavailable",
        503: "Workspace temporarily unavailable",
    }.get(status, "Workspace unavailable")
    content = f"""<div class="page-intro"><h1>{escape(title)}</h1><p>Use an authorized development workspace to continue.</p>
      <a href="/workspace/sign-in?platform={platform.value}" class="button">Go to sign-in</a></div>"""
    return _layout(title, content, platform, root=platform_root(platform), navigation=False)
