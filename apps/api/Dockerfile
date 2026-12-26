FROM python:3.11-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
COPY apps/api/requirements.txt .
RUN python -m pip install --no-cache-dir -r requirements.txt
COPY apps/api apps/api
COPY fixtures fixtures
COPY alembic.ini .
USER 10001
CMD ["sh", "-ec", "python -m alembic upgrade head && exec python -m uvicorn apps.api.main:app --host 0.0.0.0 --port 8000"]
