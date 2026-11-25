"""Chat analítico (Momento 2) — solo disponible tras procesar el Excel."""

import logging

from flask import Blueprint, current_app, jsonify, request, session

from app.services import chat_agent, storage

bp = Blueprint("chat", __name__)
log = logging.getLogger(__name__)


def _reply(respuesta: str, status: int, fuera_de_scope: bool = False):
    return jsonify(fuera_de_scope=fuera_de_scope, respuesta=respuesta), status


@bp.post("/message")
def message():
    """Recibe la pregunta, ejecuta Gemini + function calling sobre el .parquet y responde."""
    data = request.get_json(silent=True) or {}
    pregunta = str(data.get("pregunta", "")).strip()
    historial = data.get("historial") if isinstance(data.get("historial"), list) else []
    if not pregunta:
        return _reply("Escribe una pregunta.", 400)
    if len(pregunta) > chat_agent.MAX_PREGUNTA:
        return _reply(f"La pregunta es muy larga (máx. {chat_agent.MAX_PREGUNTA} caracteres).", 400)

    sid = session.get("session_id")
    df = storage.load_dataframe(sid) if sid else None
    if df is None:
        return _reply("Primero carga y analiza un archivo.", 409)
    if not current_app.config["GEMINI_ENABLED"]:
        return _reply("El chat estará disponible cuando se conecte Gemini.", 503)

    # El historial incluye la pregunta actual al final (lo agrega el frontend): se excluye
    if historial and historial[-1].get("role") == "user" and historial[-1].get("text") == pregunta:
        historial = historial[:-1]
    try:
        r = chat_agent.answer(df, pregunta, historial)
    except Exception:
        log.exception("Fallo del chat")
        return _reply("El agente no está disponible en este momento. Intenta de nuevo.", 502)
    return jsonify(r.model_dump())
