"""Herramientas de datos del chat (Momento 2): funciones puras sobre el DataFrame procesado.

Seguridad: los filtros son estructurados (columna, operador, valor) y las columnas pasan por una
lista blanca. Nunca se pasa texto del modelo a df.query() ni eval(). Los errores se devuelven como
{"error": ...} para que el modelo corrija su llamada en vez de romper el chat.
"""

import pandas as pd

from app.core.constants import COL_INCIDENT, COL_RESOLUCION

CATEGORICAS = [
    "PRIORIDAD", "Priority", "Status", "AssignedSupportOrganization", "AssignedGroup",
    "CategorizationTier1", "CategorizationTier2", "CategorizationTier3",
    "ResolutionCategoryTier1", "ResolutionCategoryTier2", "ResolutionCategoryTier3",
    "ClosureProductCategoryTier1", "ClosureProductCategoryTier2", "ClosureProductCategoryTier3",
]
NUMERICAS = ["score_total", "score_dispositivo", "score_sintoma", "score_solucion"]
BOOLEANAS = ["aw_valido", "dispositivo_en_aw", "sintoma_cumple", "solucion_cumple"]
COLUMNAS = CATEGORICAS + NUMERICAS + BOOLEANAS

OPS_TEXTO = {"=", "!=", "contiene"}
OPS_NUM = {"=", "!=", ">", ">=", "<", "<="}
MAX_TOP = 50
MAX_GRUPOS = 30
MAX_TEXTO_AW = 1500


class FiltroInvalido(ValueError):
    pass


def _mask(df: pd.DataFrame, filtros: list[dict] | None) -> pd.Series:
    mask = pd.Series(True, index=df.index)
    for f in filtros or []:
        col, op, valor = f.get("columna"), f.get("operador", "="), f.get("valor")
        if col not in COLUMNAS:
            raise FiltroInvalido(f"Columna no permitida: {col!r}. Usa una de: {', '.join(COLUMNAS)}")
        if col in CATEGORICAS:
            if op not in OPS_TEXTO:
                raise FiltroInvalido(f"Operador {op!r} no válido para texto. Usa: {', '.join(sorted(OPS_TEXTO))}")
            serie = df[col].fillna("").astype(str).str.upper()
            v = str(valor).strip().upper()
            m = serie.str.contains(v, regex=False) if op == "contiene" else serie == v
            mask &= ~m if op == "!=" else m
        elif col in NUMERICAS:
            if op not in OPS_NUM:
                raise FiltroInvalido(f"Operador {op!r} no válido para números. Usa: {', '.join(sorted(OPS_NUM))}")
            try:
                v = float(valor)
            except (TypeError, ValueError):
                raise FiltroInvalido(f"Valor numérico inválido para {col}: {valor!r}") from None
            serie = df[col]
            m = {"=": serie == v, "!=": serie != v, ">": serie > v, ">=": serie >= v,
                 "<": serie < v, "<=": serie <= v}[op]
            mask &= m.fillna(False).astype(bool)  # score vacío (no cerrado) nunca cumple
        else:  # booleanas
            if op not in {"=", "!="}:
                raise FiltroInvalido(f"Operador {op!r} no válido para {col}. Usa '=' o '!='")
            v = valor if isinstance(valor, bool) else str(valor).strip().lower() in {"true", "1", "si", "sí"}
            m = df[col].astype(bool) == v
            mask &= ~m if op == "!=" else m
    return mask


def _safe(fn):
    def wrapper(df, **kwargs):
        try:
            return fn(df, **kwargs)
        except FiltroInvalido as e:
            return {"error": str(e)}
        except TypeError as e:  # argumentos inesperados del modelo
            return {"error": f"Argumentos inválidos: {e}"}
    wrapper.__name__ = fn.__name__
    return wrapper


@_safe
def contar(df: pd.DataFrame, filtros: list[dict] | None = None) -> dict:
    n = int(_mask(df, filtros).sum())
    total = len(df)
    return {"tickets": n, "total_archivo": total, "porcentaje": round(n / total * 100, 1) if total else 0}


