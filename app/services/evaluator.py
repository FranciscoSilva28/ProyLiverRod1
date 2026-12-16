"""Momento 1 — evaluador batch: Gemini (google-genai + structured outputs) u Ollama (modelo local).

El motor se elige con EVALUATOR_BACKEND (ver `backend`); ambos usan el mismo prompt y schema.

- Un lote = lista de tickets con AW válido (ver jobs._ticket_payload)
- Respuesta validada con pydantic (EvaluacionLote); `lote.meta` lleva motor, modelo, respuesta
  cruda, tokens de entrada/salida y tiempos (para auditar, medir y guardar el JSON por lote)
- Los reintentos y la detección de tickets faltantes viven en jobs._evaluate_with_retries

Solo la pestaña "Análisis con agente" y los scripts de calibración llaman al modelo. El análisis
principal es estático y usa `placeholder`: todo en False con una justificación que lo indica.
"""

import json
import time
import urllib.request

from flask import current_app
from google.genai import types

from app.core.schemas import EvaluacionLote, EvaluacionTicket
from app.services.gemini_client import get_client, load_prompt, load_standard

JUSTIFICACION_SIN_IA = "No evaluada en el análisis estático."
JUSTIFICACION_SIN_IA_ANTERIOR = "Evaluación IA pendiente: Gemini no está configurado."  # sesiones previas al 16/12/2026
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
    modelo = current_app.config["GEMINI_MODEL"]
    inicio = time.perf_counter()
    response = client.models.generate_content(model=modelo, contents=contents, config=config)
    segundos = time.perf_counter() - inicio
    if isinstance(response.parsed, EvaluacionLote):
        lote = response.parsed
    else:
        if not response.text:
            raise EmptyModelResponse("Respuesta vacía de Gemini (¿límite de tokens de salida?)")
        try:
            lote = EvaluacionLote.model_validate_json(response.text)
        except ValueError as e:
            raise EmptyModelResponse(f"JSON inválido de Gemini: {e}") from e
    uso = getattr(response, "usage_metadata", None)
    lote.meta.update(
        motor="gemini", modelo=modelo, respuesta_cruda=response.text, segundos=round(segundos, 2),
        tokens_entrada=getattr(uso, "prompt_token_count", None),
        tokens_salida=getattr(uso, "candidates_token_count", None),
        tokens_razonamiento=getattr(uso, "thoughts_token_count", None),  # gemini-2.5 "piensa" y se cobra
        tokens_cache=getattr(uso, "cached_content_token_count", None),
    )
    return lote


def evaluate_batch_ollama(tickets: list[dict], post=None) -> EvaluacionLote:
    """Mismo prompt y schema que Gemini, pero con un modelo local vía Ollama (/api/chat).

    `format` recibe el JSON schema de EvaluacionLote: Ollama restringe la salida a ese schema.
    """
    cfg = current_app.config
    contents = (
        f"Evalúa los siguientes {len(tickets)} tickets y devuelve un resultado por cada uno.\n\n"
        + json.dumps(tickets, ensure_ascii=False, indent=1)
    )
    body = {
        "model": cfg["OLLAMA_MODEL"],
        "messages": [{"role": "system", "content": system_instruction()}, {"role": "user", "content": contents}],
        "format": EvaluacionLote.model_json_schema(),
        "stream": False,
        "options": {"temperature": cfg["GEMINI_TEMPERATURE"], "num_ctx": cfg["OLLAMA_NUM_CTX"]},
    }
    if cfg["OLLAMA_THINK"] in ("true", "false"):
        body["think"] = cfg["OLLAMA_THINK"] == "true"
    elif cfg["OLLAMA_THINK"] in ("low", "medium", "high"):  # gpt-oss: el razonamiento se gradúa, no se apaga
        body["think"] = cfg["OLLAMA_THINK"]
    inicio = time.perf_counter()
    data = (post or _post_json)(cfg["OLLAMA_URL"].rstrip("/") + "/api/chat", body, cfg["OLLAMA_TIMEOUT"])
    segundos = time.perf_counter() - inicio
    text = (data.get("message") or {}).get("content", "")
    if not text:
        raise EmptyModelResponse(f"Respuesta vacía de Ollama: {str(data)[:200]}")
    try:
        lote = EvaluacionLote.model_validate_json(text)
    except ValueError as e:
        raise EmptyModelResponse(f"JSON inválido de Ollama: {e}") from e

    def _seg(campo):  # Ollama reporta duraciones en nanosegundos
        return round(data[campo] / 1e9, 2) if isinstance(data.get(campo), (int, float)) else None

    lote.meta.update(
        motor="ollama", modelo=cfg["OLLAMA_MODEL"], respuesta_cruda=text, segundos=round(segundos, 2),
        tokens_entrada=data.get("prompt_eval_count"), tokens_salida=data.get("eval_count"),
        segundos_carga=_seg("load_duration"),        # cargar el modelo en RAM (solo si no estaba cargado)
        segundos_entrada=_seg("prompt_eval_duration"),  # leer el prompt (prefill)
        segundos_salida=_seg("eval_duration"),        # generar el JSON
    )
    return lote


def _post_json(url: str, body: dict, timeout: int) -> dict:
    req = urllib.request.Request(url, data=json.dumps(body).encode("utf-8"),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:  # noqa: S310 (URL de configuración)
        return json.loads(resp.read().decode("utf-8"))


def backend(cfg) -> str:
    """Motor efectivo: EVALUATOR_BACKEND si está definido; si no, gemini cuando está configurado."""
    elegido = cfg.get("EVALUATOR_BACKEND", "")
    if elegido:
        if elegido not in ("gemini", "ollama", "stub"):
            raise ValueError(f"EVALUATOR_BACKEND no válido: {elegido!r} (usa gemini, ollama o stub)")
        return elegido
    return "gemini" if cfg["GEMINI_ENABLED"] else "stub"


def backend_agente(cfg) -> str | None:
    """Motor de la pestaña "Análisis con agente"; None = apagada o sin Gemini configurado."""
    motor = backend(cfg)
    return None if motor == "stub" or (motor == "gemini" and not cfg["GEMINI_ENABLED"]) else motor


def modelo_agente(cfg) -> str:
    return cfg["OLLAMA_MODEL"] if backend(cfg) == "ollama" else cfg["GEMINI_MODEL"]


def batch_fn(cfg):
    """Función de evaluación de lotes del motor configurado (se busca al llamar: tests la sustituyen)."""
    fn = {"gemini": lambda t: evaluate_batch(t), "ollama": lambda t: evaluate_batch_ollama(t)}[backend(cfg)]
    # Cada llamada abre un contexto de Flask: los workers son hilos aparte y no heredan `current_app`
    app = current_app._get_current_object()

    def en_contexto(tickets: list[dict]) -> EvaluacionLote:
        with app.app_context():
            return fn(tickets)
    return en_contexto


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
