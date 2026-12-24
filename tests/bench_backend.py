"""Repeatable timings of the backend read paths on authored fixtures. No food, no engine runs.

Usage, from the root of the checkout to measure:
  PYTHONPATH="tests;." python tests/bench_backend.py [OUTPUT.json]

Counts (SQL statements, blob reads) do not depend on machine load. Compare times only between runs
made close together on the same computer; ``load`` lists what else was busy.
"""

import json
import statistics
import sys
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter, process_time
from unittest.mock import patch
from uuid import uuid4

TRIALS, LEVELS, IMAGES, RECEIPTS = 60, 500, 8, 2


def timed(action, repeat):
    """The first call, then the median wall and mean CPU time of the repeated ones, in ms."""
    start = perf_counter()
    action()
    first = perf_counter() - start
    walls, cpu = [], process_time()
    for _ in range(repeat):
        start = perf_counter()
        action()
        walls.append(perf_counter() - start)
    return {
        "first_ms": round(first * 1000, 2),
        "median_ms": round(statistics.median(walls) * 1000, 2),
        "cpu_ms": round((process_time() - cpu) / repeat * 1000, 2),
    }


def bench_levels(root):
    from scripts import levels

    book = json.loads(levels.LEDGER.read_text("utf-8"))
    template = book["levels"][-1]
    book["levels"] = [dict(template, id=f"L{n:03d}-authored") for n in range(1, LEVELS + 1)]
    ledger = root / "levels.json"
    ledger.write_text(json.dumps(book, indent=2), "utf-8")
    return timed(lambda: levels.load(ledger), 30) | {"levels": LEVELS}


def bench_trials(root):
    from backend import playground
    from scripts.phone_ar import SCHEMA

    level, body = "colmap-surface-v1", bytes(1024**2)
    digest = sha256(body).hexdigest()
    for _ in range(TRIALS):
        ident = uuid4().hex
        model = f"trial-{ident}-{level}"
        folder = root / ident / level / "output"
        folder.mkdir(parents=True)
        files = {}
        for suffix in ("glb", "usdz"):
            (folder / f"{model}.{suffix}").write_bytes(body)
            files[suffix] = {"name": f"{model}.{suffix}", "sha256": digest}
        manifest = {
            "schema": SCHEMA,
            "id": model,
            "title": level,
            "class": "preview",
            "representation": "textured_mesh",
            "level": level,
            "source": "authored",
            "note": "authored",
            "scale": {"status": "display_only"},
            "files": files,
        }
        (folder / f"{model}.json").write_text(json.dumps(manifest), "utf-8")
        trial = {
            "commit": playground.VERSIONS[level],
            "status": "succeeded",
            "model": model,
            "files": files,
        }
        record = {"id": ident, "photos": [], "trials": {level: trial}}
        (root / ident / "trial.json").write_text(json.dumps(record), "utf-8")
    with patch.object(playground, "RUNS", root):
        lab = playground.Playground(None, read_only=True)
        assert len(list(lab.entries())) == TRIALS
        lab = playground.Playground(None, read_only=True)
        return {
            "history": timed(lambda: list(lab.history()), 10),
            "entries": timed(lambda: list(lab.entries()), 10),
            "trials": TRIALS,
        }


def bench_session():
    """Status of a session whose photos each have a revision and several complete receipts."""
    import test_stage05_api

    from backend import repository, services
    from backend.storage import ArtifactStore

    case = test_stage05_api.APITests("start_session")
    case.setUp()
    try:
        session = case.start_session()
        state = case.initial(session)
        for ordinal in range(1, IMAGES + 1):
            update = case.transition(case.capture(session, ordinal), state)
            case.success(case.save_revision(update))
            for number in range(RECEIPTS):
                complete = number == RECEIPTS - 1
                case.success(case.save_evidence(case.evidence_record(update, complete=complete)))
            state = update.after

        def status():
            row = case.success(case.request("GET", f"/sessions/{session}"), 200)
            assert row["processing_status"] == "awaiting_capture", row

        reads, statements = [], []
        original_read, original_open = ArtifactStore.read, services.transaction

        def read(self, *args, **kwargs):
            reads.append(args[0])
            return original_read(self, *args, **kwargs)

        def traced(*args, **kwargs):
            from contextlib import contextmanager

            @contextmanager
            def run():
                with original_open(*args, **kwargs) as connection:
                    connection.set_trace_callback(statements.append)
                    yield connection
                    connection.set_trace_callback(None)

            return run()

        with (
            patch.object(ArtifactStore, "read", read),
            patch.object(services, "transaction", traced),
        ):
            status()
        assert repository
        return timed(status, 20) | {
            "images": IMAGES,
            "receipts": IMAGES * RECEIPTS,
            "blob_reads": len(reads),
            "distinct_blobs": len(set(reads)),
            "sql_statements": len(statements),
        }
    finally:
        case.doCleanups()


def main():
    from backend.hostinfo import host_memory

    result = {}
    for name, bench in (("levels", bench_levels), ("playground", bench_trials)):
        with TemporaryDirectory() as folder:
            result[name] = bench(Path(folder))
    result["session_status"] = bench_session()
    memory = host_memory()
    result["free_memory_gib"] = round(memory[1] / 1024**3, 1) if memory else None
    text = json.dumps(result, indent=2)
    if len(sys.argv) > 1:
        Path(sys.argv[1]).write_text(text + "\n", "utf-8")
    print(text)


if __name__ == "__main__":
    main()
