"""Momento 2 — chat analítico con Gemini + function calling.

Patrón: el modelo llama herramientas de datos (chat_tools) las veces que necesite y termina
SIEMPRE llamando a `responder(fuera_de_scope, respuesta)` (tool_config mode=ANY). Así la
respuesta final es estructurada (RespuestaChat) sin mezclar response_schema con tools, que no
todos los modelos soportan en la misma llamada.
"""

import json
import logging

import pandas as pd
from flask import current_app
from google.genai import types

from app.core.schemas import MENSAJE_FUERA_DE_SCOPE, RespuestaChat
from app.services import chat_tools
from app.services.gemini_client import get_client, load_prompt

log = logging.getLogger(__name__)

MAX_PREGUNTA = 1000
MAX_TEXTO_HISTORIAL = 2000
SIN_RESPUESTA = "No pude completar la consulta. Intenta reformular la pregunta."

_FILTROS = {
    "type": "array",
    "description": "Condiciones que deben cumplir los tickets (se combinan con AND).",
    "items": {
        "type": "object",
        "properties": {
            "columna": {"type": "string", "enum": chat_tools.COLUMNAS},
            "operador": {"type": "string", "enum": sorted(chat_tools.OPS_TEXTO | chat_tools.OPS_NUM)},
            "valor": {"type": "string", "description": "Valor a comparar; números y true/false como texto."},
        },
        "required": ["columna", "valor"],
    },
}

FUNCTION_DECLARATIONS = [
    types.FunctionDeclaration(
        name="contar",
        description="Cuenta los tickets que cumplen los filtros (sin filtros = total del archivo).",
        parameters_json_schema={"type": "object", "properties": {"filtros": _FILTROS}},
    ),
    types.FunctionDeclaration(
        name="promedio_por",
        description="Promedio de una métrica de score agrupado por una columna de texto (máx. 30 grupos, los de más tickets).",
        parameters_json_schema={
            "type": "object",
            "properties": {
                "columna": {"type": "string", "enum": chat_tools.CATEGORICAS},
                "metrica": {"type": "string", "enum": chat_tools.NUMERICAS},
                "filtros": _FILTROS,
            },
            "required": ["columna"],
        },
    ),
    types.FunctionDeclaration(
        name="top_tickets",
        description="Lista los N tickets con menor (asc) o mayor (desc) valor de una métrica. Desempate por prioridad.",
        parameters_json_schema={
            "type": "object",
            "properties": {
                "n": {"type": "integer", "minimum": 1, "maximum": chat_tools.MAX_TOP},
                "orden": {"type": "string", "enum": ["asc", "desc"]},
                "metrica": {"type": "string", "enum": chat_tools.NUMERICAS},
                "filtros": _FILTROS,
            },
        },
    ),
    types.FunctionDeclaration(
        name="detalle_ticket",
        description="Datos completos de un ticket: categorías, scores, nota de solución y justificaciones.",
        parameters_json_schema={
            "type": "object",
            "properties": {"incident_number": {"type": "string"}},
            "required": ["incident_number"],
        },
    ),
    types.FunctionDeclaration(
        name="responder",
        description="Entrega la respuesta final al usuario. Llámala siempre para terminar.",
        parameters_json_schema={
            "type": "object",
            "properties": {
                "fuera_de_scope": {"type": "boolean", "description": "True si la pregunta no es sobre el análisis cargado."},
                "respuesta": {"type": "string"},
            },
            "required": ["fuera_de_scope", "respuesta"],
        },
    ),
]


def disponible(cfg) -> bool:
    """El chat requiere CHAT_ENABLED=true y Gemini configurado; EVALUATOR_BACKEND=stub apaga toda la IA."""
    return bool(cfg["CHAT_ENABLED"] and cfg["GEMINI_ENABLED"]) and cfg["EVALUATOR_BACKEND"] != "stub"


def _system_instruction(df: pd.DataFrame) -> str:
    return (
        load_prompt("chat_system.md")
        + "\n\n# Resumen del análisis cargado\n\n"
        + json.dumps(chat_tools.resumen(df), ensure_ascii=False)
    )


def _history_contents(historial: list[dict]) -> list[types.Content]:
    limite = current_app.config["CHAT_MAX_HISTORY"]
    contents = []
    for msg in (historial or [])[-limite:]:
        text = str(msg.get("text", ""))[:MAX_TEXTO_HISTORIAL]
        if not text:
            continue
        role = "user" if msg.get("role") == "user" else "model"
        contents.append(types.Content(role=role, parts=[types.Part(text=text)]))
    return contents


def _final(fuera_de_scope: bool, respuesta: str) -> RespuestaChat:
    if fuera_de_scope:
        return RespuestaChat(fuera_de_scope=True, respuesta=MENSAJE_FUERA_DE_SCOPE)
    return RespuestaChat(fuera_de_scope=False, respuesta=respuesta.strip() or SIN_RESPUESTA)


def answer(df: pd.DataFrame, pregunta: str, historial: list[dict] | None = None, client=None) -> RespuestaChat:
    client = client or get_client()
    cfg = current_app.config
    contents = _history_contents(historial or [])
    contents.append(types.Content(role="user", parts=[types.Part(text=pregunta[:MAX_PREGUNTA])]))

    config = types.GenerateContentConfig(
        system_instruction=_system_instruction(df),
        tools=[types.Tool(function_declarations=FUNCTION_DECLARATIONS)],
        tool_config=types.ToolConfig(function_calling_config=types.FunctionCallingConfig(mode="ANY")),
        automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
        temperature=0.2,
    )

    for _ in range(cfg["CHAT_MAX_TOOL_ROUNDS"]):
        response = client.models.generate_content(model=cfg["GEMINI_MODEL"], contents=contents, config=config)
        calls = response.function_calls or []
        if not calls:  # el modelo respondió en texto pese a mode=ANY
            return _final(False, response.text or "")

        contents.append(response.candidates[0].content)
        respuestas = []
        for call in calls:
            args = dict(call.args or {})
            if call.name == "responder":
                return _final(bool(args.get("fuera_de_scope")), str(args.get("respuesta", "")))
            tool = chat_tools.TOOLS.get(call.name)
            result = tool(df, **args) if tool else {"error": f"Herramienta desconocida: {call.name}"}
            log.info("chat tool %s(%s) -> %s", call.name, args, "error" if "error" in result else "ok")
            respuestas.append(types.Part.from_function_response(name=call.name, response={"result": result}))
        contents.append(types.Content(role="user", parts=respuestas))

    return _final(False, SIN_RESPUESTA)
