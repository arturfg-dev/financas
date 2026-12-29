FROM node:24-slim AS frontend
WORKDIR /build
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/index.html frontend/tsconfig.json frontend/vite.config.ts ./
COPY frontend/src/ ./src/
COPY frontend/public/ ./public/
RUN npm run build

FROM python:3.12-slim AS backend
COPY --from=ghcr.io/astral-sh/uv:0.14.0 /uv /bin/
WORKDIR /app/backend
COPY backend/pyproject.toml backend/uv.lock ./
COPY backend/src/ ./src/
RUN uv sync --locked --no-dev

FROM python:3.12-slim
ENV PATH="/app/backend/.venv/bin:$PATH" \
    FINANCE_DB_PATH="/app/data/finance.db" \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1
WORKDIR /app/backend
RUN groupadd --gid 10001 app \
    && useradd --create-home --uid 10001 --gid app app \
    && install -d -m 0700 -o app -g app /app/data
COPY --from=backend /app/backend/.venv /app/backend/.venv
COPY backend/src/ ./src/
COPY backend/alembic.ini ./
COPY backend/alembic/ ./alembic/
COPY --from=frontend /build/dist /app/frontend/dist
COPY docker-entrypoint.sh docker-health.py /app/
COPY LICENSE /app/LICENSE
USER 10001:10001
EXPOSE 8000
HEALTHCHECK --interval=10s --timeout=3s --start-period=10s --retries=3 \
  CMD ["python", "/app/docker-health.py"]
ENTRYPOINT ["sh", "/app/docker-entrypoint.sh"]
CMD ["serve"]
