# Misma versión que el entorno local donde se probaron las dependencias
FROM python:3.15-slim

WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1

# Chromium genera el reporte PDF en el servidor (app/services/pdf_report.py)
RUN apt-get update && apt-get install -y --no-install-recommends chromium && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# Cloud Run inyecta $PORT. Threads para SSE y workers del job.
CMD exec gunicorn --bind :$PORT --workers 1 --threads 16 --timeout 0 "app:create_app()"
