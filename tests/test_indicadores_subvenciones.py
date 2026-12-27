"""Indicadores de subvenciones sobre casos sintéticos."""

import duckdb
import pytest

from analysis.indicadores import subvenciones as isub

# id, fecha_concesion, fecha_alta, nif, persona_fisica, importe, nivel3, ambito, ine,
# concesion_directa, nominativa
CASOS = [
    (
        1,
        "2024-01-10",
        "2024-01-20",
        "B11111111",
        False,
        5000,
        "AYTO A",
        "local",
        "46001",
        True,
        False,
    ),
    (
        2,
        "2024-02-10",
        "2024-02-20",
        "B11111111",
        False,
        5000,
        "AYTO A",
        "local",
        "46001",
        True,
        False,
    ),
    (
        3,
        "2024-03-10",
        "2024-12-20",
        "B11111111",
        False,
        5000,
        "AYTO A",
        "local",
        "46001",
        True,
        False,
    ),
    (
        4,
        "2024-03-10",
        "2024-03-20",
        "G22222222",
        False,
        9000,
        "AYTO A",
        "local",
        "46001",
        True,
        True,
    ),
    (
        5,
        "2024-03-10",
        "2024-03-20",
        "***1234**",
        True,
        300,
        "AYTO A",
        "local",
        "46001",
        False,
        False,
    ),
    # Línea base: dos directas al mismo NIF (no llega al mínimo de 3).
    (
        6,
        "2022-03-10",
        "2022-03-20",
        "B33333333",
        False,
        1000,
        "CONS X",
        "autonomica",
        None,
        True,
        False,
    ),
    (
        7,
        "2022-05-10",
        "2022-05-20",
        "B33333333",
        False,
        1000,
        "CONS X",
        "autonomica",
        None,
        True,
        False,
    ),
]


@pytest.fixture(scope="module")
def con():
    c = duckdb.connect()
    c.execute(
        """CREATE TABLE subvenciones (id BIGINT, fecha_concesion DATE, fecha_alta DATE,
           beneficiario_nif VARCHAR, persona_fisica BOOLEAN, importe DOUBLE, nivel3 VARCHAR,
           ambito VARCHAR, codigo_ine VARCHAR, concesion_directa BOOLEAN, nominativa BOOLEAN,
           nivel1 VARCHAR, nivel2 VARCHAR, beneficiario_nombre VARCHAR, convocatoria VARCHAR,
           tipo_convocatoria VARCHAR, programa_masivo BOOLEAN DEFAULT false,
           dana BOOLEAN DEFAULT false, administracion VARCHAR)"""
    )
    for r in CASOS:
        c.execute(
            "INSERT INTO subvenciones VALUES (?,?,?,?,?,?,?,?,?,?,?, NULL, NULL, 'n', 'c', 't',"
            " false, false, coalesce(?, 'GVA'))",
            [*r, r[8]],
        )
    # B11111111 también es contratista del municipio 46001 (en 2023); B33333333 solo en 2015,
    # fuera de la ventana de 3 años de sus concesiones de 2022.
    c.execute(
        """CREATE TABLE contratos AS SELECT * FROM (VALUES
             ('c1', '46001', 'local', '46001', 'P4600100A', 'L01460010', 'Alcaldía', 20000.0,
              DATE '2023-05-01', 'Limpieza'),
             ('c2', NULL, 'autonomica', 'GVA', 'S4611001A', 'A10000000', 'Conselleria',
              20000.0, DATE '2015-05-01', 'Limpieza'))
           t(id, codigo_ine, ambito, administracion, organo_nif, organo_dir3, organo_nombre,
             importe_adjudicacion_sin_iva, fecha_ref, objeto)"""
    )
    c.execute(
        """CREATE TABLE adjudicaciones AS SELECT * FROM (VALUES
             ('c1', 'B11111111', 'XYZ'), ('c2', 'B33333333', 'ABC'))
             t(contrato_id, adjudicatario_nif, adjudicatario_nombre)"""
    )
    isub.build(c)
    return c


