# MenuAR heavy processing engines: pycolmap (COLMAP), Blender (Cycles CPU) and torch CPU.
# The web UI keeps running with uv on the host (or the root Dockerfile); this image is only
# for processing. Every input is pinned: base image digest, uv, uv.lock, Blender archive SHA-256.
# Build and run: see scripts/engines.py.md.

ARG PYTHON_IMAGE=python:3.12-slim-bookworm@sha256:44cf1793efa7c7a476bb0f2cff81443f4a072c90c1cb127e2924933daa3e8c64

# Official Blender 4.5.17 LTS Linux x64 archive. The checksum is from
# https://download.blender.org/release/Blender4.5/blender-4.5.17.sha256 (same manifest whose
# Windows ZIP entry is recorded in docs/05-datasets/stage-14/BLENDER-AUTOMATION.md).
FROM ${PYTHON_IMAGE} AS blender
ARG BLENDER_VERSION=4.5.17
ARG BLENDER_SHA256=b7d09d1aa7c346fed1e56390e815dbf1589d47324734fbad9e2007fe75ca0b8d
ARG BLENDER_URL=https://download.blender.org/release/Blender4.5/blender-${BLENDER_VERSION}-linux-x64.tar.xz
ARG BLENDER_MIRROR=https://ftp.nluug.nl/pub/graphics/blender/release/Blender4.5/blender-${BLENDER_VERSION}-linux-x64.tar.xz
# A broken download continues from where it stopped. The checksum covers the joined file.
RUN apt-get update \
    && apt-get install -y --no-install-recommends ca-certificates curl xz-utils \
    && for url in "${BLENDER_URL}" "${BLENDER_MIRROR}" "${BLENDER_URL}" "${BLENDER_MIRROR}" "${BLENDER_MIRROR}"; do \
        curl -fsSL -C - --speed-limit 50000 --speed-time 60 -o /tmp/blender.tar.xz "${url}" && break; \
        sleep 5; \
    done \
    && echo "${BLENDER_SHA256}  /tmp/blender.tar.xz" | sha256sum -c - \
    && mkdir /opt/blender \
    && tar -xJf /tmp/blender.tar.xz -C /opt/blender --strip-components=1 \
    && rm /tmp/blender.tar.xz

# Python engines from the locked project environment plus the `engines` group (pycolmap).
# `--target no-blender` stops here (for hosts that cannot reach the Blender download).
FROM ${PYTHON_IMAGE} AS dependencies
ENV UV_PYTHON_DOWNLOADS=never UV_LINK_MODE=copy
WORKDIR /opt/menuar
COPY pyproject.toml uv.lock ./
RUN --mount=type=cache,target=/root/.cache/uv python -m pip install --no-cache-dir uv==0.13.0 \
    && uv sync --locked --no-dev --group engines

FROM ${PYTHON_IMAGE} AS no-blender
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 HOME=/tmp \
    PATH="/opt/menuar/.venv/bin:$PATH"
WORKDIR /opt/menuar
COPY --from=dependencies /opt/menuar/.venv ./.venv
COPY pyproject.toml uv.lock ./
COPY ai ai
COPY backend backend
COPY training training
COPY scripts scripts
RUN python -c "import scripts.engines, cv2, fast_simplification, pycolmap, skimage, xatlas, torch"
ENTRYPOINT ["python", "-m", "scripts.engines"]
CMD ["check"]
USER 1000:1000

# Default target: everything above plus Blender and the shared libraries it needs for
# background (-b) Cycles CPU rendering without a display.
FROM no-blender AS engines
USER root
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        libx11-6 libxi6 libxxf86vm1 libxfixes3 libxrender1 libxkbcommon0 libsm6 libice6 \
        libgl1 libegl1 libglu1-mesa \
    && rm -rf /var/lib/apt/lists/*
COPY --from=blender /opt/blender /opt/blender
RUN ln -s /opt/blender/blender /usr/local/bin/blender
USER 1000:1000
