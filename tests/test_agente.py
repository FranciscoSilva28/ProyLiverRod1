"""Pestaña "Análisis con agente": corre tras el análisis principal, sin modificarlo."""

import json
import re
from pathlib import Path

import pytest

from app.core.schemas import EvaluacionLote
from app.services import evaluator, jobs, storage
from tests.conftest import ev, scored_df
from tests.test_jobs import write_input

SID = "d" * 32


@pytest.fixture
def cliente(app):
    app.config.update(EVALUATOR_BACKEND="gemini", MAX_RETRIES=1)
    jobs._progress.clear()
    c = app.test_client()
    with c.session_transaction() as s:
        s["session_id"] = SID
    yield c
    jobs._progress.clear()


def guardar(n=2, extra=()):
    df = scored_df([{"IncidentNumber": f"INC{i}", "RESOLUCION": f"nota {i}"} for i in range(1, n + 1)] + list(extra))
    storage.save_dataframe(SID, df)
    return df


def evaluar(app):
    """Corre el job en el mismo hilo."""
    jobs._set(jobs._clave_agente(SID), estado="evaluando", mensaje="")
    jobs._run_agente(app, SID)


def test_evalua_sin_tocar_el_analisis_principal(app, cliente, monkeypatch):
    llamadas = []

    def gemini(tickets):
        llamadas.append([t["incident_number"] for t in tickets])
        return EvaluacionLote(resultados=[ev(t["incident_number"], sint=False, txt="motivo") for t in tickets])

    monkeypatch.setattr(evaluator, "evaluate_batch", gemini)
    guardar(2, extra=[{"IncidentNumber": "INC8", "RESOLUCION": None},
                      {"IncidentNumber": "INC9", "RESOLUCION": "nota", "Status": "Pendiente"}])
    assert cliente.get("/analysis/agente").get_json()["estado"] == "pendiente"
    assert llamadas == []  # consultar no llama al modelo

    evaluar(app)
    data = cliente.get("/analysis/agente").get_json()

    assert llamadas == [["INC1", "INC2"]]  # solo cerrados con nota válida
    assert data["estado"] == "completo"
    t = {x["incident"]: x for x in data["tickets"]}
    assert set(t) == {"INC1", "INC2", "INC8"}
    assert (t["INC1"]["score_estatico"], t["INC1"]["score_total"]) == (57, 85)
    assert [d["cumple"] for d in t["INC1"]["dimensiones"]] == [True, False, True]
    assert [d["maximo"] for d in t["INC1"]["dimensiones"]] == [20, 30, 50]
    assert t["INC1"]["dimensiones"][0]["justificacion"].endswith("RESOLUCION: motivo")
    assert t["INC8"]["evaluado"] is False and t["INC8"]["score_total"] == 57

    storage._cache.clear()
    principal = storage.load_dataframe(SID).set_index("IncidentNumber")
    assert principal.loc["INC1", "score_total"] == 57


def test_bloquea_archivos_grandes_y_agente_desactivado(app, cliente, monkeypatch):
    monkeypatch.setattr(jobs, "start_agente", lambda *a: pytest.fail("no debe arrancar"))
    guardar(6)
    r = cliente.post("/analysis/agente")
    assert r.status_code == 422 and "máximo es 5" in r.get_json()["error"]
    guardar(1)
    app.config["EVALUATOR_BACKEND"] = "stub"
    assert cliente.post("/analysis/agente").status_code == 422
    app.config.update(EVALUATOR_BACKEND="gemini", GEMINI_ENABLED=False)
    assert cliente.post("/analysis/agente").status_code == 422


def test_no_arranca_dos_veces(app, cliente, monkeypatch):
    monkeypatch.setattr(jobs, "_run_agente", lambda *a: None)
    guardar(1)
    assert cliente.post("/analysis/agente").status_code == 202
    assert cliente.post("/analysis/agente").status_code == 409


def test_fallo_del_modelo_no_se_muestra_como_cero(app, cliente, monkeypatch):
    guardar(2)

    def falla(tickets):
        raise RuntimeError("clave inválida")

    monkeypatch.setattr(evaluator, "evaluate_batch", falla)
    evaluar(app)
    data = cliente.get("/analysis/agente").get_json()
    assert data["estado"] == "error" and data["tickets"] == []

    monkeypatch.setattr(evaluator, "evaluate_batch", lambda t: EvaluacionLote(resultados=[ev("INC1")]))
    evaluar(app)
    data = cliente.get("/analysis/agente").get_json()
    assert "1 tickets" in data["mensaje"]
    assert {t["incident"]: t["evaluado"] for t in data["tickets"]} == {"INC1": True, "INC2": False}


@pytest.mark.parametrize("backend, n, arranca", [("gemini", 5, True), ("gemini", 6, False), ("stub", 5, False)])
def test_analizar_arranca_el_agente(app, cliente, tmp_path, monkeypatch, backend, n, arranca):
    app.config["EVALUATOR_BACKEND"] = backend
    arranques = []
    monkeypatch.setattr(jobs, "start_agente", lambda app, sid, archivo: arranques.append(sid))
    jobs._set(SID, estado="leyendo", mensaje="")
    jobs._run(app, SID, write_input(tmp_path, n=n))
    assert jobs.get_progress(SID)["estado"] == "completo"  # el estático termina en todos los casos
    assert arranques == ([SID] if arranca else [])


def test_guarda_la_respuesta_original(app, cliente, monkeypatch):
    cruda = '{"resultados": [{"incident_number": "INC1", "extra": "Síntoma"}]}'

    def gemini(tickets):
        lote = EvaluacionLote(resultados=[ev(t["incident_number"]) for t in tickets])
        lote.meta.update(motor="gemini", modelo="modelo-prueba", respuesta_cruda=cruda, tokens_entrada=10)
        return lote

    monkeypatch.setattr(evaluator, "evaluate_batch", gemini)
    guardar(1)
    jobs._run_agente(app, SID, "../../Análisis 1er: semestre.xlsx")

    (path,) = Path(app.config["RESPUESTAS_IA_DIR"]).iterdir()
    assert re.fullmatch(r"Análisis_1er_semestre_modelo-prueba_\d{4}-\d\d-\d\d_\d\d-\d\d-\d\d\.json", path.name)
    datos = json.loads(path.read_text(encoding="utf-8"))
    assert datos["tickets_enviados"] == 1 and datos["modelo"] == "modelo-prueba"
    assert datos["llamadas"] == [{"motor": "gemini", "tokens_entrada": 10, "respuesta": json.loads(cruda)}]


def test_si_no_se_puede_guardar_el_analisis_sigue(app, cliente, monkeypatch):
    monkeypatch.setattr(evaluator, "evaluate_batch",
                        lambda t: EvaluacionLote(resultados=[ev(x["incident_number"]) for x in t]))

    def sin_espacio(*a):
        raise OSError("disco lleno")

    monkeypatch.setattr(storage, "save_respuesta_ia", sin_espacio)
    guardar(1)
    evaluar(app)
    assert jobs.get_progress_agente(SID)["estado"] == "completo"


def test_sin_analisis_devuelve_404(app):
    c = app.test_client()
    assert c.get("/analysis/agente").status_code == 404
    assert c.post("/analysis/agente").status_code == 404
