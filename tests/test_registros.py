"""Registros de fundaciones, asociaciones y cooperativas de la CV."""
# ruff: noqa: E501  (fixtures CSV literales)

import datetime as dt
import io

import polars as pl

from ingest import registros as r

HOY = dt.date(2026, 12, 10)


def test_fecha_dos_digitos():
    assert r.fecha_dos_digitos("13/05/43", HOY) == dt.date(1943, 5, 13)
    assert r.fecha_dos_digitos("02/03/21", HOY) == dt.date(2021, 3, 2)
    assert r.fecha_dos_digitos("30/12/26", HOY) == dt.date(1926, 12, 30)
    assert r.fecha_dos_digitos("01/09/2011", HOY) == dt.date(2011, 9, 1)
    assert r.fecha_dos_digitos("", HOY) is None
    assert r.fecha_dos_digitos("31/02/20", HOY) is None


FUND = """n_reg;fundacion;cif;fecha_inscripcion;fecha_extincion;cod_act;actividad;cod_sub;subactividad;domicilio;cp;cod_municipio;municipio;cod_provincia;provincia
"F0001A";"FUNDACIÓN AYNAT";"Q0300066H";"13/05/43";;"40";"DOCENTES";"41";"x";"C/ X";"03400";"140";"Villena";"03";"Alicante/Alacant"
"F0001C";"FUNDACIÓN HERBENSE";;"06/08/56";"21/12/01";;;;;"y";"12317";"068";"Herbers";"12";"Castellón/Castelló"
"""


def test_fundaciones():
    df = r.normalizar_fundaciones(pl.read_csv(io.StringIO(FUND), separator=";", infer_schema=False))
    filas = df.to_dicts()
    assert filas[0]["nif"] == "Q0300066H" and filas[0]["codigo_ine"] == "03140"
    assert filas[0]["situacion"] == "ACTIVA"
    assert filas[1]["situacion"] == "EXTINGUIDA" and filas[1]["fecha_baja"] == dt.date(2001, 12, 21)


COOP = """CD_NIF;DS_RAZON_SOCIAL;CD_CLAVE_REGISTRAL;DS_DOMICILIO;CD_PROVINCIA;DS_PROVINCIA;CD_MUNICIPIO;DS_MUNICIPIO;DS_CLASE
F12012191;"COPSERTEL" SDAD. COOP. LTDA.;C-210;PLAZA 1;12;CASTELLÓN;10;ALMEDÍJAR;AGROALIMENTARIAS
"""


def test_cooperativas_con_comillas(tmp_path):
    p = tmp_path / "soc-cooperativas-2026.csv"
    p.write_text(COOP)
    df = r.normalizar_cooperativas(r._leer(p))
    assert df.row(0, named=True)["nombre"] == '"COPSERTEL" SDAD. COOP. LTDA.'
    assert df.row(0, named=True)["codigo_ine"] == "12010"
