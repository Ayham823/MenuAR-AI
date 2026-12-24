"""Shared building blocks of every page: labels, states, tables, lists and pagers.

One status table, one evidence table, one table layout and one list component serve every page, so
success, failure and missing data read the same everywhere. Arguments named ``html``, ``detail``,
``action`` or ``cells`` are trusted markup; every other argument is plain text and is escaped here.
"""

import re
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from html import escape
from itertools import count

from frontend.shell import icon

ASSETS = "/workspace-static"
REPOSITORY = "https://github.com/Ayham823/MenuAR-AI"
TAG = re.compile(r"<[^>]+>")
LONG = ' class="fact--long"'

# Every recorded state, whichever file or record it comes from, with one label and one tone.
STATUS = {
    "accepted": ("Accepted", "good"),
    "available": ("Available", "good"),
    "done": ("Done", "good"),
    "passed": ("Passed", "good"),
    "positive": ("Positive", "good"),
    "qualified": ("Qualified", "good"),
    "succeeded": ("Succeeded", "good"),
    "awaiting_owner": ("Awaiting owner", "warn"),
    "held": ("Held", "warn"),
    "heuristic": ("Heuristic", "warn"),
    "in_review": ("In review", "warn"),
    "interrupted": ("Interrupted", "warn"),
    "mixed": ("Mixed", "warn"),
    "open": ("Open", "warn"),
    "prototype": ("Prototype", "warn"),
    "unverified": ("Unverified", "warn"),
    "blocked": ("Blocked", "bad"),
    "failed": ("Failed", "bad"),
    "negative": ("Negative", "bad"),
    "foundation": ("Foundation", "info"),
    "in_progress": ("In progress", "info"),
    "preview": ("Preview", "info"),
    "processing": ("Processing", "info"),
    "queued": ("Queued", "info"),
    "ready": ("Ready", "info"),
    "registered": ("Registered", "info"),
    "not_reached": ("Not reached", "neutral"),
    "not_started": ("Not started", "neutral"),
    "provisional": ("Provisional", "neutral"),
    "unavailable": ("Unavailable", "neutral"),
    "unknown": ("Unknown", "neutral"),
}


@dataclass(frozen=True, slots=True)
class Evidence:
    label: str
    tone: str
    group: str
    meaning: str


# What a saved result was measured on. The class never says how good the result is.
EVIDENCE = {
    "authored": Evidence(
        "Synthetic fixture",
        "neutral",
        "synthetic",
        "An authored engineering check. It is not food.",
    ),
    "real_reported": Evidence(
        "Real food · reported",
        "warn",
        "real",
        "Measured on real food photos in a local run. It was not independently rerun.",
    ),
    "real_verified": Evidence(
        "Real food · verified", "good", "real", "Measured on real food and independently verified."
    ),
    "external_replica": Evidence(
        "Replica control",
        "info",
        "replica",
        "Measured on public plastic replicas. An auxiliary control, not food evidence.",
    ),
    "public_real_food": Evidence(
        "Public real food", "warn", "real", "Taken from a public dataset of real food."
    ),
}
EVIDENCE_GROUPS = (("real", "Real food"), ("replica", "Replica"), ("synthetic", "Synthetic"))


def badge(label: str, tone: str = "neutral") -> str:
    return f'<span class="badge badge--{escape(tone)}">{escape(label)}</span>'


def state_of(value: str) -> tuple[str, str]:
    """Label and tone of a recorded state; an unknown one is shown as written."""
    key = value.lower().replace(" ", "_")
    return STATUS.get(key, (value.replace("_", " "), "neutral"))


def status(value: str) -> str:
    return badge(*state_of(value))


def evidence(classification: str) -> str:
    """Honest evidence label of a saved result; an unknown class is shown as written."""
    known = EVIDENCE.get(classification)
    return badge(known.label, known.tone) if known else badge(classification)


def evidence_group(classification: str) -> str:
    known = EVIDENCE.get(classification)
    return known.group if known else "other"


# Why there is nothing to show, or what just happened. Each block states its reason.
STATES = {
    "empty": ("inbox", "neutral"),
    "off": ("power", "neutral"),
    "held": ("lock", "warn"),
    "failed": ("alert", "bad"),
    "ok": ("check", "good"),
}


