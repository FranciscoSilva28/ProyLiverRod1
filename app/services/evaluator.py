"""Momento 1 — evaluador batch con Gemini (google-genai + structured outputs).

- Lotes de BATCH_SIZE tickets con AW válido
- Valida que la respuesta contenga todos los incident_number del lote
- Reintenta solo el lote (o los tickets faltantes), máx. MAX_RETRIES

Mientras Gemini no esté configurado (GCP_PROJECT vacío) se usa `evaluate_batch_stub`:
todo en False con una justificación que lo indica. La UI muestra el aviso "Modo sin IA".
"""

from app.core.schemas import EvaluacionLote, EvaluacionTicket

JUSTIFICACION_SIN_IA = "Evaluación IA pendiente: Gemini no está configurado."


def evaluate_batch(tickets: list[dict]) -> EvaluacionLote:
    raise NotImplementedError("Conexión con Gemini pendiente (ID de proyecto GCP y modelo).")


def evaluate_batch_stub(tickets: list[dict]) -> EvaluacionLote:
    return EvaluacionLote(resultados=[
        EvaluacionTicket(
            incident_number=t["incident_number"],
            dispositivo_en_aw=False,
            sintoma_cumple=False,
            solucion_cumple=False,
            justificacion_dispositivo=JUSTIFICACION_SIN_IA,
            justificacion_sintoma=JUSTIFICACION_SIN_IA,
            justificacion_solucion=JUSTIFICACION_SIN_IA,
        )
        for t in tickets
    ])
