"""Configuración leída de variables de entorno (ver .env.example)."""

import os

from dotenv import load_dotenv

load_dotenv()


class Config:
    # Flask — en Cloud Run SECRET_KEY debe venir de Secret Manager y ser igual en todas las instancias
    # Vacía (SECRET_KEY= en .env) cuenta como no definida: en local usa la de desarrollo; en Cloud Run
    # (K_SERVICE) queda vacía para que falle en lugar de firmar cookies con una clave conocida
    SECRET_KEY = os.environ.get("SECRET_KEY") or ("" if os.environ.get("K_SERVICE") else "dev-only-change-me")

    # Gemini: Vertex AI (GCP_PROJECT, recomendado) o API key de AI Studio (GEMINI_API_KEY, solo pruebas)
    GCP_PROJECT = os.environ.get("GCP_PROJECT", "")
    GCP_LOCATION = os.environ.get("GCP_LOCATION", "us-central1")
    GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "")
    GEMINI_MODEL = os.environ.get("GEMINI_MODEL", "gemini-2.0-flash")  # pendiente #9: confirmar modelo

    # Sin Gemini la app corre en "modo sin IA" (solo puntúan los Tiers) y el chat queda deshabilitado
    GEMINI_ENABLED = bool(GCP_PROJECT or GEMINI_API_KEY)

    # Motor del evaluador batch: "gemini" | "ollama" | "stub" (sin IA).
    # Vacío = automático: gemini si está configurado, si no stub. El chat siempre usa Gemini;
    # con "stub" también queda desactivado.
    EVALUATOR_BACKEND = os.environ.get("EVALUATOR_BACKEND", "").strip().lower()
    OLLAMA_URL = os.environ.get("OLLAMA_URL", "http://localhost:11434")
    OLLAMA_MODEL = os.environ.get("OLLAMA_MODEL", "qwen3:30b-a3b")
    # Contexto del modelo: el prompt + estándar ocupan ~3-4k tokens; el default de Ollama (2-4k) los corta
    OLLAMA_NUM_CTX = int(os.environ.get("OLLAMA_NUM_CTX", "16384"))
    OLLAMA_TIMEOUT = int(os.environ.get("OLLAMA_TIMEOUT", "1800"))  # s por lote (en CPU es lento)
    # "false" desactiva el modo de razonamiento (Qwen3 y similares: mucho más rápido). Vacío = no enviar
    OLLAMA_THINK = os.environ.get("OLLAMA_THINK", "false").strip().lower()
    GEMINI_TEMPERATURE = float(os.environ.get("GEMINI_TEMPERATURE", "0"))
    GEMINI_MAX_OUTPUT_TOKENS = int(os.environ.get("GEMINI_MAX_OUTPUT_TOKENS", "8192"))
    CHAT_MAX_TOOL_ROUNDS = int(os.environ.get("CHAT_MAX_TOOL_ROUNDS", "6"))
    CHAT_MAX_HISTORY = int(os.environ.get("CHAT_MAX_HISTORY", "10"))  # mensajes previos enviados al modelo

    # Cloud Storage (estado de sesión: .parquet por session_id)
    GCS_BUCKET = os.environ.get("GCS_BUCKET", "")
    # Desarrollo local: sesiones en disco mientras no se conecte Cloud Storage
    LOCAL_SESSIONS_DIR = os.environ.get("LOCAL_SESSIONS_DIR", "data/sessions")

    # Reporte PDF: Chrome/Chromium/Edge del servidor (vacío = detectar el instalado)
    CHROME_PATH = os.environ.get("CHROME_PATH", "")
    PDF_TIMEOUT = int(os.environ.get("PDF_TIMEOUT", "90"))  # s

    # Límite de carga (la petición a Cloud Run admite máx. 32 MiB)
    MAX_CONTENT_LENGTH = 30 * 1024 * 1024

    # Procesamiento batch (Momento 1)
    # Lotes de 10: con 25 o más baja la calidad de Síntoma (medido con scripts/medir_workers.py)
    BATCH_SIZE = int(os.environ.get("BATCH_SIZE", "10"))
    MAX_WORKERS = int(os.environ.get("MAX_WORKERS", "10"))
    MAX_RETRIES = int(os.environ.get("MAX_RETRIES", "3"))
