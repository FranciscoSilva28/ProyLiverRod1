"""Schemas pydantic para structured outputs de Gemini (ver CLAUDE.md)."""

from pydantic import BaseModel, PrivateAttr


# --- Momento 1: evaluador batch ---------------------------------------------------

class EvaluacionTicket(BaseModel):
    incident_number: str
    dispositivo_en_aw: bool         # ¿se menciona el CI en AW?
    sintoma_cumple: bool            # ¿AW describe técnicamente el síntoma?
    solucion_cumple: bool           # ¿AW documenta la acción específica?
    justificacion_dispositivo: str  # solo sobre AW; Python agrega AP/AQ/AR
    justificacion_sintoma: str
    justificacion_solucion: str


class EvaluacionLote(BaseModel):
    resultados: list[EvaluacionTicket]
    # Datos de la llamada (motor, respuesta cruda, tokens, tiempos). Privado: no entra al schema
    # que se envía al modelo ni a model_dump(); lo llena evaluator.* y lo leen calibración/jobs.
    _meta: dict = PrivateAttr(default_factory=dict)

    @property
    def meta(self) -> dict:
        return self._meta


# --- Momento 2: chat analítico ----------------------------------------------------

class RespuestaChat(BaseModel):
    fuera_de_scope: bool  # True si la pregunta no es sobre el Excel procesado
    respuesta: str        # respuesta al usuario; mensaje estándar si fuera_de_scope


MENSAJE_FUERA_DE_SCOPE = "Solo puedo responder preguntas sobre el análisis del Excel cargado."
