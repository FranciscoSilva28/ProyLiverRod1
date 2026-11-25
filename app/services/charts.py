"""Las 10 gráficas de dashboards con Plotly (100% Python/pandas).

Paleta y layout base: ver LiverSystemDesign.md → "Chart palette (Plotly)".
"""

import json

import pandas as pd
import plotly.graph_objects as go
import plotly.io as pio

from app.core.constants import (
    COL_INCIDENT,
    COL_LAST_RESOLVED,
    COL_PRIORIDAD,
    PTS_DISPOSITIVO_POR_FUENTE,
    PTS_SINTOMA,
    PTS_SOLUCION,
)

ROSA = "#E10098"
PRIMARY = "#B50079"
GRID = "#E2DCE0"
AXIS_TEXT = "#59404A"
NEUTRO = "#C9BEC4"
SEQ = ["#FCEEF4", "#F7A8CE", "#E10098", "#8B005C", "#4A0030"]
DIMENSIONES = {  # columna → (etiqueta, color, máximo)
    "score_dispositivo": ("Dispositivo", "#2F5DA8", PTS_DISPOSITIVO_POR_FUENTE * 4),
    "score_sintoma": ("Síntoma", "#C26A00", PTS_SINTOMA),
    "score_solucion": ("Solución", PRIMARY, PTS_SOLUCION),
}
RANGOS = ["0–20", "21–40", "41–60", "61–80", "81–100"]
TOP_GRUPOS = 10


def _layout(fig: go.Figure, **extra) -> dict:
    base = dict(
        font=dict(family="Instrument Sans, sans-serif", size=12, color="#1A1618"),
        paper_bgcolor="#FFFFFF",
        plot_bgcolor="#FFFFFF",
        margin=dict(l=48, r=16, t=16, b=40),
        hoverlabel=dict(bgcolor="#26171E", font_color="#FFFFFF", font_family="Instrument Sans"),
        separators=".,",
        showlegend=False,
    )
    fig.update_layout(**{**base, **extra})
    fig.update_xaxes(gridcolor=GRID, linecolor=GRID, tickfont_color=AXIS_TEXT, zeroline=False)
    fig.update_yaxes(gridcolor=GRID, linecolor=GRID, tickfont_color=AXIS_TEXT, zeroline=False)
    return json.loads(pio.to_json(fig))


def _grupo(df: pd.DataFrame) -> pd.Series:
    return df["AssignedGroup"].fillna("SIN GRUPO")


def _top_grupos(df: pd.DataFrame) -> list[str]:
    return _grupo(df).value_counts().head(TOP_GRUPOS).index.tolist()


def distribucion_scores(df):
    rangos = pd.cut(df["score_total"], bins=[-1, 20, 40, 60, 80, 100], labels=RANGOS)
    counts = rangos.value_counts().reindex(RANGOS, fill_value=0)
    fig = go.Figure(go.Bar(
        x=RANGOS, y=counts.values, marker_color=SEQ, marker_line_color=GRID, marker_line_width=1,
        text=counts.values, textposition="outside", hovertemplate="%{x} pts: %{y:,} tickets<extra></extra>",
    ))
    return _layout(fig, xaxis_title="Rango de score total", yaxis_title="Tickets")


def cumplimiento_dimension(df):
    etiquetas, valores, colores = [], [], []
    for col, (label, color, maximo) in DIMENSIONES.items():
        etiquetas.append(label)
        valores.append(round(df[col].mean() / maximo * 100, 1) if len(df) else 0)
        colores.append(color)
    fig = go.Figure(go.Bar(
        x=valores, y=etiquetas, orientation="h", marker_color=colores,
        text=[f"{v:.1f}%" for v in valores], textposition="outside",
        hovertemplate="%{y}: %{x:.1f}% del máximo<extra></extra>",
    ))
    return _layout(fig, xaxis=dict(range=[0, 110], title="% de puntos obtenidos sobre el máximo"),
                   yaxis=dict(autorange="reversed"))


def score_por_prioridad(df):
    s = df.groupby(df[COL_PRIORIDAD].fillna("SIN PRIORIDAD"))["score_total"].mean().sort_index().round(1)
    fig = go.Figure(go.Bar(x=s.index, y=s.values, marker_color=ROSA, text=s.values, textposition="outside",
                           hovertemplate="%{x}: %{y:.1f} pts<extra></extra>"))
    return _layout(fig, yaxis=dict(range=[0, 105], title="Score promedio"))


def score_por_producto(df):
    s = (df.groupby(df["ClosureProductCategoryTier1"].fillna("SIN DATO"))["score_total"]
         .mean().sort_values(ascending=False).round(1))
    fig = go.Figure(go.Bar(x=s.index, y=s.values, marker_color=ROSA, text=s.values, textposition="outside",
                           hovertemplate="%{x}: %{y:.1f} pts<extra></extra>"))
    return _layout(fig, yaxis=dict(range=[0, 105], title="Score promedio"))


