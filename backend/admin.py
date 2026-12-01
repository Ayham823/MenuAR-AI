"""Local operator-only schema initialization, synthetic grants and storage reconciliation."""

import argparse
import json
import os

from backend.access import Principal, provision
from backend.app import prepare
from backend.database import transaction
from backend.settings import Settings


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    subcommands = parser.add_subparsers(dest="command", required=True)
    subcommands.add_parser("init")
    subcommands.add_parser("recover")
    grant = subcommands.add_parser("grant")
    for name in ("identity", "scope", "audience", "purpose", "role"):
        grant.add_argument(name)
    args = parser.parse_args()
    settings = Settings.from_environment()
    store = prepare(settings)
    if args.command == "init":
        print("Stage 05 schema ready")
        return
    with transaction(settings.database, write=True) as connection:
        if args.command == "recover":
            print(json.dumps(store.recover(connection), sort_keys=True))
        else:
            principal = Principal(args.identity, args.scope, args.audience, args.purpose, args.role)
            provision(connection, principal, os.environ.get("MENUAR_ACCESS_TOKEN", ""))


if __name__ == "__main__":
    main()
