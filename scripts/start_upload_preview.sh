#!/usr/bin/env bash
set -eu

cd "$(dirname "${BASH_SOURCE[0]}")/.."
menuar_root="${MENUAR_ROOT:-$HOME/MenuAR-AI}"
backend_python="$menuar_root/.venv-backend/bin/python"
research_python="$menuar_root/.venv/bin/python"
port="${MENUAR_UPLOAD_PORT:-8010}"
origin="http://127.0.0.1:$port"
if [ -z "${MENUAR_DEMO_DIR:-}" ] && [ -f "$menuar_root/.local/upload-preview-data-path" ]; then
    IFS= read -r MENUAR_DEMO_DIR < "$menuar_root/.local/upload-preview-data-path"
fi
export MENUAR_DEMO_DIR="${MENUAR_DEMO_DIR:-$menuar_root/.local/upload-preview-data}"
export MENUAR_PUBLIC_ORIGIN="${MENUAR_PUBLIC_ORIGIN:-$origin}"
export MENUAR_LOCAL_PREVIEW=1

preview="$(mktemp -d)"
worker_pid=
cleanup() {
    if [ -n "$worker_pid" ]; then
        kill -- "-$worker_pid" 2>/dev/null || true
        wait "$worker_pid" 2>/dev/null || true
    fi
    rm -rf -- "$preview"
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

export MENUAR_SHOWCASE_DIR="$preview/gallery"
export PYTHONPATH="$menuar_root/.local/showcase-deps:$menuar_root/.local/quicklook-deps${PYTHONPATH:+:$PYTHONPATH}"
"$research_python" tools/project_control/showcase/build_showcase.py \
    --run-root "$menuar_root/.local" --output "$MENUAR_SHOWCASE_DIR" \
    --base-url "${MENUAR_PUBLIC_ORIGIN%/}/" --quick-look --with-upload

if [ "${MENUAR_ENABLE_WORKER:-1}" = 1 ]; then
    setsid "$backend_python" -m backend.app.worker --provider triposr \
        --triposr-python "$research_python" --triposr-runtime "$menuar_root/.local/phase15-research" \
        --triposr-assets "$menuar_root/.local/phase11" --quick-look-python "$research_python" &
    worker_pid=$!
fi
printf 'MenuAR upload preview: %s/\n' "$origin"
"$backend_python" -m uvicorn backend.app.main:create_app --factory --host 127.0.0.1 --port "$port" --no-proxy-headers --no-access-log
