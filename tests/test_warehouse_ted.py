import duckdb

from warehouse.build import _TED_IMPORTES_SQL, ejecutar_script


def test_importe_limpio_descarta_marcos_duplicados_e_incoherentes():
    con = duckdb.connect()
    con.execute(
        """CREATE TABLE ted AS SELECT * FROM (VALUES
          ('1', 'result', 'p1', 'Servicio de limpieza', NULL, '2025-01-01', 100.0, 90.0, 100.0),
          ('2', 'result', 'p1', 'Servicio de limpieza', NULL, '2025-02-01', 100.0, 90.0, 100.0),
          ('3', 'result', 'p2', 'Acuerdo Marco de suministro', NULL, '2025-01-01', 9e9, 1.0, NULL),
          ('4', 'result', 'p3', 'Medicamentos', FALSE, '2025-01-01', 58723.0, 113.0, NULL),
          ('5', 'result', 'p4', 'Viajes', FALSE, '2025-01-01', 12000.0, NULL, 12.0),
          ('6', 'competition', 'p5', 'Obras', FALSE, '2025-01-01', NULL, NULL, 50.0)
        ) t(publicacion, tipo_formulario, id_procedimiento, titulo, acuerdo_marco,
            fecha_publicacion, importe_adjudicado, importe_ofertas_ganadoras, valor_estimado)"""
    )
    ejecutar_script(con, _TED_IMPORTES_SQL)
    r = {
        p: (m, d, i)
        for p, m, d, i in con.execute(
            "SELECT publicacion, marco, duplicado, importe_limpio FROM ted"
        ).fetchall()
    }
    assert r["2"] == (False, False, 100.0)  # la republicación más reciente se conserva
    assert r["1"] == (False, True, None)
    assert r["3"][0] is True and r["3"][2] is None
    assert r["4"][2] is None  # 58.723 frente a 113 de ofertas ganadoras
    assert r["5"][2] is None  # 1.000 veces el valor estimado
    assert r["6"][2] is None
