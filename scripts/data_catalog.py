"""Build an independent, disposable SQLite inventory without modifying source stores."""

import argparse
import csv
import hashlib
import json
import os
import re
import sqlite3
import tempfile
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path

from scripts import levels, sync_data

SCHEMA = """
PRAGMA user_version=2;
CREATE TABLE assets(
 data_id TEXT PRIMARY KEY, artifact_id TEXT, experiment_id TEXT, level_id TEXT,
 source TEXT NOT NULL, path TEXT NOT NULL, file_type TEXT, size INTEGER, sha256 TEXT,
 version TEXT, created_at TEXT, license TEXT, availability TEXT NOT NULL,
 location TEXT NOT NULL, category TEXT NOT NULL, expected_sha256 TEXT,
 UNIQUE(location,path));
CREATE INDEX content ON assets(sha256);
CREATE TABLE relationships(data_id TEXT REFERENCES assets, kind TEXT, target TEXT,
 PRIMARY KEY(data_id,kind,target));
CREATE TABLE databases(data_id TEXT PRIMARY KEY REFERENCES assets, integrity TEXT,
 schema_version INTEGER, tables_json TEXT);
CREATE TABLE levels(id TEXT PRIMARY KEY, commit_id TEXT, classification TEXT);
CREATE TABLE declarations(location TEXT, sha256 TEXT, license TEXT, manifest_id TEXT REFERENCES assets,
 PRIMARY KEY(location,sha256,license,manifest_id));
CREATE TABLE level_sources(level_id TEXT REFERENCES levels,source TEXT,
 PRIMARY KEY(level_id,source));
CREATE VIEW duplicates AS SELECT sha256,count(*) copies,sum(size)-max(size) redundant_bytes
 FROM assets WHERE sha256 IS NOT NULL GROUP BY sha256 HAVING count(*)>1;
CREATE VIEW duplicate_members AS
 SELECT a.sha256, a.data_id, a.location, a.path, a.availability,
 first_value(a.data_id) OVER (PARTITION BY a.sha256 ORDER BY
  CASE a.availability WHEN 'verified' THEN 0 WHEN 'observed' THEN 1 ELSE 2 END,
  a.location,a.path) AS representative_id
 FROM assets a INNER JOIN duplicates d ON a.sha256=d.sha256;
CREATE TABLE derived(data_id TEXT REFERENCES assets, method TEXT, digest TEXT,
 PRIMARY KEY(data_id,method));
CREATE VIEW digest_review AS
 SELECT data_id,kind,target,CASE
 WHEN EXISTS (SELECT 1 FROM derived WHERE digest=target AND
 ((kind='folder_listing_sha256' AND method='sequence-list') OR
 (kind='surface_inputs_sha256' AND method='surface-inputs'))) THEN 'verified-metadata'
 WHEN kind='surface_inputs_sha256' THEN 'input-list'
 WHEN kind='folder_listing_sha256' THEN 'listing'
 WHEN EXISTS (SELECT 1 FROM assets WHERE sha256=target AND availability IN ('verified','observed'))
 THEN 'local-bytes' ELSE 'not-in-index' END AS evidence
 FROM relationships WHERE kind LIKE '%sha256';
CREATE VIEW gaps AS SELECT location,path,availability FROM assets
 WHERE availability NOT IN ('verified','observed');
CREATE VIEW unresolved AS SELECT DISTINCT target FROM relationships
 WHERE kind LIKE '%sha256' AND NOT EXISTS (SELECT 1 FROM assets WHERE sha256=target);
"""
HASH = re.compile("[0-9a-f]{64}")
WEIGHTS = {".pt", ".pth", ".safetensors", ".ckpt", ".onnx", ".bin"}
DATABASE = {".sqlite", ".sqlite3", ".db"}


