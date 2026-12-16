"""Contenido del reporte PDF: indicadores, hallazgos y frases de interpretación (100% Python, sin IA).

Reutiliza las figuras de `charts`. Las frases solo describen cifras del análisis: no suponen causas.
El diseño vive en templates/report/ y la conversión a PDF en `pdf_report`.
"""

import unicodedata

import pandas as pd

from app.core.constants import (
    COL_LAST_RESOLVED,
    COL_PRIORIDAD,
    COL_RESOLUCION,
    COL_STATUS,
    PTS_DISPOSITIVO_POR_FUENTE,
    PTS_SINTOMA_POR_TIER,
    PTS_SOLUCION_POR_TIER,
)
from app.services import charts
from app.services.evaluator import JUSTIFICACION_ERROR_IA, JUSTIFICACION_SIN_IA, JUSTIFICACION_SIN_IA_ANTERIOR
from app.services.scoring import requiere_ia

NOTA_AUTOMATICA = "TICKET RESUELTO AUTOMATICAMENTE"
AVISOS_SIN_IA = (JUSTIFICACION_SIN_IA, JUSTIFICACION_SIN_IA_ANTERIOR)

MAX_SIN_IA = {  # puntos alcanzables cuando la nota de solución no se evalúa
    "score_dispositivo": PTS_DISPOSITIVO_POR_FUENTE * 3,
    "score_sintoma": PTS_SINTOMA_POR_TIER * 3,
    "score_solucion": PTS_SOLUCION_POR_TIER * 3,
}
MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre",
         "octubre", "noviembre", "diciembre"]


class ReporteVacio(ValueError):
    """El análisis no tiene tickets cerrados o resueltos: no hay scores que reportar."""


def modo_ia(df: pd.DataFrame) -> bool:
    """True si la IA evaluó las notas. Sin ninguna nota válida no hubo nada que evaluar: cuenta como sin IA."""
    notas = df.loc[requiere_ia(df), "justificacion_solucion"]
    return len(notas) > 0 and not bool(notas.str.endswith(AVISOS_SIN_IA).any())


def es_automatico(notas: pd.Series) -> pd.Series:
    """Notas que solo dicen 'Ticket resuelto automaticamente' (sin importar acentos, mayúsculas o punto final)."""
    def normal(v) -> str:
        if pd.isna(v):
            return ""
        texto = unicodedata.normalize("NFKD", str(v))
        return " ".join("".join(c for c in texto if not unicodedata.combining(c)).upper().split()).rstrip(".")
    return pd.Series([normal(v) == NOTA_AUTOMATICA for v in notas], index=notas.index, dtype=bool)


def _n(v) -> str:
    return f"{int(v):,}"


def _pct(parte, total) -> str:
    return f"{parte / total * 100:.1f}%" if total else "0.0%"


def _tickets(n) -> str:
    return f"{_n(n)} ticket" + ("" if n == 1 else "s")


def _mes(periodo) -> str:
    return f"{MESES[periodo.month - 1]} de {periodo.year}"


def ceros_por_grupo(cerrados: pd.DataFrame) -> list[dict]:
    """Grupos con tickets en 0 puntos, de más a menos."""
    grupos = charts._grupo(cerrados)
    totales = grupos.value_counts()
    ceros = grupos[cerrados["score_total"] == 0].value_counts()
    filas = [{"grupo": g, "ceros": int(n), "cerrados": int(totales[g]), "pct": round(n / totales[g] * 100, 1)}
             for g, n in ceros.items()]
    return sorted(filas, key=lambda f: (-f["ceros"], f["grupo"]))


def _pie_legible(fig: dict | None, df: pd.DataFrame) -> dict | None:
    """En papel no hay hover: cantidad y porcentaje van en la leyenda, no dentro de la dona."""
    if fig is None:
        return None
    conteo = df[COL_PRIORIDAD].fillna("SIN PRIORIDAD").value_counts().sort_index()  # mismo orden que charts
    etiquetas = []
    for prioridad, n in conteo.items():
        pct = n / len(df) * 100
        etiquetas.append(f"{prioridad}: {_n(n)} ({'<0.1' if pct < 0.1 else f'{pct:.1f}'}%)")
    fig["data"][0].update(labels=etiquetas, textposition="none")
    return fig


def _sin_aviso_ia(filas: list[dict]) -> list[dict]:
    """Quita de las justificaciones el aviso de IA pendiente: el reporte ya lo explica en la página 1."""
    def limpiar(texto: str) -> str:
        for aviso in AVISOS_SIN_IA:
            texto = texto.replace(f"RESOLUCION: {aviso}", "")
        return texto.strip()
    return [{k: limpiar(v) if k.startswith("just_") else v for k, v in f.items()} for f in filas]


