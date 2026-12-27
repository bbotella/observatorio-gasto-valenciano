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
           'B12345674' AS adjudicatario_nif_raw, 'B12345674' AS adjudicatario_nif FROM contratos"""
    )
    c.execute(
        """CREATE TABLE modificaciones (contrato_id VARCHAR, importe_modificacion_sin_iva DOUBLE,
           importe_final_sin_iva DOUBLE)"""
    )
    # Precio inicial 100.000: +60.000 (60 %) en "unica"; +5.000 (5 %) en "dos".
    c.execute("INSERT INTO modificaciones VALUES ('unica', 60000, 160000), ('dos', 5000, 105000)")
    c.execute("ALTER TABLE contratos ADD COLUMN fecha_anuncio_licitacion DATE")
    c.execute("UPDATE contratos SET fecha_anuncio_licitacion = fecha_publicacion")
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
        ("negociado_sin_publicidad", {"nsp"}),  # la emergencia ya la cuenta su indicador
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


# --------------------------------------------------------------------------------------
# Reglas de depuración de las revisiones manuales (docs/analisis/revision_*.md)
# --------------------------------------------------------------------------------------
DEFECTO = {
    "feed": "licitaciones", "link": None, "organo_id": "org1", "organo_nombre": "Órgano",
    "ambito": "local", "provincia": "Valencia", "codigo_ine": None, "objeto": "Servicio",
    "tipo_contrato": "Servicios", "procedimiento": "Abierto", "tramitacion_code": "1",
    "presupuesto_sin_iva": 100000.0, "valor_estimado": 100000.0,
    "importe_adjudicacion_sin_iva": 90000.0, "n_ofertas_max": 3, "fecha_publicacion": None,
    "fecha_fin_ofertas": None, "fecha_ref": "2024-05-01", "n_lotes": None,
    "presupuesto_con_iva": 121000.0, "importe_adjudicacion_con_iva": None,
    "n_resultados": None, "max_importe_resultado_sin_iva": None, "oferta_maxima": None,
    "oferta_minima": None, "sistema_contratacion_code": None, "motivo_resultado": None,
    "fecha_anuncio_licitacion": None, "cpv": None, "expediente": None, "updated": None,
    "sujeto_regulacion_armonizada": None, "con_anuncio_previo": None, "estado": None,
    "resultado_desierto": None, "fecha_fin_ofertas_max": None, "cpv_principal": None,
    "tramitacion": None,
}  # fmt: skip
TIPOS = {
    "presupuesto_sin_iva": "DOUBLE", "valor_estimado": "DOUBLE",
    "importe_adjudicacion_sin_iva": "DOUBLE", "n_ofertas_max": "INT",
    "fecha_publicacion": "DATE", "fecha_fin_ofertas": "DATE", "fecha_ref": "DATE",
    "n_lotes": "INT", "presupuesto_con_iva": "DOUBLE", "importe_adjudicacion_con_iva": "DOUBLE",
    "n_resultados": "INT", "max_importe_resultado_sin_iva": "DOUBLE", "oferta_maxima": "DOUBLE",
    "oferta_minima": "DOUBLE", "fecha_anuncio_licitacion": "DATE", "cpv": "VARCHAR[]",
    "updated": "TIMESTAMP", "con_anuncio_previo": "BOOLEAN", "resultado_desierto": "BOOLEAN",
    "fecha_fin_ofertas_max": "DATE",
}  # fmt: skip


def construir(filas, adjudicatarios=None, modificaciones=(), antes=()):
    """Almacén mínimo con los contratos ``filas`` (dicts sobre ``DEFECTO``); ``antes``:
    sentencias SQL que se ejecutan antes de calcular los indicadores."""
    c = duckdb.connect()
    cols = ", ".join(f"{k} {TIPOS.get(k, 'VARCHAR')}" for k in ["id", *DEFECTO])
    c.execute(f"CREATE TABLE contratos ({cols})")
    for f in filas:
        r = {**DEFECTO, **f}
        c.execute(
            f"INSERT INTO contratos VALUES ({', '.join('?' * (len(DEFECTO) + 1))})",
            [r["id"], *(r[k] for k in DEFECTO)],
        )
    adj = adjudicatarios or {f["id"]: ["B00000000"] for f in filas}
    c.execute(
        """CREATE TABLE adjudicaciones (contrato_id VARCHAR, adjudicatario_nombre VARCHAR,
           adjudicatario_nif_raw VARCHAR, adjudicatario_nif VARCHAR)"""
    )
    for cid, nifs in adj.items():
        for n in nifs:
            c.execute("INSERT INTO adjudicaciones VALUES (?, 'X', ?, ?)", [cid, n, n])
    c.execute(
        """CREATE TABLE modificaciones (contrato_id VARCHAR, importe_modificacion_sin_iva DOUBLE,
           importe_final_sin_iva DOUBLE, es_prorroga BOOLEAN, es_revision_precios BOOLEAN)"""
    )
    for m in modificaciones:
        c.execute("INSERT INTO modificaciones VALUES (?, ?, ?, ?, ?)", list(m))
    for sql in antes:
        c.execute(sql)
    ic.build(c)
    return c


def test_oferta_unica_sin_basados_ni_prorrogas_y_sda_aparte():
    base = {"n_ofertas_max": 1}
    c = construir(
        [
            {"id": "real", **base},
            {"id": "basado", "sistema_contratacion_code": "3", **base},
            {"id": "am_texto", "objeto": "Contrato basado en el acuerdo marco 3/2023", **base},
            {"id": "sda", "sistema_contratacion_code": "4", "procedimiento": "Restringido", **base},
            {"id": "prorroga", "objeto": "Prórroga del contrato de limpieza", **base},
            {"id": "farmaco", "cpv": ["33600000"], **base},
            {"id": "bar", "objeto": "Explotación del bar de la piscina", **base},
        ]
    )
    assert flagged(c, "oferta_unica") == {"real"}
    assert flagged(c, "oferta_unica_sda") == {"sda"}


def test_negociado_sin_excepciones_legales():
    nsp = {"procedimiento": "Negociado sin publicidad", "n_ofertas_max": 1}
    c = construir(
        [
            {"id": "sin_causa", "objeto": "Pavimento de la pista de atletismo", **nsp},
            {"id": "concierto", "objeto": "Actuación musical de la orquesta", **nsp},
            {"id": "licencia", "objeto": "Mantenimiento de licencias del programa", **nsp},
            {
                "id": "exclusiva",
                "objeto": "Repuestos",
                "motivo_resultado": "Proveedor exclusivo",
                **nsp,
            },
            # Tras una licitación desierta del mismo órgano con objeto parecido
            {
                "id": "previa",
                "objeto": "Servicio de limpieza de los edificios municipales",
                "procedimiento": "Abierto",
                "fecha_publicacion": "2024-01-10",
                "fecha_ref": "2024-01-10",
                "importe_adjudicacion_sin_iva": None,
                "resultado_desierto": True,
            },
            {
                "id": "tras_desierta",
                "objeto": "Servicio de limpieza de edificios municipales",
                **nsp,
            },
        ]
    )
    assert flagged(c, "negociado_sin_publicidad") == {"sin_causa"}


def test_emergencia_covid_dana_impropia_y_tardia():
    em = {"procedimiento": "Negociado sin publicidad", "tramitacion_code": "3"}
    c = construir(
        [
            {"id": "covid", "objeto": "Mascarillas FFP2", "fecha_ref": "2020-11-01", **em},
            {"id": "alarma", "objeto": "Material", "fecha_ref": "2020-04-01", **em},
            {"id": "dana", "objeto": "Limpieza tras la DANA", "fecha_ref": "2024-12-01", **em},
            {"id": "tardia", "objeto": "Reparación DANA", "fecha_ref": "2026-01-15", **em},
            {
                "id": "impropia",
                "objeto": "Limpieza de edificios",
                "motivo_resultado": "Servicio esencial, en trámite la adjudicación del nuevo",
                "fecha_ref": "2020-04-15",
                **em,
            },
            {"id": "otra", "objeto": "Derrumbe del muro", "fecha_ref": "2023-02-01", **em},
            {
                "id": "menor_sin_motivo",
                "feed": "menores",
                "objeto": "Tóner",
                "fecha_ref": "2023-02-01",
                **em,
            },
        ]
    )
    assert flagged(c, "emergencia") == {"tardia", "impropia", "otra"}
    assert flagged(c, "emergencia_impropia") == {"impropia"}
    assert flagged(c, "emergencia_dana_tardia") == {"tardia"}


def test_dana_tardia_sin_municipio_ni_otra_dana():
    em = {"procedimiento": "Negociado sin publicidad", "tramitacion_code": "3",
          "fecha_ref": "2026-01-15", "codigo_ine": "46017"}  # fmt: skip
    c = construir(
        [
            {"id": "texto", "objeto": "Reparación de daños de la DANA", **em},
            # solo el municipio está en la lista de afectados: sin relación con la DANA
            {"id": "municipio", "objeto": "Vinilado de puertas", **em},
            # otra DANA posterior: los días no cuentan desde el 29-10-2024
            {"id": "adam", "objeto": "Limpieza tras la DANA Adam", **em},
        ],
        antes=["CREATE TABLE municipios_dana AS SELECT '46017' AS codigo_ine"],
    )
    assert flagged(c, "emergencia_dana_tardia") == {"texto"}


def test_plazo_corto_minimos_legales_y_primer_anuncio():
    def p(i, pub, fin, **kw):
        return {
            "id": i,
            "fecha_anuncio_licitacion": pub,
            "fecha_publicacion": pub,
            "fecha_fin_ofertas": fin,
            **kw,
        }

    simpl = {"procedimiento": "Abierto simplificado", "valor_estimado": 30000.0}
    c = construir(
        [
            # abierto de obras: 26 días
            p("obras20", "2024-02-01", "2024-02-21", tipo_contrato="Obras"),
            # abierto de servicios: 15 días
            p("serv20", "2024-02-01", "2024-02-21"),
            # sumario de suministros: 5 días hábiles (jue 1 → jue 8: 5 hábiles)
            p("sum_sumin", "2024-02-01", "2024-02-08", tipo_contrato="Suministros", **simpl),
            # sumario de servicios: 10 días hábiles; 7 naturales son 5 hábiles
            p("sum_serv", "2024-02-01", "2024-02-08", **simpl),
            # 14 días frente a 15
            p("un_dia", "2024-02-01", "2024-02-15"),
            # armonizado: 30 días desde el envío al DOUE (25 desde la publicación en PLACSP)
            p(
                "sara",
                "2024-02-01",
                "2024-02-21",
                sujeto_regulacion_armonizada="true",
                valor_estimado=300000.0,
            ),
            p(
                "sara28",
                "2024-02-01",
                "2024-02-29",
                sujeto_regulacion_armonizada="true",
                valor_estimado=300000.0,
            ),
            # marca de armonizado con valor estimado bajo cualquier umbral: mínimo de 15 días
            p("sara_bajo", "2024-02-01", "2024-02-21", sujeto_regulacion_armonizada="true"),
            # la última versión adelanta el fin de ofertas del anuncio: cuenta el más tardío
            p("fin_cambiado", "2024-02-01", "2024-02-10", fecha_fin_ofertas_max="2024-02-20"),
            # sin anuncio de licitación: la fecha no es fiable
            p("sin_cn", None, "2024-02-08", fecha_publicacion="2024-02-01"),
            # basado en acuerdo marco: el plazo lo fija el órgano
            p("basado", "2024-02-01", "2024-02-05", sistema_contratacion_code="3"),
            # préstamo: fuera de la LCSP
            p("prestamo", "2024-02-01", "2024-02-05", objeto="Concertación de préstamo"),
        ]
    )
    assert flagged(c, "plazo_corto") == {"obras20", "sum_serv", "sara"}
    assert flagged(c, "plazo_corto_un_dia") == {"un_dia"}


def test_menores_umbral_legal_da54_y_emergencias():
    m = {"feed": "menores", "procedimiento": "Contrato menor", "fecha_ref": "2024-05-01"}
    hosp = {"organo_nombre": "Departamento de Salud de Alcoy", "objeto": "Reactivos"}
    c = construir(
        [
            {"id": "supera", "importe_adjudicacion_sin_iva": 16000.0, **m},
            {"id": "da54", "importe_adjudicacion_sin_iva": 16000.0, **hosp, **m},
            {"id": "da54_cerca", "importe_adjudicacion_sin_iva": 48000.0, **hosp, **m},
            {
                "id": "da54_limpieza",
                "importe_adjudicacion_sin_iva": 16000.0,
                "organo_nombre": "Departamento de Salud de Alcoy",
                "objeto": "Limpieza",
                **m,
            },
            {
                "id": "emerg",
                "importe_adjudicacion_sin_iva": 160000.0,
                "objeto": "Obras de emergencia",
                **m,
            },
            {"id": "magnitud", "importe_adjudicacion_sin_iva": 1.6e6, **m},
            {"id": "igual", "importe_adjudicacion_sin_iva": 15000.0, **m},
            {
                "id": "trlcsp",
                "importe_adjudicacion_sin_iva": 17000.0,
                **{**m, "fecha_ref": "2018-01-10"},
            },
        ],
        adjudicatarios={},
    )
    assert flagged(c, "menor_supera_umbral") == {"supera", "da54_limpieza"}
    assert flagged(c, "menor_igual_umbral") == {"igual"}
    assert flagged(c, "menor_cerca_umbral") == {"da54_cerca", "trlcsp"}


def test_fraccionamiento_una_fila_por_contrato_y_concentrado():
    m = {"feed": "menores", "procedimiento": "Contrato menor"}
    c = construir(
        [
            # Mismo proyecto en dos semanas: concentrado
            {
                "id": "a1",
                "objeto": "Dirección de obra del centro cívico",
                "fecha_ref": "2024-03-01",
                "importe_adjudicacion_sin_iva": 8000.0,
                **m,
            },
            {
                "id": "a2",
                "objeto": "Coordinación de seguridad del centro cívico",
                "fecha_ref": "2024-03-10",
                "importe_adjudicacion_sin_iva": 8000.0,
                **m,
            },
            # Compras distintas a lo largo del año: solo fraccionamiento
            {
                "id": "b1",
                "objeto": "Tóner",
                "fecha_ref": "2024-01-01",
                "importe_adjudicacion_sin_iva": 8000.0,
                **m,
            },
            {
                "id": "b2",
                "objeto": "Mobiliario de oficina",
                "fecha_ref": "2024-09-01",
                "importe_adjudicacion_sin_iva": 8000.0,
                **m,
            },
        ],  # fmt: skip
        # UTE de dos empresas: dos ventanas, pero una sola alerta por contrato
        adjudicatarios={"a1": ["B1", "B9"], "a2": ["B1", "B9"], "b1": ["B2"], "b2": ["B2"]},
    )
    filas = c.execute(
        "SELECT count(*) FROM alertas_contratos WHERE indicador = 'fraccionamiento'"
    ).fetchone()[0]
    assert filas == 2
    assert flagged(c, "fraccionamiento") == {"a2", "b2"}  # el que completa el umbral
    assert flagged(c, "fraccionamiento_concentrado") == {"a2"}


def test_modificacion_sin_prorrogas_sobre_adjudicado():
    c = construir(
        [{"id": "mod"}, {"id": "pro"}],
        modificaciones=[
            ("mod", 50000.0, 140000.0, False, False),  # 55,6 % de 90.000
            ("pro", 90000.0, 180000.0, True, False),  # prórroga: no cuenta
            ("pro", 10000.0, 190000.0, False, False),
        ],
    )
    assert flagged(c, "modificacion_excesiva") == {"mod"}


def test_oferta_sin_baja_precio_fijado_y_patrones():
    o = {"importe_adjudicacion_sin_iva": 100000.0, "n_ofertas_max": 3}
    c = construir(
        [
            {"id": "fijado", "oferta_minima": 100000.0, "oferta_maxima": 100000.0, **o},
            {"id": "encima", "oferta_minima": 100000.0, "oferta_maxima": 112000.0, **o},
            {"id": "mas_bajas", "oferta_minima": 80000.0, "oferta_maxima": 100000.0, **o},
            {"id": "mejoras", "motivo_resultado": "Mejoras ofertadas", **o},
            {"id": "sin_datos", **o},
            {"id": "unica", "motivo_resultado": "Única oferta admitida", **o},
        ]
    )
    assert flagged(c, "oferta_sin_baja") == {"encima", "sin_datos", "unica"}
    assert flagged(c, "oferta_sin_baja_ofertas_encima") == {"encima"}
    assert flagged(c, "oferta_sin_baja_unica_admitida") == {"unica"}


def test_tasa_de_oferta_unica_sin_basados():
    c = construir(
        [
            {"id": "u", "n_ofertas_max": 1},
            {"id": "b", "n_ofertas_max": 1, "sistema_contratacion_code": "3"},
            {"id": "d", "n_ofertas_max": 2},
        ]
    )
    assert c.execute("SELECT n_competitivos, n_oferta_unica FROM alertas_organos").fetchone() == (
        2,
        1,
    )


def test_calidad_datos_errores_de_magnitud_y_fechas():
    c = construir(
        [
            {"id": "menor_x10", "feed": "menores", "importe_adjudicacion_sin_iva": 200000.0},
            {"id": "x10", "importe_adjudicacion_sin_iva": 1_000_000.0},
            {"id": "fechas", "fecha_publicacion": "2024-03-10", "fecha_fin_ofertas": "2024-03-01",
             "fecha_anuncio_licitacion": "2024-03-10"},
            {"id": "normal"},
        ]
    )  # fmt: skip
    tipos = {r for r in c.execute("SELECT contrato_id, tipo FROM calidad_datos").fetchall()}
    assert {t[0] for t in tipos} == {"menor_x10", "x10", "fechas"}
    assert ("fechas", "Fin de ofertas antes del anuncio") in tipos


def test_matices_reglas_opcionales():
    c = duckdb.connect()
    c.execute(
        """CREATE TEMP TABLE _cx AS SELECT * FROM (VALUES
           ('em', 'Servicio', NULL, 'Abierto', 4, NULL, '3', FALSE, 'Servicios', 'licitaciones',
            90000.0, 90000.0, 90000.0),
           ('nsp', 'Prórroga del contrato de limpieza', 'exclusividad técnica',
            'Negociado sin publicidad', 1, 10.0, '1', FALSE, 'Servicios', 'licitaciones',
            9000.0, 9000.0, 9000.0),
           ('pc', 'Servicio', NULL, 'Abierto', 2, NULL, '1', FALSE, 'Servicios', 'licitaciones',
            12000.0, 12000.0, 12000.0),
           ('er', 'Material', NULL, 'Contrato menor', 3, NULL, '1', FALSE, 'Suministros',
            'menores', 14000.0, 14000.0, 14000.0))
           AS t(id, objeto, motivo_resultado, procedimiento, n_ofertas_max, oferta_minima,
                tramitacion_code, dana, tipo_contrato, feed, importe_ref, valor_estimado,
                presupuesto_sin_iva)"""
    )
    c.execute(
        """CREATE TABLE alertas_contratos AS SELECT * FROM (VALUES
           ('em', 'emergencia'), ('nsp', 'negociado_sin_publicidad'), ('pc', 'plazo_corto'),
           ('er', 'empresa_reciente'), ('er', 'empresa_reciente_sin_concurrencia'))
           AS t(contrato_id, indicador)"""
    )
    c.execute(
        """CREATE TABLE indicadores_def AS SELECT * FROM (VALUES
           ('emergencia', 0.2), ('negociado_sin_publicidad', 0.25), ('plazo_corto', 0.8),
           ('empresa_reciente', 0.0), ('empresa_reciente_sin_concurrencia', 0.6))
           AS t(indicador, peso)"""
    )
    c.execute("CREATE TABLE modificaciones (contrato_id VARCHAR, nota VARCHAR)")
    ic.build_matices(c)
    reglas = set(c.execute("SELECT contrato_id, regla FROM matices_contratos").fetchall())
    assert reglas == {
        ("em", "EM4"),
        ("nsp", "NSP7"),
        ("nsp", "NSP8"),
        ("nsp", "NSP9"),  # importe de menor: matiz, no exclusión
        ("pc", "P9"),
        ("er", "E6"),  # menor con tres ofertas
        ("er", "INF"),  # empresa_reciente pesa 0: informativa
    }


# --------------------------------------------------------------------------------------
# Reglas adicionales de la reevaluación (docs/analisis/reevaluacion_contratos.md)
# --------------------------------------------------------------------------------------
def test_reglas_reevaluacion_procedimientos():
    nsp = {"procedimiento": "Negociado sin publicidad", "n_ofertas_max": 1}
    em = {"procedimiento": "Negociado sin publicidad", "tramitacion_code": "3"}
    c = construir(
        [
            {"id": "nsp", "objeto": "Pavimento", **nsp},
            {"id": "nsp_artistico", "objeto": "Servicios artísticos de las fiestas", **nsp},
            {"id": "nsp_cpv", "objeto": "Gala", "cpv_principal": "92310000", **nsp},
            {"id": "nsp_motivo", "objeto": "Taxi", "motivo_resultado": "Resolución de prórroga",
             **nsp},
            # EM5: DANA de un órgano estatal sin la palabra
            {"id": "em_estatal", "ambito": "estatal_en_cv", "objeto": "Reparación de daños en la "
             "N-332", "fecha_ref": "2024-12-10", **em},
            # Emergencia real con «servicio esencial»: avería, no uso impropio
            {"id": "averia", "objeto": "Reparación de la impulsión de agua",
             "motivo_resultado": "Servicio esencial", "fecha_ref": "2023-02-01", **em},
            # DANA tardía con licitación abierta y 10 ofertas: no es una emergencia (EM4)
            {"id": "dana_abierto", "objeto": "Reconstrucción tras la DANA",
             "fecha_ref": "2026-01-15", "tramitacion_code": "3", "procedimiento": "Abierto",
             "n_ofertas_max": 10},
        ]
    )  # fmt: skip
    assert flagged(c, "negociado_sin_publicidad") == {"nsp"}
    assert "em_estatal" not in flagged(c, "emergencia")
    assert flagged(c, "emergencia_impropia") == set()
    assert flagged(c, "emergencia_dana_tardia") == set()


def test_reglas_reevaluacion_plazos_y_menores():
    def p(i, **kw):
        f = {"fecha_anuncio_licitacion": "2024-02-01", "fecha_publicacion": "2024-02-01"}
        return {"id": i, "fecha_fin_ofertas": "2024-02-10", **f, **kw}

    m = {"feed": "menores", "procedimiento": "Contrato menor", "fecha_ref": "2024-05-01"}
    c = construir(
        [
            p("plazo"),
            p("correos", organo_nombre="Sociedad Estatal Correos y Telégrafos"),
            {"id": "supera", "importe_adjudicacion_sin_iva": 16000.0, **m},
            {"id": "x10", "importe_adjudicacion_sin_iva": 16000.0, "presupuesto_sin_iva": 1600.0,
             **m},
            {"id": "varios", "importe_adjudicacion_sin_iva": 33000.0, "n_resultados": 3,
             "presupuesto_sin_iva": 12000.0, **m},
            {"id": "prorroga", "objeto": "Prórroga del mantenimiento",
             "importe_adjudicacion_sin_iva": 16000.0, **m},
        ],
        adjudicatarios={},
    )  # fmt: skip
    assert flagged(c, "plazo_corto") == {"plazo"}
    assert flagged(c, "menor_supera_umbral") == {"supera"}


def test_reglas_reevaluacion_fraccionamiento_y_ejecucion():
    m = {
        "feed": "menores",
        "procedimiento": "Contrato menor",
        "importe_adjudicacion_sin_iva": 9000.0,
    }
    o = {"importe_adjudicacion_sin_iva": 100000.0, "n_ofertas_max": 3, "oferta_minima": 100000.0}
    c = construir(
        [
            {"id": "v1", "objeto": "Billetes de avión", "fecha_ref": "2024-01-10", **m},
            {"id": "v2", "objeto": "Billetes de tren", "fecha_ref": "2024-02-10", **m},
            {"id": "mod50", "importe_adjudicacion_sin_iva": 872727.27,
             "presupuesto_sin_iva": 900000.0, "presupuesto_con_iva": 1089000.0},
            {"id": "mod_red", "importe_adjudicacion_sin_iva": 100000.0},
            {"id": "encima", "oferta_maxima": 112000.0, **o},
            {"id": "encima_em", "oferta_maxima": 112000.0, "tramitacion_code": "3", **o},
            {"id": "unidades", "oferta_maxima": 8_700_000.0, **o},
            {"id": "unica_unit", "objeto": "Suministro de combustible", "oferta_minima": None,
             "importe_adjudicacion_sin_iva": 100000.0, "n_ofertas_max": 3,
             "motivo_resultado": "Única oferta admitida"},
            {"id": "sobre", "importe_adjudicacion_sin_iva": 130000.0},
            {"id": "sobre_am", "importe_adjudicacion_sin_iva": 130000.0,
             "sistema_contratacion_code": "4"},
            {"id": "sobre_bar", "objeto": "Servicio de cafetería del centro",
             "importe_adjudicacion_sin_iva": 130000.0},
        ],
        adjudicatarios={"v1": ["B1"], "v2": ["B1"]},
        modificaciones=[
            ("mod50", 436363.64, 1309090.91, False, False),  # 50,0000006 %
            ("mod_red", 60000.0, 40000.0, False, False),  # final menor que la modificación
        ],
    )  # fmt: skip
    assert flagged(c, "fraccionamiento") == set()
    assert flagged(c, "modificacion_excesiva") == set()
    assert flagged(c, "oferta_sin_baja_ofertas_encima") == {"encima"}
    assert "unidades" not in flagged(c, "oferta_sin_baja")
    assert flagged(c, "oferta_sin_baja_unica_admitida") == set()
    assert flagged(c, "adjudicacion_sobre_presupuesto") == {"sobre"}


def test_vinculadas_puntuan_y_peso_cero_informativo():
    c = construir(
        [
            {"id": "v", "feed": "menores", "importe_adjudicacion_sin_iva": 9000.0},
            {"id": "sinbaja", "importe_adjudicacion_sin_iva": 100000.0, "n_ofertas_max": 3},
        ],
        antes=[
            """CREATE TABLE fraccionamiento_vinculadas AS SELECT 'placsp' AS fuente,
                 'v' AS contrato_id, 20000.0 AS acumulado_grupo, 15000.0 AS umbral"""
        ],
    )
    p = dict(c.execute("SELECT contrato_id, puntuacion FROM riesgo_contratos").fetchall())
    assert p["v"] == pytest.approx(0.55)
    # oferta sin baja: peso 0 (revisión de pesos), alerta informativa con matiz
    assert flagged(c, "oferta_sin_baja") == {"sinbaja"}
    assert p["sinbaja"] == pytest.approx(0.0)
    assert (
        c.execute(
            "SELECT matiz FROM matices_contratos WHERE contrato_id = 'sinbaja' AND regla = 'INF'"
        )
        .fetchall()[0][0]
        .startswith("Varias ofertas, sin rebaja: indicador informativo")
    )
    # analysis.redes recalcula la tabla: las alertas y la puntuación se actualizan
    c.execute("UPDATE fraccionamiento_vinculadas SET contrato_id = 'sinbaja'")
    ic.actualizar_vinculadas(c)
    p = dict(c.execute("SELECT contrato_id, puntuacion FROM riesgo_contratos").fetchall())
    assert p["v"] == 0 and p["sinbaja"] == pytest.approx(0.55)


def test_menor_cerca_umbral_aislado_c4():
    import pandas as pd

    filas = pd.DataFrame(
        {
            "id": ["a", "b", "c", "d", "e"],
            "org": ["o"] * 5,
            "nif": ["X", "X", "Y", "Z", "W"],
            "tipo": ["Servicios"] * 5,
            "f": pd.to_datetime(
                ["2024-01-10", "2024-09-01", "2024-03-01", "2024-03-05", "2024-03-07"]
            ),
            # a: acompañado (X suma el umbral con b, aunque b sea posterior)
            # c: aislado; d: tramo temporal; e: objeto parecido a c... pero solos no suman
            "objeto": ["limpieza", "pintura", "catering fiestas patronales",
                       "servicio de vigilancia durante 3 meses", "catering fiestas mayores"],
            "importe": [14000.0, 6000.0, 14000.0, 14500.0, 1200.0],
            "umbral": [15000.0] * 5,
        }
    )  # fmt: skip
    assert ic.aislados(filas, {"a", "c", "d"}) == set()  # c + e (parecido) suman el umbral
    filas.loc[filas["id"] == "e", "objeto"] = "reparación de aceras"
    assert ic.aislados(filas, {"a", "c", "d"}) == {"c"}


def test_menor_aislado_con_reparto_c4b():
    import pandas as pd

    filas = pd.DataFrame(
        {
            "id": ["a", "b", "c", "d", "e"],
            "org": ["o1", "o2", "o3", "o1", "o1"],
            "adm": ["A"] * 4 + ["B"],
            "nif": ["X", "Y", "Z", "W", "V"],
            "tipo": ["Servicios"] * 5,
            "f": pd.to_datetime(
                ["2024-01-10", "2024-03-01", "2024-06-01", "2023-01-01", "2024-02-01"]
            ),
            # b y c: plurales y otro órgano de la misma administración (sí cuentan);
            # d: fuera de ±12 meses; e: otra administración
            "objeto": ["Mantenimiento de jardín del colegio", "Mantenimiento de jardines",
                       "Mantenimiento jardines colegios", "Mantenimiento de jardín",
                       "Mantenimiento de jardín"],
            "importe": [14500.0, 8000.0, 7000.0, 14000.0, 14000.0],
            "umbral": [15000.0] * 5,
        }
    )  # fmt: skip
    assert ic.reparto(filas, {"a"}) == {"a"}
    filas.loc[filas["id"] == "c", "importe"] = 1000.0  # 8.000 + 1.000 < 14.500
    assert ic.reparto(filas, {"a"}) == set()


def test_familia_de_menores_con_tope():
    """Cerca del umbral acompañado + fraccionamiento: la familia no suma más de 0,85."""
    c = duckdb.connect()
    c.execute(
        """CREATE TABLE contratos AS SELECT * FROM (VALUES
             ('x', 'menores', 'o', 'O', 'local', NULL, NULL, 'obj', 'Servicios', 'Menor',
              14000.0, DATE '2024-01-01', NULL, NULL, NULL)) t(id, feed, organo_id,
             organo_nombre, ambito, provincia, codigo_ine, objeto, tipo_contrato, procedimiento,
             importe_adjudicacion_sin_iva, fecha_ref, link, sistema_contratacion_code,
             n_ofertas_max)"""
    )
    c.execute("""CREATE TABLE adjudicaciones (contrato_id VARCHAR, adjudicatario_nif VARCHAR,
        adjudicatario_nombre VARCHAR)""")
    c.execute("CREATE TABLE indicadores_def (indicador VARCHAR, peso DOUBLE)")
    c.execute(
        """INSERT INTO indicadores_def VALUES ('menor_cerca_umbral', 0.4),
           ('menor_cerca_umbral_acompanado', 0.35), ('fraccionamiento', 0.55),
           ('fraccionamiento_concentrado', 0.0), ('oferta_unica', 1.0)"""
    )
    c.execute(
        """CREATE TABLE alertas_contratos AS SELECT 'x' AS contrato_id, i AS indicador
           FROM (VALUES ('menor_cerca_umbral'), ('menor_cerca_umbral_acompanado'),
                        ('fraccionamiento'), ('oferta_unica')) t(i)"""
    )
    ic.build_puntuacion(c)
    assert c.execute("SELECT puntuacion FROM riesgo_contratos").fetchone()[0] == pytest.approx(
        ic.TOPE_FAMILIA_MENORES + 1.0
    )


def test_ventana_y_filtros_anuales_en_el_cambio_de_periodo():
    """Un expediente se cuenta una vez en cada selección y el año no cambia el periodo."""
    c = construir(
        [
            {"id": "antes", "fecha_ref": "2018-12-31"},
            {"id": "inicio", "fecha_ref": "2019-01-01"},
            {"id": "junio", "fecha_ref": "2023-06-30"},
            {"id": "julio", "fecha_ref": "2023-07-01"},
            {"id": "actual", "fecha_ref": "2032-01-01"},
            {"id": "manana", "fecha_ref": "2032-01-02"},
        ],
        antes=["CREATE TEMP MACRO current_date() AS DATE '2032-01-01'"],
    )
    from analysis.export_site import _cobertura_contratos

    filas = _cobertura_contratos(c)
    assert sum(d["n"] for d in filas) == 4
    assert {d["anio"] for d in filas} == {2019, 2023, 2032}
    assert max(d["hasta"] for d in filas) == "2032-01-01"
    por_periodo = dict(
        c.execute("""
            SELECT periodo,n_contratos FROM alertas_organos_filtros WHERE anio=2023
        """).fetchall()
    )
    assert por_periodo == {"todos": 2, "linea_base": 1, "estudio": 1}


def test_cuotas_recalculadas_con_lotes_y_cobertura_del_importe():
    c = construir(
        [
            {"id": "unico", "importe_adjudicacion_sin_iva": 100.0},
            {"id": "lotes", "importe_adjudicacion_sin_iva": 100.0},
            {"id": "sin_desglosar", "importe_adjudicacion_sin_iva": 300.0},
        ],
        adjudicatarios={
            "unico": ["A12345678"],
            "lotes": ["A12345678", "B12345678"],
            "sin_desglosar": ["A12345678", "B12345678"],
        },
        antes=[
            "ALTER TABLE contratos ADD COLUMN estado_code VARCHAR DEFAULT 'ADJ'",
            "ALTER TABLE contratos ADD COLUMN n_adjudicatarios INT",
            """CREATE TABLE resultados AS SELECT * FROM (VALUES
               ('lotes', 'A12345678', 20, true), ('lotes','B12345678',80,true)
               ) t(contrato_id,adjudicatario_nif,importe_sin_iva,adjudicatario_unico)""",
        ],
    )
    assert c.execute("""
        SELECT cuota_mayor,hhi,cobertura_importe FROM alertas_organos_filtros
        WHERE anio=2024 AND periodo='todos'
    """).fetchone() == pytest.approx((0.6, 0.52, 0.4))