def flagged(con, ind):
    q = "SELECT subvencion_id FROM alertas_subvenciones WHERE indicador = ?"
    return {r[0] for r in con.execute(q, [ind]).fetchall()}


@pytest.mark.parametrize(
    "ind,esperado",
    [
        ("directa_no_nominativa", {1, 2, 3, 6, 7}),
        ("beneficiario_recurrente_directa", {1, 2, 3}),
        ("publicacion_tardia", {3}),
        ("beneficiario_tambien_contratista", {1, 2, 3}),
    ],
)
def test_indicador(con, ind, esperado):
    assert flagged(con, ind) == esperado


def test_concedentes(con):
    r = con.execute(
        """SELECT n_concesiones, round(cuota_directa, 3), n_beneficiarios
           FROM alertas_concedentes WHERE nivel3 = 'AYTO A' AND periodo = 'estudio'"""
    ).fetchone()
    assert r == (5, round(24000 / 24300, 3), 3)


def test_reglas_de_depuracion():
    """Reglas de docs/analisis/revision_subvenciones.md: entes públicos, nominativas, líneas
    regladas, pagos de contratos, recurrencia por año natural y órgano sin nivel3."""
    c = duckdb.connect()
    c.execute(
        """CREATE TABLE subvenciones (id BIGINT, fecha_concesion DATE, fecha_alta DATE,
           beneficiario_nif VARCHAR, beneficiario_nombre VARCHAR, persona_fisica BOOLEAN,
           importe DOUBLE, nivel2 VARCHAR, nivel3 VARCHAR, ambito VARCHAR,
           codigo_ine VARCHAR, concesion_directa BOOLEAN, nominativa BOOLEAN,
           programa_masivo BOOLEAN, beneficiario_publico BOOLEAN, prevista_en_ley BOOLEAN,
           pago_contrato BOOLEAN, financiero BOOLEAN, n_beneficiarios_conv INTEGER,
           nivel1 VARCHAR, convocatoria VARCHAR, tipo_convocatoria VARCHAR,
           administracion VARCHAR)"""
    )
    filas = [
        # id, concesión, alta, nif, directa, publico, nominativa, pago, n_conv, nivel3
        (1, "2024-01-10", "2024-01-20", "B1", True, False, False, False, 1, "DG X"),
        (2, "2024-01-10", "2024-01-20", "Q4618001D", True, True, False, False, 1, "DG X"),
        (3, "2024-01-10", "2024-01-20", "G3", True, False, True, False, 1, "DG X"),
        (4, "2024-01-10", "2024-01-20", "B4", True, False, False, False, 300, "DG X"),
        (5, "2024-01-10", "2024-01-20", "U5", True, False, False, True, 1, "DG X"),
        # Recurrente: tres en un año (universidad sin nivel3) frente a una por año
        (6, "2024-02-01", "2024-02-02", "G6", True, False, False, False, 1, None),
        (7, "2024-03-01", "2024-03-02", "G6", True, False, False, False, 1, None),
        (8, "2024-04-01", "2024-04-02", "G6", True, False, False, False, 1, None),
        (9, "2023-02-01", "2023-02-02", "G9", True, False, True, False, 1, "DG X"),
        (10, "2024-02-01", "2024-02-02", "G9", True, False, True, False, 1, "DG X"),
        (11, "2025-02-01", "2025-02-02", "G9", True, False, True, False, 1, "DG X"),
        # Tardía: directa privada frente a concurrencia
        (12, "2024-01-10", "2024-12-20", "B12", True, False, False, False, 1, "DG X"),
        (13, "2024-01-10", "2024-12-20", "B13", False, False, False, False, 1, "DG X"),
    ]
    for i, f, a, nif, d, pub, nom, pago, n, n3 in filas:
        c.execute(
            "INSERT INTO subvenciones VALUES (?, ?, ?, ?, 'X', FALSE, 20000, 'UNIVERSIDAD', ?,"
            " 'autonomica', NULL, ?, ?, FALSE, ?, FALSE, ?, FALSE, ?, 'AUTONOMICA', 'c', 't',"
            " 'GVA')",
            [i, f, a, nif, n3, d, nom, pub, pago, n],
        )
    isub.build(c)
    assert flagged(c, "directa_no_nominativa") == {1, 6, 7, 8, 12}
    assert flagged(c, "beneficiario_recurrente_directa") == {6, 7, 8}
    assert flagged(c, "publicacion_tardia") == {12}
    concedentes = {r[0] for r in c.execute("SELECT nivel3 FROM alertas_concedentes").fetchall()}
    assert concedentes == {"DG X", "UNIVERSIDAD"}