def _frases_cerrados(df: pd.DataFrame, con_ia: bool) -> dict[str, str]:
    total = len(df)
    f = {}

    rangos = pd.cut(df["score_total"], bins=[-1, 20, 40, 60, 80, 100], labels=charts.RANGOS).value_counts()
    f["distribucion"] = (f"El rango de {rangos.index[0]} puntos reúne más tickets: {_n(rangos.iloc[0])} "
                         f"({_pct(rangos.iloc[0], total)} de los cerrados).")
    if not con_ia:
        f["distribucion"] += f" Sin IA ningún ticket puede pasar de {sum(MAX_SIN_IA.values())} puntos."

    avance = {c: df[c].mean() / m * 100 for c, (_, _, m) in charts.DIMENSIONES.items()}
    peor = min(avance, key=avance.get)
    nombre, _, maximo = charts.DIMENSIONES[peor]
    f["cumplimiento"] = f"{nombre} es la dimensión más baja: obtiene {avance[peor]:.1f}% de sus puntos."
    if not con_ia:
        f["cumplimiento"] += f" Sin IA, lo más que puede alcanzar es {MAX_SIN_IA[peor] / maximo * 100:.0f}%."

    p = df.groupby(df[COL_PRIORIDAD].fillna("SIN PRIORIDAD"))["score_total"].agg(["mean", "size"]).sort_values("mean")
    if len(p) == 1:
        f["prioridad"] = f"Todos los cerrados son {p.index[0]} y promedian {p['mean'].iloc[0]:.1f} puntos."
    else:
        f["prioridad"] = (f"{p.index[-1]} tiene el promedio más alto ({p['mean'].iloc[-1]:.1f}, {_tickets(p['size'].iloc[-1])}) "
                          f"y {p.index[0]} el más bajo ({p['mean'].iloc[0]:.1f}, {_tickets(p['size'].iloc[0])}).")
    mayor = p["size"].idxmax()
    f["pie_prioridad"] = f"{mayor} es la más frecuente: {_tickets(p.loc[mayor, 'size'])} ({_pct(p.loc[mayor, 'size'], total)})."

    sin_prod = df["ClosureProductCategoryTier1"].isna()
    if sin_prod.any():
        f["producto"] = (f"Hay {_tickets(sin_prod.sum())} ({_pct(sin_prod.sum(), total)} de los cerrados) sin tipo de producto "
                         f"al cierre; su promedio es {df.loc[sin_prod, 'score_total'].mean():.1f} puntos.")
    else:
        f["producto"] = "Todos los tickets cerrados tienen tipo de producto al cierre."

    top = df[charts._grupo(df).isin(charts._top_grupos(df))]
    por_grupo = top.groupby(charts._grupo(top))
    s = por_grupo["score_total"].agg(["mean", "size"]).sort_values("mean")
    if len(s) == 1:
        f["grupo"] = f"{s.index[0]} promedia {s['mean'].iloc[0]:.1f} puntos en {_tickets(s['size'].iloc[0])}."
    else:
        f["grupo"] = (f"Entre los grupos con más tickets, {s.index[-1]} tiene el promedio más alto ({s['mean'].iloc[-1]:.1f}) "
                      f"y {s.index[0]} el más bajo ({s['mean'].iloc[0]:.1f}, {_tickets(s['size'].iloc[0])}).")

    celdas = {(g, lab): v / m * 100 for c, (lab, _, m) in charts.DIMENSIONES.items()
              for g, v in por_grupo[c].mean().items()}
    grupo, dim = min(celdas, key=celdas.get)
    f["heatmap"] = f"El valor más bajo es {dim} en {grupo}: {celdas[grupo, dim]:.0f}% de los puntos posibles."

    vacias = ~df["aw_valido"].astype(bool)
    if vacias.any():
        v = charts._grupo(df[vacias]).value_counts()
        f["aw_grupo"] = (f"Hay {_tickets(vacias.sum())} ({_pct(vacias.sum(), total)} de los cerrados) sin nota de solución válida; "
                         f"{v.index[0]} tiene más casos ({_n(v.iloc[0])}).")
    else:
        f["aw_grupo"] = "Todos los tickets cerrados tienen nota de solución con contenido."

    f["temporal"] = _frase_temporal(df)
    return f


def _frase_temporal(df: pd.DataFrame) -> str:
    fechas = df[COL_LAST_RESOLVED].dropna()
    if fechas.empty:
        return ""
    ultimo = fechas.max()
    s = df.loc[fechas.index].groupby(fechas.dt.to_period("M"))["score_total"].mean()
    parcial = ultimo.day < ultimo.days_in_month
    nota = f" {_mes(s.index[-1]).capitalize()} es parcial: hay datos hasta el {ultimo:%d/%m/%Y}." if parcial else ""
    completos = s.iloc[:-1] if parcial else s
    if len(completos) < 2:
        return f"Aún no hay dos meses completos para comparar.{nota}"
    return (f"El promedio pasó de {completos.iloc[0]:.1f} en {_mes(completos.index[0])} a {completos.iloc[-1]:.1f} "
            f"en {_mes(completos.index[-1])}.{nota}")


