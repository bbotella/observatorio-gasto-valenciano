"""Comprobaciones de los cruces locales con el Fondo de Cooperación."""

import io
from decimal import Decimal

import pytest

from analysis.conciliacion_fondo import _anexo, _bdns, _gva, diferencias

MUNICIPIOS = {"46001": "Ademuz", "03075": "Castell de Guadalest, el"}
DIRECTORIO = [
    {"dir3": "L01460018", "nif": "municipio1", "estado_dir3": "V"},
    {"dir3": "L01030759", "nif": "municipio2", "estado_dir3": "V"},
    {
        "dir3": "L04030002",
        "nif": "menor",
        "estado_dir3": "V",
        "provincia": "03",
        "nombre_dir3": "Xara, La, Entidad Local Menor",
    },
]


def test_dos_formatos_anexo_corregido_entidad_menor_y_ceros_iniciales():
    paginas = [
        "Ademuz   El Rincón de Ademuz    10.232,46 €",
        "Ademuz   El Rincón de Ademuz    10.232,00 €",
        "Castell de Guadalest, el   Alacant/Alicante    24.857 €\n"
        "Xara, la (*)    Alacant/Alicante   1.700 €",
    ]
    filas = _anexo(paginas, 2, MUNICIPIOS, DIRECTORIO)
    assert len(filas) == 3
    assert filas["municipio1"][-3:] == (1, 2, Decimal(10232))
    assert filas["municipio2"][0] == "03075"
    assert filas["menor"][:3] == ("", "Xara, la", "L04030002")
    with pytest.raises(ValueError, match="duplicado"):
        _anexo(paginas, 1, MUNICIPIOS, DIRECTORIO)


def test_rechaza_paginacion_incompleta_y_duplicados():
    with pytest.raises(ValueError, match="todas las concesiones"):
        _bdns({"last": True, "number": 1, "content": [], "totalElements": 7}, "123")
    csv = "beneficiario;cd_bdns;importe\nmunicipio1;123;10,04\nmunicipio1;123;11,00\n"
    with pytest.raises(ValueError, match="duplicado"):
        _gva(io.StringIO(csv), "123")


def test_diferencias_separan_ausencias_de_importes():
    pdf = _anexo(["Ademuz   València/Valencia   1.200,35 €"], 1, MUNICIPIOS, DIRECTORIO)
    gva = _gva(io.StringIO("cd_bdns;beneficiario;importe\n123;municipio1;1200,35\n"), "123")
    bdns = {"municipio1": (Decimal("1200.35"), "SB1")}
    assert not list(diferencias(pdf, bdns, gva))
    assert list(diferencias(pdf, {}, gva))[0][-1] == "sin_fila_bdns"
    assert list(diferencias(pdf, {}, {}))[0][-1] == "sin_fila_gva_y_bdns"
    assert list(diferencias(pdf, bdns, {}))[0][-1] == "sin_fila_gva"
    gva["municipio1"] = Decimal(0)
    assert list(diferencias(pdf, bdns, gva))[0][-1] == "importes_distintos_gva_y_bdns"
    bdns["municipio1"] = (Decimal(0), "SB1")
    assert list(diferencias(pdf, bdns, gva))[0][-1] == "importe_distinto_del_anexo"
    with pytest.raises(ValueError, match="ajenos"):
        list(diferencias({}, bdns, gva))
