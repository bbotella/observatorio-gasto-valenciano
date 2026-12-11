"""Indicadores de contratos sobre casos sintéticos positivos y negativos."""

import duckdb
import pytest

from analysis.indicadores import contratos as ic

COLS = """id VARCHAR, feed VARCHAR, link VARCHAR, organo_id VARCHAR, organo_nombre VARCHAR,
          ambito VARCHAR, provincia VARCHAR, codigo_ine VARCHAR, objeto VARCHAR,
          tipo_contrato VARCHAR, procedimiento VARCHAR, tramitacion_code VARCHAR,
          presupuesto_sin_iva DOUBLE, valor_estimado DOUBLE,
          importe_adjudicacion_sin_iva DOUBLE, n_ofertas_max INT,
          fecha_publicacion DATE, fecha_fin_ofertas DATE, fecha_ref DATE, n_lotes INT,
          presupuesto_con_iva DOUBLE, importe_adjudicacion_con_iva DOUBLE, n_resultados INT,
          max_importe_resultado_sin_iva DOUBLE, oferta_maxima DOUBLE"""

# id, feed, tipo, procedimiento, tramitacion, importe, ofertas, publicación, fin ofertas, fecha_ref
CASOS = [
    ("unica", "licitaciones", "Servicios", "Abierto", "1", 100000, 1, None, None, "2024-01-10"),
    ("dos", "licitaciones", "Servicios", "Abierto", "1", 100000, 2, None, None, "2024-01-10"),
    (
        "nsp",
        "licitaciones",
        "Servicios",
        "Negociado sin publicidad",
        "1",
        50000,
        1,
        None,
        None,
        "2024-01-10",
    ),
    (
        "emerg",
        "licitaciones",
        "Obras",
        "Negociado sin publicidad",
        "3",
        50000,
        1,
        None,
        None,
        "2024-01-10",
    ),
    (
        "plazo7",
        "licitaciones",
        "Suministros",
        "Abierto simplificado",
        "1",
        200000,
        3,
        "2024-02-01",
        "2024-02-08",
        "2024-03-01",
    ),
    (
        "plazo20",
        "licitaciones",
        "Suministros",
        "Abierto simplificado",
        "1",
        200000,
        3,
        "2024-02-01",
        "2024-02-21",
        "2024-03-01",
    ),
    ("cerca", "menores", "Servicios", "Contrato menor", "1", 14800, 1, None, None, "2024-05-01"),
    ("lejos", "menores", "Servicios", "Contrato menor", "1", 9000, 1, None, None, "2023-01-01"),
    ("supera", "menores", "Obras", "Contrato menor", "1", 41000, 1, None, None, "2024-05-01"),
    # Fraccionamiento: dos menores de servicios al mismo NIF en 3 meses = 18.000 € > 15.000 €.
    ("frac1", "menores", "Servicios", "Contrato menor", "1", 9000, 1, None, None, "2024-06-01"),
    ("frac2", "menores", "Servicios", "Contrato menor", "1", 9000, 1, None, None, "2024-09-01"),
    # Mismo NIF pero a más de un año: no es fraccionamiento.
    ("solo", "menores", "Suministros", "Contrato menor", "1", 9000, 1, None, None, "2022-01-01"),
    ("solo2", "menores", "Suministros", "Contrato menor", "1", 9000, 1, None, None, "2023-06-01"),
]


@pytest.fixture(scope="module")
def con():
    c = duckdb.connect()
    c.execute(f"CREATE TABLE contratos ({COLS})")
    for i, f, tipo, proc, tram, imp, of, pub, fin, ref in CASOS:
        c.execute(
            "INSERT INTO contratos VALUES (?, ?, NULL, 'org1', 'Órgano', 'local', 'Valencia',"
            " NULL, 'obj', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, NULL, NULL, NULL, NULL, NULL, NULL)",
            # presupuesto un 10 % por encima de lo adjudicado (con rebaja)
            [i, f, tipo, proc, tram, imp * 1.1, imp, imp, of, pub, fin, ref],
        )
    c.execute(
        """CREATE TABLE adjudicaciones AS SELECT id AS contrato_id, 'X' AS adjudicatario_nombre,
           'B00000000' AS adjudicatario_nif_raw, 'B00000000' AS adjudicatario_nif FROM contratos"""
    )
    c.execute(
        """CREATE TABLE modificaciones (contrato_id VARCHAR, importe_modificacion_sin_iva DOUBLE,
           importe_final_sin_iva DOUBLE)"""
    )
    # Precio inicial 100.000: +60.000 (60 %) en "unica"; +5.000 (5 %) en "dos".
    c.execute("INSERT INTO modificaciones VALUES ('unica', 60000, 160000), ('dos', 5000, 105000)")
    ic.build(c)
    return c


def flagged(con, indicador):
    return {
        r[0]
        for r in con.execute(
            "SELECT contrato_id FROM alertas_contratos WHERE indicador = ?", [indicador]
        ).fetchall()
    }


