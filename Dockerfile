FROM python:3.14-slim

# uv installs the exact versions recorded in uv.lock
COPY --from=ghcr.io/astral-sh/uv:0.13.10 /uv /uvx /bin/

WORKDIR /app

ENV PYTHONUNBUFFERED=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    PORT=8000

# Dependencies first, so this layer is cached until they change
COPY pyproject.toml uv.lock .python-version ./
RUN uv sync --frozen --no-dev --no-install-project

# Application code. The project is installed in editable mode (the default),
# which the app relies on to find its templates and static files in src/.
COPY README.md app.py ./
COPY src ./src
RUN uv sync --frozen --no-dev

# Run as a normal user that can write only to the generated-content folders
RUN useradd --create-home --uid 1000 appuser \
    && mkdir -p src/outputs src/images \
    && chown appuser:appuser src/outputs src/images
USER appuser

ENV PATH="/app/.venv/bin:$PATH"

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=30s --retries=3 \
    CMD ["python", "-c", "import os, urllib.request; urllib.request.urlopen(f\"http://127.0.0.1:{os.getenv('PORT', '8000')}/api/health\", timeout=4)"]

# 0.0.0.0 makes the server reachable from outside the container
CMD ["sh", "-c", "exec uvicorn app:app --host 0.0.0.0 --port ${PORT:-8000}"]
