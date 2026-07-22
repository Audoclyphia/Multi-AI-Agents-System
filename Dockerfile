# syntax=docker/dockerfile:1.7

ARG PYTHON_VERSION=3.11

# =========================================================
# Builder
# =========================================================
FROM python:${PYTHON_VERSION}-slim AS builder

# Install uv binary
COPY --from=ghcr.io/astral-sh/uv:0.8.13 /uv /bin/uv

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_SYSTEM_PYTHON=1

WORKDIR /app

# Native build deps
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    gcc \
    libpq-dev \
    && rm -rf /var/lib/apt/lists/*

# ---------------------------------------------------------
# Install dependencies FIRST (cacheable layer)
# ---------------------------------------------------------

COPY requirements.txt .

# Regenerate lock file inside Linux builder to eliminate Windows-specific packages (like pywin32)
# The original requirements.txt already includes --extra-index-url for CPU PyTorch
RUN uv pip compile requirements.txt -o requirements.lock

RUN --mount=type=cache,target=/root/.cache/uv \
    uv pip install -r requirements.lock \
    --extra-index-url https://download.pytorch.org/whl/cpu \
    --system

# ---------------------------------------------------------
# Copy application AFTER dependencies
# ---------------------------------------------------------

COPY app ./app
COPY evals ./evals

# =========================================================
# Runtime
# =========================================================
FROM python:${PYTHON_VERSION}-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app \
    HF_HOME=/app/.cache/huggingface

WORKDIR /app

# Runtime-only libs + procps for healthcheck
RUN apt-get update && apt-get install -y --no-install-recommends \
    libpq5 \
    procps \
    && rm -rf /var/lib/apt/lists/*

# Non-root user + Cache Dir Permissions
RUN addgroup --system --gid 1000 appgroup \
    && adduser --system --uid 1000 \
       --ingroup appgroup \
       --home /home/appuser \
       appuser \
    && mkdir -p /app/logs /app/.cache/huggingface \
    && chown -R appuser:appgroup /app

# Copy installed packages from builder
COPY --from=builder /usr/local /usr/local

# Copy source
COPY --from=builder --chown=appuser:appgroup /app/app ./app
COPY --from=builder --chown=appuser:appgroup /app/evals ./evals

USER appuser

HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
    CMD pgrep -f "python -m app.main" || exit 1

CMD ["python", "-m", "app.main"]