def test_reglas_reevaluacion():
    """Reglas N4-N6 de docs/analisis/reevaluacion_subvenciones.md."""
    c = duckdb.connect()
    c.execute(
        """CREATE TABLE subvenciones (id BIGINT, fecha_concesion DATE, fecha_alta DATE,
           beneficiario_nif VARCHAR, persona_fisica BOOLEAN, importe DOUBLE, nivel2 VARCHAR,
           nivel3 VARCHAR, ambito VARCHAR, codigo_ine VARCHAR, concesion_directa BOOLEAN,
           nominativa BOOLEAN, n_beneficiarios_conv INTEGER, tipo_convocatoria VARCHAR,
           intermediario BOOLEAN, nivel1 VARCHAR, beneficiario_nombre VARCHAR,
           convocatoria VARCHAR, administracion VARCHAR)"""
    )
    filas = [
        # N4: tres nominativas del mismo ayuntamiento a la misma entidad en el año
        (1, "2024-01-10", "G1", True, 1, "Concesión directa - instrumental", False),
        (2, "2024-03-10", "G1", True, 1, "Concesión directa - instrumental", False),
        (3, "2024-05-10", "G1", True, 1, "Concesión directa - instrumental", False),
        # tres directas no nominativas: recurrente
        (4, "2024-01-10", "G4", False, 1, "Concesión directa - instrumental", False),
        (5, "2024-03-10", "G4", False, 1, "Concesión directa - instrumental", False),
        (6, "2024-05-10", "G4", False, 1, "Concesión directa - instrumental", False),
        # N5: directa canónica con 12 beneficiarios: convocatoria pública
        (7, "2024-01-10", "G7", False, 12, "Concesión directa - canónica", False),
        # N6: intermediario de una ayuda individual
        (8, "2024-01-10", "G8", False, 1, "Concesión directa - instrumental", True),
    ]
    for i, f, nif, nom, n, tipo, inter in filas:
        c.execute(
            "INSERT INTO subvenciones VALUES (?, ?, ?, ?, FALSE, 20000, 'AYTO', 'AYTO',"
            " 'local', '46001', TRUE, ?, ?, ?, ?, 'LOCAL', 'X', 'c', '46001')",
            [i, f, f, nif, nom, n, tipo, inter],
        )
    isub.build(c)
    assert flagged(c, "beneficiario_recurrente_directa") == {4, 5, 6}
    assert flagged(c, "directa_no_nominativa") == {4, 5, 6}


