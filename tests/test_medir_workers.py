import argparse
import time

import pandas as pd
import pytest

from app.core.schemas import EvaluacionLote
from scripts import medir_workers as mw
from tests.conftest import ev

PAYLOADS = [{"incident_number": f"INC{i}", "resolucion": f"nota {i}"} for i in range(3)]
ETQ = pd.DataFrame({f"h_{c}": [True, False, True] for c, _ in mw.DIMENSIONES.values()})


def test_ronda_respeta_el_limite_y_compara_con_la_etiqueta_correcta():
    enviados = []

    def fn(tickets):
        enviados.extend(tickets)
        si = {t["incident_number"]: t["resolucion"] != "nota 1" for t in tickets}
        return EvaluacionLote(resultados=[ev(i, v, v, v) for i, v in si.items()])

    llamadas, evaluaciones = mw.correr_ronda(fn, PAYLOADS, workers=3, lote=2, rpm=5, duracion=30)
    assert len(llamadas) == 5 and len(evaluaciones) == 10
    assert len({t["incident_number"] for t in enviados}) == 10  # IDs únicos aunque se repitan las notas
    fila = mw.resumir(llamadas, evaluaciones, ETQ)
    assert fila["tickets_por_min"] == 10 and fila["kappa_sintoma"] == 1.0


def test_ronda_cuenta_errores_y_no_suma_respuestas_tardias():
    class Cuota(Exception):
        code = 429

    def falla(tickets):
        raise Cuota("sin cuota")

    fila = mw.resumir(*mw.correr_ronda(falla, PAYLOADS, 2, 2, rpm=4, duracion=30), ETQ)
    assert fila["error_429"] == 4 and fila["tickets_por_min"] == 0 and fila["kappa_sintoma"] is None

    def lenta(tickets):
        time.sleep(0.1)
        return EvaluacionLote(resultados=[ev(t["incident_number"]) for t in tickets])

    llamadas, evaluaciones = mw.correr_ronda(lenta, PAYLOADS, 1, 2, rpm=4, duracion=0.05)
    assert len(llamadas) == 1 and mw.resumir(llamadas, evaluaciones, ETQ)["tickets_por_min"] == 0


def test_formato_de_ronda():
    assert mw._ronda("3x10") == (3, 10)
    with pytest.raises(argparse.ArgumentTypeError):
        mw._ronda("0x10")
