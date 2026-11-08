FROM node:22-slim AS web
WORKDIR /src
COPY mobile/package.json mobile/package-lock.json mobile/.npmrc ./
RUN npm ci
COPY mobile/ ./
RUN npx expo export --platform web --output-dir /web

FROM python:3.12-slim

WORKDIR /app

RUN pip install --no-cache-dir uv

ENV PATH="/app/.venv/bin:$PATH"
COPY backend/pyproject.toml backend/uv.lock ./
RUN uv sync --frozen --no-dev

COPY backend/ .
COPY --from=web /web /app/web
ENV WEB_DIST_DIR=/app/web

RUN useradd --create-home --uid 1000 appuser && chown -R appuser:appuser /app
USER appuser

CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --proxy-headers --ws-max-size 65536"]
