FROM python:3.12-slim-bookworm@sha256:44cf1793efa7c7a476bb0f2cff81443f4a072c90c1cb127e2924933daa3e8c64 AS dependencies
ENV UV_PYTHON_DOWNLOADS=never UV_LINK_MODE=copy
WORKDIR /opt/menuar
COPY pyproject.toml uv.lock ./
RUN --mount=type=cache,target=/root/.cache/uv python -m pip install --no-cache-dir uv==0.13.0 \
    && uv sync --locked --no-dev

FROM python:3.12-slim-bookworm@sha256:44cf1793efa7c7a476bb0f2cff81443f4a072c90c1cb127e2924933daa3e8c64 AS workspace
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 HOME=/tmp \
    PATH="/opt/menuar/.venv/bin:$PATH"
WORKDIR /opt/menuar
COPY --from=dependencies /opt/menuar/.venv ./.venv
COPY pyproject.toml uv.lock ./
COPY ai ai
COPY backend backend
COPY frontend frontend
COPY scripts scripts
COPY training training
COPY evaluation/levels.json evaluation/levels.json
COPY evaluation/levels evaluation/levels
COPY evaluation/real_food evaluation/real_food
COPY evaluation/replica evaluation/replica
COPY configs/roadmap.json configs/roadmap.json
COPY configs/engines configs/engines
COPY configs/drive-deliveries.json configs/drive-deliveries.json
COPY NEXT_WORK.md NEXT_WORK.md
RUN python -c "import scripts.launch_workspace, scripts.sync_data, scripts.phone_ar"
RUN mkdir /data && chown 10001:10001 /data
USER 10001:10001
CMD ["python", "-m", "scripts.launch_workspace", "--state", "/data", "--view-saved-trials"]
