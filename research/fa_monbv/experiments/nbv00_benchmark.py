"""FA-MONBV NBV-00 selection performance benchmark."""

import hashlib
import json
import platform
import subprocess
import sys

from datetime import datetime, timezone
from pathlib import Path
from statistics import median
from timeit import Timer

import numpy as np

from fa_monbv.algorithms import selection

from fa_monbv.algorithms.selection import (
    select_best_view,
    select_best_view_numpy,
)


# ============================================================
# 1. Experiment Configuration
# ============================================================

SEED = 42

ROUNDS = 20

CANDIDATE_SIZES = [
    3,
    10,
    50,
    100,
    500,
    1000,
    5000,
    10000,
    100000,
]

ROOT = Path(__file__).resolve().parents[1]

RESULTS_DIR = ROOT / "results" / "nbv00"


# ============================================================
# 2. Reproducibility Metadata
# ============================================================

def get_git_commit() -> str:

    try:
        return subprocess.check_output(
            ["git", "rev-parse", "HEAD"],
            cwd=ROOT,
            text=True,
            stderr=subprocess.DEVNULL,
        ).strip()

    except (OSError, subprocess.CalledProcessError):
        return "unknown"


def file_hash(path: Path) -> str:

    return hashlib.sha256(path.read_bytes()).hexdigest()


# ============================================================
# 3. Performance Measurement
# ============================================================

def measure_time(function, gains, repetitions):

    timer = Timer(lambda: function(gains))

    elapsed_seconds = timer.timeit(
        number=repetitions
    )

    # Average execution time per call in microseconds

    return elapsed_seconds * 1_000_000 / repetitions


# ============================================================
# 4. Benchmark One Candidate Size
# ============================================================

def benchmark_size(size, rng):

    manual_times = []

    numpy_times = []

    repetitions = max(
        3,
        min(500, 100_000 // size),
    )

    # Warm-up

    warmup = rng.random(size)

    select_best_view(warmup)

    select_best_view_numpy(warmup)

    for round_index in range(ROUNDS):

        # Same input for both algorithms

        gains = rng.random(size)

        manual_index = select_best_view(gains)

        numpy_index = select_best_view_numpy(gains)

        # SCIENTIFIC VALIDATION
        # Both implementations must agree

        if manual_index != numpy_index:

            raise RuntimeError(
                f"Decision mismatch at size {size}, "
                f"round {round_index}"
            )

        # Alternate execution order

        if round_index % 2 == 0:

            manual_time = measure_time(
                select_best_view,
                gains,
                repetitions,
            )

            numpy_time = measure_time(
                select_best_view_numpy,
                gains,
                repetitions,
            )

        else:

            numpy_time = measure_time(
                select_best_view_numpy,
                gains,
                repetitions,
            )

            manual_time = measure_time(
                select_best_view,
                gains,
                repetitions,
            )

        manual_times.append(manual_time)

        numpy_times.append(numpy_time)

    manual_median = median(manual_times)

    numpy_median = median(numpy_times)

    # CORE PERFORMANCE EQUATION
    # Speedup = T_manual / T_numpy

    speedup = manual_median / numpy_median

    return {
        "candidates": size,
        "rounds": ROUNDS,
        "repetitions_per_round": repetitions,
        "manual_median_us": manual_median,
        "numpy_median_us": numpy_median,
        "speedup": speedup,
        "decisions_match": True,
        "manual_raw_us": manual_times,
        "numpy_raw_us": numpy_times,
    }


# ============================================================
# 5. Run Benchmark
# ============================================================

def main():

    rng = np.random.default_rng(SEED)

    RESULTS_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    timestamp = datetime.now(timezone.utc)

    run_id = timestamp.strftime(
        "%Y%m%dT%H%M%S_%fZ"
    )

    results = []

    print("=" * 72)
    print("FA-MONBV Research Lab")
    print("NBV-00 | Selection Performance Benchmark")
    print("=" * 72)

    print(f"Python: {platform.python_version()}")
    print(f"NumPy: {np.__version__}")
    print(f"Seed: {SEED}")
    print(f"Rounds: {ROUNDS}")

    print("-" * 72)

    print(
        f"{'N':>10}"
        f"{'Manual (us)':>18}"
        f"{'NumPy (us)':>18}"
        f"{'Speedup':>14}"
    )

    print("-" * 72)

    for size in CANDIDATE_SIZES:

        result = benchmark_size(size, rng)

        results.append(result)

        print(
            f"{size:>10,}"
            f"{result['manual_median_us']:>18.3f}"
            f"{result['numpy_median_us']:>18.3f}"
            f"{result['speedup']:>13.2f}x"
        )

    # ========================================================
    # 6. Save Scientific Experiment
    # ========================================================

    report = {
        "experiment_id": "NBV-00-D3-BENCHMARK",
        "run_id": run_id,
        "experiment_type": "synthetic_performance",
        "timestamp_utc": timestamp.isoformat(),
        "seed": SEED,
        "rounds": ROUNDS,
        "candidate_sizes": CANDIDATE_SIZES,
        "time_unit": "microseconds_per_call",
        "measurement": "median_of_round_means",
        "includes_input_validation": True,
        "python_version": sys.version,
        "numpy_version": np.__version__,
        "platform": platform.platform(),
        "processor": platform.processor(),
        "git_head": get_git_commit(),
        "selection_sha256": file_hash(
            Path(selection.__file__)
        ),
        "benchmark_sha256": file_hash(
            Path(__file__)
        ),
        "results": results,
    }

    output_path = (
        RESULTS_DIR / f"benchmark_{run_id}.json"
    )

    with output_path.open(
        "x",
        encoding="utf-8",
    ) as file:

        json.dump(
            report,
            file,
            indent=4,
            allow_nan=False,
        )

    print("-" * 72)

    print("All compared decisions matched.")

    print(f"Saved report: {output_path}")

    print("=" * 72)


if __name__ == "__main__":
    main()