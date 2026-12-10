"""Cruce REGIA (reuniones de grupos de interés) con contratos de la Generalitat."""

import duckdb

from analysis.indicadores import lobbies


def _con():
    c = duckdb.connect()
    c.execute(
        """CREATE TABLE regia_reuniones AS SELECT * FROM (VALUES
           (1, DATE '2024-01-10', 'DG X', 'Presentación'),
           (2, DATE '2024-06-01', 'DG X', 'Seguimiento'),
           (3, DATE '2024-01-10', 'DG Y', 'Visita')) t(id_reunion, fecha, cargos, asuntos)"""
    )
    c.execute(
        """CREATE TABLE regia_grupos AS SELECT * FROM (VALUES
           (1, 'B1', 'Nueva SL'), (2, 'B1', 'Nueva SL'), (3, 'B2', 'Vieja SA'))
           t(id_reunion, nif, nombre)"""
    )
    c.execute(
        """CREATE TABLE contratos_regcon AS SELECT * FROM (VALUES
           ('c1', 'O', 'obj', 'Negociado sin publicidad', '1', 50000.0, DATE '2024-07-01'),
           ('c2', 'O', 'obj', 'Abierto', '1', 90000.0, DATE '2026-01-01'),
           ('c3', 'O', 'obj', 'Abierto', '1', 10000.0, DATE '2022-01-01'),
           ('c4', 'O', 'obj', 'Contrato menor', '1', 5000.0, DATE '2024-03-01'))
           t(id, organo_nombre, objeto, procedimiento, tramitacion_code,
             importe_adjudicacion_sin_iva, fecha_ref)"""
    )
    c.execute(
        """CREATE TABLE adjudicaciones_regcon AS SELECT * FROM (VALUES
           ('c1', 'B1'), ('c2', 'B1'), ('c3', 'B2'), ('c4', 'B2'))
           t(contrato_id, adjudicatario_nif)"""
    )
    return c


def test_lobby_contratos():
    c = _con()
    lobbies.build(c)
    filas = c.execute(
        """SELECT contrato_id, id_reunion, dias, no_competitivo, sin_relacion_previa
           FROM lobby_contratos ORDER BY contrato_id"""
    ).fetchall()
    # c1: 30 días tras la reunión 2 (la más reciente); c2 fuera de ventana; c3 anterior.
    assert filas == [("c1", 2, 30, True, True), ("c4", 3, 51, True, False)]
    res = dict(c.execute("SELECT nif, contratos_posteriores FROM lobby_resumen").fetchall())
    assert res == {"B1": 1, "B2": 1}


def test_sin_tablas_no_falla():
    lobbies.build(duckdb.connect())
