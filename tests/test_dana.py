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
        """CREATE TABLE adjudicaciones_regcon AS SELECT * FROM (VALUES ('c1', 'B2'))
           t(contrato_id, adjudicatario_nif)"""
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
