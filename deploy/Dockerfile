FROM node:24-bookworm-slim AS web
WORKDIR /web
COPY apps/web/package*.json ./
RUN npm ci --no-audit --no-fund
COPY apps/web .
RUN npm run build -- --mode demo

FROM python:3.11-slim-bookworm
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 \
    PATH="/usr/lib/postgresql/15/bin:${PATH}"
RUN mkdir -p /etc/postgresql-common && echo 'create_main_cluster = false' > /etc/postgresql-common/createcluster.conf \
    && apt-get update && apt-get install -y --no-install-recommends postgresql-15 \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY apps/api/requirements.txt .
RUN python -m pip install --no-cache-dir -r requirements.txt
COPY fixtures fixtures
COPY apps/api apps/api
COPY alembic.ini .
COPY --from=web /web/dist apps/web/dist
COPY deploy/start.sh /app/start.sh
USER postgres
EXPOSE 10000
CMD ["sh", "/app/start.sh"]
