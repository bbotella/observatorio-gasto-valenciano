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
            " NULL, NULL, ?, NULL, NULL, NULL, NULL, NULL, NULL)",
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


def test_entidad_social_reciente():
    c = duckdb.connect()
    c.execute(
        """CREATE TABLE entidades_sociales AS SELECT * FROM (VALUES
           ('fundacion', 'G1', 'Fundación Nueva', DATE '2024-01-01'),
           ('asociacion', NULL, 'Asociación Cultural El Puente', DATE '2024-03-01'),
           ('asociacion', NULL, 'Asociación Repetida', DATE '2024-03-01'),
           ('asociacion', NULL, 'ASOCIACION REPETIDA', DATE '2010-03-01'))
           t(tipo, nif, nombre, fecha_inscripcion)"""
    )
    c.execute(
        """CREATE TABLE subvenciones AS SELECT * FROM (VALUES
           (1, 'G1', 'FUNDACION NUEVA', FALSE, DATE '2024-06-01'),
           (2, 'G2', 'ASOCIACION CULTURAL EL PUENTE', FALSE, DATE '2024-09-01'),
           (3, 'B3', 'Asociación Cultural El Puente', FALSE, DATE '2024-09-01'),
           (4, 'G4', 'Asociación Repetida', FALSE, DATE '2024-09-01'),
           (5, 'G1', 'FUNDACION NUEVA', FALSE, DATE '2026-06-01'))
           t(id, beneficiario_nif, beneficiario_nombre, persona_fisica, fecha_concesion)"""
    )
    ie.build(c)
    ids = sorted(r[0] for r in c.execute(ie.sql_sociales_subvenciones(False)).fetchall())
    # 3: NIF de sociedad (B); 4: denominación ambigua; 5: fuera de plazo
    assert ids == [1, 2]


def test_empresa_reciente_subvencion_forma_y_nif():
    """La forma jurídica del BORME debe casar con la letra del NIF del beneficiario."""
    c = duckdb.connect()
    c.execute(
        """CREATE TABLE subvenciones AS SELECT * FROM (VALUES
           (1, 'B1', 'Nueva Empresa SL', FALSE, DATE '2024-06-01', TRUE, 20000.0),
           (2, 'A2', 'Otra Nueva SL', FALSE, DATE '2024-06-01', TRUE, 20000.0),
           (3, 'B1', 'Nueva Empresa SL', FALSE, DATE '2024-06-02', FALSE, 20000.0))
           t(id, beneficiario_nif, beneficiario_nombre, persona_fisica, fecha_concesion,
             concesion_directa, importe)"""
    )
    for col, tipo in (
        ("programa_masivo", "BOOLEAN"),
        ("financiero", "BOOLEAN"),
        ("n_beneficiarios_conv", "INTEGER"),
        ("emprende", "BOOLEAN"),
    ):
        c.execute(f"ALTER TABLE subvenciones ADD COLUMN {col} {tipo}")
    c.execute(
        """CREATE TABLE empresas_alias AS SELECT * FROM (VALUES
           ('NUEVA EMPRESA|SL', 'V 1', DATE '2024-01-10'),
           ('OTRA NUEVA|SL', 'V 2', DATE '2024-01-10')) t(clave, hoja, desde)"""
    )
    c.execute(
        """CREATE TABLE empresas AS SELECT * FROM (VALUES
           ('V 1', 'NUEVA EMPRESA SL', 'VALENCIA', DATE '2024-01-10', NULL),
           ('V 2', 'OTRA NUEVA SL', 'VALENCIA', DATE '2024-01-10', NULL))
           t(hoja, denominacion, provincia, fecha_constitucion, capital)"""
    )
    ie.build(c)
    ids = sorted(r[0] for r in c.execute(ie.sql_subvenciones(False)).fetchall())
    # 2: una SL con NIF de sociedad anónima; 3: concurrencia por menos de 500.000 € (E4)
    assert ids == [1]
