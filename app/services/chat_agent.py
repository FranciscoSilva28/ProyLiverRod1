"""Momento 2 — chat analítico con Gemini + function calling.

Herramientas: contar, promedio_por, top_tickets, detalle_ticket.
⚠️ Los filtros son estructurados (columna, operador, valor) con lista blanca de columnas.
   Nunca pasar texto del modelo a df.query() ni eval().
"""

from app.core.schemas import RespuestaChat


def answer(session_id: str, pregunta: str, historial: list[dict]) -> RespuestaChat:
    raise NotImplementedError
