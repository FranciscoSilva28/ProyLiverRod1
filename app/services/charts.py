"""Gráficas de dashboards con Plotly (100% Python/pandas), por vista: cerrados / abiertos.

Paleta y layout base: ver LiverSystemDesign.md → "Chart palette (Plotly)".
Estilo: solo líneas guía horizontales tenues, barras redondeadas, valores como etiquetas,
márgenes automáticos para nombres largos.
"""

import json

import pandas as pd
import plotly.graph_objects as go
import plotly.io as pio

from app.core.constants import (
    COL_INCIDENT,
    COL_LAST_RESOLVED,
    COL_PRIORIDAD,
    COL_STATUS,
    PTS_DISPOSITIVO_POR_FUENTE,
    PTS_SINTOMA,
    PTS_SOLUCION,
)

ROSA = "#E10098"
PRIMARY = "#B50079"
GRID = "#EFE9EC"
AXIS_TEXT = "#59404A"
TEXT = "#1A1618"
NEUTRO = "#C9BEC4"
SEQ = ["#FCEEF4", "#F7A8CE", "#E10098", "#8B005C", "#4A0030"]
DIMENSIONES = {  # columna → (etiqueta, color, máximo)
    "score_dispositivo": ("Dispositivo", "#2F5DA8", PTS_DISPOSITIVO_POR_FUENTE * 4),
    "score_sintoma": ("Síntoma", "#C26A00", PTS_SINTOMA),
    "score_solucion": ("Solución", PRIMARY, PTS_SOLUCION),
}
RANGOS = ["0–20", "21–40", "41–60", "61–80", "81–100"]
TOP_GRUPOS = 10
ALTO = 360        # gráficas en media columna
ALTO_ANCHO = 420  # gráficas a lo ancho
FONT = "Instrument Sans, sans-serif"


def _layout(fig: go.Figure, height: int = ALTO, horizontal: bool = False, **extra) -> dict:
    """Layout base. `horizontal=True` para barras horizontales (líneas guía verticales ocultas)."""
    base = dict(
        height=height,
        font=dict(family=FONT, size=13, color=TEXT),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        margin=dict(l=8, r=24, t=8, b=8),
        hoverlabel=dict(bgcolor="#26171E", bordercolor="#26171E", font=dict(color="#FFFFFF", family=FONT, size=13)),
        separators=".,",
        showlegend=False,
        bargap=0.35,
        barcornerradius=6,
        uniformtext=dict(minsize=11, mode="hide"),
    )
    fig.update_layout(**base)
    axis = dict(showline=False, zeroline=False, ticks="", automargin=True, ticklabelstandoff=8,
                tickfont=dict(color=AXIS_TEXT, size=12), title_font=dict(color=AXIS_TEXT, size=12))
    grid = dict(showgrid=True, gridcolor=GRID, griddash="dot")
    if horizontal:
        fig.update_xaxes(**axis, showgrid=False, showticklabels=False)
        fig.update_yaxes(**axis, showgrid=False)
    else:
        fig.update_xaxes(**axis, showgrid=False)
        fig.update_yaxes(**axis, **grid)
    fig.update_layout(**extra)  # al final: los ajustes de cada gráfica ganan sobre la base
    return json.loads(pio.to_json(fig))


def _bar_text(values, suffix=""):
    return dict(text=[f"{v:,.1f}{suffix}" if isinstance(v, float) else f"{v:,}{suffix}" for v in values],
                textposition="outside", textfont=dict(size=12, color=TEXT), cliponaxis=False)


def _grupo(df: pd.DataFrame) -> pd.Series:
    return df["AssignedGroup"].fillna("SIN GRUPO")


def _top_grupos(df: pd.DataFrame) -> list[str]:
    return _grupo(df).value_counts().head(TOP_GRUPOS).index.tolist()


def _rango_y(maximo: float) -> list[float]:
    """Espacio extra arriba para las etiquetas de valor."""
    return [0, max(maximo, 1) * 1.15]


def distribucion_scores(df):
    rangos = pd.cut(df["score_total"], bins=[-1, 20, 40, 60, 80, 100], labels=RANGOS)
    counts = rangos.value_counts().reindex(RANGOS, fill_value=0)
    fig = go.Figure(go.Bar(
        x=[f"{r} pts" for r in RANGOS], y=counts.values,
        marker_color=["#F7A8CE", "#EB5BB0", "#E10098", "#8B005C", "#4A0030"],  # rampa del design system
        marker_line_width=0, hovertemplate="%{x}: %{y:,} tickets<extra></extra>",
        **_bar_text([int(v) for v in counts.values]),
    ))
    return _layout(fig, yaxis=dict(title="Tickets", range=_rango_y(counts.max())))


