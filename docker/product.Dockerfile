# The product server with its interface and engines, processor only.
# Start: docker compose --profile product up --build product   then open http://127.0.0.1:5182
# The engines take their pinned source from Git history, so compose mounts .git read-only.
ARG PYTHON_IMAGE=python:3.12-slim-bookworm@sha256:44cf1793efa7c7a476bb0f2cff81443f4a072c90c1cb127e2924933daa3e8c64

FROM node:22.17.1-bookworm-slim AS interface
WORKDIR /src/frontend/product
COPY frontend/product/package.json frontend/product/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY configs/engines /src/configs/engines
COPY frontend/product ./
RUN VITE_SERVICES=http VITE_API_BASE_URL=/product/v1 npx vite build --outDir /ui --emptyOutDir

FROM ${PYTHON_IMAGE} AS product
ENV UV_PYTHON_DOWNLOADS=never UV_LINK_MODE=copy PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 \
    HOME=/tmp PATH="/opt/menuar/.venv/bin:$PATH"
WORKDIR /opt/menuar
RUN apt-get update && apt-get install -y --no-install-recommends git \
    && rm -rf /var/lib/apt/lists/* \
    && git config --system --add safe.directory /opt/menuar
COPY pyproject.toml uv.lock ./
COPY requirements/product-http.txt requirements/product-http.txt
RUN --mount=type=cache,target=/root/.cache/uv python -m pip install --no-cache-dir uv==0.13.0 \
    && uv sync --locked --no-dev --group engines \
    && uv pip install --require-hashes --no-deps -r requirements/product-http.txt
COPY ai ai
COPY backend backend
COPY capture capture
COPY training training
COPY scripts scripts
COPY configs/engines configs/engines
COPY configs/product-engines.json configs/product-engines.json
COPY --from=interface /ui /opt/menuar/ui
RUN mkdir -p .local/product && ln -s /opt/menuar/ui .local/product/ui \
    && chown -R 10001:10001 .local
USER 10001:10001
EXPOSE 5182
CMD ["python", "-m", "backend.product_server", "--container"]
