"""Ayudas DANA: identificación de programas por decreto y marcas de beneficiarios."""

import datetime as dt

import duckdb

from analysis import dana


def _con():
    c = duckdb.connect()
    c.execute(
        """CREATE TABLE subvenciones_gva AS SELECT * FROM (VALUES
        ('1', 'DECRETO 163/2024, de 4 de noviembre', NULL, 'Conc', NULL, 'X', TRUE,
         6000.0, 6000.0, 0.0, DATE '2024-11-20', 'L''Horta Sud', 'PERSONAS FÍSICAS'),
        ('2', 'Ayudas DANA a empresas', NULL, 'Conc', 'B1', 'NUEVA SL', FALSE,
         1000.0, 1000.0, 0.0, DATE '2025-03-01', 'L''Alacantí', 'PYME'),
        ('2', 'Ayudas DANA a empresas', NULL, 'Conc', 'B2', 'VIEJA SL', FALSE,
         9000.0, 9000.0, 0.0, DATE '2025-03-01', 'L''Horta Sud', 'PYME'),
        ('2', 'Ayudas DANA a empresas', NULL, 'Conc', 'B3', 'OTRA SL', FALSE,
         1000.0, 1000.0, 0.0, DATE '2025-03-01', 'Los Serranos', 'PYME'),
        ('3', 'Becas de comedor', NULL, 'Conc', 'B4', 'X SL', FALSE,
         500.0, 500.0, 0.0, DATE '2025-03-01', 'L''Horta Sud', 'PYME'))
        t(cod_bdns, convocatoria, linea, concedente, beneficiario_nif, beneficiario_nombre,
          persona_fisica, importe, pagado, reintegros, fecha_concesion, comarca,
          tipo_beneficiario)"""
    )
    c.execute(
        """CREATE TABLE municipios_dana AS SELECT * FROM (VALUES ('46001'), ('46002'))
           t(codigo_ine)"""
    )
    c.execute(
        """CREATE TABLE gobierno_municipal AS SELECT * FROM (VALUES
           ('46001', 2023, 'l''Horta Sud'), ('46002', 2023, 'La Serranía'))
           t(cod_ine, legislatura, comarca)"""
    )
    c.execute(
        """CREATE TABLE contratos_regcon AS SELECT * FROM (VALUES ('c1', TRUE, 50000.0))
           t(id, dana, importe_adjudicacion_sin_iva)"""
    )
    c.execute(
        """CREATE TABLE adjudicaciones_regcon AS SELECT * FROM (VALUES ('c1', 'B2', 50000.0))
           t(contrato_id, adjudicatario_nif, importe_atribuible)"""
    )
    return c


def test_dana():
    c = _con()
    decretos = [{"decreto": "163/2024", "titulo": "t", "fecha_publicacion": "2024-11-04",
                 "url": "u"}]  # fmt: skip
    dana.build(c, decretos)
    progs = dict(c.execute("SELECT cod_bdns, concesiones FROM dana_programas").fetchall())
    assert progs == {"1": 1, "2": 3}  # '3' no es DANA
    b = {r[0]: r[1:] for r in c.execute(
        """SELECT nif, fuera_zona, importe_atipico, contratista_dana
           FROM dana_beneficiarios""").fetchall()}  # fmt: skip
    assert set(b) == {"B1", "B2", "B3"}  # sin personas físicas
    assert b["B1"][0] is True  # L'Alacantí: sin municipios afectados
    assert b["B3"][0] is False  # Los Serranos = La Serranía (afectada)
    assert b["B2"][1] is True and b["B2"][2] is True  # 9000 > 5 x mediana 1000


def test_patron_titulo():
    assert dana.PATRON_TITULO.search("temporal de viento y lluvias iniciado el 29")
    assert not dana.PATRON_TITULO.search("ayudas a la ciudadanía")
    assert dt.date.fromisoformat(dana.FECHA_DANA).year == 2024


def test_contratos_dana_marcas():
    import duckdb

    from analysis import dana

    con = duckdb.connect()
    con.execute(
        """CREATE TABLE contratos_regcon AS SELECT * FROM (VALUES
          ('c0', 'Org', 'Org — U', 'Obra previa', 'Obras', 'Abierto', '1', 1000.0,
           DATE '2023-05-01', FALSE),
          ('c1', 'Org', 'Org — U', 'Emergencia puente', 'Obras', 'Sin informar', '3', 500000.0,
           DATE '2024-11-15', TRUE),
          ('c2', 'Org', 'Org — U', 'Emergencia limpieza', 'Servicios', 'Sin informar', '3',
           200000.0, DATE '2024-11-20', TRUE),
          ('c3', 'Org', 'Org — U', 'Mal fechado', 'Obras', 'Sin informar', '3', 1000.0,
           DATE '2024-02-19', TRUE)
        ) t(id, organo_superior, organo_nombre, objeto, tipo_contrato, procedimiento,
            tramitacion_code, importe_adjudicacion_sin_iva, fecha_ref, dana)"""
    )
    con.execute(
        """CREATE TABLE adjudicaciones_regcon AS SELECT * FROM (VALUES
          ('c0', 'VIEJA SA', 'A11111111', 1000), ('c1', 'VIEJA SA', 'A11111111', 500000),
          ('c2', 'UTE LIMPIEZA DANA', 'U22222222', 200000), ('c3', 'NUEVA SL', 'B33333333', 1000)
        ) t(contrato_id, adjudicatario_nombre, adjudicatario_nif, importe_atribuible)"""
    )
    dana.build_contratos(con)
    r = {
        x[0]: x[1:]
        for x in con.execute(
            """SELECT id, emergencia, sin_relacion_previa, ute, fecha_incoherente
               FROM dana_contratos"""
        ).fetchall()
    }
    assert r["c1"] == (True, False, False, False)
    assert r["c2"] == (True, True, True, False)
    assert r["c3"] == (True, True, False, True)
    cuotas = dict(con.execute("SELECT nif, cuota FROM dana_contratistas").fetchall())
    assert abs(cuotas["A11111111"] - 500000 / 701000) < 1e-9