def cumplimiento_dimension(df):
    etiquetas, valores, colores = [], [], []
    for col, (label, color, maximo) in DIMENSIONES.items():
        etiquetas.append(f"{label} ({maximo} pts)")
        valores.append(round(df[col].mean() / maximo * 100, 1) if len(df) else 0.0)
        colores.append(color)
    fig = go.Figure([
        # Pista de fondo al 100% para leer la proporción de un vistazo
        go.Bar(x=[100] * 3, y=etiquetas, orientation="h", marker_color=GRID, hoverinfo="skip", width=0.55),
        go.Bar(x=valores, y=etiquetas, orientation="h", marker_color=colores, width=0.55,
               hovertemplate="%{y}: %{x:.1f}% del máximo<extra></extra>", **_bar_text(valores, "%")),
    ])
    return _layout(fig, horizontal=True, barmode="overlay",
                   xaxis=dict(range=[0, 115]), yaxis=dict(autorange="reversed", tickfont=dict(size=13, color=TEXT)))


def score_por_prioridad(df):
    s = df.groupby(df[COL_PRIORIDAD].fillna("SIN PRIORIDAD"))["score_total"].mean().sort_index().round(1)
    fig = go.Figure(go.Bar(x=s.index, y=s.values, marker_color=ROSA, marker_line_width=0,
                           hovertemplate="%{x}: %{y:.1f} pts<extra></extra>", **_bar_text(list(s.values))))
    return _layout(fig, yaxis=dict(title="Score promedio", range=[0, 115]))


def score_por_producto(df):
    s = (df.groupby(df["ClosureProductCategoryTier1"].fillna("SIN DATO"))["score_total"]
         .mean().sort_values(ascending=True).round(1))
    fig = go.Figure(go.Bar(x=s.values, y=s.index, orientation="h", marker_color=ROSA, width=0.6,
                           hovertemplate="%{y}: %{x:.1f} pts<extra></extra>", **_bar_text(list(s.values), " pts")))
    return _layout(fig, horizontal=True, xaxis=dict(range=[0, 120]))


def score_por_grupo(df):
    top = _top_grupos(df)
    s = df[_grupo(df).isin(top)].groupby(_grupo(df))["score_total"].mean().sort_values().round(1)
    fig = go.Figure(go.Bar(x=s.values, y=s.index, orientation="h", marker_color=ROSA, width=0.6,
                           hovertemplate="%{y}: %{x:.1f} pts<extra></extra>", **_bar_text(list(s.values), " pts")))
    return _layout(fig, horizontal=True, xaxis=dict(range=[0, 120]))


def tickets_por_prioridad(df):
    counts = df[COL_PRIORIDAD].fillna("SIN PRIORIDAD").value_counts().sort_index()
    colores = ["#4A0030", "#8B005C", "#E10098", "#F7A8CE"][: len(counts)] + [NEUTRO] * max(0, len(counts) - 4)
    total = int(counts.sum())
    fig = go.Figure(go.Pie(
        labels=counts.index, values=counts.values, hole=0.62, sort=False, direction="clockwise",
        marker=dict(colors=colores, line=dict(color="#FFFFFF", width=3)),
        texttemplate="%{percent:.1%}", textfont=dict(size=12), insidetextfont=dict(color="#FFFFFF"),
        hovertemplate="%{label}: %{value:,} tickets (%{percent})<extra></extra>",
    ))
    return _layout(fig, showlegend=True,
                   legend=dict(orientation="v", x=1, xanchor="left", y=0.5, yanchor="middle", font=dict(size=12)),
                   annotations=[dict(text=f"<b>{total:,}</b><br><span style='font-size:12px;color:{AXIS_TEXT}'>tickets</span>",
                                     showarrow=False, font=dict(size=22, color=TEXT), x=0.5, y=0.5)])


