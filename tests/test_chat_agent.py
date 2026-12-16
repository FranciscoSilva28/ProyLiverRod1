from types import SimpleNamespace

from google.genai import types

from app.core.schemas import MENSAJE_FUERA_DE_SCOPE
from app.services import chat_agent, storage
from tests.conftest import FakeClient, scored_df


def call_response(*calls):
    """Respuesta de Gemini con una o más llamadas a función."""
    fcs = [types.FunctionCall(name=name, args=args) for name, args in calls]
    content = types.Content(role="model", parts=[types.Part(function_call=fc) for fc in fcs])
    return SimpleNamespace(function_calls=fcs, candidates=[SimpleNamespace(content=content)], text=None)


DF_ROWS = [
    {"IncidentNumber": "INC1", "AssignedGroup": "ATS LIV", "RESOLUCION": None},
    {"IncidentNumber": "INC2", "AssignedGroup": "PVD", "RESOLUCION": None},
]


def test_tool_loop_executes_tools_and_returns_responder(app):
    df = scored_df(DF_ROWS)
    client = FakeClient([
        call_response(("contar", {"filtros": [{"columna": "AssignedGroup", "valor": "ATS LIV"}]})),
        call_response(("responder", {"fuera_de_scope": False, "respuesta": "ATS LIV tiene 1 ticket."})),
    ])

    r = chat_agent.answer(df, "¿Cuántos tickets tiene ATS LIV?", client=client)

    assert r.respuesta == "ATS LIV tiene 1 ticket." and not r.fuera_de_scope
    segunda = client.models.calls[1].contents
    fr = segunda[-1].parts[0].function_response
    assert fr.name == "contar" and fr.response["result"]["tickets"] == 1
    cfg = client.models.calls[0].config
    assert cfg.tool_config.function_calling_config.mode == "ANY"
    assert '"tickets": 2' in cfg.system_instruction  # resumen del análisis en el contexto


def test_out_of_scope_uses_standard_message(app):
    client = FakeClient([call_response(("responder", {"fuera_de_scope": True, "respuesta": "El clima es soleado"}))])
    r = chat_agent.answer(scored_df(DF_ROWS), "¿Cómo está el clima?", client=client)
    assert r.fuera_de_scope and r.respuesta == MENSAJE_FUERA_DE_SCOPE


def test_tool_error_is_returned_to_model(app):
    client = FakeClient([
        call_response(("contar", {"filtros": [{"columna": "RESOLUCION", "valor": "x"}]})),
        call_response(("responder", {"fuera_de_scope": False, "respuesta": "ok"})),
    ])
    chat_agent.answer(scored_df(DF_ROWS), "x", client=client)
    result = client.models.calls[1].contents[-1].parts[0].function_response.response["result"]
    assert "Columna no permitida" in result["error"]


def test_stops_after_max_rounds(app):
    app.config["CHAT_MAX_TOOL_ROUNDS"] = 2
    client = FakeClient([call_response(("contar", {}))] * 2)
    r = chat_agent.answer(scored_df(DF_ROWS), "x", client=client)
    assert r.respuesta == chat_agent.SIN_RESPUESTA


def test_history_is_trimmed_and_mapped(app):
    app.config["CHAT_MAX_HISTORY"] = 2
    historial = [{"role": "user", "text": "a"}, {"role": "agent", "text": "b"}, {"role": "user", "text": "c"}]
    client = FakeClient([call_response(("responder", {"fuera_de_scope": False, "respuesta": "ok"}))])
    chat_agent.answer(scored_df(DF_ROWS), "d", historial, client=client)
    contents = client.models.calls[0].contents
    assert [(c.role, c.parts[0].text) for c in contents] == [("model", "b"), ("user", "c"), ("user", "d")]


# ── Ruta /chat/message ────────────────────────────────────────────────────────

def test_route_requires_analysis(app):
    res = app.test_client().post("/chat/message", json={"pregunta": "hola"})
    assert res.status_code == 409


def test_route_disabled_without_gemini(app):
    app.config["GEMINI_ENABLED"] = False
    c = app.test_client()
    with c.session_transaction() as s:
        s["session_id"] = "0" * 32
    storage.save_dataframe("0" * 32, scored_df(DF_ROWS))
    assert c.post("/chat/message", json={"pregunta": "hola"}).status_code == 503


def test_stub_desactiva_el_chat_y_oculta_el_boton(app):
    c = app.test_client()
    boton = lambda: c.get("/").get_data(as_text=True).split('id="open-chat-btn"')[1].split(">")[0]  # noqa: E731
    assert "inline-flex" in boton()
    app.config["CHAT_ENABLED"] = False
    assert 'class="hidden' in boton()
    app.config.update(CHAT_ENABLED=True, EVALUATOR_BACKEND="stub")  # aunque Gemini esté configurado
    assert 'class="hidden' in boton()
    with c.session_transaction() as s:
        s["session_id"] = "2" * 32
    storage.save_dataframe("2" * 32, scored_df(DF_ROWS))
    assert c.post("/chat/message", json={"pregunta": "hola"}).status_code == 503


def test_route_answers_and_drops_duplicated_question(app, monkeypatch):
    seen = {}

    def fake_answer(df, pregunta, historial):
        seen.update(pregunta=pregunta, historial=historial)
        return chat_agent._final(False, "respuesta")

    monkeypatch.setattr(chat_agent, "answer", fake_answer)
    c = app.test_client()
    with c.session_transaction() as s:
        s["session_id"] = "1" * 32
    storage.save_dataframe("1" * 32, scored_df(DF_ROWS))
    res = c.post("/chat/message", json={"pregunta": "¿total?", "historial": [{"role": "user", "text": "¿total?"}]})
    assert res.status_code == 200 and res.json == {"fuera_de_scope": False, "respuesta": "respuesta"}
    assert seen["historial"] == []
