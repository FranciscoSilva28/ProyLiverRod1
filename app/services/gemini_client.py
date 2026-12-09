"""Cliente único de Gemini (Vertex AI o API key de AI Studio) y carga de prompts."""

from functools import lru_cache
from pathlib import Path

from flask import current_app
from google import genai

PROMPTS_DIR = Path(__file__).resolve().parent.parent / "prompts"
REFERENCE_DIR = Path(__file__).resolve().parent.parent.parent / "reference"


@lru_cache(maxsize=1)
def _client(project: str, location: str, api_key: str) -> genai.Client:
    if project:
        # Vertex AI (preferido): Application Default Credentials (gcloud auth application-default
        # login en local; cuenta de servicio de Cloud Run en producción)
        return genai.Client(vertexai=True, project=project, location=location)
    # API key de AI Studio: solo pruebas. En el plan gratuito Google puede usar los datos enviados
    return genai.Client(api_key=api_key)


def get_client() -> genai.Client:
    cfg = current_app.config
    return _client(cfg["GCP_PROJECT"], cfg["GCP_LOCATION"], cfg["GEMINI_API_KEY"])


@lru_cache(maxsize=None)
def load_prompt(name: str) -> str:
    return (PROMPTS_DIR / name).read_text(encoding="utf-8")


@lru_cache(maxsize=1)
def load_standard() -> str:
    return (REFERENCE_DIR / "GestionAtencionIncidentes.md").read_text(encoding="utf-8")
