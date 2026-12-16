"""Read the single execution queue from NEXT_WORK.md for the Control overview."""

import re
from pathlib import Path

NEXT_WORK = Path(__file__).resolve().parent.parent / "NEXT_WORK.md"
ROW = re.compile(r"^\| (Q\d+) \| (.*?) \| (.*?) \| (.*?) \| (.*) \|\s*$")
LINK = re.compile(r"\[([^\]]+)\]\([^)]+\)")
BLOCKING = {"Blocked", "Awaiting owner", "Held"}


def plain(text: str) -> str:
    return LINK.sub(r"\1", text).replace("`", "").replace("**", "")


def first_sentence(text: str, limit: int = 220) -> str:
    text = plain(text).strip()
    cut = re.compile(r"(?<=[.;])\s").search(text, 40)
    sentence = text[: cut.start()] if cut else text
    return sentence if len(sentence) <= limit else sentence[: limit - 1].rstrip() + "…"


def load(path: Path = NEXT_WORK) -> list[dict]:
    """Rows in priority order; an unreadable file gives an empty queue, never invented rows."""
    try:
        lines = path.read_text("utf-8").splitlines()
    except OSError:
        return []
    rows = []
    for line in lines:
        match = ROW.match(line)
        if match:
            ident, work, state, depends, entry = match.groups()
            rows.append(
                {
                    "id": ident,
                    "work": plain(work),
                    "state": state.strip(),
                    "depends": plain(depends).strip(),
                    "entry": first_sentence(entry),
                    "blocking": state.strip() in BLOCKING,
                }
            )
    return rows
