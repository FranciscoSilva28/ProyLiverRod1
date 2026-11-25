import json
from types import SimpleNamespace

import pytest

from app.core.schemas import EvaluacionLote
from app.services import evaluator
from app.services.jobs import _evaluate_with_retries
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
    assert evaluator.evaluate_batch(TICKETS[:1], client=client) == lote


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
            raise RuntimeError("429 Resource exhausted")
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
