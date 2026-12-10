"""Cruce con el BORME: empresa constituida poco antes de la adjudicación."""

import duckdb

from analysis.indicadores import contratos as ic
from analysis.indicadores import empresas as ie
from tests.test_indicadores_contratos import COLS


def test_empresa_reciente():
    c = duckdb.connect()
    c.execute(f"CREATE TABLE contratos ({COLS})")
    for cid, ref in (("nuevo", "2024-06-01"), ("viejo", "2026-06-01"), ("homonimo", "2024-06-01")):
        c.execute(
            "INSERT INTO contratos VALUES (?, 'menores', NULL, 'o', 'O', 'local', 'Valencia',"
            " NULL, 'x', 'Servicios', 'Contrato menor', '1', 1000, 1000, 1000, 1,"
            " NULL, NULL, ?)",
            [cid, ref],
        )
    c.execute(
        """CREATE TABLE adjudicaciones AS SELECT * FROM (VALUES
           ('nuevo', 'Nueva Empresa, S.L.', 'B1', 'B1'),
           ('viejo', 'NUEVA EMPRESA SL', 'B1', 'B1'),
           ('homonimo', 'Duplicada SL', 'B2', 'B2'))
           t(contrato_id, adjudicatario_nombre, adjudicatario_nif_raw, adjudicatario_nif)"""
    )
    c.execute(
        """CREATE TABLE modificaciones (contrato_id VARCHAR, importe_modificacion_sin_iva DOUBLE,
           importe_final_sin_iva DOUBLE)"""
    )
    # "DUPLICADA|SL" apunta a dos hojas (homónimos en dos registros): se descarta.
    c.execute(
        """CREATE TABLE empresas_alias AS SELECT * FROM (VALUES
           ('NUEVA EMPRESA|SL', 'V 1', DATE '2024-01-10'),
           ('DUPLICADA|SL', 'V 2', DATE '2023-12-01'),
           ('DUPLICADA|SL', 'A 9', DATE '2023-12-01')) t(clave, hoja, desde)"""
    )
    c.execute(
        """CREATE TABLE empresas AS SELECT * FROM (VALUES
           ('V 1', 'NUEVA EMPRESA SL', 'VALENCIA', DATE '2024-01-10', '3.000,00 Euros'),
           ('V 2', 'DUPLICADA SL', 'VALENCIA', DATE '2023-12-01', NULL),
           ('A 9', 'DUPLICADA SL', 'ALICANTE', DATE '2023-12-01', NULL))
           t(hoja, denominacion, provincia, fecha_constitucion, capital)"""
    )
    ie.build(c)
    ic.build(c)
    flag = c.execute(
        "SELECT contrato_id, valor FROM alertas_contratos WHERE indicador = 'empresa_reciente'"
    ).fetchall()
    assert flag == [("nuevo", 143.0)]