@pytest.mark.parametrize(
    "indicador,esperado",
    [
        ("oferta_unica", {"unica"}),
        ("negociado_sin_publicidad", {"nsp", "emerg"}),
        ("emergencia", {"emerg"}),
        ("plazo_corto", {"plazo7"}),
        ("menor_cerca_umbral", {"cerca"}),
        ("menor_supera_umbral", {"supera"}),
        ("fraccionamiento", {"frac1", "frac2"}),
        ("modificacion_excesiva", {"unica"}),
    ],
)
def test_indicador(con, indicador, esperado):
    assert flagged(con, indicador) == esperado


def test_puntuacion_y_periodo(con):
    r = dict(
        con.execute(
            "SELECT contrato_id, periodo FROM riesgo_contratos "
            "WHERE contrato_id IN ('lejos','cerca')"
        ).fetchall()
    )
    assert r == {"lejos": "linea_base", "cerca": "estudio"}
    p = con.execute("SELECT puntuacion FROM riesgo_contratos WHERE contrato_id = 'dos'").fetchone()[
        0
    ]
    assert p == 0


def test_alertas_organos(con):
    row = con.execute(
        """SELECT n_competitivos, n_oferta_unica, hhi FROM alertas_organos
           WHERE periodo = 'estudio'"""
    ).fetchone()
    assert row[0] == 4 and row[1] == 1  # unica, dos, plazo7, plazo20
    assert row[2] == pytest.approx(1.0)  # un único adjudicatario


def test_adjudicacion_sobre_presupuesto_y_sin_baja():
    c = duckdb.connect()
    c.execute(f"CREATE TABLE contratos ({COLS})")
    filas = [
        # id, presupuesto, valor estimado, adjudicado, ofertas
        ("sobre", 100000, 100000, 130000, 3),  # supera presupuesto y valor estimado
        ("iva", 100000, 100000, 121000, 3),  # ×1,21: IVA incluido por error
        ("prorroga", 100000, 200000, 130000, 3),  # dentro del valor estimado
        ("sinbaja", 100000, 100000, 100000, 4),  # varias ofertas, sin rebaja
        ("rebaja", 100000, 100000, 90000, 4),
    ]
    for i, pres, ve, adj, of in filas:
        c.execute(
            "INSERT INTO contratos VALUES (?, 'licitaciones', NULL, 'o', 'Ó', 'local', 'V', NULL,"
            " 'obj', 'Servicios', 'Abierto', '1', ?, ?, ?, ?, NULL, NULL, '2024-01-01', NULL,"
            " NULL, NULL, NULL, NULL, NULL)",
            [i, pres, ve, adj, of],
        )
    c.execute(
        """CREATE TABLE adjudicaciones AS SELECT id AS contrato_id, 'X' AS adjudicatario_nombre,
           'B1' AS adjudicatario_nif_raw, 'B1' AS adjudicatario_nif FROM contratos"""
    )
    c.execute(
        """CREATE TABLE modificaciones (contrato_id VARCHAR, importe_modificacion_sin_iva DOUBLE,
           importe_final_sin_iva DOUBLE)"""
    )
    ic.build(c)
    al = {
        (a, i)
        for a, i in c.execute("SELECT contrato_id, indicador FROM alertas_contratos").fetchall()
    }
    assert ("sobre", "adjudicacion_sobre_presupuesto") in al
    assert not {(x, "adjudicacion_sobre_presupuesto") for x in ("iva", "prorroga")} & al
    assert ("sinbaja", "oferta_sin_baja") in al and ("rebaja", "oferta_sin_baja") not in al


def test_sobre_presupuesto_descarta_al_alza_y_resultados_repetidos():
    c = duckdb.connect()
    c.execute(f"CREATE TABLE contratos ({COLS})")
    # id, tipo, objeto, adjudicado, n_resultados, máximo por resultado
    filas = [
        ("real", "Servicios", "Limpieza de colegios", 130000, 1, 130000),
        ("bar", "Servicios", "Explotación del bar de la piscina municipal", 130000, 1, 130000),
        ("patrim", "Patrimonial", "Arrendamiento de local", 130000, 1, 130000),
        ("dup", "Servicios", "Mantenimiento", 130000, 2, 65000),
    ]
    for i, tipo, obj, adj, nres, maxr in filas:
        c.execute(
            "INSERT INTO contratos VALUES (?, 'licitaciones', NULL, 'o', 'Ó', 'local', 'V', NULL,"
            " ?, ?, 'Abierto', '1', 100000, 100000, ?, 3, NULL, NULL, '2024-01-01', NULL,"
            " NULL, NULL, ?, ?, NULL)",
            [i, obj, tipo, adj, nres, maxr],
        )
    c.execute(
        """CREATE TABLE adjudicaciones AS SELECT id AS contrato_id, 'X' AS adjudicatario_nombre,
           'B1' AS adjudicatario_nif_raw, 'B1' AS adjudicatario_nif FROM contratos"""
    )
    c.execute(
        """CREATE TABLE modificaciones (contrato_id VARCHAR, importe_modificacion_sin_iva DOUBLE,
           importe_final_sin_iva DOUBLE)"""
    )
    ic.build(c)
    marcados = {
        r[0]
        for r in c.execute(
            "SELECT contrato_id FROM alertas_contratos "
            "WHERE indicador = 'adjudicacion_sobre_presupuesto'"
        ).fetchall()
    }
    assert marcados == {"real"}
