"""Read the single execution queue from NEXT_WORK.md for the Control overview."""

import re
from pathlib import Path

from scripts.resume import parse_queue

NEXT_WORK = Path(__file__).resolve().parent.parent / "NEXT_WORK.md"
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
        text = path.read_text("utf-8")
    except (OSError, UnicodeDecodeError):
        return []
    return [
        {
            "id": row["id"],
            "work": plain(row["work"]),
            "state": row["state"],
            "depends": ", ".join(row["depends"]) or "—",
            "entry": first_sentence(row["entry"]),
            "blocking": row["state"] in BLOCKING,
        }
        for row in parse_queue(text)
    ]
