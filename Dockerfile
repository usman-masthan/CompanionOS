FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && useradd --system --user-group --uid 10001 lifeos

COPY --chown=lifeos:lifeos app app
COPY --chown=lifeos:lifeos static static
COPY --chown=lifeos:lifeos alembic alembic
COPY --chown=lifeos:lifeos alembic.ini .
USER lifeos
EXPOSE 3000

CMD ["sh", "-c", "alembic upgrade head && exec uvicorn app.main:app --host 0.0.0.0 --port 3000 --no-access-log"]
