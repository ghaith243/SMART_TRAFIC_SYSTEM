FROM python:3.12-slim

WORKDIR /app

RUN useradd --create-home --uid 1000 app

COPY requirements_api.txt .

ENV PIP_INDEX_URL=https://pypi.org/simple \
    PIP_DEFAULT_TIMEOUT=1000 \
    PIP_NO_CACHE_DIR=1
RUN pip install --upgrade pip && pip install --retries 5 -r requirements_api.txt

COPY --chown=app:app . /app/backend

ENV PYTHONPATH=/app \
    PYTHONUNBUFFERED=1

USER app

CMD ["sh", "-c", "python -m backend.init_db && uvicorn backend.main:app --host 0.0.0.0 --port 8000 --no-server-header --root-path \"${API_ROOT_PATH:-}\""]