def test_lineas_recurrentes():
    conv = isub.pd.DataFrame(
        [
            ("1", "DG EMPLEO", 2022, "DECRETO 44/2022, de 22 de abril, del Consell, de "
             "aprobación de las bases reguladoras para la concesión directa de las subvenciones "
             "destinadas al fomento del empleo de personas con diversidad funcional o "
             "discapacidad en centros especiales de empleo"),
            ("2", "DG EMPLEO", 2024, "DECRETO 54/2024, de 13 de mayo, del Consell, de "
             "aprobación de las bases reguladoras para la concesión directa de las subvenciones "
             "destinadas al fomento del empleo de personas con discapacidad en centros "
             "especiales de empleo (CEE) y enclaves laborales"),
            # otro objeto del mismo órgano: no es la misma línea
            ("3", "DG EMPLEO", 2024, "DECRETO 82/2024, del Consell, de concesión directa de "
             "subvenciones para acciones formativas con compromiso de contratación"),
            # misma línea, mismo año: no se repite en otro ejercicio
            ("4", "DG CULTURA", 2024, "DECRETO 1/2024 de concesión directa a la Federación X "
             "para la promoción de la música tradicional valenciana"),
            ("5", "DG CULTURA", 2024, "DECRETO 9/2024 de concesión directa a la Federación X "
             "para la promoción de la música tradicional valenciana"),
        ],
        columns=["num_convocatoria", "organo", "anio", "titulo"],
    )  # fmt: skip
    r = isub.lineas_recurrentes(conv)
    assert r.values.tolist() == [["2", 1]]


def test_omision_bdns():
    c = duckdb.connect()
    c.execute(
        """CREATE TABLE subvenciones AS SELECT * FROM (VALUES
             (1, DATE '2022-01-02', 'local', '46001'), (2, DATE '2022-12-30', 'local', '46002'),
             (3, DATE '2023-01-03', 'local', '46001'), (4, DATE '2023-12-28', 'local', '46001'),
             (5, DATE '2024-02-01', 'local', '46001'))
           t(id, fecha_concesion, ambito, administracion)"""
    )
    c.execute(
        """CREATE TABLE contratos AS SELECT * FROM (VALUES
             ('a', '46001', DATE '2022-05-01', 100.0), ('b', '46002', DATE '2023-05-01', 100.0),
             ('c', '46003', DATE '2023-05-01', 100.0))
           t(id, administracion, fecha_ref, importe_adjudicacion_sin_iva)"""
    )
    c.execute(
        """CREATE TABLE entidades AS SELECT * FROM (VALUES ('46001', 'A', '46', 1000),
             ('46002', 'B', '46', 2000), ('46003', 'C', '46', 3000))
           t(codigo_ine, nombre, provincia, poblacion)"""
    )
    # C registra convocatorias (con nombre bilingüe) pero ninguna concesión
    c.execute(
        """CREATE TABLE convocatorias AS SELECT * FROM (VALUES
             (DATE '2023-03-01', 'C/CE', 'AYUNTAMIENTO DE C'),
             (DATE '2023-04-01', 'C/CE', 'AYUNTAMIENTO DE C'))
           t(fecha_recepcion, nivel2, nivel3)"""
    )
    isub.build_omision_bdns(c)
    r = c.execute(
        "SELECT codigo_ine, anios, convocatorias_total FROM omision_bdns ORDER BY 1"
    ).fetchall()
    # 2024 no es un año completo; 46002 contrata en 2023 sin concesiones ese año
    assert r == [("46002", [2023], 0), ("46003", [2023], 2)]


def test_matices_subvenciones(con):
    m = con.execute("SELECT subvencion_id, regla FROM matices_subvenciones ORDER BY ALL").fetchall()
    # las tres concesiones recurrentes de B11111111 no tienen tres convocatorias distintas
    assert {(i, r) for i, r in m if r == "N4b"} == {(1, "N4b"), (2, "N4b"), (3, "N4b")}


def test_lineas_recurrentes_sin_cadenas_transitivas():
    # A (2022) ~ B (2023) ~ C (2024), pero A y C no se parecen: C repite un ejercicio (B),
    # no dos como daría la cadena transitiva.
    conv = isub.pd.DataFrame(
        [
            ("A", "DG", 2022, "alfa beta gamma delta cinco seis"),
            ("B", "DG", 2023, "alfa beta gamma delta siete ocho"),
            ("C", "DG", 2024, "siete ocho gamma delta nueve diez"),
        ],
        columns=["num_convocatoria", "organo", "anio", "titulo"],
    )
    r = isub.lineas_recurrentes(conv)
    assert sorted(r.values.tolist()) == [["B", 1], ["C", 1]]
