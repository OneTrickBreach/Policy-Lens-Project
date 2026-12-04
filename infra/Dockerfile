# A11.2: the review service (D-018, D-062, docs/specs/deploy.md).
#
# Build it from the bundle, never from the repository, so nothing outside the bundle's allowlist
# is ever sent to a build:
#   uv run python -m policylens.api.deploy bundle
#   docker build -f .cache/deploy/bundle/infra/Dockerfile .cache/deploy/bundle
#
# It serves one logged run, read-only, without --live: no local models, no API key, no .env.

# The Python the runs were logged on (config.json: 3.12.10), and the uv that wrote uv.lock.
FROM python:3.12.10-slim-bookworm
COPY --from=ghcr.io/astral-sh/uv:0.13.6 /uv /bin/uv

ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 PATH="/app/.venv/bin:$PATH"
WORKDIR /app

# The locked dependencies first (base plus the `serve` extra, no dev group), then the project.
COPY pyproject.toml uv.lock README.md ./
RUN uv sync --locked --no-dev --extra serve --no-install-project
COPY . .
RUN uv sync --locked --no-dev --extra serve

# The run to serve (policylens.api.deploy.DEFAULT_RUN) and the review log on the share that
# infra/azure/deploy.ps1 mounts at /mnt/overrides (D-061). Without the share, the log lives
# in the container and goes when it does.
ARG RUN=2026-11-25-stage2-ablation-validation-silver-advisory
ENV POLICYLENS_RUN=evals/results/${RUN} \
    POLICYLENS_OVERRIDE_LOG=/mnt/overrides/${RUN}.jsonl

# Not root. The share's mount options make uid 1000 its owner (deploy.MOUNT_OPTIONS).
RUN useradd --uid 1000 --user-group --no-create-home --shell /usr/sbin/nologin policylens \
    && mkdir -p /mnt/overrides && chown policylens:policylens /mnt/overrides
USER policylens

EXPOSE 8000
CMD ["python", "-m", "policylens.api.app", "--host", "0.0.0.0", "--port", "8000"]
