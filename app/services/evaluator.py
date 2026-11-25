"""Momento 1 — evaluador batch con Gemini (google-genai + structured outputs).

- Lotes de BATCH_SIZE tickets con AW válido
- Valida que la respuesta contenga todos los incident_number del lote
- Reintenta solo el lote (o los tickets faltantes), máx. MAX_RETRIES
"""

from app.core.schemas import EvaluacionLote


def evaluate_batch(tickets: list[dict]) -> EvaluacionLote:
    raise NotImplementedError
