import pandas as pd

from app.core.constants import COLS_TO_READ
from app.services import charts
from app.services.cleaning import clean
from app.services.evaluator import evaluate_batch_stub
from app.services.scoring import apply_ai_results, compute_totals, score_tiers


def scored_df(rows: list[dict]) -> pd.DataFrame:
    base = {c: "X" for c in COLS_TO_READ}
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
