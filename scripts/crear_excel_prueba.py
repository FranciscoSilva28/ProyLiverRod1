"""Crea data/prueba_5_tickets.xlsx: 5 tickets anonimizados para probar la pestaña "Análisis con agente".

Uso (desde la raíz del proyecto, con el venv activo):

    python scripts/crear_excel_prueba.py

Salen del set de calibración anonimizado, nunca de tickets reales: los Tiers de
data/calibracion/contexto_anon.parquet y las notas de data/evaluacionAWmanual_anon.ods.
"""

import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.core.constants import COLS_TO_READ  # noqa: E402
from app.services.excel_writer import as_literal_text  # noqa: E402

CONTEXTO = ROOT / "data" / "calibracion" / "contexto_anon.parquet"
NOTAS = ROOT / "data" / "evaluacionAWmanual_anon.ods"
DESTINO = ROOT / "data" / "prueba_5_tickets.xlsx"

# Etiqueta manual de cada nota (Dispositivo / Síntoma / Solución)
TICKETS = [
    "INC900000000013",  # Sí / Sí / Sí
    "INC900000000022",  # Sí / No / Sí
    "INC900000000039",  # Sí / Sí / No
    "INC900000000010",  # No / No / Sí
    "INC900000000047",  # No / No / No
]

# Columnas que el set anonimizado no tiene: valores inventados
RELLENO = {
    "Summary": "Ticket de prueba",
    "PRIORIDAD": "03-MEDIO",
    "Priority": "Medio",
    "AssignedSupportOrganization": "ORGANIZACION DE PRUEBA",
    "AssignedGroup": "GRUPO DE PRUEBA",
    "LastResolvedDate": "05/07/2026, 12:05:22 PM",
    "Status": "Cerrado",
}


def crear() -> pd.DataFrame:
    df = pd.read_parquet(CONTEXTO).set_index("IncidentNumber").loc[TICKETS].reset_index()
    notas = pd.read_excel(NOTAS, dtype=str).set_index("Id (L)")["Resolucion (AW)"]
    df = df.assign(**RELLENO, RESOLUCION=df["IncidentNumber"].map(notas))[COLS_TO_READ]
    if df["RESOLUCION"].isna().any():
        raise SystemExit("Hay tickets sin nota de resolución en el archivo de etiquetas.")
    with pd.ExcelWriter(DESTINO, engine="openpyxl") as writer:
        df.to_excel(writer, index=False, sheet_name="Tickets")
        as_literal_text(writer.sheets["Tickets"])
    return df


if __name__ == "__main__":
    print(f"{len(crear())} tickets guardados en {DESTINO}")
