import json
from types import SimpleNamespace

import pytest
from google.genai import errors as genai_errors

from app.core.schemas import EvaluacionLote
from app.services import evaluator
from app.services.jobs import MAX_ESPERAS, _evaluate_with_retries
from tests.conftest import FakeClient, ev

TICKETS = [
    {"incident_number": "INC1", "resolucion": "Se reemplazó el cargador de la laptop", "categorizacion": ["FALLA / ERROR", None, None],
     "resolucion_tiers": [None, None, None], "producto_cierre": ["HARDWARE", "WORKSTATION", "LAPTOP"]},
    {"incident_number": "INC2", "resolucion": "PRUEBA", "categorizacion": [None, None, None],
     "resolucion_tiers": [None, None, None], "producto_cierre": [None, None, None]},
]


def test_request_includes_prompt_standard_tickets_and_schema(app):
    lote = EvaluacionLote(resultados=[ev("INC1"), ev("INC2", False, False, False)])
    client = FakeClient([SimpleNamespace(parsed=lote, text=None)])

    result = evaluator.evaluate_batch(TICKETS, client=client)

    assert result == lote
    call = client.models.calls[0]
    assert call.model == "modelo-prueba"
    assert "Formato Nota de Solución" in call.config.system_instruction  # estándar incluido
    assert "la ausencia de Tiers nunca penaliza" in call.config.system_instruction
    assert call.config.response_schema is EvaluacionLote
    assert call.config.response_mime_type == "application/json"
    payload = json.loads(call.contents[call.contents.index("["):])
    assert [t["incident_number"] for t in payload] == ["INC1", "INC2"]


def test_falls_back_to_text_json(app):
    lote = EvaluacionLote(resultados=[ev("INC1")])
    client = FakeClient([SimpleNamespace(parsed=None, text=lote.model_dump_json())])
    assert evaluator.evaluate_batch(TICKETS[:1], client=client).resultados == lote.resultados


def test_gemini_meta_has_raw_text_and_usage(app):
    lote = EvaluacionLote(resultados=[ev("INC1")])
    uso = SimpleNamespace(prompt_token_count=4100, candidates_token_count=350,
                          thoughts_token_count=120, cached_content_token_count=None)
    client = FakeClient([SimpleNamespace(parsed=None, text=lote.model_dump_json(), usage_metadata=uso)])
    meta = evaluator.evaluate_batch(TICKETS[:1], client=client).meta
    assert meta["motor"] == "gemini" and meta["modelo"] == "modelo-prueba"
    assert meta["respuesta_cruda"] == lote.model_dump_json()
    assert (meta["tokens_entrada"], meta["tokens_salida"], meta["tokens_razonamiento"]) == (4100, 350, 120)
    assert meta["segundos"] >= 0


def test_meta_is_not_sent_to_model():
    lote = EvaluacionLote(resultados=[ev("INC1")])
    lote.meta["respuesta_cruda"] = "x"
    assert "meta" not in EvaluacionLote.model_json_schema()["properties"]
    assert "meta" not in lote.model_dump() and "_meta" not in lote.model_dump()


@pytest.mark.parametrize("text", [None, "", "{no es json"])
def test_empty_or_invalid_response_raises(app, text):
    client = FakeClient([SimpleNamespace(parsed=None, text=text)])
    with pytest.raises(evaluator.EmptyModelResponse):
        evaluator.evaluate_batch(TICKETS[:1], client=client)


def test_retries_with_backoff_then_succeeds():
    calls, sleeps = [], []

    def flaky(batch):
        calls.append([t["incident_number"] for t in batch])
        if len(calls) == 1:
            raise RuntimeError("falla de red")
        return EvaluacionLote(resultados=[ev(t["incident_number"]) for t in batch])

    res = _evaluate_with_retries(TICKETS, flaky, max_retries=3, sleep=sleeps.append)
    assert [r.incident_number for r in res] == ["INC1", "INC2"]
    assert sleeps == [2]


def test_retries_only_missing_tickets_and_ignores_unknown():
    calls = []

    def partial(batch):
        calls.append([t["incident_number"] for t in batch])
        if len(calls) == 1:  # devuelve solo INC1 y un ID que no se pidió
            return EvaluacionLote(resultados=[ev("INC1"), ev("INC999")])
        return EvaluacionLote(resultados=[ev(t["incident_number"]) for t in batch])

    res = _evaluate_with_retries(TICKETS, partial, max_retries=3, sleep=lambda s: None)
    assert calls == [["INC1", "INC2"], ["INC2"]]
    assert sorted(r.incident_number for r in res) == ["INC1", "INC2"]


