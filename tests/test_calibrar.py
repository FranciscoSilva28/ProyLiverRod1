import os

import pandas as pd
import pytest

from app.core.schemas import EvaluacionLote
from scripts import calibrar_aw as cal


def test_metricas_con_clases_desbalanceadas():
    h = pd.Series([True, True, False, False, False, False])
    m = pd.Series([True, False, False, False, False, True])
    r = cal.metricas(h, m)
    assert r["coincidencia_%"] == 66.7 and r["si_detectados_%"] == 50.0 and r["no_acertados_%"] == 75.0
    assert r["modelo_si_de_mas"] == 1 and r["modelo_si_omitidos"] == 1 and r["kappa"] == 0.25


def test_cargar_etiquetas_formato_manual(tmp_path):
    path = tmp_path / "etq.xlsx"
    pd.DataFrame({
        "Id (L)": ["INC1 ", "INC2"], "Resolucion (AW)": ["se cambió la impresora", "PRUEBA"],
        "Dispositivo": ["Si", "No"], "Puntuación (5)": [5, 0], "Justificación": ["Se menciona", "No se menciona"],
        "Síntoma": ["no", "No"], "Puntuación (15)": [0, 0], "Justificación.1": ["", ""],
        "Solución": ["Sí", "NO"], "Puntuación (23)": [23, 0], "Justificación.2": ["acción concreta", ""],
    }).to_excel(path, index=False)
    etq = cal.cargar_etiquetas(path)
    assert etq["incident_number"].tolist() == ["INC1", "INC2"]
    assert etq["h_dispositivo_en_aw"].tolist() == [True, False]
    assert etq["h_solucion_cumple"].tolist() == [True, False]
    assert etq.loc[0, "hj_solucion_cumple"] == "acción concreta"


def test_cargar_etiquetas_rechaza_valores_raros(tmp_path):
    path = tmp_path / "etq.xlsx"
    pd.DataFrame({"Id": ["INC1"], "Resolucion": ["x"], "Dispositivo": ["tal vez"],
                  "Síntoma": ["No"], "Solución": ["No"]}).to_excel(path, index=False)
    with pytest.raises(SystemExit):
        cal.cargar_etiquetas(path)


def test_consumo_suma_tokens_e_incluye_llamadas_fallidas():
    llamadas, intentos = [], []

    def fn(tickets):
        intentos.append(1)
        if len(intentos) == 1:
            raise RuntimeError("503")
        lote = EvaluacionLote(resultados=[])
        lote.meta.update(tokens_entrada=1000, tokens_salida=200, segundos=30.0, segundos_carga=5.0, segundos_salida=20.0, respuesta_cruda="{}")
        return lote

    medida = cal.medir(fn, llamadas)
    with pytest.raises(RuntimeError):
        medida([{}, {}])
    medida([{}, {}])
    c = cal.resumen_consumo(llamadas, tickets=2, segundos=30).set_index("medida")
    assert c.loc["Llamadas al modelo", "total"] == 2 and c.loc["Llamadas con error", "total"] == 1
    assert c.loc["Tokens de entrada", "por_ticket"] == 500 and c.loc["Tokens de salida", "total"] == 200
    assert c.loc["Tokens/s solo generando", "total"] == 10 and c.loc["Tokens/s de respuesta (comparable)", "total"] == 8
    assert c.loc["Segundos leyendo la entrada", "total"] == "n/d"  # el motor no lo informó
    assert c.loc["Segundos totales", "por_ticket"] == 15
    assert "respuesta_cruda" not in llamadas[1]


def test_contexto_ignora_analisis_recientes_sin_los_tickets(tmp_path):
    ids = pd.Series(["INC1", "INC2"])
    assert cal.buscar_contexto(ids, tmp_path) is None
    for mtime, (sesion, tickets) in enumerate([("completo", ["INC1", "INC2", "INC3"]), ("prueba", ["INC9"])], start=1):
        (tmp_path / sesion).mkdir()
        path = tmp_path / sesion / "resultado.parquet"
        pd.DataFrame({"IncidentNumber": tickets}).to_parquet(path)
        os.utime(path, (mtime, mtime))
    assert cal.buscar_contexto(ids, tmp_path) == tmp_path / "completo" / "resultado.parquet"