def score_por_grupo(df):
    top = _top_grupos(df)
    s = df[_grupo(df).isin(top)].groupby(_grupo(df))["score_total"].mean().sort_values().round(1)
    fig = go.Figure(go.Bar(x=s.values, y=s.index, orientation="h", marker_color=ROSA,
                           text=s.values, textposition="outside", hovertemplate="%{y}: %{x:.1f} pts<extra></extra>"))
    return _layout(fig, xaxis=dict(range=[0, 105], title="Score promedio"), margin=dict(l=200, r=16, t=16, b=40))


def tickets_por_prioridad(df):
    counts = df[COL_PRIORIDAD].fillna("SIN PRIORIDAD").value_counts().sort_index()
    colores = list(reversed(SEQ[1:]))[: len(counts)] + [NEUTRO] * max(0, len(counts) - 4)
    fig = go.Figure(go.Pie(labels=counts.index, values=counts.values, hole=0.5, sort=False,
                           marker=dict(colors=colores, line=dict(color="#FFFFFF", width=2)),
                           textinfo="percent", hovertemplate="%{label}: %{value:,} tickets<extra></extra>"))
    return _layout(fig, showlegend=True, legend=dict(orientation="v"))


def heatmap_grupo_dimension(df):
    top = _top_grupos(df)
    sub = df[_grupo(df).isin(top)]
    z, filas = [], []
    for g, gdf in sub.groupby(_grupo(sub)):
        filas.append(g)
        z.append([round(gdf[c].mean() / m * 100, 1) for c, (_, _, m) in DIMENSIONES.items()])
    cols = [label for label, _, _ in DIMENSIONES.values()]
    fig = go.Figure(go.Heatmap(
        z=z, x=cols, y=filas, zmin=0, zmax=100,
        colorscale=[[i / (len(SEQ) - 1), c] for i, c in enumerate(SEQ)],
        text=[[f"{v:.0f}%" for v in fila] for fila in z], texttemplate="%{text}",
        colorbar=dict(title="%", ticksuffix="%"),
        hovertemplate="%{y} · %{x}: %{z:.1f}%<extra></extra>",
    ))
    return _layout(fig, margin=dict(l=200, r=16, t=16, b=40))


def aw_por_grupo(df):
    top = _top_grupos(df)
    sub = df[_grupo(df).isin(top)]
    tabla = pd.crosstab(_grupo(sub), sub["aw_valido"]).reindex(columns=[True, False], fill_value=0)
    tabla = tabla.loc[tabla.sum(axis=1).sort_values().index]
    fig = go.Figure([
        go.Bar(name="AW con contenido", y=tabla.index, x=tabla[True], orientation="h", marker_color=PRIMARY,
               hovertemplate="%{y}: %{x:,} con AW<extra></extra>"),
        go.Bar(name="AW vacío / inválido", y=tabla.index, x=tabla[False], orientation="h", marker_color=NEUTRO,
               hovertemplate="%{y}: %{x:,} sin AW<extra></extra>"),
    ])
    return _layout(fig, barmode="stack", showlegend=True, legend=dict(orientation="h", y=-0.15),
                   xaxis_title="Tickets", margin=dict(l=200, r=16, t=16, b=40))


def evolucion_temporal(df):
    fechas = df.dropna(subset=[COL_LAST_RESOLVED])
    if fechas.empty:
        return None
    s = fechas.groupby(fechas[COL_LAST_RESOLVED].dt.to_period("M"))["score_total"].mean().round(1)
    meses = [p.strftime("%Y-%m") for p in s.index]
    fig = go.Figure(go.Scatter(x=meses, y=s.values, mode="lines+markers", line=dict(color=ROSA, width=2.5),
                               marker=dict(size=8, color="#FFFFFF", line=dict(color=ROSA, width=2)),
                               hovertemplate="%{x}: %{y:.1f} pts<extra></extra>"))
    return _layout(fig, yaxis=dict(range=[0, 105], title="Score promedio"), xaxis=dict(type="category"))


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
    total = len(df)
    return {
        "tickets": total,
        "score_promedio": round(float(df["score_total"].mean()), 1) if total else 0,
        "pct_aw_vacio": round(float((~df["aw_valido"]).mean() * 100), 1) if total else 0,
    }


def build_all(df: pd.DataFrame) -> dict:
    """Devuelve {kpis, charts: {id: figura_plotly}, tabla}."""
    return {
        "kpis": kpis(df),
        "charts": {
            "distribucion": distribucion_scores(df),
            "cumplimiento": cumplimiento_dimension(df),
            "prioridad": score_por_prioridad(df),
            "producto": score_por_producto(df),
            "grupo": score_por_grupo(df),
            "pie_prioridad": tickets_por_prioridad(df),
            "heatmap": heatmap_grupo_dimension(df),
            "aw_grupo": aw_por_grupo(df),
            "temporal": evolucion_temporal(df),
        },
        "tabla": top10_peores(df),
    }
