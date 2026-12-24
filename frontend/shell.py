"""Shared shell: icons, navigation, breadcrumb, section tabs, phone bar and global search.

The navigation is the same on every page. It lists links only; each address still checks the read
grant of its own workspace.
"""

from html import escape

from frontend.catalog import NAVIGATION, SECTIONS, Page, Platform, Section, platform_root

Location = tuple[str, Section, Page]


def _circle(cx: float, cy: float, r: float) -> str:
    return f"M{cx - r} {cy}a{r} {r} 0 1 0 {2 * r} 0a{r} {r} 0 1 0 {-2 * r} 0"


# Simple 24 × 24 stroke icons authored for this project; colour comes from currentColor.
ICONS = {
    "home": "M3 10.5 12 3l9 7.5V21h-6v-6H9v6H3z",
    "camera": "M4 7h3l2-3h6l2 3h3v13H4z" + _circle(12, 13, 3.5),
    "evolution": "M3 17l6-6 4 4 8-8M15 7h6v6",
    "compare": "M9 3H4v18h5M15 3h5v18h-5M12 2v20",
    "flask": "M9 3h6M10 3v6L4.2 18.6A1.6 1.6 0 0 0 5.6 21h12.8a1.6 1.6 0 0 0 1.4-2.4L14 9V3M7 15h10",
    "chart": "M4 20V11M10 20V5M16 20v-6M21 20H3",
    "cube": "M12 2 3 7v10l9 5 9-5V7zM3 7l9 5 9-5M12 12v10",
    "scan": "M4 8V4h4M16 4h4v4M20 16v4h-4M8 20H4v-4M7 12h10",
    "qr": "M4 4h6v6H4zM14 4h6v6h-6zM4 14h6v6H4zM14 14h2v2h-2zM18 18h2v2h-2zM14 18h2M18 14h2",
    "flag": "M4 21V4M4 4h13l-2.5 4L17 12H4",
    "layers": "M12 3 2 8l10 5 10-5zM2 13l10 5 10-5",
    "chip": "M7 7h10v10H7zM10 3v4M14 3v4M10 17v4M14 17v4M3 10h4M3 14h4M17 10h4M17 14h4",
    "workflow": "M3 5h6v5H3zM15 14h6v5h-6zM6 10v3a3 3 0 0 0 3 3h6",
    "sliders": "M4 6h16M4 12h16M4 18h16M15 4v4M8 10v4M17 16v4",
    "ruler": "M3 17 17 3l4 4L7 21zM7 13l2 2M10 10l2 2M13 7l2 2",
    "shield": "M12 3l8 3v6c0 5-3.5 8-8 9-4.5-1-8-4-8-9V6zM9 12l2 2 4-4",
    "database": "M4 6c0-1.7 3.6-3 8-3s8 1.3 8 3-3.6 3-8 3-8-1.3-8-3zM4 6v12c0 1.7 3.6 3 8 3s8-1.3 8-3V6M4 12c0 1.7 3.6 3 8 3s8-1.3 8-3",
    "learning": "M2 9l10-5 10 5-10 5zM6 11v5c3 2 9 2 12 0v-5M22 9v5",
    "activity": "M3 12h4l3-8 4 16 3-8h4",
    "image": "M3 5h18v14H3zM3 16l5-5 4 4 3-3 6 6" + _circle(16, 9, 1.5),
    "server": "M3 4h18v6H3zM3 14h18v6H3zM7 7h.01M7 17h.01",
    "gauge": "M12 14l4-4M3 18a9 9 0 1 1 18 0",
    "coin": "M12 2v20M17 6H9.5a3.5 3.5 0 0 0 0 7h5a3.5 3.5 0 0 1 0 7H6",
    "doc": "M6 2h9l5 5v15H6zM14 2v6h6M9 13h8M9 17h8",
    "lock": "M5 11h14v10H5zM8 11V7a4 4 0 0 1 8 0v4",
    "cloud": "M7 18a5 5 0 1 1 .9-9.9A6 6 0 0 1 19 10a4 4 0 0 1 0 8M12 12v7M9 15l3-3 3 3",
    "search": _circle(11, 11, 7) + "M21 21l-5-5",
    "sun": _circle(12, 12, 4)
    + "M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4",
    "moon": "M21 13A9 9 0 1 1 11 3a7 7 0 0 0 10 10z",
    "system": "M3 4h18v12H3zM8 20h8M12 16v4",
    "arrow": "M5 12h14M13 6l6 6-6 6",
    "switch": "M7 7h13l-4-4M17 17H4l4 4",
    "menu": "M4 6h16M4 12h16M4 18h16",
    "plus": "M12 5v14M5 12h14",
    "download": "M12 3v12M7 10l5 5 5-5M4 21h16",
    "refresh": "M20 11A8 8 0 1 0 18 17M20 4v7h-7",
    "play": "M7 4v16l13-8z",
    "grid": "M4 4h7v7H4zM13 4h7v7h-7zM4 13h7v7H4zM13 13h7v7h-7z",
    "list": "M8 6h13M8 12h13M8 18h13M3 6h.01M3 12h.01M3 18h.01",
    "check": "M4 12.5l5 5L20 6.5",
    "alert": "M12 4 2.5 20h19zM12 10v4M12 17h.01",
    "inbox": "M3 13l3-8h12l3 8v6H3zM3 13h5l1.5 3h5L16 13h5",
    "power": "M12 3v8M6.3 6.5a8 8 0 1 0 11.4 0",
    "phone": "M7 2h10v20H7zM11 18.5h2",
}


