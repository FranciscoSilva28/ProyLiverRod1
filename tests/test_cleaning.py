import pytest

from app.services.cleaning import is_valid


@pytest.mark.parametrize("value", [None, float("nan"), "", "  ", "SIN DATOS", "sin datos", "IMOD", "PENDIENTE", "=CONCATENATE(A1,B1)"])
def test_invalid_values(value):
    assert not is_valid(value)


@pytest.mark.parametrize("value", ["HARDWARE", "TERMINAL POS 4690", "Se reinició el equipo"])
def test_valid_values(value):
    assert is_valid(value)