@_safe
def promedio_por(df: pd.DataFrame, columna: str, metrica: str = "score_total",
                 filtros: list[dict] | None = None) -> dict:
    if columna not in CATEGORICAS:
        raise FiltroInvalido(f"Solo se agrupa por columnas de texto: {', '.join(CATEGORICAS)}")
    if metrica not in NUMERICAS:
        raise FiltroInvalido(f"Métrica no válida. Usa: {', '.join(NUMERICAS)}")
    sub = df[_mask(df, filtros)]
    g = sub.groupby(sub[columna].fillna("SIN DATO"))[metrica].agg(["mean", "count"])
    g = g[g["count"] > 0]  # grupos solo con tickets no evaluados (sin score) no tienen promedio
    g = g.sort_values("count", ascending=False).head(MAX_GRUPOS)
    return {
        "metrica": metrica,
        "grupos": [{"valor": k, "promedio": round(float(r["mean"]), 1), "tickets": int(r["count"])}
                   for k, r in g.iterrows()],
        "grupos_totales": int(sub[columna].fillna("SIN DATO").nunique()),
    }


@_safe
def top_tickets(df: pd.DataFrame, n: int = 10, orden: str = "asc", metrica: str = "score_total",
                filtros: list[dict] | None = None) -> dict:
    if metrica not in NUMERICAS:
        raise FiltroInvalido(f"Métrica no válida. Usa: {', '.join(NUMERICAS)}")
    n = max(1, min(int(n), MAX_TOP))
    sub = df[_mask(df, filtros)].sort_values(
        [metrica, "PRIORIDAD", COL_INCIDENT], ascending=[orden != "desc", True, True], na_position="last"
    ).head(n)
    return {"tickets": [
        {"incident_number": r[COL_INCIDENT], metrica: _num(r[metrica]),
         "prioridad": _txt(r["PRIORIDAD"]), "grupo": _txt(r["AssignedGroup"])}
        for _, r in sub.iterrows()
    ]}


@_safe
def detalle_ticket(df: pd.DataFrame, incident_number: str) -> dict:
    fila = df[df[COL_INCIDENT].str.upper() == str(incident_number).strip().upper()]
    if fila.empty:
        return {"error": f"No existe el ticket {incident_number} en el análisis."}
    r = fila.iloc[0]
    aw = _txt(r[COL_RESOLUCION])
    return {
        "incident_number": r[COL_INCIDENT],
        **{c: _txt(r[c]) for c in CATEGORICAS},
        **{c: _num(r[c]) for c in NUMERICAS},  # None = no evaluado (ticket no cerrado)
        "nota_solucion": aw[:MAX_TEXTO_AW] + ("…" if len(aw) > MAX_TEXTO_AW else ""),
        "justificacion_dispositivo": r["justificacion_dispositivo"],
        "justificacion_sintoma": r["justificacion_sintoma"],
        "justificacion_solucion": r["justificacion_solucion"],
    }


def _txt(v) -> str:
    return "" if v is None or (not isinstance(v, str) and pd.isna(v)) else str(v)


def _num(v) -> int | None:
    return None if pd.isna(v) else int(v)


def resumen(df: pd.DataFrame, valores_por_columna: int = 15) -> dict:
    """Contexto inicial del chat: totales y valores exactos disponibles para filtrar.

    Promedios y % de AW vacío se calculan solo sobre los tickets evaluados (Cerrado/Resuelto)."""
    ev = df[df["evaluable"]]
    n = len(ev)
    return {
        "tickets": len(df),
        "tickets_evaluados": n,
        "tickets_no_evaluados": len(df) - n,
        "tickets_por_status": {k: int(v) for k, v in df["Status"].fillna("SIN STATUS").value_counts().items()},
        "score_promedio": round(float(ev["score_total"].mean()), 1) if n else 0,
        "promedios_por_dimension": {c: round(float(ev[c].mean()), 1) if n else 0 for c in NUMERICAS[1:]},
        "porcentaje_resolucion_vacia": round(float((~ev["aw_valido"]).mean() * 100), 1) if n else 0,
        "valores_frecuentes": {
            c: df[c].fillna("SIN DATO").value_counts().head(valores_por_columna).index.tolist()
            for c in CATEGORICAS
        },
    }


TOOLS = {"contar": contar, "promedio_por": promedio_por, "top_tickets": top_tickets, "detalle_ticket": detalle_ticket}
