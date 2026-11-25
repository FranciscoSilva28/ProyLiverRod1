"""Chat analítico (Momento 2) — solo disponible tras procesar el Excel."""

from flask import Blueprint, jsonify

bp = Blueprint("chat", __name__)


@bp.post("/message")
def message():
    """Recibe la pregunta, ejecuta Gemini + function calling sobre el .parquet y responde."""
    return jsonify(
        fuera_de_scope=False,
        respuesta="El chat estará disponible cuando se conecte Gemini.",
    ), 501
