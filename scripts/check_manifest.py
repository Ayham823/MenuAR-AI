"""Validate a versioned image manifest, asset integrity and split isolation."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import sys

SPLITS = {"development", "train", "validation", "locked_test", "real_world_holdout"}
TEXT_FIELDS = ("sample_id", "object_id", "category", "source", "license", "split", "image_path", "image_sha256")


def asset_path(root: Path, value: str) -> Path:
    """Accept portable relative paths which resolve within the data root."""
    path = PurePosixPath(value)
    if (path.is_absolute() or ".." in path.parts or "\\" in value or ":" in value
            or path.as_posix() != value or value == "."):
        raise ValueError("expected a normalized relative POSIX path")
    resolved = (root / value).resolve()
    if not resolved.is_relative_to(root.resolve()):
        raise ValueError("asset resolves outside data root")
    if not resolved.is_file():
        raise ValueError("asset is missing or is not a regular file")
    return resolved


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def validate_manifest(payload: object, data_root: Path) -> dict:
    errors = []
    def error(code, location, message):
        errors.append({"code": code, "location": location, "message": message})
    def report(count):
        return {"valid": not errors, "schema_version": "0.1", "records_checked": count, "errors": errors}

    if not isinstance(payload, dict):
        error("schema", "$", "manifest must be an object")
        return report(0)
    if payload.get("schema_version") != "0.1":
        error("schema", "schema_version", "supported version is 0.1")
    if payload.get("purpose") not in ("development", "research"):
        error("schema", "purpose", "expected development or research")
    records = payload.get("records")
    if not isinstance(records, list) or not records:
        error("schema", "records", "expected a nonempty array")
        return report(0)
    sample_ids, objects, hashes = set(), {}, {}
    for index, record in enumerate(records):
        location = f"records[{index}]"
        if not isinstance(record, dict):
            error("schema", location, "record must be an object")
            continue
        malformed = False
        for field in TEXT_FIELDS:
            value = record.get(field)
            if not isinstance(value, str) or not value.strip() or value != value.strip():
                error("field", location + "." + field, "expected nonempty trimmed text")
                malformed = True
        if type(record.get("is_synthetic")) is not bool:
            error("field", location + ".is_synthetic", "expected explicit boolean")
            malformed = True
        if malformed:
            continue
        sample, obj, split = record["sample_id"], record["object_id"], record["split"]
        if sample in sample_ids:
            error("duplicate_sample", location, f"duplicate sample_id: {sample}")
        sample_ids.add(sample)
        if split not in SPLITS:
            error("split", location, "unknown split")
        if record["is_synthetic"] and (payload.get("purpose") != "development" or split != "development"):
            error("synthetic_scope", location, "synthetic fixtures require development purpose and split")
        identity = (split, record["category"])
        if obj in objects and objects[obj][0] != split:
            error("object_leakage", location, f"object_id appears in multiple splits: {obj}")
        if obj in objects and objects[obj][1] != record["category"]:
            error("category_conflict", location, f"inconsistent category for object_id: {obj}")
        objects.setdefault(obj, identity)
        if not re.fullmatch(r"[0-9a-f]{64}", record["image_sha256"]):
            error("hash_format", location, "image_sha256 must be 64 lowercase hexadecimal characters")
        try:
            image = asset_path(data_root, record["image_path"])
            actual_hash = sha256(image)
        except (OSError, ValueError, RuntimeError) as exc:
            error("asset", location + ".image_path", str(exc))
        else:
            if actual_hash != record["image_sha256"]:
                error("hash_mismatch", location, "image content differs from declared SHA-256")
            if actual_hash in hashes and hashes[actual_hash] != split:
                error("content_leakage", location, "identical image bytes appear in multiple splits")
            hashes.setdefault(actual_hash, split)
        # Geometry may be absent at this stage; validate any declared mesh path.
        mesh = record.get("mesh_path")
        if mesh is not None:
            try:
                if not isinstance(mesh, str) or not mesh.strip():
                    raise ValueError("mesh_path must be null or a relative path")
                asset_path(data_root, mesh)
            except (OSError, ValueError, RuntimeError) as exc:
                error("asset", location + ".mesh_path", str(exc))
    return report(len(records))


def unique_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON key: {key}")
        result[key] = value
    return result


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--data-root", type=Path, help="Default: manifest directory")
    args = parser.parse_args(argv)
    try:
        payload = json.loads(args.manifest.read_text(encoding="utf-8"), object_pairs_hook=unique_keys)
        report = validate_manifest(payload, args.data_root or args.manifest.resolve().parent)
    except (OSError, UnicodeError, ValueError, RuntimeError) as exc:
        print(json.dumps({"valid": False, "errors": [{"code": "input", "message": str(exc)}]}, ensure_ascii=False))
        return 2
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["valid"] else 1


if __name__ == "__main__":
    sys.exit(main())
