"""Las columnas se localizan por encabezado: ni el orden ni las columnas extra importan."""

import pandas as pd
import pytest

from app.core.constants import COLS_TO_READ
from app.services.excel_reader import InvalidInputFile, read_tickets


def _guardar(tmp_path, columnas):
    path = tmp_path / "helix.xlsx"
    pd.DataFrame([{c: f"valor {c}" for c in columnas}])[columnas].to_excel(path, index=False)
    return path


def test_reads_by_header_with_extra_columns_and_other_order(tmp_path):
    columnas = ["Nueva A", *reversed(COLS_TO_READ), "Nueva B"]
    columnas.insert(5, "Nueva C")
    df = read_tickets(_guardar(tmp_path, columnas))
    assert list(df.columns) == COLS_TO_READ
    assert all(df.iloc[0][c] == f"valor {c}" for c in COLS_TO_READ)


def test_reads_with_only_the_required_columns(tmp_path):
    assert list(read_tickets(_guardar(tmp_path, COLS_TO_READ)).columns) == COLS_TO_READ


def test_missing_required_column_is_named_in_the_error(tmp_path):
    with pytest.raises(InvalidInputFile, match="RESOLUCION"):
        read_tickets(_guardar(tmp_path, [c for c in COLS_TO_READ if c != "RESOLUCION"]))
