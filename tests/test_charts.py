import pandas as pd

from app.core.constants import COLS_TO_READ
from app.services import charts
from app.services.cleaning import clean
from app.services.evaluator import evaluate_batch_stub
from app.services.scoring import apply_ai_results, compute_totals, score_tiers


def scored_df(rows: list[dict]) -> pd.DataFrame:
    base = {c: "X" for c in COLS_TO_READ}
    base["Status"] = "Cerrado"
    df = score_tiers(clean(pd.DataFrame([{**base, **r} for r in rows])))
    tickets = [{"incident_number": i} for i in df.loc[df["aw_valido"], "IncidentNumber"]]
    return compute_totals(apply_ai_results(df, evaluate_batch_stub(tickets).resultados))


def test_build_all_produces_every_chart():
    df = scored_df([
        {"IncidentNumber": "INC1", "PRIORIDAD": "01-CRITICO", "AssignedGroup": "ATS LIV", "RESOLUCION": "texto",
         "LastResolvedDate": "05/07/2026, 12:05:22 PM"},
        {"IncidentNumber": "INC2", "PRIORIDAD": "04-BAJO", "AssignedGroup": None, "RESOLUCION": None,
         "LastResolvedDate": "06/07/2026, 12:05:22 PM", "ClosureProductCategoryTier1": "SIN DATOS"},
    ])
    data = charts.build_all(df)
    # Tiers sin IA: INC1 = AP/AQ/AR 15 + AF/AG/AH 15 + AM/AN/AO 27 = 57 · INC2 = 10 + 15 + 27 = 52 → 54.5
    assert data["kpis"] == {"tickets": 2, "score_promedio": 54.5, "pct_aw_vacio": 50.0}
    assert all(fig is not None for fig in data["charts"].values())
    assert [r["incident"] for r in data["tabla"]] == ["INC2", "INC1"]  # INC2 tiene menor score (AP inválido)


def test_temporal_chart_none_without_dates():
    df = scored_df([{"IncidentNumber": "INC1", "RESOLUCION": "texto", "LastResolvedDate": None}])
    assert charts.build_all(df)["charts"]["temporal"] is None


def test_results_route_detects_no_ai_mode(app):
    from app.services import storage
    c = app.test_client()
    with c.session_transaction() as s:
        s["session_id"] = "2" * 32
    storage.save_dataframe("2" * 32, scored_df([{"IncidentNumber": "INC1", "RESOLUCION": "texto"}]))
    assert c.get("/analysis/results").get_json()["modo_ia"] is False


def _mixed_df():
    return scored_df([
        {"IncidentNumber": "INC1", "AssignedGroup": "ATS LIV", "RESOLUCION": "texto", "PRIORIDAD": "01-CRITICO"},
        {"IncidentNumber": "INC2", "AssignedGroup": "ATS LIV", "RESOLUCION": None, "Status": "Asignado"},
        {"IncidentNumber": "INC3", "AssignedGroup": "PVD", "RESOLUCION": None, "Status": "Pendiente"},
    ])


def test_vista_cerrados_ignora_no_cerrados():
    data = charts.build_all(_mixed_df(), "cerrados")
    assert data["conteos"] == {"cerrados": 1, "abiertos": 2}
    assert data["kpis"] == {"tickets": 1, "score_promedio": 57.0, "pct_aw_vacio": 0.0}
    assert [r["incident"] for r in data["tabla"]] == ["INC1"]


def test_vista_abiertos_solo_volumen():
    data = charts.build_all(_mixed_df(), "abiertos")
    assert set(data["charts"]) == {"status", "pie_prioridad", "abiertos_grupo"}
    assert all(fig is not None for fig in data["charts"].values())
    assert data["tabla"] == [] and data["kpis"]["tickets"] == 1  # KPIs siempre de cerrados


def test_vista_sin_tickets_devuelve_graficas_vacias():
    df = scored_df([{"IncidentNumber": "INC1", "RESOLUCION": "texto"}])
    assert all(fig is None for fig in charts.build_all(df, "abiertos")["charts"].values())


def test_results_route_vista(app):
    from app.services import storage
    c = app.test_client()
    with c.session_transaction() as s:
        s["session_id"] = "3" * 32
    storage.save_dataframe("3" * 32, _mixed_df())
    assert c.get("/analysis/results?vista=abiertos").get_json()["vista"] == "abiertos"
    assert c.get("/analysis/results?vista=otra").status_code == 400


def test_excel_incluye_status_y_no_evaluados_vacios():
    from openpyxl import load_workbook

    from app.services.excel_writer import build_output_excel
    ws = load_workbook(build_output_excel(_mixed_df()))["Scores"]
    filas = {r[0]: r for r in ws.iter_rows(min_row=2, values_only=True)}
    assert [c.value for c in ws[1]][:3] == ["IncidentNumber", "Status", "Dispositivo"]
    assert filas["INC1"][3] == 57 and filas["INC2"][3] is None
    assert filas["INC2"][9] == "No evaluado: ticket en estado Asignado."
