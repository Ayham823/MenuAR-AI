"""The one page layout of both local workspaces, and which module builds each page."""

from collections.abc import Mapping, Sequence
from html import escape

from frontend import control, evolution, library, records, research, shell, studio
from frontend.catalog import PLATFORM_LABELS, Page, Platform, State, locate, pages
from frontend.components import ASSETS, REPOSITORY, badge, intro
from frontend.shell import icon

MARKS = {State.FOUNDATION: "neutral", State.UNAVAILABLE: "warn"}
BRAND = '<span class="brand-mark" aria-hidden="true"></span><span>MenuAR <b>AI</b></span>'
MENU = (
    '<button type="button" class="nav-toggle" aria-controls="workspace-nav" aria-expanded="true" '
    f"hidden>{icon('menu')}<span>Menu</span></button>"
)
TOOLS = (
    '<button type="button" class="search-trigger" data-palette-open aria-haspopup="dialog" '
    f'aria-controls="palette">{icon("search")}<span>Search</span><kbd aria-hidden="true">Ctrl K</kbd></button>'
    '<button type="button" class="icon-button theme-toggle" data-theme-toggle aria-label="Theme: system">'
    f"{icon('system')}{icon('sun')}{icon('moon')}</button>"
)


def _layout(
    title: str,
    content: str,
    platform: Platform,
    *,
    active: str = "-",
    context: str | None = None,
    navigation: bool = True,
) -> str:
    """The document around every page.

    ``active`` is the slug whose section is marked in the navigation. ``context`` binds the page to
    its workspace; a page without it checks its access by itself.
    """
    product = PLATFORM_LABELS[platform]
    place = locate(platform, active)
    context_tag = f'<meta name="workspace-context" content="{escape(context)}">' if context else ""
    menu, nav, tabs, tools, extras = "", "", "", "", ""
    if navigation:
        menu, nav, tools = MENU, shell.navigation(place), TOOLS
        tabs = shell.tabs(place, title)
        extras = shell.palette(platform) + shell.tabbar(place)
    return f'''<!doctype html>
<html lang="en" dir="ltr">
<head>
  <meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
  <meta name="color-scheme" content="light dark">
  {context_tag}
  <title>{escape(title)} | MenuAR AI</title>
  <script src="{ASSETS}/theme.js"></script>
  <link rel="stylesheet" href="{ASSETS}/workspace.css">
  <script type="module" src="{ASSETS}/workspace.js"></script>
  <script type="module" src="{ASSETS}/shell.js"></script>
</head>
<body data-platform="{platform.value}" class="{"with-sidebar" if navigation else "without-sidebar"}">
  <a class="skip-link" href="#main-content">Skip to content</a>
  {shell.sprite()}
  <aside class="sidebar" aria-label="Navigation and workspaces">
    <div class="sidebar-head"><a class="brand" href="/ai">{BRAND}</a>{menu}</div>
    {nav}
  </aside>
  <div class="workspace">
    <header class="topbar">{shell.breadcrumb(place, title, product)}
      <div class="top-actions">{tools}</div></header>
    <main id="main-content" tabindex="-1">{tabs}{content}</main>
    <footer class="workspace-footer"><span>{escape(product)} · local preview · data stays on this computer unless you share it</span><a href="{REPOSITORY}/issues/165">Workspace scope</a></footer>
  </div>
  {extras}
</body>
</html>'''


def framed(
    page: Page,
    content: str,
    *,
    context: str | None = None,
    title: str = "",
    summary: str = "",
    action: str = "",
) -> str:
    """A page of the navigation, or one below it when it carries its own title."""
    name = title or page.title
    mark = "" if page.state is State.AVAILABLE else badge(page.state, MARKS[page.state])
    head = intro(name, summary or page.summary, mark=mark, action=action)
    return _layout(name, head + content, page.platform, active=page.slug, context=context)


def capture_pair(context: str) -> str:
    """The capture check on a page of its own. It checks its own context and says when it changed."""
    return framed(
        pages(Platform.RESEARCH)["studio"],
        studio.pair_check(context),
        title="Check a food photo pair",
        summary="Compare two views of the same stationary food, then keep adding views. The "
        "workspace checks pixel overlap with every kept photo, requests the next view and lets you "
        "remove a weak photo before you prepare a calibrated study.",
    )


def render_page(
    platform: Platform,
    page: Page,
    root: str,
    context: str,
    phone=None,
    saved: Sequence = (),
    query: Mapping | None = None,
    lab=None,
    share=None,
) -> str:
    """One catalog page. Pages with an address of their own are rendered by their own route."""
    if platform is Platform.CONTROL:
        return framed(page, control.content(page, phone), context=context)
    if not page.slug:
        home = research.overview(saved)
        return _layout(page.title, home, platform, active=page.slug, context=context)
    build = {
        "studio": lambda: studio.page(context, saved),
        "3d-ar": lambda: library.page(saved, query, phone, lab, share),
        "qr": lambda: library.qr(phone, saved, lab),
        "evolution": lambda: evolution.page(phone, saved, lab) + records.integration(page.path),
        "compare": research.compare,
        "research": research.page,
    }[page.slug]
    return framed(page, build(), context=context)


def denied(platform: Platform, status: int) -> str:
    title, detail = {
        403: ("Workspace access denied", "Open the configured direct loopback address."),
        404: ("Page unavailable", "This page is outside the active local workspace."),
        409: ("Workspace context changed", "Reload after verifying the local development launch."),
    }.get(
        status,
        (
            "Local workspace unavailable",
            "Start the local development preview with its server-owned read grants.",
        ),
    )
    return _layout(title, intro(title, detail), platform, navigation=False)