def test_gives_up_after_max_retries():
    def always_fails(batch):
        raise RuntimeError("caído")

    sleeps = []
    assert _evaluate_with_retries(TICKETS, always_fails, max_retries=3, sleep=sleeps.append) == []
    assert sleeps == [2, 4]


def _error_503(*_):
    raise genai_errors.ServerError(503, {"error": {"code": 503, "message": "high demand", "status": "UNAVAILABLE"}})


def test_overload_waits_longer_without_using_up_retries():
    calls, sleeps = [], []

    def saturado(batch):
        calls.append(len(batch))
        if len(calls) <= 5:
            _error_503()
        return EvaluacionLote(resultados=[ev(t["incident_number"]) for t in batch])

    res = _evaluate_with_retries(TICKETS, saturado, max_retries=3, sleep=sleeps.append)
    assert len(res) == 2
    assert all(base <= s <= base * 1.2 for s, base in zip(sleeps, [5, 10, 20, 40, 60], strict=True))


def test_overload_gives_up_after_max_waits():
    sleeps = []
    assert _evaluate_with_retries(TICKETS, _error_503, max_retries=3, sleep=sleeps.append) == []
    assert len(sleeps) == MAX_ESPERAS


def test_truncated_response_splits_batch_and_isolates_bad_ticket():
    tickets = [{"incident_number": f"INC{i}"} for i in range(1, 6)]

    def cortado(batch):
        ids = [t["incident_number"] for t in batch]
        if len(ids) > 2 or "INC4" in ids:
            raise evaluator.EmptyModelResponse("JSON cortado")
        return EvaluacionLote(resultados=[ev(i) for i in ids])

    res = _evaluate_with_retries(tickets, cortado, max_retries=2, sleep=lambda s: None)
    assert sorted(r.incident_number for r in res) == ["INC1", "INC2", "INC3", "INC5"]


def test_ollama_sends_prompt_schema_and_parses(app):
    lote = EvaluacionLote(resultados=[ev("INC1"), ev("INC2", False, False, False)])
    llamadas = []

    def fake_post(url, body, timeout):
        llamadas.append((url, body, timeout))
        return {"message": {"content": lote.model_dump_json()}, "prompt_eval_count": 3900, "eval_count": 640,
                "load_duration": 1_500_000_000, "prompt_eval_duration": 30_000_000_000,
                "eval_duration": 85_250_000_000}

    app.config.update(OLLAMA_URL="http://localhost:11434/", OLLAMA_MODEL="qwen-prueba", OLLAMA_THINK="false")
    result = evaluator.evaluate_batch_ollama(TICKETS, post=fake_post)
    assert result.resultados == lote.resultados
    assert result.meta["motor"] == "ollama" and result.meta["modelo"] == "qwen-prueba"
    assert result.meta["respuesta_cruda"] == lote.model_dump_json()
    assert (result.meta["tokens_entrada"], result.meta["tokens_salida"]) == (3900, 640)
    assert (result.meta["segundos_carga"], result.meta["segundos_entrada"], result.meta["segundos_salida"]) == (
        1.5, 30.0, 85.25)
    url, body, _ = llamadas[0]
    assert url == "http://localhost:11434/api/chat" and body["model"] == "qwen-prueba"
    assert body["format"] == EvaluacionLote.model_json_schema() and body["think"] is False
    assert "Formato Nota de Solución" in body["messages"][0]["content"]
    assert "Se reemplazó el cargador" in body["messages"][1]["content"]
    assert body["options"]["num_ctx"] == app.config["OLLAMA_NUM_CTX"]


def test_ollama_invalid_json_raises(app):
    with pytest.raises(evaluator.EmptyModelResponse):
        evaluator.evaluate_batch_ollama(TICKETS, post=lambda *a: {"message": {"content": "no es json"}})


@pytest.mark.parametrize("cfg, esperado", [
    ({"EVALUATOR_BACKEND": "", "GEMINI_ENABLED": True}, "gemini"),
    ({"EVALUATOR_BACKEND": "", "GEMINI_ENABLED": False}, "stub"),
    ({"EVALUATOR_BACKEND": "ollama", "GEMINI_ENABLED": False}, "ollama"),
])
def test_backend_selection(cfg, esperado):
    assert evaluator.backend(cfg) == esperado


def test_backend_invalid():
    with pytest.raises(ValueError):
        evaluator.backend({"EVALUATOR_BACKEND": "otro", "GEMINI_ENABLED": False})