def state(kind: str, title: str, detail: str = "", action: str = "") -> str:
    name, tone = STATES[kind]
    text = f"<p>{detail}</p>" if detail else ""
    return (
        f'<div class="state state--{tone}" data-state="{kind}">{icon(name)}'
        f"<div><strong>{escape(title)}</strong>{text}{action}</div></div>"
    )


def intro(title: str, summary: str, *, mark: str = "", action: str = "") -> str:
    """The one page header: title, one sentence, and a badge only when the page is limited."""
    actions = f'<div class="actions">{action}</div>' if action else ""
    return (
        f'<header class="page-intro">{mark}<h1>{escape(title)}</h1>'
        f"<p>{escape(summary)}</p>{actions}</header>"
    )


def panel(
    title: str, html: str, kicker: str = "", *, ident: str = "", kind: str = "", action: str = ""
) -> str:
    anchor = f' id="{escape(ident, quote=True)}"' if ident else ""
    extra = f" {kind}" if kind else ""
    detail = f'<p class="panel-kicker">{escape(kicker)}</p>' if kicker else ""
    head = f"<h2>{escape(title)}</h2>"
    if action:
        head = f'<div class="section-head">{head}{action}</div>'
    return f'<section class="panel{extra}"{anchor}>{head}{detail}{html}</section>'


def more(summary: str, html: str, *, kind: str = "more", ident: str = "") -> str:
    """Detail that stays one click away."""
    anchor = f' id="{escape(ident, quote=True)}"' if ident else ""
    return f'<details class="{kind}"{anchor}><summary>{escape(summary)}</summary>{html}</details>'


def link(address: str, label: str, name: str = "arrow") -> str:
    return f'<a class="link" href="{escape(address, quote=True)}">{escape(label)} {icon(name)}</a>'


def button(address: str, label: str, name: str = "", *, primary: bool = False) -> str:
    kind = "button" if primary else "button button--secondary"
    mark = f"{icon(name)} " if name else ""
    return f'<a class="{kind}" href="{escape(address, quote=True)}">{mark}{escape(label)}</a>'


def document(path: str, label: str = "", *, commit: str = "main") -> str:
    """Link to a committed file on GitHub."""
    name = escape(label) if label else f"<code>{escape(path)}</code>"
    return f'<a rel="noreferrer" href="{REPOSITORY}/blob/{commit}/{escape(path, quote=True)}">{name}</a>'


def commit(sha: str) -> str:
    return (
        f'<a rel="noreferrer" href="{REPOSITORY}/commit/{escape(sha, quote=True)}">'
        f'<code class="commit">{escape(sha[:12])}</code></a>'
    )


def stats(items: Iterable[Sequence[str]]) -> str:
    """Row of figures: (value, label, tone) or (value, label, tone, address)."""
    tiles = []
    for value, label, tone, *address in items:
        name = escape(label)
        if address:
            name = f'<a href="{escape(address[0], quote=True)}">{name}</a>'
        tiles.append(
            f'<div class="stat stat--{escape(tone)}"><dd>{escape(value)}</dd><dt>{name}</dt></div>'
        )
    return f'<dl class="stats">{"".join(tiles)}</dl>'


def facts(items: Iterable[tuple[str, str]]) -> str:
    """Label and value pairs; the values are markup. A long text gets a line of its own."""
    rows = "".join(
        f"<div{LONG if len(TAG.sub('', html)) > 120 else ''}>"
        f"<dt>{escape(label)}</dt><dd>{html}</dd></div>"
        for label, html in items
        if html
    )
    return f'<dl class="facts">{rows}</dl>'


def row(columns: Sequence[str], cells: Sequence[str], attributes: str = "") -> str:
    """One table row. Each value keeps its column name for the stacked phone layout."""
    values = "".join(
        f'<td role="cell" data-label="{escape(name, quote=True)}">{cell}</td>'
        for name, cell in zip(columns[1:], cells[1:], strict=True)
    )
    return f"<tr role=\"row\"{attributes}><th scope='row'>{cells[0]}</th>{values}</tr>"