def icon(name: str, label: str = "") -> str:
    """Inline reference to the page sprite; decorative unless a label is given."""
    a11y = f'role="img" aria-label="{escape(label, quote=True)}"' if label else 'aria-hidden="true"'
    return f'<svg class="icon" {a11y} focusable="false"><use href="#i-{escape(name)}"></use></svg>'


def sprite() -> str:
    symbols = "".join(
        f'<symbol id="i-{name}" viewBox="0 0 24 24"><path d="{path}"></path></symbol>'
        for name, path in ICONS.items()
    )
    return f'<svg class="icon-sprite" aria-hidden="true" focusable="false">{symbols}</svg>'


def navigation(active: Location | None) -> str:
    """The one sidebar: every section under its group, with the current one marked."""
    groups = []
    for group, sections in NAVIGATION:
        links = []
        for section in sections:
            current = ""
            if active and section is active[1]:
                # The page itself is marked in the section tabs when the section has several pages.
                current = f' aria-current="{"page" if len(section.pages) == 1 else "true"}"'
            links.append(
                f'<li><a href="{escape(section.path)}"{current}>{icon(section.icon)}'
                f"<span>{escape(section.title)}</span></a></li>"
            )
        groups.append(f"<li><p>{escape(group)}</p><ul>{''.join(links)}</ul></li>")
    return f'<nav id="workspace-nav" aria-label="Workspace"><ul>{"".join(groups)}</ul></nav>'


def breadcrumb(active: Location | None, title: str, product: str) -> str:
    """Group, section and page. A page below a section page keeps its own title at the end."""
    if active is None:
        trail, current = [f"<span>{escape(product)}</span>"], title
    else:
        group, section, page = active
        trail = [f"<span>{escape(group)}</span>"]
        if len(section.pages) > 1:
            trail.append(f'<a href="{escape(section.path)}">{escape(section.title)}</a>')
        current = page.label if title == page.title else title
    divider = '<span class="location-divider" aria-hidden="true">/</span>'
    return f'<div class="location">{divider.join([*trail, f"<b>{escape(current)}</b>"])}</div>'


def tabs(active: Location | None, title: str) -> str:
    """The pages of the current section."""
    if active is None or len(active[1].pages) == 1:
        return ""
    _, section, page = active
    links = "".join(
        f'<a href="{escape(item.path)}"'
        + (f' aria-current="{"page" if title == page.title else "true"}"' if item is page else "")
        + f">{escape(item.label)}</a>"
        for item in section.pages
    )
    return f'<nav class="tabs" aria-label="{escape(section.title)} pages">{links}</nav>'


# Phone-only bottom bar: the four most used sections and search.
QUICK = {"Overview": "Overview", "AI Studio": "Studio", "3D & AR": "3D", "AI Evolution": "Results"}


