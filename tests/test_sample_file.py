"""Prueba con el archivo real de muestra en data/ (no está en git; se omite si no existe)."""

from pathlib import Path

import pytest

from app.core.constants import COLS_TO_READ
from app.services.cleaning import clean
from app.services.excel_reader import InvalidInputFile, read_tickets

SAMPLES = sorted(Path("data").glob("*.ods")) + sorted(Path("data").glob("*.xlsx"))


@pytest.mark.skipif(not SAMPLES, reason="sin archivo de muestra en data/")
def test_read_and_clean_sample():
    df = clean(read_tickets(SAMPLES[0]))
    assert list(df.columns[: len(COLS_TO_READ)]) == COLS_TO_READ
    assert df["IncidentNumber"].notna().all()
    assert not df["IncidentNumber"].duplicated().any()


def test_rejects_unknown_extension():
    with pytest.raises(InvalidInputFile):
        read_tickets("archivo.csv")
