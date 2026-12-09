import pandas as pd
import pytest

from app.core.constants import COLS_TO_READ, JUSTIFICACION_AW_VACIO
from app.core.schemas import EvaluacionTicket
from app.services.cleaning import clean
from app.services.scoring import MissingEvaluations, apply_ai_results, compute_totals, score_tiers


def make_df(rows: list[dict]) -> pd.DataFrame:
    base = {c: "X" for c in COLS_TO_READ}
    base["Status"] = "Cerrado"
    base["LastResolvedDate"] = None
    return clean(pd.DataFrame([{**base, **r} for r in rows]))


def ev(incident, disp=True, sint=True, sol=True) -> EvaluacionTicket:
    return EvaluacionTicket(
        incident_number=incident, dispositivo_en_aw=disp, sintoma_cumple=sint, solucion_cumple=sol,
        justificacion_dispositivo="d", justificacion_sintoma="s", justificacion_solucion="o",
    )


def run(df, resultados):
    return compute_totals(apply_ai_results(score_tiers(df), resultados))


def test_perfect_ticket_scores_100():
    df = run(make_df([{"IncidentNumber": "INC1", "RESOLUCION": "Se reemplazó el cargador"}]), [ev("INC1")])
    row = df.iloc[0]
    assert (row.score_dispositivo, row.score_sintoma, row.score_solucion, row.score_total) == (20, 30, 50, 100)


def test_sources_are_independent():
    df = make_df([{
        "IncidentNumber": "INC1", "RESOLUCION": "texto",
        "ClosureProductCategoryTier1": "HARDWARE", "ClosureProductCategoryTier2": "SIN DATOS", "ClosureProductCategoryTier3": "LAPTOP",
    }])
    row = run(df, [ev("INC1", disp=False, sint=True, sol=False)]).iloc[0]
    assert row.score_dispositivo == 10
    assert row.score_solucion == 27  # AM/AN/AO válidos, AW no cumple
    assert row.score_total == 10 + 30 + 27
    assert row.justificacion_dispositivo.startswith("ClosureProductCategoryTier: 2 de 3 válidos (sin dato: Tier2).")
    assert row.Dispositivo == "LAPTOP"


def test_aw_invalid_gets_zero_without_gemini():
    df = make_df([{"IncidentNumber": "INC1", "RESOLUCION": "."}])
    row = run(df, []).iloc[0]
    assert (row.score_dispositivo, row.score_sintoma, row.score_solucion) == (15, 15, 27)
    assert row.justificacion_sintoma == "CategorizationTier: 3 de 3 válidos. RESOLUCION: " + JUSTIFICACION_AW_VACIO
    assert row.justificacion_solucion == "ResolutionCategoryTier: 3 de 3 válidos. RESOLUCION: " + JUSTIFICACION_AW_VACIO


def test_missing_ai_result_raises():
    df = make_df([{"IncidentNumber": "INC1", "RESOLUCION": "texto"}, {"IncidentNumber": "INC2", "RESOLUCION": "texto"}])
    with pytest.raises(MissingEvaluations) as exc:
        apply_ai_results(score_tiers(df), [ev("INC1")])
    assert exc.value.incident_numbers == ["INC2"]


def test_dispositivo_empty_when_ar_invalid():
    df = make_df([{"IncidentNumber": "INC1", "RESOLUCION": "texto", "ClosureProductCategoryTier3": "SIN DATOS"}])
    assert run(df, [ev("INC1")]).iloc[0].Dispositivo == ""


def test_sintoma_tiers_score_independently_of_aw():
    df = make_df([{
        "IncidentNumber": "INC1", "RESOLUCION": "texto",
        "CategorizationTier1": "FALLA", "CategorizationTier2": "SIN DATOS", "CategorizationTier3": None,
    }])
    row = run(df, [ev("INC1", disp=False, sint=True, sol=False)]).iloc[0]
    assert row.score_sintoma == 5 + 15  # AF + AW
    assert row.justificacion_sintoma == "CategorizationTier: 1 de 3 válidos (sin dato: Tier2, Tier3). RESOLUCION: s"


def test_sintoma_without_tiers_only_aw_points():
    df = make_df([{
        "IncidentNumber": "INC1", "RESOLUCION": "texto",
        "CategorizationTier1": None, "CategorizationTier2": None, "CategorizationTier3": None,
    }])
    assert run(df, [ev("INC1")]).iloc[0].score_sintoma == 15
    assert run(df, [ev("INC1", sint=False)]).iloc[0].score_sintoma == 0


def test_solucion_tiers_9_pts_each_plus_aw_23():
    df = make_df([{
        "IncidentNumber": "INC1", "RESOLUCION": "texto",
        "ResolutionCategoryTier1": "SOPORTE", "ResolutionCategoryTier2": "SIN  DATOS", "ResolutionCategoryTier3": "IMOD",
    }])
    row = run(df, [ev("INC1", sol=True)]).iloc[0]
    assert row.score_solucion == 9 + 23
    assert row.justificacion_solucion == "ResolutionCategoryTier: 1 de 3 válidos (sin dato: Tier2, Tier3). RESOLUCION: o"
    assert run(df, [ev("INC1", sol=False)]).iloc[0].score_solucion == 9


def test_only_closed_or_resolved_tickets_are_scored():
    df = make_df([
        {"IncidentNumber": "INC1", "RESOLUCION": "texto", "Status": " resuelto "},
        {"IncidentNumber": "INC2", "RESOLUCION": "texto", "Status": "Asignado"},
        {"IncidentNumber": "INC3", "RESOLUCION": None, "Status": "Cancelado"},
    ])
    assert df["evaluable"].tolist() == [True, False, False]
    out = run(df, [ev("INC1")]).set_index("IncidentNumber")  # INC2 no requiere evaluación de Gemini
    assert out.loc["INC1", "score_total"] == 100
    for inc, status in [("INC2", "Asignado"), ("INC3", "Cancelado")]:
        assert out[["score_total", "score_dispositivo", "score_sintoma", "score_solucion"]].loc[inc].isna().all()
        assert out.loc[inc, "justificacion_solucion"] == f"No evaluado: ticket en estado {status}."
        assert not out.loc[inc, "solucion_cumple"]
    assert out["score_total"].mean() == 100  # los no evaluados quedan fuera del promedio