def classify(path):
    ext = path.suffix.lower()
    parts = set(path.parts)
    if ext in DATABASE or path.name.endswith(("-wal", "-shm", "-journal")):
        return "runtime"
    if ext in WEIGHTS:
        return "weights"
    if ext in {".glb", ".usdz", ".gltf", ".obj", ".ply"}:
        return "3d"
    if ext in {".zip", ".tar", ".gz", ".7z"} or "inbox" in parts:
        return "backups"
    if "cache" in parts or ".cache" in parts:
        return "cache"
    if "datasets" in parts:
        return "datasets"
    if path.stem in {"metrics", "report", "comparison"} or "evaluation" in parts:
        return "metrics"
    if path.stem in {"result", "results", "output"}:
        return "results"
    if path.stem in {"run", "experiment", "cohort"} or "experiments" in parts:
        return "experiments"
    if ext in {".png", ".jpg", ".jpeg", ".webp"}:
        if "TripoSR" in parts and path.parent.name in {"examples", "figures"}:
            return "upstream-example" if path.parent.name == "examples" else "upstream-figure"
        if "manifest_v0_1" in parts and path.stem.startswith("fixture-"):
            return "fixture"
        if "evaluation_v0_1" in parts and path.stem == "reference":
            return "evaluation-reference"
        if path.stem in {"preprocessed", "normalized"} or (
            "prepared-256" in parts and path.stem.startswith("image-")
        ):
            return "processed"
        if path.stem.endswith("-mask") or path.stem == "mask":
            return "mask"
        if path.stem == "mask-review":
            return "mask-review"
        if path.stem == "faar-pilot-mse":
            return "metric-plot"
        if path.stem in {"matched-views", "triposr-cpu-views"} or (
            path.stem == "views" and "mesh-density" in parts
        ):
            return "comparison"
    if path.stem in {"input", "original", "source"} or "raw" in parts:
        return "original"
    if path.stem in {"processed", "mask", "preview"} or "processed" in parts:
        return "processed"
    if ext in {".png", ".jpg", ".jpeg", ".webp"}:
        return "image-unresolved"
    return "metadata"


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def inspect_snapshot(path):
    """Read only closed, pinned recovery copies. Never open an active database."""
    if any(Path(str(path) + s).exists() for s in ("-wal", "-shm", "-journal")):
        raise ValueError("snapshot has sidecars")
    with closing(
        sqlite3.connect(path.absolute().as_uri() + "?mode=ro&immutable=1", uri=True)
    ) as db:
        db.execute("PRAGMA trusted_schema=OFF")
        tables = [
            row[0]
            for row in db.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")
        ]
        if (
            not tables
            or db.execute("PRAGMA integrity_check").fetchall() != [("ok",)]
            or db.execute("PRAGMA foreign_key_check").fetchone()
        ):
            raise ValueError("invalid snapshot")
        ids = [r[0] for r in db.execute("SELECT id FROM jobs")] if "jobs" in tables else []
        return db.execute("PRAGMA user_version").fetchone()[0], tables, ids


def links(value):
    if isinstance(value, dict):
        for k, v in value.items():
            if k.endswith("sha256") and isinstance(v, str) and HASH.fullmatch(v):
                yield k, v
            elif k.endswith("sha256") and isinstance(v, dict):
                for member in v.values():
                    if isinstance(member, str) and HASH.fullmatch(member):
                        yield "member_sha256", member
                yield from links(v)
            elif isinstance(v, (list, dict)):
                yield from links(v)
    elif isinstance(value, list):
        for v in value:
            yield from links(v)


def derived_digests(obj):
    """Match the two serialization contracts without asserting custody of any input."""
    if not isinstance(obj, dict):
        return
    inputs = obj.get("inputs")
    if (
        isinstance(inputs, list)
        and inputs
        and all(
            isinstance(x, dict)
            and isinstance(x.get("name"), str)
            and HASH.fullmatch(str(x.get("sha256")))
            for x in inputs
        )
    ):
        yield (
            "surface-inputs",
            hashlib.sha256(json.dumps(inputs, sort_keys=True).encode()).hexdigest(),
        )
    capture = obj.get("capture")
    if isinstance(capture, dict) and isinstance(capture.get("views"), list) and capture["views"]:
        views = capture["views"]
        if all(
            isinstance(x, dict)
            and isinstance(x.get("view"), str)
            and HASH.fullmatch(str(x.get("sha256")))
            for x in views
        ):
            listing = "\n".join(x["view"] + " " + x["sha256"] for x in views)
            yield "sequence-list", hashlib.sha256(listing.encode()).hexdigest()


def walk(root):
    if root.is_symlink() or root.is_junction():
        raise ValueError("linked source")
    for item in sorted(root.iterdir()):
        if item.is_symlink() or item.is_junction():
            raise ValueError("linked entry")
        if item.is_dir():
            yield from walk(item)
        elif item.is_file():
            yield item
        else:
            raise ValueError("unsupported entry")


def recovery_pins(root):
    expected = {}
    later = root / "wsl-sqlite-verification.csv"
    verified = set()
    if later.is_symlink():
        raise ValueError("linked receipt")
    if later.exists():
        with later.open(encoding="utf-8-sig", newline="") as f:
            verified = {(name, h) for name, h, status in list(csv.reader(f))[1:] if status == "ok"}
    with (root / "wsl-recovery-receipt.csv").open(encoding="utf-8-sig", newline="") as f:
        for name, h, n, status in list(csv.reader(f))[1:]:
            if status in {"local identity or credential file", "restricted or out of scope"}:
                continue
            if (
                status == "error: OperationalError"
                and (name, h) in verified
                and Path(name).suffix in DATABASE
            ):
                status = "verified copy"
            if name in expected or not HASH.fullmatch(h) or status != "verified copy":
                raise ValueError("invalid receipt")
            expected[name] = (h, int(n))
    sums = (root / "SHA256SUMS.txt").read_text("utf-8-sig").splitlines()
    if not expected or sorted(sums) != sorted(
        f"{h}  payload/{name}" for name, (h, _) in expected.items()
    ):
        raise ValueError("recovery manifests disagree")
    return expected


