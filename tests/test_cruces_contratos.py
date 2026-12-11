import duckdb

from analysis import cruces_contratos as cc


def _contratos(con):
    con.execute(
        """CREATE TABLE contratos AS SELECT * FROM (VALUES
          ('c1', 'licitaciones', 'Órgano A', 'S4611001A', 'GVA', 'autonomica', 'EXP-2024/001',
           'Servicio de limpieza', 'Servicios', 'Abierto', 'Resuelta', 500000.0, 400000.0,
           '90910000', DATE '2024-03-01', 'l1', TRUE),
          ('c2', 'licitaciones', 'Órgano A', 'S4611001A', 'GVA', 'autonomica', 'EXP-2024/002',
           'Suministro de equipos', 'Suministros', 'Abierto', 'Resuelta', 900000.0, 800000.0,
           '33100000', DATE '2024-04-01', 'l2', TRUE),
          ('c3', 'licitaciones', 'Órgano A', 'S4611001A', 'GVA', 'autonomica', 'BAM 12/2024',
           'Contrato basado en el Acuerdo Marco 3/23', 'Suministros', 'Abierto', 'Resuelta',
           300000.0, 300000.0, '30190000', DATE '2024-05-01', 'l3', TRUE),
          ('c4', 'licitaciones', 'Órgano B', 'P4600000A', '46001', 'local', '15/2019',
           'Concesión antigua', 'Servicios', 'Abierto', 'Resuelta', 2000000.0, NULL,
           '90000000', DATE '2024-06-01', 'l4', TRUE)
        ) t(id, feed, organo_nombre, organo_nif, administracion, ambito, expediente, objeto,
            tipo_contrato, procedimiento, estado, valor_estimado, importe_adjudicacion_sin_iva,
            cpv_principal, fecha_publicacion, link, sujeto_regulacion_armonizada)"""
    )


def test_sara_sin_ted():
    con = duckdb.connect()
    _contratos(con)
    con.execute(
        """CREATE TABLE ted AS SELECT * FROM (VALUES
          ('1-2024', 'eforms', 'exp 2024 001', 'S4611001A', '90910000', '2024-03-05', NULL)
        ) t(publicacion, esquema, expediente, comprador_nif, cpv_principal,
            fecha_publicacion, valor_total)"""
    )
    cc.build_ted(con)
    r = dict(con.execute("SELECT id, sin_ted FROM placsp_sara_ted").fetchall())
    # c1 cruza por NIF + expediente normalizado; c2 no está en TED; c3 (basado en acuerdo
    # marco) y c4 (expediente de 2019) quedan fuera.
    assert r == {"c1": False, "c2": True}


def test_regcon_quita_sufijo_de_lote():
    con = duckdb.connect()
    _contratos(con)
    con.execute(
        "CREATE TABLE adjudicaciones AS SELECT * FROM (VALUES ('c2', 'B12345678')) "
        "t(contrato_id, adjudicatario_nif)"
    )
    con.execute(
        """CREATE TABLE regcon AS SELECT * FROM (VALUES
          ('r1', 2024, 'EXP-2024/002/L04', 'Org', 'Unidad', 'x', 'Suministros', 'Abierto',
           'Ordinario', 'Mayor', 'No', 1000.0, 'B12345678', 'Empresa', '2024-05-01', NULL, FALSE),
          ('r2', 2024, 'EXP-2024/002 LOTE 1 reactivos', 'Org', 'Unidad', 'x', 'Suministros',
           'Abierto', 'Ordinario', 'Mayor', 'No', 1000.0, 'B87654321', 'Otra', '2024-05-01',
           NULL, FALSE),
          ('r3', 2024, 'OTRO/2024/9', 'Org', 'Unidad', 'x', 'Servicios', 'Abierto',
           'Ordinario', 'Mayor', 'No', 5000.0, 'B11111111', 'Tercera', '2024-05-01', NULL, FALSE),
          ('r4', 2024, 'M-1', 'Org', 'Unidad', 'x', 'Servicios', 'Adjudicación directa',
           'Ordinario', 'Menor', 'No', 500.0, 'B11111111', 'Tercera', '2024-05-01', NULL, FALSE)
        ) t(registro_id, anio, expediente, organo, unidad, objeto, tipo, procedimiento,
            tipo_tramitacion, clase_de_contrato, exp_acuerdo_marco_o_sda, imp_adjud_sin_iva,
            adjudicatario_nif, adjudicatario_nombre, fecha_adjudicacion, url_placsp, dana)"""
    )
    cc.build_regcon(con)
    r = {
        x[0]: x[1:]
        for x in con.execute(
            "SELECT registro_id, en_placsp, mismo_adjudicatario FROM regcon_placsp"
        ).fetchall()
    }
    assert r == {"r1": (True, True), "r2": (True, False), "r3": (False, None)}
