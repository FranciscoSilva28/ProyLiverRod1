import pandas as pd
import pytest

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
