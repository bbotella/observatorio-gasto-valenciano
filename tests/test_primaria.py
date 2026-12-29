"""Anotaciones de Atención Primaria frente al modelo. Sin identificar un pago por cuantía."""

import datetime as dt

import polars as pl

from analysis.portal import tesoreria
from analysis.portal.identidad import con_nombre, directorio_univoco


def test_solo_entidades_locales_univocas_en_atencion_primaria():
    dato = {
        "anio": 2031,
        "mes": 7,
        "fecha": dt.date(2031, 7, 4),
        "ente": "G001",
        "seccion": "G0110",
        "centro": "G01100204",
        "economica": "22699",
        "unidad": "DG ATENCIÓN PRIMARIA",
        "tercero": "AYUNTAMIENTO DE EJEMPLO",
        "centimos": 55000,
        "endoso": False,
    }
    excluir = [
        {"tercero": "Ayuntamiento de Ejemplo Norte"},
        {"tercero": "Ayuntamiento de Dos nombres"},
        {"tercero": "Proveedor omitido"},
        {"tercero": "Ajuntament de Exemple"},
        {"endoso": True},
        {"fecha": None},
        {"centimos": 0},
        {"centimos": -55000},
        {"centro": "G01100201"},
        {"unidad": "Hospitales"},
        {"ente": "G002"},
        {"seccion": "G0105"},
        {"economica": "22503"},
    ]
    directorio = directorio_univoco(
        con_nombre(
            pl.DataFrame(
                {
                    "nif": ["P0000100A", "P0000200B", "P0000300C", "P0000400D", "B00005001"],
                    "nombre": [
                        "Ayuntamiento de Ejemplo",
                        "Ayuntamiento de Dos nombres",
                        "Ayuntamiento de Dos nombres",
                        "Proveedor omitido",
                        "Ajuntament de Exemple",
                    ],
                }
            )
        )
    )
    datos = pl.DataFrame([dato, dato, dato | {"centimos": 55001}] + [dato | c for c in excluir])
    df = tesoreria.vincular(datos, directorio)
    result = tesoreria.primaria(df, "https://example.org/mes.zip")
    assert result.select("centimos", "apuntes").rows() == [(55000, 2), (55001, 1)]
    assert result["fecha"].unique().to_list() == ["2031-07-04"]
    assert result["nif"].unique().to_list() == ["P0000100A"]
    assert set(result.columns) == {"anio", "mes", "fecha", "nif", "centimos", "apuntes", "url"}
    assert "Ejemplo" not in str(result.to_dicts())
    assert tesoreria.primaria(df.filter(pl.col("endoso")), "").is_empty()
