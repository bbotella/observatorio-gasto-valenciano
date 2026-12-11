"""Modificaciones por lote y prórrogas excesivas (analysis/indicadores/modificaciones.py)."""

import duckdb

from analysis.indicadores import modificaciones as M


def _mod(numero, imp, fin, modificado=True):
    return {"numero_contrato": numero, "imp": imp, "fin": fin, "modificado": modificado}


def test_asigna_por_numero_de_contrato():
    lotes = [
        {"lote": "1", "importe": 100_000.0, "numeros": ["C1"]},
        {"lote": "2", "importe": 10_000.0, "numeros": ["C2"]},
    ]
    r = M.asignar_lotes([_mod("C2", 6_000.0, None)], lotes, 110_000)
    assert r["n_sin_asignar"] == 0
    assert round(r["pct_lote"]) == 60  # 6.000 sobre el lote de 10.000, no sobre 110.000


def test_asigna_por_cadena_de_importes():
    # Mismo número de contrato en los dos lotes: se encadena por importe.
    lotes = [
        {"lote": "1", "importe": 120_373.63, "numeros": ["X"]},
        {"lote": "2", "importe": 84_119.32, "numeros": ["X"]},
    ]
    mods = [
        _mod("X", 84_119.32, 168_238.64, modificado=False),  # prórroga del lote 2
        _mod("X", 50_000.0, 218_238.64),  # modificado que sigue a la prórroga del lote 2
    ]
    r = M.asignar_lotes(mods, lotes, 204_492.95)
    assert r["n_asignados"] == 2 and r["n_sin_asignar"] == 0
    assert round(r["pct_lote"]) == round(100 * 50_000 / 84_119.32)


def test_lote_simbolico_no_sirve_de_base():
    lotes = [
        {"lote": "1", "importe": 1.0, "numeros": ["A"]},
        {"lote": "2", "importe": 50_000.0, "numeros": ["B"]},
    ]
    r = M.asignar_lotes([_mod("A", 10_000.0, None)], lotes, 50_001)
    assert r["n_sin_asignar"] == 1


def test_prorroga_excesiva():
    c = duckdb.connect()
    c.execute(
        """CREATE TABLE _cx AS SELECT * FROM (VALUES
           ('largo', 'Servicios', 48.0, 100000.0, '50000000'),
           ('error_unidad', 'Servicios', 24.0, 100000.0, '50000000'),
           ('personas', 'Servicios', 48.0, 100000.0, '85000000'),
           ('obra', 'Obras', 48.0, 100000.0, '45000000'),
           ('lotes', 'Servicios', 24.0, 100000.0, '92000000'),
           ('direccion', 'Servicios', 48.0, 100000.0, '71000000'))
           AS t(id, tipo_contrato, duracion_meses, importe_adjudicacion_sin_iva, cpv_principal)"""
    )
    c.execute(
        """CREATE TABLE modificaciones AS SELECT * FROM (VALUES
           -- 48 meses + 2 prórrogas de 12: 72 meses por las tres estimaciones
           ('largo', '1', 'A', 12.0, 60.0, 25000.0, TRUE),
           ('largo', '2', 'A', 12.0, 72.0, 25000.0, TRUE),
           -- duración final en días tomada por meses: solo una estimación supera el límite
           ('error_unidad', '1', 'A', 12.0, 1095.0, 50000.0, TRUE),
           ('personas', '1', 'A', 24.0, 72.0, 50000.0, TRUE),
           ('obra', '1', 'A', 24.0, 72.0, 50000.0, TRUE),
           -- dos lotes con una prórroga de 24 meses cada uno: 48 meses, no 72
           ('lotes', '1', 'L1', 24.0, 48.0, 100000.0, TRUE),
           ('lotes', '2', 'L2', 24.0, 48.0, 100000.0, TRUE),
           -- dirección de obra (CPV 71): dura lo que la obra (art. 29.7)
           ('direccion', '1', 'A', 24.0, 72.0, 50000.0, TRUE))
           AS t(contrato_id, id, numero_contrato, duracion_modificacion_meses,
                duracion_final_meses, importe_modificacion_sin_iva, es_prorroga)"""
    )
    filas = c.execute(M.sql_prorroga()).fetchall()
    assert {f[0] for f in filas} == {"largo"}
    assert filas[0][1] == 72
