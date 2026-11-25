"""Las 10 gráficas de dashboards con Plotly (100% Python/pandas).

Paleta y layout base: ver LiverSystemDesign.md → "Chart palette (Plotly)".
"""

import pandas as pd


def build_all(df: pd.DataFrame) -> dict:
    """Devuelve {nombre_grafica: figura_plotly_json}."""
    raise NotImplementedError
