FROM python:3.12-slim

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    ca-certificates \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --create-home --uid 1000 app

COPY requirements_fe.txt .

RUN pip install --upgrade pip setuptools wheel && \
    pip install --no-cache-dir \
      --index-url https://pypi.org/simple \
      --retries 10 --timeout 1000 \
      -r requirements_fe.txt

COPY --chown=app:app . /app

USER app
EXPOSE 8050
CMD ["gunicorn", "--bind", "0.0.0.0:8050", "--workers", "2", "--threads", "4", "--timeout", "60", "app:server"]
