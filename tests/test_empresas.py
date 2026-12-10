import pytest

from normalize.empresas import clave_empresa


@pytest.mark.parametrize(
    "a,b",
    [
        ("Construcciones Pérez, S.L.U.", "CONSTRUCCIONES PEREZ SL"),
        ("CONSTRUCCIONES PEREZ SOCIEDAD LIMITADA", "Construcciones Perez S.L."),
        ("Briforic Servicios SL", "BRIFORIC SERVICIOS, S. L."),
        ("TRANSPORTES GARCÍA S.A.", "Transportes Garcia, Sociedad Anónima"),
        ("Hortícola del Túria, S. Coop. V.", "HORTICOLA DEL TURIA COOP V"),
        ("ACME SL EN LIQUIDACION", "Acme, S.L."),
    ],
)
def test_misma_empresa(a, b):
    assert clave_empresa(a) == clave_empresa(b)


@pytest.mark.parametrize(
    "a,b",
    [
        ("Construcciones Pérez SL", "Construcciones Pérez SA"),
        ("Servicios Levante SL", "Servicios Levantinos SL"),
    ],
)
def test_distinta_empresa(a, b):
    assert clave_empresa(a) != clave_empresa(b)


def test_vacios():
    assert clave_empresa(None) is None
    assert clave_empresa("  ") is None
    assert clave_empresa("S.L.") is None
