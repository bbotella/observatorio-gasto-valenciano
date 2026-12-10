"""Indicadores de contratos sobre casos sintéticos positivos y negativos."""

import duckdb
import pytest

from analysis.indicadores import contratos as ic

COLS = """id VARCHAR, feed VARCHAR, link VARCHAR, organo_id VARCHAR, organo_nombre VARCHAR,
          ambito VARCHAR, provincia VARCHAR, codigo_ine VARCHAR, objeto VARCHAR,
          tipo_contrato VARCHAR, procedimiento VARCHAR, tramitacion_code VARCHAR,
          presupuesto_sin_iva DOUBLE, valor_estimado DOUBLE,
          importe_adjudicacion_sin_iva DOUBLE, n_ofertas_max INT,
          fecha_publicacion DATE, fecha_fin_ofertas DATE, fecha_ref DATE"""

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
            " NULL, 'obj', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [i, f, tipo, proc, tram, imp, imp, imp, of, pub, fin, ref],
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
