import pytest

from app.services import chat_tools as t
from tests.conftest import ev, scored_df


@pytest.fixture
def df():
    return scored_df(
        [
            {"IncidentNumber": "INC1", "PRIORIDAD": "01-CRITICO", "AssignedGroup": "ATS LIV", "RESOLUCION": "texto"},
            {"IncidentNumber": "INC2", "PRIORIDAD": "04-BAJO", "AssignedGroup": "ATS LIV", "RESOLUCION": None},
            {"IncidentNumber": "INC3", "PRIORIDAD": "04-BAJO", "AssignedGroup": "PVD", "RESOLUCION": "texto",
             "ClosureProductCategoryTier3": "TERMINAL POS 4690"},
        ],
        {"INC1": ev("INC1", True, True, True), "INC3": ev("INC3", True, False, True)},
    )
    # scores: INC1 = 20+30+50 = 100 · INC2 = 15+15+0 = 30 · INC3 = 20+15+50 = 85 (AF/AG/AH suman 15)


def test_contar_sin_filtros_y_con_filtros(df):
    assert t.contar(df) == {"tickets": 3, "total_archivo": 3, "porcentaje": 100.0}
    r = t.contar(df, filtros=[{"columna": "AssignedGroup", "valor": "ats liv"}, {"columna": "score_total", "operador": "<", "valor": "50"}])
    assert r["tickets"] == 1


def test_contar_contiene_y_booleanos(df):
    assert t.contar(df, filtros=[{"columna": "ClosureProductCategoryTier3", "operador": "contiene", "valor": "pos"}])["tickets"] == 1
    assert t.contar(df, filtros=[{"columna": "aw_valido", "valor": "false"}])["tickets"] == 1
    assert t.contar(df, filtros=[{"columna": "sintoma_cumple", "operador": "!=", "valor": "true"}])["tickets"] == 2


@pytest.mark.parametrize("filtro, mensaje", [
    ({"columna": "RESOLUCION", "valor": "x"}, "Columna no permitida"),
    ({"columna": "__import__('os')", "valor": "x"}, "Columna no permitida"),
    ({"columna": "AssignedGroup", "operador": ">", "valor": "x"}, "no válido para texto"),
    ({"columna": "score_total", "operador": "contiene", "valor": "1"}, "no válido para números"),
    ({"columna": "score_total", "operador": ">", "valor": "mucho"}, "Valor numérico inválido"),
])
def test_filtros_invalidos_devuelven_error(df, filtro, mensaje):
    r = t.contar(df, filtros=[filtro])
    assert mensaje in r["error"]


def test_promedio_por(df):
    r = t.promedio_por(df, columna="AssignedGroup")
    assert r["grupos"] == [{"valor": "ATS LIV", "promedio": 65.0, "tickets": 2}, {"valor": "PVD", "promedio": 85.0, "tickets": 1}]
    assert "error" in t.promedio_por(df, columna="score_total")
    assert "error" in t.promedio_por(df, columna="AssignedGroup", metrica="RESOLUCION")


def test_top_tickets_orden_y_limite(df):
    assert [x["incident_number"] for x in t.top_tickets(df, n=2)["tickets"]] == ["INC2", "INC3"]
    assert [x["incident_number"] for x in t.top_tickets(df, n=1, orden="desc")["tickets"]] == ["INC1"]
    assert len(t.top_tickets(df, n=9999)["tickets"]) == 3


def test_detalle_ticket(df):
    r = t.detalle_ticket(df, incident_number=" inc3 ")
    assert r["score_total"] == 85 and r["ClosureProductCategoryTier3"] == "TERMINAL POS 4690"
    assert "error" in t.detalle_ticket(df, incident_number="INC404")


def test_argumentos_inesperados_no_rompen(df):
    assert "error" in t.contar(df, columna_rara="x")


def test_resumen(df):
    r = t.resumen(df)
    assert r["tickets"] == 3 and r["score_promedio"] == 71.7
    assert "ATS LIV" in r["valores_frecuentes"]["AssignedGroup"]