def heatmap_grupo_dimension(df):
    top = _top_grupos(df)
    sub = df[_grupo(df).isin(top)]
    z, filas = [], []
    for g, gdf in sub.groupby(_grupo(sub)):
        filas.append(g)
        z.append([round(gdf[c].mean() / m * 100, 1) for c, (_, _, m) in DIMENSIONES.items()])
    cols = [label for label, _, _ in DIMENSIONES.values()]
    fig = go.Figure(go.Heatmap(
        z=z, x=cols, y=filas, zmin=0, zmax=100, xgap=4, ygap=4,
        colorscale=[[i / (len(SEQ) - 1), c] for i, c in enumerate(SEQ)],
        text=[[f"{v:.0f}%" for v in fila] for fila in z], texttemplate="%{text}", textfont=dict(size=13),
        colorbar=dict(thickness=10, outlinewidth=0, ticksuffix="%", tickfont=dict(size=11, color=AXIS_TEXT), len=0.8),
        hovertemplate="%{y} · %{x}: %{z:.1f}%<extra></extra>",
    ))
    return _layout(fig, height=ALTO_ANCHO, horizontal=True,
                   xaxis=dict(side="top", showticklabels=True, tickfont=dict(size=13, color=TEXT)),
                   yaxis=dict(autorange="reversed"))


def aw_por_grupo(df):
    top = _top_grupos(df)
    sub = df[_grupo(df).isin(top)]
    tabla = pd.crosstab(_grupo(sub), sub["aw_valido"]).reindex(columns=[True, False], fill_value=0)
    tabla = tabla.loc[tabla.sum(axis=1).sort_values().index]
    fig = go.Figure([
        go.Bar(name="Resolución con contenido", y=tabla.index, x=tabla[True], orientation="h", marker_color=PRIMARY, width=0.6,
               hovertemplate="%{y}: %{x:,} con resolución<extra></extra>"),
        go.Bar(name="Resolución vacía / inválida", y=tabla.index, x=tabla[False], orientation="h", marker_color=NEUTRO, width=0.6,
               hovertemplate="%{y}: %{x:,} sin resolución<extra></extra>"),
    ])
    fig = _layout(fig, height=ALTO_ANCHO, barmode="stack", showlegend=True,
                  legend=dict(orientation="h", x=0, y=1.02, yanchor="bottom", font=dict(size=12), traceorder="normal"),
                  margin=dict(l=8, r=24, t=36, b=8))
    fig["layout"]["xaxis"].update(showgrid=True, gridcolor=GRID, griddash="dot", showticklabels=True)
    fig["layout"]["yaxis"]["showgrid"] = False
    return fig


def evolucion_temporal(df):
    fechas = df.dropna(subset=[COL_LAST_RESOLVED])
    if fechas.empty:
        return None
    s = fechas.groupby(fechas[COL_LAST_RESOLVED].dt.to_period("M"))["score_total"].mean().round(1)
    meses = [p.strftime("%Y-%m") for p in s.index]
    fig = go.Figure(go.Scatter(
        # Línea recta entre puntos: el suavizado (spline) inventa picos que no existen en los datos
        x=meses, y=s.values, mode="lines+markers+text", line=dict(color=ROSA, width=3),
        fill="tozeroy", fillcolor="rgba(225, 0, 152, 0.08)",
        marker=dict(size=9, color="#FFFFFF", line=dict(color=ROSA, width=2.5)),
        text=[f"{v:.1f}" for v in s.values], textposition="top center", textfont=dict(size=12, color=TEXT),
        cliponaxis=False, hovertemplate="%{x}: %{y:.1f} pts<extra></extra>",
    ))
    return _layout(fig, height=ALTO_ANCHO, yaxis=dict(title="Score promedio", range=[0, 110]),
                   xaxis=dict(type="category", range=[-0.4, len(meses) - 0.6]))  # aire en los extremos


def top10_peores(df) -> list[dict]:
    """Desempate: prioridad más alta primero (01-CRITICO), luego IncidentNumber."""
    peores = df.sort_values(["score_total", COL_PRIORIDAD, COL_INCIDENT], na_position="last").head(10)
    return [
        {
            "incident": r[COL_INCIDENT],
            "prioridad": r[COL_PRIORIDAD] if pd.notna(r[COL_PRIORIDAD]) else "",
            "grupo": r["AssignedGroup"] if pd.notna(r["AssignedGroup"]) else "",
            "score": int(r["score_total"]),
            "just_dispositivo": r["justificacion_dispositivo"],
            "just_sintoma": r["justificacion_sintoma"],
            "just_solucion": r["justificacion_solucion"],
        }
        for _, r in peores.iterrows()
    ]


