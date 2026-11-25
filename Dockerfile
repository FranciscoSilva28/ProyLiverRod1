# Misma versión que el entorno local donde se probaron las dependencias
FROM python:3.15-slim

WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# Cloud Run inyecta $PORT. Threads para SSE y workers del job.
CMD exec gunicorn --bind :$PORT --workers 1 --threads 16 --timeout 0 "app:create_app()"