def _frases_abiertos(df: pd.DataFrame) -> dict[str, str]:
    total = len(df)
    if not total:
        return {}
    estados = df[COL_STATUS].fillna("SIN STATUS").value_counts()
    prioridad = df[COL_PRIORIDAD].fillna("SIN PRIORIDAD").value_counts()
    grupos = charts._grupo(df).value_counts()
    cancelados = int(df[COL_STATUS].fillna("").str.strip().str.upper().eq("CANCELADO").sum())
    status = f"{estados.index[0]} es el estado más frecuente: {_tickets(estados.iloc[0])} ({_pct(estados.iloc[0], total)})."
    if cancelados:
        status += f" Sin los cancelados ({_n(cancelados)}), quedan {_n(total - cancelados)} por resolver."
    return {
        "status": status,
        "pie_prioridad": f"{prioridad.index[0]} es la más frecuente: {_tickets(prioridad.iloc[0])} ({_pct(prioridad.iloc[0], total)}).",
        "abiertos_grupo": f"{grupos.index[0]} tiene más tickets no cerrados: {_n(grupos.iloc[0])} ({_pct(grupos.iloc[0], total)}).",
    }


def build(df: pd.DataFrame) -> dict:
    """Todo lo que muestra el reporte. Lanza ReporteVacio si no hay tickets cerrados o resueltos."""
    cer, abi = charts.build_all(df, "cerrados"), charts.build_all(df, "abiertos")
    total, n_abiertos = cer["conteos"]["cerrados"], cer["conteos"]["abiertos"]
    if not total:
        raise ReporteVacio("No hay tickets cerrados o resueltos para generar el reporte.")
    cerrados = df[df["evaluable"]].astype({c: int for c in ["score_total", *charts.DIMENSIONES]})
    con_ia = modo_ia(df)
    maximo = 100 if con_ia else sum(MAX_SIN_IA.values())

    auto = es_automatico(cerrados[COL_RESOLUCION])
    n_auto = int(auto.sum())
    sin_auto = round(float(cerrados.loc[~auto, "score_total"].mean()), 1) if n_auto < total else None
    ceros = ceros_por_grupo(cerrados)
    n_ceros = sum(c["ceros"] for c in ceros)
    frases = _frases_cerrados(cerrados, con_ia)

    hallazgos = [f"Los tickets cerrados ({_n(total)}) promedian {cer['kpis']['score_promedio']} de {maximo} puntos posibles."]
    if n_auto:
        texto = f"Hay {_tickets(n_auto)} ({_pct(n_auto, total)} de los cerrados) con la nota «Ticket resuelto automaticamente»."
        hallazgos.append(texto + (f" Sin ellos, el promedio es {sin_auto}." if sin_auto is not None else ""))
    hallazgos.append(frases["grupo"])
    if n_ceros:
        hallazgos.append(f"Hay {_tickets(n_ceros)} en 0 puntos, en {len(ceros)} grupo{'s' if len(ceros) != 1 else ''}; "
                         f"{ceros[0]['grupo']} tiene más casos ({_n(ceros[0]['ceros'])}).")
    if n_abiertos:
        hallazgos.append(f"Hay {_tickets(n_abiertos)} sin cerrar, que no reciben score.")

    _pie_legible(cer["charts"]["pie_prioridad"], cerrados)
    _pie_legible(abi["charts"]["pie_prioridad"], df[~df["evaluable"]])
    fechas = cerrados[COL_LAST_RESOLVED].dropna()
    return {
        "con_ia": con_ia,
        "maximo": maximo,
        "periodo": f"{fechas.min():%d/%m/%Y} al {fechas.max():%d/%m/%Y}" if len(fechas) else None,
        "conteos": {"total": len(df), "cerrados": total, "abiertos": n_abiertos},
        "kpis": {**cer["kpis"], "sin_automaticos": sin_auto, "automaticos": n_auto, "ceros": n_ceros},
        "sin_evaluar": int(cerrados["justificacion_solucion"].str.endswith(JUSTIFICACION_ERROR_IA).sum()),
        "dimensiones": [{"nombre": lab, "maximo": m, "sin_ia": MAX_SIN_IA[c], "promedio": round(float(cerrados[c].mean()), 1)}
                        for c, (lab, _, m) in charts.DIMENSIONES.items()],
        "hallazgos": hallazgos,
        "cerrados": {"charts": cer["charts"], "frases": frases},
        "abiertos": {"charts": abi["charts"], "frases": _frases_abiertos(df[~df["evaluable"]])},
        "ceros": ceros,
        "top10": _sin_aviso_ia(cer["tabla"]),
    }
