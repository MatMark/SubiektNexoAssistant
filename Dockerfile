FROM node:22-bookworm-slim AS frontend
WORKDIR /ui
COPY frontend/package*.json ./
RUN npm ci --no-fund --no-audit
COPY frontend ./
RUN npm run build

FROM python:3.12-slim-bookworm AS base
COPY --from=ghcr.io/astral-sh/uv:0.10.12 /uv /usr/local/bin/uv
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PATH="/app/.venv/bin:$PATH"
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project --no-cache

FROM base AS api
RUN install -d -o 10001 -g 10001 /state
COPY --from=frontend /ui/dist frontend/dist
COPY assistant assistant
USER 10001
CMD ["uvicorn", "assistant.api:app", "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]

FROM base AS knowledge
RUN uv sync --frozen --extra knowledge --no-dev --no-install-project --no-cache
COPY scripts/download_e5.py /tmp/download_e5.py
RUN python /tmp/download_e5.py
COPY assistant assistant
COPY evaluation evaluation
USER 10001
CMD ["python", "-m", "assistant.knowledge"]

FROM base AS erp
RUN apt-get update && apt-get install -y --no-install-recommends curl ca-certificates \
    && curl -fsSL https://packages.microsoft.com/config/debian/12/packages-microsoft-prod.deb -o /tmp/ms.deb \
    && dpkg -i /tmp/ms.deb && apt-get update \
    && ACCEPT_EULA=Y apt-get install -y --no-install-recommends msodbcsql18 \
    && rm -rf /var/lib/apt/lists/* /tmp/ms.deb
COPY assistant assistant
USER 10001
CMD ["python", "-m", "assistant.erp", "--http"]