def table(
    label: str,
    columns: Sequence[str],
    rows: Iterable[str | Sequence[str]],
    *,
    phone: str = "",
    body: str = "",
) -> str:
    """One table layout: columns on a wide screen, labelled blocks on a phone.

    Rows are cell sequences, or finished ``row`` markup when they carry list attributes. The roles
    repeat what the elements mean, because some browsers drop it once they are laid out as blocks.
    ``phone`` picks another phone layout: ``compact`` sets short values side by side, and ``pair``
    keeps two compared columns. ``body`` holds the attributes of a table body that a script fills.
    """
    kind = {"": "", "compact": " levels--compact", "pair": " levels--pair"}[phone]
    heads = "".join(f'<th role="columnheader" scope="col">{escape(name)}</th>' for name in columns)
    lines = "".join(item if isinstance(item, str) else row(columns, item) for item in rows)
    return (
        f'<div class="table-scroll" tabindex="0" role="region" aria-label="{escape(label, quote=True)}">'
        f'<table class="levels levels--stack{kind}" role="table"><thead role="rowgroup">'
        f'<tr role="row">{heads}</tr></thead><tbody role="rowgroup"{body}>{lines}</tbody></table></div>'
    )


RATIO = re.compile(r"^of (\d+) ")


def metric_text(metric: Mapping) -> str:
    unit = f" {metric['unit']}" if metric.get("unit") else ""
    value = metric["value"]
    if isinstance(value, bool):
        value = "yes" if value else "no"
    return f"{value}{unit}"


def brief(metric: Mapping) -> str:
    """The value for a card. A long decimal is cut to four digits; the full record keeps it all."""
    value = metric["value"]
    if isinstance(value, float) and len(repr(value)) > 8:
        return metric_text({**metric, "value": f"{value:.4g}"})
    return metric_text(metric)


def metric_bars(metrics: Mapping[str, Mapping]) -> str:
    """Saved metrics as recorded. Only values recorded as k of N get a bar; nothing is derived."""
    rows = []
    for name, metric in metrics.items():
        label = name.replace("_", " ")
        value, text = metric["value"], metric_text(metric)
        found = RATIO.match((metric.get("unit") or "") + " ")
        total = int(found[1]) if found else 0
        bar = ""
        if total > 0 and isinstance(value, (int, float)) and not isinstance(value, bool):
            share = max(0.0, min(1.0, value / total))
            bar = (
                f'<meter min="0" max="{total}" value="{value}" '
                f'aria-label="{escape(f"{label}: {text}", quote=True)}"></meter>'
            )
            text = f"{text} · {round(share * 100)}%"
        rows.append(
            f'<li><span class="bar-label">{escape(label)}</span>{bar}'
            f'<span class="bar-value">{escape(text)}</span></li>'
        )
    return f'<ul class="bars">{"".join(rows)}</ul>'


def short_id(ident: str) -> str:
    return ident.split("-")[0]


def level_address(ident: str) -> str:
    return f"/ai/evolution#level-{ident}"


def level_links(idents: Iterable[str]) -> str:
    return ", ".join(
        f'<a href="{escape(level_address(ident), quote=True)}">{escape(short_id(ident))}</a>'
        for ident in idents
    )


def record_fields(names: Iterable[str]) -> str:
    """What each record of a page holds, so an empty page still explains its data."""
    return f'<ul class="field-list">{"".join(f"<li>{escape(name)}</li>" for name in names)}</ul>'


def related(label: str, links: Iterable[tuple[str, str, str, str]]) -> str:
    """Cards that lead to the pages holding the rest of a subject: address, title, detail, icon."""
    cards = "".join(
        f'<a class="quick-link" href="{escape(address, quote=True)}"><span class="quick-icon">'
        f"{icon(name)}</span><span><strong>{escape(title)}</strong><span>{escape(detail)}</span>"
        f'</span><span class="quick-arrow">{icon("arrow")}</span></a>'
        for address, title, detail, name in links
    )
    return f'<nav class="shortcuts" aria-label="{escape(label, quote=True)}">{cards}</nav>'


@dataclass(frozen=True, slots=True)
class Filter:
    """One filter of a list. It matches the ``data-<name>`` words of each entry."""

    name: str
    label: str
    options: tuple[tuple[str, str], ...]
    chips: bool = False


def entry(ident: str, **values: object) -> str:
    """Attributes of one list entry; views of the same entry share its identifier."""
    data = "".join(
        f' data-{name.replace("_", "-")}="{escape(str(value), quote=True)}"'
        for name, value in values.items()
    )
    return f' data-item="{escape(ident, quote=True)}"{data}'


