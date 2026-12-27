"""Candidatos para investigar. La coincidencia de cuantías no identifica una concesión."""

import polars as pl
import pytest

from analysis.portal import transferencias
from analysis.portal.comun import poblaciones

FONDO = {
    "bdns": "123456",
    "recepcion": "2032-04-03",
    "nif": "P0000001A",
    "ine": "12345",
    "dir3": "L01123456",
    "anio": 2032,
    "programa": "001X00",
    "anexo": 101.0,
    "dos_pagos": True,
    "linea": "General",
}
PARTIDA = {"anio": 2032, "programa": "001X00", "centro": "G0105AA"}
MOV = {
    "anio": 2032,
    "mes": 7,
    "fecha": "2032-07-07",
    "centro": "G0105AA",
    "nif": "P0000001A",
    "centimos": 10100,
    "apuntes": 1,
}
M1 = MOV | {"centimos": 5100}
M2 = MOV | {"centimos": 5000, "fecha": "2032-08-03", "mes": 8}


def cotejar(mov, fondo=(FONDO,), partidas=(PARTIDA,)):
    return transferencias.cotejar(
        pl.DataFrame(fondo), pl.DataFrame(mov), pl.DataFrame(partidas)
    ).to_dicts()


def test_dos_movimientos_suman_al_centimo_en_dias_distintos():
    (fila,) = cotejar([M2, M1])
    assert fila["tesoreria"] == "Importe compatible"
    assert (fila["movimiento_1"], fila["movimiento_2"]) == (51, 50)
    assert (fila["fecha_1"], fila["fecha_2"]) == ("2032-07-07", "2032-08-03")
    a, b = cotejar([MOV], [FONDO, FONDO | {"anio": 2031, "bdns": "654321"}])
    assert a["otras_convocatorias"] == "654321" and a["movimiento_1"] == 101
    assert b["tesoreria"] == "Sin cruce disponible"


@pytest.mark.parametrize(
    "apuntes",
    [
        [MOV | {"fecha": "2032-04-02"}],
        [MOV | {"apuntes": 2}],
        [MOV | {"centro": "G0105BB"}],
        [MOV | {"nif": "P0000002B"}],
        [M1, M2 | {"fecha": M1["fecha"]}],
        [M1, M2 | {"centimos": 4999}],
        [M1 | {"centimos": 5101}, M2 | {"centimos": 4999}],
        [M1],
        [MOV | {"fecha": "2031-02-02"}],
    ],
)
def test_sin_imputar_movimientos_incompatibles(apuntes):
    (fila,) = cotejar(apuntes)
    assert fila["tesoreria"] == "Sin coincidencia íntegra"
    assert fila["fecha_1"] is fila["movimiento_1"] is None


def test_no_asigna_si_comparten_movimientos_o_hay_varias_opciones():
    compartidos = cotejar([MOV], [FONDO, FONDO | {"bdns": "654321"}])
    repetido = cotejar([MOV, MOV | {"fecha": "2032-09-11"}])
    for fila in compartidos + repetido:
        assert fila["tesoreria"] == "Coincidencia ambigua"
        assert fila["movimiento_1"] is None
    (fila,) = cotejar([M1, M2], [FONDO | {"dos_pagos": False}])
    assert fila["tesoreria"] == "Sin coincidencia íntegra"
    (fila,) = cotejar([MOV], partidas=[PARTIDA, PARTIDA | {"centro": "G0105AB"}])
    assert fila["tesoreria"] == "Sin cruce disponible"


def test_referencias_explicitas_sin_suponer_programas():
    ficha = {"codigoBDNS": "123456", "fechaRecepcion": "2032-04-03", "presupuestoTotal": 10000}
    paginas = ["Se aprueba la línea T1234.", "Subprograma 125A00. En dos pagos del 50 %."]
    info = transferencias.descripcion(paginas, ficha)
    assert info["dos_pagos"] and info["pag_credito"] == 2
    assert info["credito"] == "T1234" and info["programa"] == "125A00"
    otra = transferencias.descripcion(paginas + ["Otra partida T4567 del 125C00."], ficha)
    assert otra["credito"] is otra["programa"] is None


def test_sin_liquidacion_no_es_un_cero(tmp_path):
    pl.DataFrame(
        {
            "codigo_ine": ["01", "02"],
            "anio": [2032, 2032],
            "poblacion": [20, 25],
            "reconocido": [None, 0.0],
        }
    ).write_parquet(tmp_path / "eell_capitulos.parquet")
    assert poblaciones(tmp_path).sort("ine")["obligaciones"].to_list() == [None, 0]