def scan(db, label, root, version, pins=None, ledger=None):
    paths = {p.relative_to(root).as_posix(): p for p in walk(root)}
    jobs = {}
    for name in sorted(set(paths) | set(pins or {})):
        path = paths.get(name)
        ident = hashlib.sha256((label + "\0" + name).encode()).hexdigest()
        ext = Path(name).suffix.lower()
        expected = (pins or {}).get(name)
        state = "missing"
        size = h = created = experiment = level = None
        category = classify(Path(name))
        if path:
            stat = path.stat()
            size = stat.st_size
            if hasattr(stat, "st_birthtime"):
                created = datetime.fromtimestamp(stat.st_birthtime, UTC).isoformat()
            state = "observed" if pins is None else "unexpected"
            if category == "runtime" and not expected:
                state = "live-excluded"
            else:
                h = digest(path)
                if expected:
                    state = "verified" if (h, size) == expected else "changed"
                if path.stat().st_mtime_ns != stat.st_mtime_ns:
                    state = "unstable"
        if ledger:
            url = "https://github.com/Ayham823/MenuAR-AI/blob/main/evaluation/" + name
            for key, entry in ledger.items():
                if url in entry["sources"]:
                    db.execute(
                        "INSERT INTO relationships VALUES(?,?,?)", (ident, "level-source", key)
                    )
                    level = key
        if state == "verified" and ext in DATABASE:
            try:
                schema, tables, ids = inspect_snapshot(path)
                db.execute(
                    "INSERT INTO databases VALUES(?,?,?,?)",
                    (ident, "ok", schema, json.dumps(tables)),
                )
                for job in ids:
                    jobs[(path.parent, str(job))] = ident
            except (sqlite3.Error, ValueError):
                state = "invalid-snapshot"
                db.execute("INSERT INTO databases VALUES(?,?,NULL,NULL)", (ident, state))
        if state in {"verified", "observed"} and ext == ".json" and size <= 8_000_000:
            try:
                raw = path.read_bytes()
                try:
                    obj = json.loads(raw)
                except json.JSONDecodeError:
                    lines = raw.splitlines()
                    if lines and re.fullmatch(rb"[0-9.]+ [0-9]+ frames", lines[0]):
                        obj = json.loads(b"\n".join(lines[1:]))
                        category = "metrics"
                    else:
                        obj = [json.loads(line) for line in lines if line.strip()]
                if (
                    state == "verified"
                    and path.name in {"manifest.json", "source-manifest.json", "assigned.json"}
                    and isinstance(obj, dict)
                    and isinstance(obj.get("records"), list)
                ):
                    for item in obj["records"]:
                        if not isinstance(item, dict):
                            continue
                        claim = item.get("image_sha256")
                        terms = item.get("license")
                        if (
                            isinstance(claim, str)
                            and HASH.fullmatch(claim)
                            and isinstance(terms, str)
                            and terms.strip()
                        ):
                            db.execute(
                                "INSERT OR IGNORE INTO declarations VALUES(?,?,?,?)",
                                (label, claim, terms.strip(), ident),
                            )
                for method, calculated in derived_digests(obj):
                    db.execute("INSERT INTO derived VALUES(?,?,?)", (ident, method, calculated))
                package = isinstance(obj, dict) and obj.get("schema") == "menuar.ar-model.v1"
                packet = obj.get("input") if package else None
                if package and isinstance(obj.get("level"), str):
                    db.execute(
                        "INSERT OR IGNORE INTO relationships VALUES(?,?,?)",
                        (ident, "declared-level", obj["level"]),
                    )
                for key, target in links(obj):
                    if (
                        isinstance(packet, dict)
                        and packet.get("name") == "summary.json"
                        and key == "sha256"
                        and packet.get("sha256") == target
                    ):
                        key = "surface_inputs_sha256"
                    db.execute(
                        "INSERT OR IGNORE INTO relationships VALUES(?,?,?)", (ident, key, target)
                    )
                if isinstance(obj, dict):
                    experiment = obj.get("experiment_id") or obj.get("run_id")
                    if not isinstance(experiment, str):
                        experiment = None
            except (ValueError, RecursionError):
                state = "invalid-json"
        db.execute(
            "INSERT INTO assets VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                ident,
                "sha256:" + h if h else None,
                experiment,
                level,
                "wsl-receipt" if pins is not None else label,
                name,
                ext,
                size,
                h,
                version,
                created,
                "restricted-review" if category == "weights" else "unknown",
                state,
                label,
                category,
                expected[0] if expected else None,
            ),
        )
    for name, path in paths.items():
        for ancestor in path.parents:
            if ancestor == root:
                break
            source = jobs.get((ancestor.parent, ancestor.name))
            if source:
                db.execute(
                    """INSERT OR IGNORE INTO relationships SELECT data_id,'job',?
                  FROM assets WHERE location=? AND path=? AND availability='verified'""",
                    (source + ":" + ancestor.name, label, name),
                )
                break