def kpis(df) -> dict:
    """KPIs del hero: siempre sobre los tickets evaluados (cerrados/resueltos)."""
    total = len(df)
    return {
        "tickets": total,
        "score_promedio": round(float(df["score_total"].mean()), 1) if total else 0,
        "pct_aw_vacio": round(float((~df["aw_valido"]).mean() * 100), 1) if total else 0,
    }


# --- Vista "No cerrados": inventario de pendientes (sin score) --------------------

def tickets_por_status(df):
    counts = df[COL_STATUS].fillna("SIN STATUS").value_counts().sort_values()
    fig = go.Figure(go.Bar(x=counts.values, y=counts.index, orientation="h", marker_color=ROSA, width=0.6,
                           hovertemplate="%{y}: %{x:,} tickets<extra></extra>",
                           **_bar_text([int(v) for v in counts.values])))
    return _layout(fig, horizontal=True, xaxis=dict(range=[0, max(counts.max(), 1) * 1.2]))


def abiertos_por_grupo(df):
    top = _top_grupos(df)
    sub = df[_grupo(df).isin(top)]
    tabla = pd.crosstab(_grupo(sub), sub[COL_STATUS].fillna("SIN STATUS"))
    tabla = tabla.loc[tabla.sum(axis=1).sort_values().index]
    estados = tabla.sum().sort_values(ascending=False).index
    colores = ["#4A0030", "#8B005C", "#E10098", "#F7A8CE"] + [NEUTRO] * max(0, len(estados) - 4)
    fig = go.Figure([
        go.Bar(name=s, y=tabla.index, x=tabla[s], orientation="h", marker_color=c, width=0.6,
               hovertemplate="%{y} · " + s + ": %{x:,}<extra></extra>")
        for s, c in zip(estados, colores)
    ])
    fig = _layout(fig, height=ALTO_ANCHO, barmode="stack", showlegend=True,
                  legend=dict(orientation="h", x=0, y=1.02, yanchor="bottom", font=dict(size=12), traceorder="normal"),
                  margin=dict(l=8, r=24, t=36, b=8))
    fig["layout"]["xaxis"].update(showgrid=True, gridcolor=GRID, griddash="dot", showticklabels=True)
    fig["layout"]["yaxis"]["showgrid"] = False
    return fig


# --- Ensamblado por vista -----------------------------------------------------------

VISTAS = ("cerrados", "abiertos")


def _vacia(df: pd.DataFrame, fn):
    return fn(df) if len(df) else None


def build_all(df: pd.DataFrame, vista: str = "cerrados") -> dict:
    """Devuelve {vista, conteos, kpis, charts: {id: figura_plotly | None}, tabla}.

    - cerrados: tickets Cerrado/Resuelto (los únicos con score) → las 9 gráficas + Top 10.
    - abiertos: el resto (sin score) → solo gráficas de volumen.
    Los KPIs siempre describen los cerrados.
    """
    if vista not in VISTAS:
        raise ValueError(f"Vista no válida: {vista!r}")
    abiertos = df[~df["evaluable"]]
    # Los cerrados nunca tienen score vacío: int normal en vez de Int64 nullable para Plotly/JSON
    cerrados = df[df["evaluable"]].astype({c: int for c in ["score_total", *DIMENSIONES]})
    data = {
        "vista": vista,
        "conteos": {"cerrados": len(cerrados), "abiertos": len(abiertos)},
        "kpis": kpis(cerrados),
    }
    if vista == "abiertos":
        data["charts"] = {
            "status": _vacia(abiertos, tickets_por_status),
            "pie_prioridad": _vacia(abiertos, tickets_por_prioridad),
            "abiertos_grupo": _vacia(abiertos, abiertos_por_grupo),
        }
        data["tabla"] = []
        return data

    data["charts"] = {
        "distribucion": _vacia(cerrados, distribucion_scores),
        "cumplimiento": _vacia(cerrados, cumplimiento_dimension),
        "prioridad": _vacia(cerrados, score_por_prioridad),
        "producto": _vacia(cerrados, score_por_producto),
        "grupo": _vacia(cerrados, score_por_grupo),
        "pie_prioridad": _vacia(cerrados, tickets_por_prioridad),
        "heatmap": _vacia(cerrados, heatmap_grupo_dimension),
        "aw_grupo": _vacia(cerrados, aw_por_grupo),
        "temporal": _vacia(cerrados, evolucion_temporal),
    }
    data["tabla"] = top10_peores(cerrados)
    return data
