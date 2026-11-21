#!/usr/bin/env bash
set -euo pipefail

if [[ $# -ne 1 ]]; then
    printf 'Usage: %s PATH_TO_LOCAL_RUN_ARTIFACTS\n' "$0" >&2
    exit 2
fi

source_dir="$(cd -- "$(dirname -- "$0")" && pwd)"
python="${MENUAR_PYTHON:-python3}"
port="${MENUAR_PREVIEW_PORT:-8475}"
output="$(mktemp -d)/showcase"

"$python" "$source_dir/build_showcase.py" \
    --run-root "$1" --output "$output" --base-url "http://127.0.0.1:$port/"
printf 'Development preview: http://127.0.0.1:%s/\n' "$port"
exec "$python" -m http.server "$port" --bind 127.0.0.1 --directory "$output"
