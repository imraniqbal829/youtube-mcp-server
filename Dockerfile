# ---- build stage: install locked dependencies with uv ----
FROM python:3.12-slim AS build

COPY --from=ghcr.io/astral-sh/uv:0.10.9 /uv /bin/uv
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    UV_PROJECT_ENVIRONMENT=/app/.venv

WORKDIR /app
COPY pyproject.toml uv.lock README.md ./
RUN uv sync --locked --no-dev --no-install-project
COPY src ./src
RUN uv sync --locked --no-dev --no-editable

# ---- runtime stage: just Python + the venv, running as a non-root user ----
FROM python:3.12-slim

RUN useradd --create-home --uid 1000 app \
 && mkdir -p /app/.cache /app/results \
 && chown app:app /app/.cache /app/results
WORKDIR /app
COPY --from=build --chown=app:app /app/.venv /app/.venv

ENV PATH="/app/.venv/bin:$PATH" \
    PYTHONUNBUFFERED=1 \
    MCP_TRANSPORT=http \
    MCP_HOST=0.0.0.0 \
    MCP_PORT=8000 \
    CACHE_DIR=/app/.cache \
    RESULTS_DIR=/app/results

USER app
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=3)" || exit 1

# HTTP server by default (Claude Code, Inspector).
# Claude Desktop uses: docker exec -i youtube-mcp youtube-mcp --transport stdio
CMD ["youtube-mcp"]
