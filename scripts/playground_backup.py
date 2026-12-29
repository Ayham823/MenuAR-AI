"""Copy a finished trial to private storage or verify and restore a teammate's copy."""

import argparse
import hashlib
import json
import shutil
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import UUID

from backend.playground import ENGINES, RUNS, VERSIONS, model_dir, verified_batch
from scripts.sync_data import DATA, inventory

BACKUPS = DATA / "backups" / "playground"


def verify(root):
    files = inventory(root)
    selected = {
        name: sha
        for name, sha in files.items()
        if name.endswith((".jpg", ".json", ".glb", ".usdz", ".ply", ".png"))
    }
    record = json.loads((root / "trial.json").read_bytes())
    ident = UUID(hex=record["id"]).hex
    if record["id"] != ident or not record["trials"]:
        raise ValueError("Invalid trial")
    for i, photo in enumerate(record["photos"]):
        for kind, field in (("original", "sha256"), ("input", "input_sha256")):
            if selected.get(f"{kind}/{i:02d}.jpg") != photo[field]:
                raise ValueError("Input mismatch")
    photos = record["photos"]
    batch = None
    if any("batch_sha256" in t for t in record["trials"].values()):
        batch = verified_batch(root / "input", photos)
        if batch is None:
            raise ValueError("Invalid input batch")
    for level, trial in record["trials"].items():
        if (
            level not in VERSIONS
            or trial["commit"] != VERSIONS[level]
            or trial["status"] not in {"succeeded", "failed"}
        ):
            raise ValueError("Trial incomplete or version unavailable")
        if "batch_sha256" in trial:
            count = 1 if "{first_photo}" in ENGINES[level].command else len(photos)
            if trial["batch_sha256"] != batch or trial.get("input_count") != count:
                raise ValueError("Batch receipt mismatch")
        if "profile_sha256" in trial and (
            selected.get(f"{level}/profile.json") != trial["profile_sha256"]
        ):
            raise ValueError("Profile mismatch")
        if trial["status"] == "succeeded":
            model = f"trial-{ident}-{level}"
            directory = model_dir(level)
            prefix = f"{level}/{directory}/{model}"
            manifest = json.loads((root / (prefix + ".json")).read_bytes())
            if (
                trial["model"] != model
                or manifest["id"] != model
                or manifest["files"] != trial["files"]
            ):
                raise ValueError("Wrong model")
            for suffix in ("glb", "usdz"):
                if selected.get(prefix + "." + suffix) != trial["files"][suffix]["sha256"]:
                    raise ValueError("Model mismatch")
    fingerprint = hashlib.sha256(json.dumps(selected, sort_keys=True).encode()).hexdigest()
    return ident, selected, fingerprint


def transfer(source, destination, expected=None):
    ident, files, fingerprint = verify(source)
    if expected is not None and expected != fingerprint:
        raise ValueError("Private receipt mismatch")
    destination.mkdir(parents=True, exist_ok=True)
    final = destination / ident
    if final.exists():
        if verify(final)[2] != fingerprint:
            raise FileExistsError("Conflicting trial, preserve both copies")
        return fingerprint
    with TemporaryDirectory(dir=destination) as tmp:
        stage = Path(tmp)
        for name in files:
            path = stage / name
            path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source / name, path)
        if verify(stage)[2] != fingerprint:
            raise ValueError("Staging verification failed")
        stage.rename(final)
    return fingerprint


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    choice = parser.add_mutually_exclusive_group(required=True)
    choice.add_argument("--backup", type=UUID)
    choice.add_argument("--restore", type=Path)
    parser.add_argument("--sha256")
    args = parser.parse_args()
    if args.backup:
        print(transfer(RUNS / args.backup.hex, BACKUPS))
    elif args.sha256:
        print(transfer(args.restore, RUNS, args.sha256))
    else:
        parser.error("Provide the trusted sender's SHA-256 via --sha256")


if __name__ == "__main__":
    main()
