"""Require nonempty adjacent Markdown for repository source files."""

from __future__ import annotations

import argparse
import json
from pathlib import Path, PurePosixPath
import subprocess
import sys

SOURCE_SUFFIXES = {".py", ".ts", ".tsx", ".js", ".jsx", ".go", ".sql", ".sh"}
EXEMPTION_KINDS = {"generated", "vendor", "build", "lock"}


def load_exemptions(root: Path) -> dict[str, str]:
    config = root / ".code-docs-exemptions.json"
    if not config.exists():
        return {}
    payload = json.loads(config.read_text(encoding="utf-8"))
    if not isinstance(payload, dict) or set(payload) != {"files"}:
        raise ValueError("Exemption config must contain only a 'files' object")
    records = payload["files"]
    if not isinstance(records, dict):
        raise ValueError("Exemption 'files' must be an object")
    exemptions = {}
    for name, record in records.items():
        path = PurePosixPath(name)
        if (not name or path.is_absolute() or ".." in path.parts or "\\" in name
                or ":" in name or any(char in name for char in "*?[")
                or path.as_posix() != name or path.suffix not in SOURCE_SUFFIXES):
            raise ValueError(f"Invalid exact source path in exemptions: {name}")
        if not isinstance(record, dict) or set(record) != {"kind", "reason"}:
            raise ValueError(f"Exemption requires kind and reason: {name}")
        if (not isinstance(record["kind"], str) or record["kind"] not in EXEMPTION_KINDS
                or not isinstance(record["reason"], str) or not record["reason"].strip()):
            raise ValueError(f"Invalid exemption kind or empty reason: {name}")
        exemptions[name] = record["reason"]
    return exemptions


def repository_files(root: Path) -> list[str]:
    top = subprocess.run(
        ["git", "-C", str(root), "rev-parse", "--show-toplevel"],
        check=True, capture_output=True, text=True, encoding="utf-8",
    ).stdout.strip()
    if Path(top).resolve() != root.resolve():
        raise ValueError("--root must be the Git repository root")
    result = subprocess.run(
        ["git", "-C", str(root), "ls-files", "--cached", "--others",
         "--exclude-standard", "-z"],
        check=True, capture_output=True,
    )
    return sorted(set(result.stdout.decode("utf-8").split("\0")) - {""})


def check_files(root: Path, paths: list[str], exemptions: dict[str, str]) -> list[str]:
    errors = []
    for name in paths:
        if PurePosixPath(name).suffix not in SOURCE_SUFFIXES:
            continue
        source = root / name
        if source.is_symlink():
            errors.append(f"{name}: source symlinks require an explicit policy decision")
            continue
        if not source.exists():  # A tracked source deleted in the working tree.
            continue
        if name in exemptions:
            continue
        explanation = root / (name + ".md")
        if explanation.is_symlink():
            errors.append(f"{name}: documentation must be a regular file")
            continue
        try:
            contents = explanation.read_text(encoding="utf-8").strip()
        except FileNotFoundError:
            errors.append(f"{name}: missing {name}.md")
        except (OSError, UnicodeError) as exc:
            errors.append(f"{name}: unreadable documentation ({type(exc).__name__})")
        else:
            if not contents:
                errors.append(f"{name}: documentation is empty")
    return errors


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    args = parser.parse_args(argv)
    root = args.root.resolve()
    try:
        errors = check_files(root, repository_files(root), load_exemptions(root))
    except (OSError, UnicodeError, ValueError, subprocess.CalledProcessError) as exc:
        print(f"Documentation check could not run: {exc}", file=sys.stderr)
        return 2
    if errors:
        print("\n".join(errors), file=sys.stderr)
        return 1
    print("Source documentation check passed (presence and nonempty content).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
