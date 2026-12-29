FROM node:24-bookworm-slim AS studio
WORKDIR /build/web-studio
COPY web-studio/package*.json ./
RUN npm ci --ignore-scripts --no-audit --no-fund
COPY deploy/compose.yaml /build/deploy/compose.yaml
COPY deploy/local/ /build/deploy/local/
COPY pyproject.toml LICENSE /build/
COPY web-studio/ ./
RUN npm run build

FROM python:3.12-slim
LABEL org.opencontainers.image.title="AGL Studio" \
    org.opencontainers.image.source="https://github.com/liiider/Agent-Growth-Layer" \
    org.opencontainers.image.description="Shared source history and access management for OpenViking workspaces" \
    org.opencontainers.image.licenses="MIT"
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 AGL_WORKSPACE=/var/lib/agl/workspace.json
WORKDIR /app
COPY pyproject.toml README.md LICENSE ./
COPY src/ ./src/
COPY --from=studio /build/src/agl/server/static/ ./src/agl/server/static/
COPY --from=studio /build/src/agl/server/sample/ ./src/agl/server/sample/
RUN python -m pip install --no-cache-dir . \
    && useradd --no-create-home --uid 10001 agl \
    && mkdir -p /var/lib/agl && chown agl /var/lib/agl
USER agl
EXPOSE 8765
HEALTHCHECK --interval=30s --timeout=4s --start-period=10s \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8765/health', timeout=3)"
CMD ["agl", "serve", "--host", "0.0.0.0"]
