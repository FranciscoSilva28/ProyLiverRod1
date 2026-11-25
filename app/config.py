"""Configuración leída de variables de entorno (ver .env.example)."""

import os

from dotenv import load_dotenv

load_dotenv()


class Config:
    # Flask — en Cloud Run SECRET_KEY debe venir de Secret Manager y ser igual en todas las instancias
    SECRET_KEY = os.environ.get("SECRET_KEY", "dev-only-change-me")

    # GCP / Vertex AI
    GCP_PROJECT = os.environ.get("GCP_PROJECT", "")
    GCP_LOCATION = os.environ.get("GCP_LOCATION", "us-central1")
    GEMINI_MODEL = os.environ.get("GEMINI_MODEL", "gemini-2.0-flash")  # ⚠️ pendiente #9

    # Sin GCP_PROJECT la app corre en "modo sin IA": Síntoma/Solución/Dispositivo-AW = 0
    GEMINI_ENABLED = bool(GCP_PROJECT)
    GEMINI_TEMPERATURE = float(os.environ.get("GEMINI_TEMPERATURE", "0"))
    GEMINI_MAX_OUTPUT_TOKENS = int(os.environ.get("GEMINI_MAX_OUTPUT_TOKENS", "8192"))
    CHAT_MAX_TOOL_ROUNDS = int(os.environ.get("CHAT_MAX_TOOL_ROUNDS", "6"))
    CHAT_MAX_HISTORY = int(os.environ.get("CHAT_MAX_HISTORY", "10"))  # mensajes previos enviados al modelo

    # Cloud Storage (estado de sesión: .parquet por session_id)
    GCS_BUCKET = os.environ.get("GCS_BUCKET", "")
    # Desarrollo local: sesiones en disco mientras no se conecte Cloud Storage
    LOCAL_SESSIONS_DIR = os.environ.get("LOCAL_SESSIONS_DIR", "data/sessions")

    # Límite de carga (la petición a Cloud Run admite máx. 32 MiB)
    MAX_CONTENT_LENGTH = 30 * 1024 * 1024

    # Procesamiento batch (Momento 1)
    BATCH_SIZE = int(os.environ.get("BATCH_SIZE", "50"))
    MAX_WORKERS = int(os.environ.get("MAX_WORKERS", "10"))
    MAX_RETRIES = int(os.environ.get("MAX_RETRIES", "3"))
