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
        r.update(IncidentNumber=f"INC{i}", RESOLUCION=f"nota {i}", LastResolvedDate=None)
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
    assert df.loc["INC4", "justificacion_solucion"].endswith("AW: " + evaluator.JUSTIFICACION_ERROR_IA)
    assert df.loc["INC4", "justificacion_sintoma"].endswith("AW: " + evaluator.JUSTIFICACION_ERROR_IA)


def test_job_reports_missing_columns(app, tmp_path):
    path = tmp_path / "malo.xlsx"
    pd.DataFrame([{"IncidentNumber": "INC1"}]).to_excel(path, index=False)
    jobs._set(SID, estado="leyendo", procesados=0, total=0, mensaje="")
    jobs._run(app, SID, path)
    p = jobs.get_progress(SID)
    assert p["estado"] == "error" and "Faltan columnas requeridas" in p["mensaje"]
