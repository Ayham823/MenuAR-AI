"""Fetch the approved public data sets again, byte for byte, from their own publishers.

``configs/public-data/<name>.json`` lists every file with its size and checksum, the licence and
the limits of use. No data is stored in Git. Files come one by one, or as single members of a
large remote ZIP, so only the approved part is downloaded.

Examples:
  python -m scripts.public_data list
  python -m scripts.public_data fetch uco3d-hamburger
  python -m scripts.public_data verify uco3d-hamburger
"""

import argparse
import json
import struct
import subprocess
import sys
import tempfile
import time
import zlib
from hashlib import file_digest, sha256
from pathlib import Path, PurePosixPath

from scripts.sync_data import DATA, ROOT

RECORDS = ROOT / "configs" / "public-data"
FORMAT = "menuar.public-data.v1"
GAP, SPAN, CHUNK = 200_000, 64_000_000, 16_000_000  # join close members, limit memory
HEADER = 30


def load(name: str, folder: Path = RECORDS) -> dict:
    record = json.loads((folder / f"{name}.json").read_text("utf-8"))
    if record["format"] != FORMAT or record["id"] != name or not record["licence"]:
        raise ValueError(f"invalid record: {name}")
    for item in record["files"]:
        item.setdefault("url", record.get("archive", ""))  # one address for the whole set
        path = PurePosixPath(item["path"])
        if path.is_absolute() or ".." in path.parts or set(item["path"]) & set(':\\*?"<>|'):
            raise ValueError(f"unsafe name: {item['path']}")
        if not item["url"].startswith("https://"):
            raise ValueError(f"unsafe address: {item['url']}")
    return record


def _get(url: str, span: tuple[int, int] | None = None) -> bytes:
    """Bytes of an address, or of one inclusive range of it. Retries a dropped connection."""
    with tempfile.TemporaryDirectory() as folder:
        out = Path(folder) / "part"
        command = ["curl", "-sSL", "--fail", "--proto-redir", "=https", "-m", "600", "-o", str(out)]
        if span:
            command += ["-r", f"{span[0]}-{span[1]}"]
        for wait in (0, 5, 15, 45):
            time.sleep(wait)
            done = subprocess.run([*command, url], capture_output=True, text=True)
            if done.returncode == 0 and (not span or out.stat().st_size == span[1] - span[0] + 1):
                return out.read_bytes()
    raise OSError(f"download failed: {url.split('?')[0]}: {done.stderr.strip()[:200]}")


def _good(path: Path, item: dict) -> bool:
    if not path.is_file() or path.stat().st_size != item["size"]:
        return False
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest() == item["sha256"]


def _save(root: Path, item: dict, data: bytes) -> None:
    if len(data) != item["size"] or sha256(data).hexdigest() != item["sha256"]:
        raise ValueError(f"the publisher's file changed: {item['path']}")
    out = root / item["path"]
    out.parent.mkdir(parents=True, exist_ok=True)
    part = out.with_name(out.name + ".part")
    part.write_bytes(data)
    part.replace(out)


def _member(data: bytes, start: int, item: dict) -> bytes:
    """One file of a ZIP, read from its local header."""
    if data[start : start + 4] != b"PK\x03\x04":
        raise ValueError(f"the publisher's archive changed: {item['path']}")
    method = struct.unpack_from("<H", data, start + 8)[0]
    begin = start + HEADER + sum(struct.unpack_from("<HH", data, start + 26))
    raw = data[begin : begin + item["compressed"]]
    return zlib.decompressobj(-15).decompress(raw, item["size"] + 1) if method == 8 else raw


def _groups(items: list[dict]) -> list[list[dict]]:
    """Members that lie close together in one archive are read in one request."""
    groups: list[list[dict]] = []
    for item in sorted(items, key=lambda x: (x["url"], x["offset"])):
        last = groups[-1][-1] if groups else None
        if (
            last
            and last["url"] == item["url"]
            and item["offset"] - last["offset"] - last["compressed"] < GAP
            and item["offset"] + item["compressed"] - groups[-1][0]["offset"] < SPAN
        ):
            groups[-1].append(item)
        else:
            groups.append([item])
    return groups


def fetch(record: dict, root: Path, get=_get) -> int:
    """Download what is missing. A file that is present but differs stops the run."""
    missing = []
    for item in record["files"]:
        path = root / item["path"]
        if path.exists() and not _good(path, item):
            raise ValueError(f"differs from the record, move it away first: {path}")
        if not path.exists():
            missing.append(item)
    for item in (x for x in missing if "offset" not in x):
        _save(root, item, get(item["url"]))
    groups = _groups([x for x in missing if "offset" in x])
    for number, group in enumerate(groups, 1):
        first, last = group[0]["offset"], group[-1]
        # The local header repeats the name and may hold extra fields.
        end = last["offset"] + last["compressed"] + HEADER + len(last["path"].encode()) + 1024
        data = b"".join(
            get(group[0]["url"], (at, min(at + CHUNK, end) - 1)) for at in range(first, end, CHUNK)
        )
        for item in group:
            _save(root, item, _member(data, item["offset"] - first, item))
        print(f"part {number} of {len(groups)}", flush=True)
    return len(missing)


def verify(record: dict, root: Path) -> list[str]:
    return [item["path"] for item in record["files"] if not _good(root / item["path"], item)]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("command", choices=("list", "fetch", "verify"))
    parser.add_argument("name", nargs="?")
    parser.add_argument("--into", type=Path, help="another private folder")
    args = parser.parse_args(argv)
    if args.command == "list":
        for path in sorted(RECORDS.glob("*.json")):
            record = load(path.stem)
            size = sum(item["size"] for item in record["files"]) / 1e6
            print(
                f"{record['id']:<24} {len(record['files']):>5} files {size:>6.0f} MB  {record['licence']}"
            )
        return 0
    if not args.name:
        parser.error("give the name of a data set")
    try:
        record = load(args.name)
        root = args.into or DATA / "public" / record["id"]
        if args.command == "fetch":
            print(f"downloaded {fetch(record, root)} files into {root}")
        bad = verify(record, root)
    except (OSError, ValueError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    print(
        f"{len(record['files']) - len(bad)} of {len(record['files'])} files match",
        *bad[:20],
        sep="\n",
    )
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
