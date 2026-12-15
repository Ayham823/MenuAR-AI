"""Plan (never execute) retention for versioned backup packages.

Proposed policy, pending owner approval: keep the three newest backups that have a verified
restore receipt, every backup that is newer than the newest verified one, every backup that
has not been verified, and every package that carries unique research evidence. Anything
else is listed only as a candidate for a separately approved manual removal. This tool has
no delete operation.
"""

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DELIVERIES = ROOT / "configs" / "drive-deliveries.json"
KEEP_VERIFIED = 3


def plan(packages: list[dict], keep: int = KEEP_VERIFIED) -> list[dict]:
    """Return a keep/candidate decision with a reason for every package, newest first."""
    ordered = sorted(packages, key=lambda p: p["version"], reverse=True)
    verified = [p["version"] for p in ordered if p.get("verified_restores")]
    kept_verified = set(verified[:keep])
    newest_verified = verified[0] if verified else None
    decisions = []
    for package in ordered:
        version = package["version"]
        if package.get("unique_evidence"):
            action, reason = "keep", "unique research evidence"
        elif not package.get("verified_restores"):
            action, reason = "keep", "no verified restore receipt yet"
        elif version in kept_verified:
            action, reason = "keep", f"one of the {keep} newest verified backups"
        elif newest_verified is not None and version > newest_verified:
            action, reason = "keep", "newer than the newest verified backup"
        else:
            action, reason = "candidate", "older verified backup beyond the retention window"
        decisions.append({"version": version, "action": action, "reason": reason})
    return decisions


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inventory", type=Path, default=DELIVERIES)
    parser.add_argument("--keep", type=int, default=KEEP_VERIFIED)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    if args.keep < 1:
        parser.error("--keep must be at least 1")
    packages = json.loads(args.inventory.read_text("utf-8"))["deliveries"]
    decisions = plan(packages, args.keep)
    if args.json:
        print(json.dumps(decisions, indent=2))
    else:
        for item in decisions:
            print(f"{item['action']:9} {item['version']:16} {item['reason']}")
        print("Dry run only: nothing is deleted. Removal needs a separate owner approval.")
    sys.exit(0)


if __name__ == "__main__":
    main()