def build(data, extras=None, evaluation=levels.LEDGER.parent, output=None):
    ledger = levels.load(evaluation / "levels.json")
    sources = {"evaluation": evaluation, **(extras or {})}
    catalog = output or data / "catalog"
    if any(
        catalog.resolve().is_relative_to((data / name).resolve())
        for name in ("inbox", "restored", "recovered")
    ):
        raise ValueError("catalog inside input")
    if catalog.is_symlink() or catalog.is_junction():
        raise ValueError("linked catalog")
    for label, root in sources.items():
        if not re.fullmatch("[a-zA-Z0-9_-]+", label) or catalog.resolve().is_relative_to(
            root.resolve()
        ):
            raise ValueError("unsafe source label or recursive source")
    catalog.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=catalog) as tmp:
        file = Path(tmp) / "index.sqlite3"
        with closing(sqlite3.connect(file)) as db, db:
            db.executescript(SCHEMA)
            db.executemany(
                "INSERT INTO levels VALUES(?,?,?)",
                [(k, v["commit"], v["classification"]) for k, v in ledger.items()],
            )
            for key, entry in ledger.items():
                for source in entry["sources"]:
                    db.execute("INSERT OR IGNORE INTO level_sources VALUES(?,?)", (key, source))
            for folder in ("recovered", "restored", "inbox"):
                parent = data / folder
                if parent.is_symlink() or parent.is_junction():
                    raise ValueError("linked collection")
                if not parent.exists():
                    continue
                for root in sorted(parent.iterdir()):
                    if root.is_symlink() or root.is_junction():
                        raise ValueError("linked version")
                    if not root.is_dir():
                        continue
                    recovery = folder == "recovered"
                    if recovery and any(
                        (root / n).is_symlink()
                        for n in ["SHA256SUMS.txt", "wsl-recovery-receipt.csv"]
                    ):
                        raise ValueError("linked manifest")
                    pins = recovery_pins(root) if recovery else None
                    scan(
                        db,
                        folder + "/" + root.name,
                        root / "payload" if recovery else root,
                        root.name,
                        pins,
                    )
            for label, root in sources.items():
                scan(db, label, root, None, ledger=ledger if label == "evaluation" else None)
            db.execute("""UPDATE assets SET license='declared: ' || (
                SELECT min(d.license) FROM declarations d
                WHERE d.location=assets.location AND d.sha256=assets.sha256)
                WHERE availability='verified' AND category NOT IN ('runtime','weights')
                AND (SELECT count(DISTINCT d.license) FROM declarations d
                WHERE d.location=assets.location AND d.sha256=assets.sha256)=1""")
            if db.execute("PRAGMA foreign_key_check").fetchone() or db.execute(
                "PRAGMA integrity_check"
            ).fetchone() != ("ok",):
                raise ValueError("invalid catalog")
            report = {
                name: db.execute("SELECT count(*) FROM " + name).fetchone()[0]
                for name in (
                    "assets",
                    "duplicates",
                    "databases",
                    "levels",
                    "relationships",
                    "gaps",
                    "unresolved",
                )
            }
            report["blocked"] = db.execute(
                "SELECT count(*) FROM gaps WHERE availability!='live-excluded'"
            ).fetchone()[0]
        dest = catalog / (datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ") + ".sqlite3")
        os.link(file, dest)
        return {**report, "catalog": str(dest)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output", type=Path, help="Private index directory, e.g. /data/catalog in Docker"
    )
    parser.add_argument("--data", type=Path, default=sync_data.DATA)
    parser.add_argument("--source", action="append", default=[], metavar="LABEL=PATH")
    args = parser.parse_args()
    extras = {}
    for item in args.source:
        label, sep, path = item.partition("=")
        if not sep or not path or label in extras or label == "evaluation":
            parser.error("invalid source")
        extras[label] = Path(path)
    report = build(args.data, extras, output=args.output)
    print(json.dumps(report, indent=2))
    raise SystemExit(int(bool(report["blocked"])))


if __name__ == "__main__":
    main()
