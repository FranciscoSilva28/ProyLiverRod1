"""Generación del Excel de salida (10 columnas, ver OUTPUT_COLUMNS).

Incluye todos los tickets; los no cerrados van con scores vacíos y justificación 'No evaluado'."""

import io

import pandas as pd

from app.core.constants import OUTPUT_COLUMNS


def as_literal_text(ws) -> None:
    """openpyxl guarda como fórmula todo texto que empiece con '=' (ej. AW '===\\nHola !…'): Excel
    lo muestra como error y al releerlo sale vacío. Se fuerza a texto literal."""
    for row in ws.iter_rows():
        for cell in row:
            if cell.data_type == "f":
                cell.data_type = "s"


def build_output_excel(df: pd.DataFrame) -> io.BytesIO:
    buffer = io.BytesIO()
    with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
        df[OUTPUT_COLUMNS].to_excel(writer, index=False, sheet_name="Scores")
        ws = writer.sheets["Scores"]
        as_literal_text(ws)
        ws.freeze_panes = "A2"
        widths = {"A": 20, "B": 14, "C": 28, "D": 12, "E": 18, "F": 14, "G": 15, "H": 60, "I": 60, "J": 60}
        for col, width in widths.items():
            ws.column_dimensions[col].width = width
    buffer.seek(0)
    return buffer
