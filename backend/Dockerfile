FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app
COPY backend/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt
COPY backend/app ./app
COPY backend/alembic ./alembic
COPY backend/alembic.ini ./alembic.ini
COPY backend/tests ./tests
COPY frontend/public ./test-assets/frontend/public

EXPOSE 8000
CMD ["sh", "-c", "alembic upgrade head && if [ \"${DEMO_TOOLS:-false}\" = \"true\" ]; then python -m app.seed --demo --live 9; else python -m app.seed; fi && uvicorn app.main:app --host 0.0.0.0 --port 8000"]

