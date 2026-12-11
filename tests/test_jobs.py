import json
from types import SimpleNamespace

import pandas as pd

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


def test_full_job_marks_unevaluated_tickets_and_completes(app, tmp_path, monkeypatch):
    app.config.update(BATCH_SIZE=2, MAX_WORKERS=2, MAX_RETRIES=2)
    monkeypatch.setattr(jobs.time, "sleep", lambda s: None)

    def gemini_que_omite_inc4(tickets):
        return EvaluacionLote(resultados=[ev(t["incident_number"]) for t in tickets if t["incident_number"] != "INC4"])

    monkeypatch.setattr(evaluator, "evaluate_batch", gemini_que_omite_inc4)

    jobs._set(SID, estado="leyendo", procesados=0, total=0, mensaje="")
    jobs._run(app, SID, write_input(tmp_path))

    p = jobs.get_progress(SID)
    assert p["estado"] == "completo" and p["no_evaluados"] == 1 and p["procesados"] == 4
    df = storage.load_dataframe(SID).set_index("IncidentNumber")
    assert df.loc["INC1", "score_total"] == 100
    assert df.loc["INC4", "score_total"] == 57  # solo Tiers: AP/AQ/AR 15 + AF/AG/AH 15 + AM/AN/AO 27
    assert df.loc["INC4", "justificacion_solucion"].endswith("RESOLUCION: " + evaluator.JUSTIFICACION_ERROR_IA)
    assert df.loc["INC4", "justificacion_sintoma"].endswith("RESOLUCION: " + evaluator.JUSTIFICACION_ERROR_IA)


def test_workers_llegan_al_cliente_de_gemini(app, tmp_path, monkeypatch):
    """Solo se simula el cliente: los workers (hilos) deben poder leer la configuración de Flask."""
    class Modelos:
        def generate_content(self, *, model, contents, config):
            ids = [t["incident_number"] for t in json.loads(contents[contents.index("["):])]
            return SimpleNamespace(parsed=EvaluacionLote(resultados=[ev(i) for i in ids]), text="{}")

    app.config.update(BATCH_SIZE=2, MAX_WORKERS=2, MAX_RETRIES=1)
    monkeypatch.setattr(evaluator, "get_client", lambda: SimpleNamespace(models=Modelos()))
    jobs._set(SID, estado="leyendo", procesados=0, total=0, mensaje="")
    jobs._run(app, SID, write_input(tmp_path))

    p = jobs.get_progress(SID)
    assert p["estado"] == "completo" and p["no_evaluados"] == 0


def test_job_reports_missing_columns(app, tmp_path):
    path = tmp_path / "malo.xlsx"
    pd.DataFrame([{"IncidentNumber": "INC1"}]).to_excel(path, index=False)
    jobs._set(SID, estado="leyendo", procesados=0, total=0, mensaje="")
    jobs._run(app, SID, path)
    p = jobs.get_progress(SID)
    assert p["estado"] == "error" and "Faltan columnas requeridas" in p["mensaje"]


def test_job_sends_only_closed_tickets_to_gemini(app, tmp_path, monkeypatch):
    enviados = []

    def gemini(tickets):
        enviados.extend(t["incident_number"] for t in tickets)
        return EvaluacionLote(resultados=[ev(t["incident_number"]) for t in tickets])

    monkeypatch.setattr(evaluator, "evaluate_batch", gemini)
    path = write_input(tmp_path, n=3)
    df = pd.read_excel(path)
    df.loc[1, "Status"] = "Pendiente"
    df.to_excel(path, index=False)

    jobs._set(SID, estado="leyendo", procesados=0, total=0, mensaje="")
    jobs._run(app, SID, path)

    assert sorted(enviados) == ["INC1", "INC3"]
    assert jobs.get_progress(SID)["total"] == 2
    out = storage.load_dataframe(SID).set_index("IncidentNumber")
    assert pd.isna(out.loc["INC2", "score_total"]) and out.loc["INC1", "score_total"] == 100
