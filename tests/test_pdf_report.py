import re

import pytest

from app.core.constants import COLS_TIER
from app.services import pdf_report, report_data, storage
from tests.conftest import ev, scored_df

SID = "4" * 32


def _df():
    vacios = {c: "SIN DATOS" for c in COLS_TIER}
    return scored_df([
        {"IncidentNumber": "INC1", "AssignedGroup": "POS", "PRIORIDAD": "02-ALTO", "RESOLUCION": "Se cambió el mouse",
         "LastResolvedDate": "05/31/2026, 12:05:22 PM"},
        {"IncidentNumber": "INC2", "AssignedGroup": "ATS LIV", "PRIORIDAD": "03-MEDIO",
         "RESOLUCION": "Ticket resuelto automáticamente.", "LastResolvedDate": "06/30/2026, 12:05:22 PM", **vacios},
        {"IncidentNumber": "INC3", "AssignedGroup": "ATS LIV", "PRIORIDAD": "04-BAJO", "RESOLUCION": None,
         "LastResolvedDate": "07/10/2026, 12:05:22 PM"},
        {"IncidentNumber": "INC4", "AssignedGroup": "<b>RED</b>", "RESOLUCION": None, "Status": "Cancelado"},
        {"IncidentNumber": "INC5", "AssignedGroup": "<b>RED</b>", "RESOLUCION": None, "Status": "Asignado"},
    ], {"INC1": ev("INC1")})


def _cliente(app, df):
    storage.save_dataframe(SID, df)
    c = app.test_client()
    with c.session_transaction() as s:
        s["session_id"] = SID
    return c


def test_indicadores_y_ceros():
    r = report_data.build(_df())
    # INC1 = 100 · INC2 = 0 (automático, sin Tiers) · INC3 = 57
    assert r["kpis"]["score_promedio"] == 52.3
    assert (r["kpis"]["automaticos"], r["kpis"]["sin_automaticos"], r["kpis"]["ceros"]) == (1, 78.5, 1)
    assert r["ceros"] == [{"grupo": "ATS LIV", "ceros": 1, "cerrados": 2, "pct": 50.0}]
    assert r["conteos"] == {"total": 5, "cerrados": 3, "abiertos": 2}


def test_frase_temporal_no_compara_contra_mes_parcial():
    frase = report_data.build(_df())["cerrados"]["frases"]["temporal"]
    assert "de 100.0 en mayo de 2026 a 0.0 en junio de 2026" in frase
    assert "Julio de 2026 es parcial: hay datos hasta el 10/07/2026" in frase


def test_cancelados_no_cuentan_como_pendientes():
    frase = report_data.build(_df())["abiertos"]["frases"]["status"]
    assert "Sin los cancelados (1), quedan 1 por resolver" in frase


def test_cada_grafica_con_datos_tiene_frase():
    r = report_data.build(_df())
    for vista in ("cerrados", "abiertos"):
        assert all(r[vista]["frases"].get(k) for k, fig in r[vista]["charts"].items() if fig)


def test_un_solo_ticket_automatico_sin_fecha():
    r = report_data.build(scored_df([{"IncidentNumber": "INC1", "RESOLUCION": "Ticket resuelto automaticamente"}]))
    assert r["kpis"]["sin_automaticos"] is None and r["cerrados"]["charts"]["temporal"] is None


def test_sin_notas_validas_cuenta_como_sin_ia():
    r = report_data.build(scored_df([{"IncidentNumber": "INC1", "RESOLUCION": None}]))
    assert not r["con_ia"] and r["maximo"] == 57


@pytest.mark.parametrize("sin_ia", report_data.AVISOS_SIN_IA)  # texto actual y el de sesiones anteriores
def test_top10_sin_repetir_aviso_de_ia(sin_ia):
    df = scored_df([{"IncidentNumber": "INC1", "RESOLUCION": "texto"}], {"INC1": ev("INC1", False, False, False, sin_ia)})
    r = report_data.build(df)
    assert not r["con_ia"] and r["maximo"] == 57
    assert sin_ia not in str(r["top10"]) and "CategorizationTier" in r["top10"][0]["just_sintoma"]


def test_html_escapa_datos_del_excel_y_no_usa_red(app, monkeypatch):
    monkeypatch.setattr(pdf_report, "get_plotlyjs", lambda: "")
    html = pdf_report.render_html(_df())
    assert "<b>RED</b>" not in html
    assert "http://" not in html and "https://" not in html
    assert "El Puerto de Liverpool" in html and "Soporte TI - Usuario Final" in html


def test_ruta_sin_analisis_y_sin_cerrados(app):
    assert app.test_client().get("/analysis/download/pdf").status_code == 404
    c = _cliente(app, scored_df([{"IncidentNumber": "INC1", "RESOLUCION": None, "Status": "Asignado"}]))
    assert c.get("/analysis/download/pdf").status_code == 422


def test_ruta_sin_chrome_da_error_claro(app):
    app.config["CHROME_PATH"] = "/no/existe"
    res = _cliente(app, _df()).get("/analysis/download/pdf")
    assert res.status_code == 500 and "PDF" in res.get_json()["error"]


def test_pdf_real_desde_la_ruta(app):
    try:
        pdf_report.find_chrome()
    except pdf_report.PdfError:
        pytest.skip("Sin Chrome/Chromium/Edge en este equipo")
    res = _cliente(app, _df()).get("/analysis/download/pdf")
    assert res.status_code == 200 and res.mimetype == "application/pdf"
    assert len(re.findall(rb"/Type /Page\b", res.data)) == 6  # una por sección: sin páginas en blanco
    assert res.data.startswith(b"%PDF") and "reporte_tickets.pdf" in res.headers["Content-Disposition"]
