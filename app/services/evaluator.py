"""Momento 1 — evaluador batch con Gemini (google-genai + structured outputs).

- Un lote = lista de tickets con AW válido (ver jobs._ticket_payload)
- Respuesta validada con pydantic (EvaluacionLote)
- Los reintentos y la detección de tickets faltantes viven en jobs._evaluate_with_retries

Mientras Gemini no esté configurado (GCP_PROJECT vacío) se usa `evaluate_batch_stub`:
todo en False con una justificación que lo indica. La UI muestra el aviso "Modo sin IA".
"""

import json

from flask import current_app
from google.genai import types

from app.core.schemas import EvaluacionLote, EvaluacionTicket
from app.services.gemini_client import get_client, load_prompt, load_standard

JUSTIFICACION_SIN_IA = "Evaluación IA pendiente: Gemini no está configurado."
JUSTIFICACION_ERROR_IA = "No se pudo evaluar con IA tras varios intentos."


class EmptyModelResponse(RuntimeError):
    """Gemini no devolvió un JSON válido para el lote."""


def system_instruction() -> str:
    return (
        load_prompt("evaluator_system.md")
        + "\n\n---\n\n# Estándar de referencia: Gestión de Atención de Incidentes\n\n"
        + load_standard()
    )


def build_request(tickets: list[dict]) -> tuple[str, types.GenerateContentConfig]:
    cfg = current_app.config
    contents = (
        f"Evalúa los siguientes {len(tickets)} tickets y devuelve un resultado por cada uno.\n\n"
        + json.dumps(tickets, ensure_ascii=False, indent=1)
    )
    config = types.GenerateContentConfig(
        system_instruction=system_instruction(),
        response_mime_type="application/json",
        response_schema=EvaluacionLote,
        temperature=cfg["GEMINI_TEMPERATURE"],
        max_output_tokens=cfg["GEMINI_MAX_OUTPUT_TOKENS"],
    )
    return contents, config


def evaluate_batch(tickets: list[dict], client=None) -> EvaluacionLote:
    client = client or get_client()
    contents, config = build_request(tickets)
    response = client.models.generate_content(
        model=current_app.config["GEMINI_MODEL"], contents=contents, config=config
    )
    if isinstance(response.parsed, EvaluacionLote):
        return response.parsed
    if not response.text:
        raise EmptyModelResponse("Respuesta vacía de Gemini (¿límite de tokens de salida?)")
    try:
        return EvaluacionLote.model_validate_json(response.text)
    except ValueError as e:
        raise EmptyModelResponse(f"JSON inválido de Gemini: {e}") from e


def placeholder(incident_number: str, justificacion: str) -> EvaluacionTicket:
    """Evaluación en 0 con una justificación fija (modo sin IA o fallo definitivo)."""
    return EvaluacionTicket(
        incident_number=incident_number,
        dispositivo_en_aw=False,
        sintoma_cumple=False,
        solucion_cumple=False,
        justificacion_dispositivo=justificacion,
        justificacion_sintoma=justificacion,
        justificacion_solucion=justificacion,
    )


def evaluate_batch_stub(tickets: list[dict]) -> EvaluacionLote:
    return EvaluacionLote(resultados=[placeholder(t["incident_number"], JUSTIFICACION_SIN_IA) for t in tickets])
