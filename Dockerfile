# syntax=docker/dockerfile:1.7

ARG PYTHON_VERSION=3.11

# ---------------------------------------------------------
# Builder Stage
# ---------------------------------------------------------
FROM python:${PYTHON_VERSION}-slim AS builder

# Prevent Python from writing .pyc files and buffering stdout/stderr
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONIOENCODING=utf-8 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /build

# Install OS-level dependencies required for building Python packages
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        build-essential \
        libpq-dev \
        gcc \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .

# Upgrade pip and pre-compile dependencies into wheels for faster/cleaner runtime installation
RUN python -m pip install --upgrade pip setuptools wheel \
    && pip wheel --wheel-dir /build/wheels -r requirements.txt

# ---------------------------------------------------------
# Runtime Stage
# ---------------------------------------------------------
FROM python:${PYTHON_VERSION}-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONIOENCODING=utf-8 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PIP_NO_CACHE_DIR=1 \
    PYTHONPATH=/app

WORKDIR /app

# Install runtime OS dependencies if needed (e.g., for neo4j or db connections)
# RUN apt-get update && apt-get install -y --no-install-recommends <libs> && rm -rf /var/lib/apt/lists/*

# Create a non-root user and group
RUN addgroup --system --gid 1000 appgroup \
    && adduser --system --uid 1000 --ingroup appgroup --home /home/appuser appuser

# Install dependencies using pre-built wheels from builder
COPY --from=builder /build/wheels /tmp/wheels
COPY requirements.txt .

RUN python -m pip install --upgrade pip \
    && pip install --no-index /tmp/wheels/* \
    && rm -rf /tmp/wheels requirements.txt

# Copy source code and set ownership in a single layer to reduce image size
COPY --chown=appuser:appgroup ./app /app/app

# Adjust ownership for the entire working directory
RUN chown -R appuser:appgroup /app

# Switch to the non-root user
USER appuser

# Optional Healthcheck: verify the process is running or module is importable
HEALTHCHECK --interval=30s --timeout=10s --start-period=20s --retries=3 \
    CMD python -c "import sys; from app.main import main; sys.exit(0)" || exit 1

# Start the workflow consumer
CMD ["python", "-m", "app.main"]
