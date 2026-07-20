# syntax=docker/dockerfile:1.7
FROM python:3.12.7-slim AS base
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_DISABLE_PIP_VERSION_CHECK=1
WORKDIR /app
RUN groupadd --gid 10001 app && useradd --uid 10001 --gid app --create-home app
COPY pyproject.toml README.md ./
COPY src ./src
RUN --mount=type=cache,target=/root/.cache/pip pip install .

FROM base AS development
USER root
ENV PYTHONPATH=/app/src
RUN --mount=type=cache,target=/root/.cache/pip pip install '.[dev]'
COPY alembic.ini ./
COPY migrations ./migrations
COPY tests ./tests
RUN chown -R app:app /app
USER app

FROM base AS production
USER app
EXPOSE 8000
CMD ["/bin/sh", "-c", "exec uvicorn signalops.interfaces.api.main:app --host 0.0.0.0 --port ${PORT:-8000}"]

FROM base AS migration
USER root
COPY alembic.ini ./
COPY migrations ./migrations
RUN chown -R app:app /app
USER app
CMD ["alembic", "upgrade", "head"]