def tabbar(active: Location | None) -> str:
    links = "".join(
        f'<a href="{escape(section.path)}"'
        f"{' aria-current="true"' if active and section is active[1] else ''}>"
        f"{icon(section.icon)}<span>{escape(QUICK[section.title])}</span></a>"
        for section in SECTIONS
        if section.title in QUICK
    )
    return (
        f'<nav class="tabbar" aria-label="Quick pages">{links}'
        f'<button type="button" data-palette-open aria-haspopup="dialog" aria-controls="palette">'
        f"{icon('search')}<span>Search</span></button></nav>"
    )


ACTIONS = (
    (
        "Start a capture session",
        "Add food photos one at a time and check overlap",
        "/ai/studio/pair-check",
        "camera",
    ),
    (
        "Compare engine versions",
        "Run several versions on the same photos",
        "/ai/playground/runs",
        "flask",
    ),
    (
        "Compare two saved levels",
        "Side-by-side saved results from the ledger",
        "/ai/compare",
        "compare",
    ),
    ("Open the roadmap", "35 stages, 7 gates and 8 engines", "/control/roadmap", "flag"),
    (
        "Check a backup package",
        "Verify a Drive catalog and archive in the browser",
        "/control/backup",
        "cloud",
    ),
)


def search_index() -> dict:
    """Everything the palette can find. Built from committed catalogs and ledgers only."""

    def item(title: str, detail: str, group: str, url: str, mark: str, words: str = "") -> dict:
        found = {"title": title, "detail": detail, "group": group, "url": url, "icon": mark}
        return found | {"words": words} if words else found

    actions = [
        item(title, detail, "Quick actions", url, mark) for title, detail, url, mark in ACTIONS
    ]
    actions.append(
        {
            "title": "Change theme",
            "detail": "System, light or dark",
            "group": "Quick actions",
            "action": "theme",
            "icon": "moon",
        }
    )
    pages = [
        item(
            page.title,
            page.summary,
            f"{group} · {section.title}",
            page.path,
            section.icon,
            page.keywords,
        )
        for group, sections in NAVIGATION
        for section in sections
        for page in section.pages
    ]
    records = []
    try:
        from scripts.levels import load as levels

        for ident, level in levels().items():
            records.append(
                item(
                    f"{ident.split('-')[0]} · {level['title']}",
                    f"{level['classification']} · {level['outcome']} · {level['stage']}",
                    "Saved levels",
                    f"/ai/evolution#level-{ident}",
                    "evolution",
                )
            )
    except (OSError, ValueError, KeyError):
        pass
    try:
        from frontend.roadmap import load as roadmap

        data = roadmap()
        for engine in data["engines"]:
            ident, name = engine["id"], engine["name"]
            records.append(
                item(
                    f"{ident} · {name}",
                    f"Engine · {engine['status']}",
                    "Engines",
                    f"/control/engines#engine-{ident}",
                    "chip",
                )
            )
        for kind, label in (("stages", "Stage"), ("gates", "Gate")):
            for step in data[kind]:
                records.append(
                    item(
                        f"{step['id']} · {step.get('name') or step['scope']}",
                        f"{label} · {step['status'].replace('_', ' ')}",
                        f"{label}s",
                        f"/control/roadmap#{step['id']}",
                        "flag",
                    )
                )
    except (OSError, ValueError, KeyError):
        pass
    from frontend.queue import load as queue

    records += [
        item(
            f"{row['id']} · {row['work']}",
            f"Task · {row['state']}",
            "Tasks",
            f"/control#{row['id']}",
            "list",
        )
        for row in queue()
    ]
    return {"actions": actions, "pages": pages, "records": records}


def palette(platform: Platform) -> str:
    """The search dialog. Its index is fetched the first time it opens."""
    return f"""<dialog class="palette" id="palette" aria-labelledby="palette-title" data-index="{platform_root(platform)}/search-index">
      <h2 id="palette-title" class="visually-hidden">Search and quick actions</h2>
      <div class="palette-field">{icon("search")}
        <input id="palette-input" type="text" role="combobox" aria-expanded="true"
          aria-controls="palette-results" aria-autocomplete="list" autocomplete="off" spellcheck="false"
          aria-label="Search pages, saved levels, stages, engines, tasks and actions"
          placeholder="Search pages, levels, stages, engines…">
        <kbd>Esc</kbd></div>
      <ul id="palette-results" role="listbox" aria-label="Results"></ul>
      <p class="palette-hint" id="palette-status" role="status"></p>
    </dialog>"""
