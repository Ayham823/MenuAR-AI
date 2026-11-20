"""Provision local owner credentials; no public signup or hard-coded demo secret."""
import argparse
import json
import os
from pathlib import Path
from backend.app.dish_store import DishStore


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data-dir', type=Path, default=Path(os.environ.get('MENUAR_DEMO_DIR', '.local/menuar-demo')))
    commands = parser.add_subparsers(dest='command', required=True)
    create = commands.add_parser('create')
    create.add_argument('--name', required=True)
    revoke = commands.add_parser('revoke')
    revoke.add_argument('--owner-id', required=True)
    args = parser.parse_args()
    store = DishStore(args.data_dir)
    if args.command == 'create':
        print(json.dumps(store.create_owner(args.name), ensure_ascii=False))
    else:
        print(json.dumps({'revoked': store.revoke_owner(args.owner_id)}))


if __name__ == '__main__':
    main()