def _filter(item: Filter) -> str:
    if not item.chips:
        options = "".join(
            f'<option value="{escape(value, quote=True)}">{escape(label)}</option>'
            for value, label in item.options
        )
        return (
            f'<label class="collection-menu"><span>{escape(item.label)}</span>'
            f'<select data-filter-menu="{item.name}"><option value="">All</option>{options}</select></label>'
        )
    every = (
        '<button type="button" class="chip" data-filter-value="" aria-pressed="true">All</button>'
    )
    options = (every if len(item.options) > 1 else "") + "".join(
        f'<button type="button" class="chip" data-filter-value="{escape(value, quote=True)}" '
        f'aria-pressed="false">{escape(label)}</button>'
        for value, label in item.options
    )
    return (
        f'<div class="chips" role="group" aria-label="{escape(item.label, quote=True)}" '
        f'data-filter-chips="{item.name}">{options}</div>'
    )


def collection(
    ident: str,
    html: str,
    *,
    noun: str,
    total: int,
    filters: Sequence[Filter] = (),
    orders: Sequence[tuple[str, str]] = (),
    layouts: Sequence[tuple[str, str, str]] = (),
    page_size: int = 0,
) -> str:
    """A searchable list with filters, order and pages, driven by ``collection.js``.

    ``html`` holds elements marked with ``entry``. Every entry is in the page, so without
    JavaScript the whole list stays readable; the script only hides and orders it.
    ``orders`` are (field, label) with a leading minus for descending.
    """
    if not total:
        return html
    controls = "".join(_filter(item) for item in filters if item.options)
    if len(orders) > 1:
        options = "".join(
            f'<option value="{escape(value, quote=True)}">{escape(label)}</option>'
            for value, label in orders
        )
        controls += (
            '<label class="collection-menu"><span>Order</span>'
            f"<select data-order>{options}</select></label>"
        )
    if layouts:
        controls += (
            '<div class="segmented" role="group" aria-label="Layout">'
            + "".join(
                f'<button type="button" data-layout="{name}" '
                f'aria-pressed="{"true" if index == 0 else "false"}">{icon(mark)} {escape(label)}</button>'
                for index, (name, label, mark) in enumerate(layouts)
            )
            + "</div>"
        )
    if page_size:
        # Entries after the first page stay out of the first paint, and their images are not fetched.
        seen: dict[str, int] = {}
        order = count()

        def later(match: re.Match) -> str:
            position = seen.setdefault(match[1], -1)
            if position < 0:
                position = seen[match[1]] = next(order)
            return match[0] if position < page_size else f" data-later{match[0]}"

        html = re.sub(r' data-item="([^"]*)"', later, html)
    return f"""<div class="collection" id="{ident}" data-collection data-noun="{escape(noun, quote=True)}" data-page-size="{page_size}">
      <div class="collection-bar"><label class="collection-search">{icon("search")}
        <span class="visually-hidden">Search {escape(noun)}</span>
        <input type="search" data-collection-search placeholder="Search {escape(noun, quote=True)}" autocomplete="off" spellcheck="false"></label>{controls}</div>
      <p class="filter-status" role="status" data-filter-status>{total} {escape(noun)}</p>
      {html}
      <div class="state state--neutral" data-collection-none hidden>{icon("search")}<div><strong>No match</strong>
        <p>No {escape(noun)} match the search and filters.</p>
        <button type="button" class="button button--secondary" data-collection-clear>Show all</button></div></div>
      <nav class="pager" data-collection-pager aria-label="Pages of {escape(noun, quote=True)}" hidden>
        <button type="button" class="button button--secondary" data-page="previous">Previous</button>
        <span data-page-label></span>
        <button type="button" class="button button--secondary" data-page="next">Next</button></nav>
      <script type="module" src="{ASSETS}/collection.js"></script>
    </div>"""


def pager(page: int, pages: int, address: Callable[[int], str], noun: str) -> str:
    """Links between the pages of a list that the server cuts itself."""
    if pages < 2:
        return ""

    def step(label: str, target: int, relation: str) -> str:
        if not 1 <= target <= pages:
            return f'<span class="button button--secondary" aria-disabled="true">{label}</span>'
        return (
            f'<a class="button button--secondary" rel="{relation}" '
            f'href="{escape(address(target), quote=True)}">{label}</a>'
        )

    return (
        f'<nav class="pager" aria-label="Pages of {escape(noun, quote=True)}">'
        f"{step('Previous', page - 1, 'prev')}<span>Page {page} of {pages}</span>"
        f"{step('Next', page + 1, 'next')}</nav>"
    )
