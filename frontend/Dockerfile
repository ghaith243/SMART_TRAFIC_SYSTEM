FROM python:3.12-slim

WORKDIR /app

# Important: certs + outils réseau (souvent nécessaire en docker)
RUN apt-get update && apt-get install -y --no-install-recommends \
    ca-certificates \
    && rm -rf /var/lib/apt/lists/*

COPY requirements_fe.txt .

# Force PyPI + gros timeout/retries (évite "versions: none")
RUN pip install --upgrade pip setuptools wheel && \
    pip install --no-cache-dir \
      --index-url https://pypi.org/simple \
      --retries 10 --timeout 1000 \
      -r requirements_fe.txt

COPY . /app

EXPOSE 8050
CMD ["python", "app.py"]
