import json
from types import SimpleNamespace

import pandas as pd
import pytest

from app.core.constants import COLS_TO_READ
from app.core.schemas import EvaluacionLote
from app.services import evaluator, jobs, storage
from tests.conftest import ev

SID = "c" * 32


def write_input(tmp_path, n=4):
    rows = []
    for i in range(1, n + 1):
        r = {c: "X" for c in COLS_TO_READ}
        r.update(IncidentNumber=f"INC{i}", RESOLUCION=f"nota {i}", LastResolvedDate=None, Status="Cerrado")
        rows.append(r)
    path = tmp_path / "input.xlsx"
    pd.DataFrame(rows).to_excel(path, index=False)
    return path


def correr(app, path):
    jobs._set(SID, estado="leyendo", mensaje="")
    jobs._run(app, SID, path)


def test_el_analisis_principal_nunca_llama_a_la_ia(app, tmp_path, monkeypatch):
    app.config["EVALUATOR_BACKEND"] = "gemini"
    app.config["AGENTE_MAX_TICKETS"] = 3  # el agente tampoco corre: el archivo tiene 4
    monkeypatch.setattr(evaluator, "get_client", lambda: pytest.fail("no debe llamar al modelo"))
    path = write_input(tmp_path)
    df = pd.read_excel(path)
    df.loc[1, "Status"] = "Pendiente"
    df.loc[4] = {**df.loc[0], "IncidentNumber": "INC5"}
    df.to_excel(path, index=False)
    correr(app, path)

    assert jobs.get_progress(SID)["estado"] == "completo"
    out = storage.load_dataframe(SID).set_index("IncidentNumber")
    assert out.loc["INC1", "score_total"] == 57  # solo Tiers: AP/AQ/AR 15 + AF/AG/AH 15 + AM/AN/AO 27
    assert out.loc["INC1", "justificacion_solucion"].endswith("RESOLUCION: " + evaluator.JUSTIFICACION_SIN_IA)
    assert pd.isna(out.loc["INC2", "score_total"])


def test_workers_llegan_al_cliente_de_gemini(app, monkeypatch):
    """Solo se simula el cliente: los workers (hilos) deben poder leer la configuración de Flask."""
    class Modelos:
        def generate_content(self, *, model, contents, config):
            assert model == "modelo-prueba"
            ids = [t["incident_number"] for t in json.loads(contents[contents.index("["):])]
            return SimpleNamespace(parsed=EvaluacionLote(resultados=[ev(i) for i in ids]), text="{}")

    app.config.update(BATCH_SIZE=2, MAX_WORKERS=2, MAX_RETRIES=1)
    monkeypatch.setattr(evaluator, "get_client", lambda: SimpleNamespace(models=Modelos()))
    tickets = [{"incident_number": f"INC{i}"} for i in range(5)]
    res = jobs._evaluar_lotes(tickets, evaluator.batch_fn(app.config), app.config)
    assert [r.incident_number for r in res] == [t["incident_number"] for t in tickets]


def test_job_reports_missing_columns(app, tmp_path):
    path = tmp_path / "malo.xlsx"
    pd.DataFrame([{"IncidentNumber": "INC1"}]).to_excel(path, index=False)
    jobs._set(SID, estado="leyendo", mensaje="")
    jobs._run(app, SID, path)
    p = jobs.get_progress(SID)
    assert p["estado"] == "error" and "Faltan columnas requeridas" in p["mensaje"]
