FROM ghcr.io/astral-sh/uv:0.13.15 AS uv
FROM python:3.14-slim
COPY --from=uv /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never \
    PYTHONUNBUFFERED=1 SPLITSER_TRANSPORT=streamable-http \
    SPLITSER_COOKIE_FILE=/data/cookies.txt
WORKDIR /app
COPY api ./api
COPY mcp ./mcp
RUN cd mcp && uv sync --locked --no-dev --no-editable \
    && groupadd -g 10001 splitser && useradd -u 10001 -g 10001 -M splitser \
    && mkdir -p /data /run/splitser-mcp \
    && chown -R 10001:10001 /data /run/splitser-mcp
USER 10001:10001
ENTRYPOINT ["/app/mcp/.venv/bin/python", "-m", "splitser_mcp"]
