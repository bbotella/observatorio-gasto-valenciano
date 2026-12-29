"""Correcciones del almacén sobre PLACSP y BDNS (revisiones manuales de indicadores)."""

import gzip
import json

import duckdb

from ingest.placsp import latest_versions
from warehouse.build import (
    _CONTRATOS_SQL,
    _MODIFICACIONES_CORRECCIONES_SQL,
    _MODIFICACIONES_SQL,
    _ORGANO_SQL,
    _SUBVENCIONES_MARCAS_SQL,
    _SUBVENCIONES_PODER_ADJUDICADOR_SQL,
    RE_ORGANO_LOCAL,
    _entes_locales,
    _nombre_clave,
    crear_macros,
    ejecutar_script,
)


def _org(nombre, id_plataforma=None, dir3=None, nif=None, jerarquia=None, cp="46001"):
    return {
        "nombre": nombre,
        "id_plataforma": id_plataforma,
        "dir3": dir3,
        "nif": nif,
        "jerarquia": jerarquia or [],
        "codigo_postal": cp,
        "municipio": None,
    }


def _res(lote, importe, nif, nombre="X", code="8", oferta_min=None, motivo=None):
    return {
        "lote": lote,
        "resultado_code": code,
        "importe_sin_iva": importe,
        "importe_con_iva": importe * 1.21,
        "oferta_minima": oferta_min,
        "oferta_maxima": None,
        "motivo": motivo,
        "adjudicatarios": [{"nombre": nombre, "nif": nif, "nif_norm": nif}],
        "contrato_id": f"N{lote}",
        "fecha_formalizacion": None,
        "fecha_inicio_contrato": None,
    }


def _entrada(id_, updated, organo, resultados=(), avisos=(), cv_motivo="jerarquia", **kw):
    base = {
        "id": id_,
        "link": None,
        "updated": updated,
        "expediente": id_,
        "estado_code": "ADJ",
        "estado": "Adjudicada",
        "organo": organo,
        "objeto": "objeto",
        "tipo_contrato_code": "2",
        "tipo_contrato": "Servicios",
        "subtipo_code": None,
        "procedimiento_code": "1",
        "procedimiento": "Abierto",
        "tramitacion_code": "1",
        "tramitacion": "Ordinaria",
        "sistema_contratacion_code": "0",
        "sujeto_regulacion_armonizada": "false",
        "cpv": ["79000000"],
        "presupuesto_sin_iva": 1000.0,
        "presupuesto_con_iva": 1210.0,
        "valor_estimado": 1000.0,
        "duracion": "2",
        "duracion_unidad": "ANN",
        "importe_adjudicacion_sin_iva": sum(r["importe_sin_iva"] for r in resultados) or None,
        "n_ofertas_min": 1,
        "n_ofertas_max": 1,
        "fecha_publicacion": "2024-03-10",
        "fecha_fin_ofertas": "2024-03-30",
        "fecha_adjudicacion": "2024-05-01",
        "fecha_formalizacion": None,
        "adjudicatarios": [a for r in resultados for a in r["adjudicatarios"]],
        "lotes": [{"id": "1", "objeto": "x"}],
        "resultados": list(resultados),
        "modificaciones": [
            {
                "id": "1",
                "nota": "x",
                "importe_modificacion_sin_iva": 1.0,
                "duracion_modificacion": None,
                "importe_final_sin_iva": 2.0,
                "contrato_id": None,
                "duracion_final": None,
                "duracion_unidad": None,
            }
        ],
        "avisos": list(avisos),
        "cv_motivo": cv_motivo,
    }
    base.update(kw)
    return base


def _construye(tmp_path, entradas, menores=()):
    files = []
    for feed, filas in (("licitaciones", entradas), ("menores", menores)):
        if not filas:
            continue
        d = tmp_path / feed
        d.mkdir()
        with gzip.open(d / "202401.jsonl.gz", "wt", encoding="utf-8") as f:
            for e in filas:
                f.write(json.dumps(e) + "\n")
        files.append(str(d / "202401.jsonl.gz"))
    con = duckdb.connect()
    crear_macros(con)
    con.execute(
        """CREATE TABLE entidades AS SELECT * FROM (VALUES
             ('P4601700J', '46017', 'Alzira', 'Ayuntamiento de Alzira'))
           t(nif, codigo_ine, nombre, nombre_dir3)"""
    )
    _nombre_clave(con)
    _entes_locales(con)
    ejecutar_script(con, _CONTRATOS_SQL.format(files=files, re_local=RE_ORGANO_LOCAL))
    ejecutar_script(con, _ORGANO_SQL)
    ejecutar_script(con, _MODIFICACIONES_SQL)
    ejecutar_script(con, _MODIFICACIONES_CORRECCIONES_SQL)
    return con


def test_version_unica_ante_empates_de_fecha(tmp_path):
    org = _org(
        "Ayuntamiento de Alzira", "111", "L01460174", "P4601700J", ["ENTIDADES LOCALES"]
    )
    instante = "2026-09-14T12:03:56.252+02:00"
    resuelta = _entrada(
        "a",
        instante,
        org,
        [_res("1", 242.36, "B1")],
        avisos=[{"tipo": "DOC_CAN_ADJ", "medio": "Perfil", "fechas": ["2026-09-14"]}],
        estado_code="RES",
        estado="Resuelta",
    )
    pendiente = _entrada(
        "a", instante, org, estado_code="EV", estado="Pendiente", modificaciones=[]
    )
    # Pendiente y resuelta pueden aparecer en cualquier orden a la misma hora.
    # Una anulación simultánea o una actualización posterior sí las sustituyen.
    entradas = [
        resuelta,
        pendiente,
        dict(pendiente, id="b", updated="2026-09-14T10:03:56.252Z"),
        dict(resuelta, id="b"),
        dict(pendiente, id="c", estado_code="ANUL"),
        dict(resuelta, id="c"),
        dict(pendiente, id="d", updated="2026-09-14T10:03:56.253Z"),
        dict(resuelta, id="d"),
        dict(resuelta, id="e", objeto="primera"),
        dict(resuelta, id="e", objeto="segunda"),
    ]
    con = _construye(tmp_path, entradas)
    estados = {"a": "RES", "b": "RES", "c": "ANUL", "d": "EV", "e": "RES"}
    versiones = latest_versions(entradas)
    assert {k: v["estado_code"] for k, v in versiones.items()} == estados
    assert dict(con.sql("SELECT id, estado_code FROM contratos").fetchall()) == estados
    assert versiones["e"]["objeto"] == "segunda"
    assert con.sql("SELECT objeto FROM contratos WHERE id='e'").fetchall() == [("segunda",)]
    ids = ["a", "b", "e"]
    for tabla in ("adjudicaciones", "resultados", "modificaciones"):
        assert con.sql(f"SELECT contrato_id FROM {tabla} ORDER BY 1").fetchall() == [
            (i,) for i in ids
        ]
    assert con.sql("""
        SELECT id, importe_adjudicacion_sin_iva, a.adjudicatario_nif, r.adjudicatario_nif
        FROM contratos c JOIN adjudicaciones a ON a.contrato_id=c.id
        JOIN resultados r ON r.contrato_id=c.id ORDER BY id
    """).fetchall() == [(i, 242.36, "B1", "B1") for i in ids]


def test_contratos_organo_ambito_importes_y_fechas(tmp_path):
    alzira = _org(
        "Alcaldía del Ayuntamiento de Alzira",
        "111",
        "L01460174",
        "P4601700J",
        jerarquia=["Ayuntamiento de Alzira", "ENTIDADES LOCALES"],
    )
    entradas = [
        # Órgano con id de plataforma
        _entrada("a", "2024-05-02T00:00:00", alzira, [_res(None, 500.0, "B1")]),
        # El mismo órgano sin id (CODICE antiguo) y con otra grafía: se rellena por DIR3+nombre
        _entrada(
            "b",
            "2020-01-01T00:00:00",
            _org("Alcaldia del Ayuntamiento de Alzira", None, "L01460174", "P4601700J"),
            [_res(None, 100.0, "B1"), _res(None, 100.0, "B1")],  # adjudicado y formalizado
            cv_motivo="cp",
        ),
        # Órgano desconocido sin id: clave sintética, no NULL
        _entrada(
            "c",
            "2020-01-01T00:00:00",
            _org("Concejalía de Fiestas", None, "L0XXX"),
            [_res(None, 300.0, "B2"), _res(None, 200.0, "B3")],
            cv_motivo="cp",
        ),
        # Órgano estatal en la CV
        _entrada(
            "d",
            "2024-01-01T00:00:00",
            _org("Autoridad Portuaria", "222", "EA0001321", "Q4667047G"),
            cv_motivo="cp",
        ),
        # UTE: el resultado de la UTE es la suma de las cuotas de sus empresas
        _entrada(
            "e",
            "2024-01-01T00:00:00",
            alzira,
            [_res(None, 1000.0, "U1"), _res(None, 600.0, "B4"), _res(None, 400.0, "B5")],
        ),
        # Dos versiones: el primer anuncio de licitación está en la primera
        _entrada(
            "f",
            "2024-03-01T00:00:00",
            alzira,
            avisos=[{"tipo": "DOC_CN", "medio": None, "fechas": ["2024-02-01"]}],
        ),
        _entrada(
            "f",
            "2024-04-01T00:00:00",
            alzira,
            [_res(None, 50.0, "B1", oferta_min=40.0, motivo="Mejoras")],
            avisos=[
                {"tipo": "DOC_CN", "medio": None, "fechas": ["2024-03-15"]},
                {"tipo": "DOC_PIN", "medio": None, "fechas": ["2024-01-01"]},
            ],
        ),
    ]
    con = _construye(tmp_path, entradas)
    r = {
        x[0]: x[1:]
        for x in con.execute(
            """SELECT id, organo_id, ambito, importe_adjudicacion_sin_iva, codigo_ine,
                      fecha_anuncio_licitacion::VARCHAR, oferta_minima, motivo_resultado
               FROM contratos"""
        ).fetchall()
    }
    assert r["a"][0] == "111" and r["b"][0] == "111"
    assert r["b"][1] == "local" and r["b"][3] == "46017"  # antes 'estatal_en_cv'
    assert r["b"][2] == 100.0  # resultado repetido: no se suma dos veces
    assert r["c"][0] == "dir3:L0XXX|concejalia de fiestas"
    assert r["c"][1] == "local"  # nombre de órgano local
    assert r["c"][2] == 500.0  # resultados sin lote a adjudicatarios distintos: se suman
    assert r["d"][1] == "estatal_en_cv"
    assert r["e"][2] == 1000.0  # la UTE y sus cuotas no se suman
    assert r["f"][4] == "2024-02-01"  # primer DOC_CN de todas las versiones
    assert r["f"][5] == 40.0 and r["f"][6] == "Mejoras"
    # Duración en meses, resultados con su número de contrato y modificaciones con el suyo
    assert con.execute("SELECT DISTINCT duracion_meses FROM contratos").fetchall() == [(24.0,)]
    assert con.execute(
        "SELECT lote, numero_contrato, importe_sin_iva FROM resultados WHERE contrato_id = 'e'"
        " ORDER BY importe_sin_iva DESC LIMIT 1"
    ).fetchone() == (None, "NNone", 1000.0)
    cols = {c[0] for c in con.execute("DESCRIBE modificaciones").fetchall()}
    assert {"numero_contrato", "duracion_modificacion_meses", "duracion_final_meses"} <= cols
    assert "contrato_id_1" not in cols


def test_adjudicatario_repetido_y_modificaciones_duplicadas():
    con = duckdb.connect()
    con.execute(
        """CREATE TABLE modificaciones AS SELECT * FROM (VALUES
             ('c1', '1', 'Modificación del contrato', NULL, 100.0, 1100.0),
             ('c1', '2', 'Modificación del contrato', NULL, 100.0, 1100.0),
             ('c1', '3', 'PRÓRROGA del contrato', '12', 1000.0, 2100.0),
             ('c1', '4', NULL, '6', 500.0, 2600.0),
             ('c1', '5', 'Revisión de precios (IPC)', NULL, 10.0, 2610.0),
             ('c2', '1', 'Ampliación', NULL, NULL, NULL),
             ('c2', '2', 'Otra nota', NULL, NULL, NULL)
           ) t(contrato_id, id, nota, duracion_modificacion, importe_modificacion_sin_iva,
               importe_final_sin_iva)"""
    )
    ejecutar_script(con, _MODIFICACIONES_SQL)
    filas = con.execute(
        """SELECT contrato_id, id, es_prorroga, es_revision_precios FROM modificaciones
           ORDER BY ALL"""
    ).fetchall()
    assert filas == [
        ("c1", "1", False, False),
        ("c1", "3", True, False),
        ("c1", "4", True, False),  # sin nota de modificación y amplía la duración
        ("c1", "5", False, True),
        ("c2", "1", False, False),
        ("c2", "2", False, False),  # sin importes: distintos por la nota
    ]


def test_marcas_de_subvenciones():
    con = duckdb.connect()
    con.execute(
        """CREATE TABLE convocatorias AS SELECT * FROM (VALUES
             ('1', 'Concesión directa - instrumental', 'Convenio con la falla',
              'Bases de ejecución del presupuesto 2025'),
             ('2', 'Concesión directa - instrumental', 'SUBVENCIÓN NÓMINATIVA', NULL),
             ('3', 'Concesión directa - instrumental', 'Ayuda singular', NULL),
             ('4', 'Concesión directa - instrumental',
              'Subvención de explotación del contrato de servicio público de transporte', NULL),
             ('5', 'Concesión directa - instrumental', 'SUB. NOM. a la cofradía', NULL),
             ('6', 'Concesión directa - instrumental', 'Subvención nomiativa', NULL)
           ) t(num_convocatoria, tipo_convocatoria, descripcion, bases_reguladoras)"""
    )
    con.execute(
        """CREATE TABLE subvenciones AS SELECT * FROM (VALUES
             (1, '1', 'C1', 'G11111111', 'FALLA X', FALSE, TRUE, FALSE, 'SUBVENCIÓN'),
             (2, '2', 'C2', 'G22222222', 'ASOCIACION Y', FALSE, TRUE, FALSE, 'SUBVENCIÓN'),
             (3, '3', 'C3', 'P4601700J', 'AYUNTAMIENTO DE ALZIRA', FALSE, TRUE, FALSE,
              'SUBVENCIÓN'),
             (4, '3', 'C3', 'Q4618001D', 'UNIVERSITAT DE VALÈNCIA', FALSE, TRUE, FALSE,
              'SUBVENCIÓN'),
             (5, '3', 'C3', 'Q4600000A', 'COLEGIO OFICIAL DE MEDICOS', FALSE, TRUE, FALSE,
              'PRÉSTAMO'),
             (6, '4', 'C4', 'U12345678', 'UTE AUTOBUSES', FALSE, TRUE, FALSE, 'SUBVENCIÓN'),
             (7, '5', 'C5', 'G77777777', 'COFRADIA', FALSE, TRUE, FALSE, 'SUBVENCIÓN'),
             (8, '6', 'C6', 'G88888888', 'CLUB', FALSE, TRUE, FALSE, 'SUBVENCIÓN'),
             (9, '3', 'C3', 'G16913162', 'FUNDACIO VALGRAI', FALSE, TRUE, FALSE,
              'SUBVENCIÓN'),
             (10, '3', 'C3', 'G10101010', 'FERIA X', FALSE, TRUE, FALSE, 'SUBVENCIÓN'),
             (11, '3', 'C3', 'A03021961', 'MERCALICANTE SA', FALSE, TRUE, FALSE, 'SUBVENCIÓN')
           ) t(id, num_convocatoria, convocatoria, beneficiario_nif, beneficiario_nombre,
               persona_fisica, concesion_directa, nominativa, instrumento)"""
    )
    # Inventario de entes locales (BDGEL): Mercalicante es una sociedad municipal
    con.execute(
        """CREATE TABLE entes_locales_dependientes AS
           SELECT 'A03021961' AS nif, 'P0301400I' AS entidad_nif"""
    )
    ejecutar_script(con, _SUBVENCIONES_MARCAS_SQL)
    r = {
        x[0]: x[1:]
        for x in con.execute(
            """SELECT id, nominativa, beneficiario_publico, pago_contrato, financiero
               FROM subvenciones"""
        ).fetchall()
    }
    assert r[1][0] and r[2][0] and not r[3][0]  # bases de ejecución; «NÓMINATIVA»
    assert r[3][1] and r[4][1] and not r[5][1]  # el colegio profesional no es público
    assert r[6][2] and not r[1][2]
    assert r[5][3]
    assert r[7][0] and r[8][0]  # «SUB. NOM.» y la errata «nomiativa»
    assert r[9][1]  # ValgrAI: sector público
    assert not r[10][1]
    assert r[11][1]  # sociedad municipal del inventario de Hacienda
    # Regla N2: el beneficiario es órgano de contratación en PLACSP
    con.execute("CREATE TABLE contratos AS SELECT 'G10101010' AS organo_nif")
    ejecutar_script(con, _SUBVENCIONES_PODER_ADJUDICADOR_SQL)
    pub = dict(con.execute("SELECT id, beneficiario_publico FROM subvenciones").fetchall())
    assert pub[10] and not pub[1]


def test_menor_con_ofertas_como_resultados_y_fin_de_ofertas(tmp_path):
    org = _org("Dirección del Centro Penitenciario", "333", "E1", "S1", jerarquia=["INTERIOR"])
    menores = [
        # Tres ofertas pedidas registradas como resultados: no se suman
        _entrada(
            "ofertas",
            "2024-01-01T00:00:00",
            org,
            [_res(None, 10944.0, "B1"), _res(None, 11000.0, "B2"), _res(None, 11206.0, "B3")],
            presupuesto_sin_iva=12397.0,
        ),
        # Dos contratos distintos agrupados en una entrada: se suman
        _entrada(
            "agrupados",
            "2024-01-01T00:00:00",
            org,
            [_res(None, 6000.0, "B1"), _res(None, 4000.0, "B2")],
            presupuesto_sin_iva=10000.0,
        ),
    ]
    entradas = [
        # La última versión adelanta el fin de ofertas del anuncio
        _entrada(
            "plazo",
            "2024-03-01T00:00:00",
            org,
            fecha_fin_ofertas="2024-03-30",
            avisos=[{"tipo": "DOC_CN", "medio": None, "fechas": ["2024-03-01"]}],
        ),
        _entrada(
            "plazo",
            "2024-04-01T00:00:00",
            org,
            fecha_fin_ofertas="2024-03-15",
            avisos=[{"tipo": "DOC_CN", "medio": None, "fechas": ["2024-03-01"]}],
        ),
    ]
    con = _construye(tmp_path, entradas, menores)
    r = dict(con.execute("SELECT id, importe_adjudicacion_sin_iva FROM contratos").fetchall())
    assert r["ofertas"] == 11206.0 and r["agrupados"] == 10000.0
    assert con.execute(
        "SELECT fecha_fin_ofertas::VARCHAR, fecha_fin_ofertas_max::VARCHAR FROM contratos"
        " WHERE id = 'plazo'"
    ).fetchone() == ("2024-03-15", "2024-03-30")


def test_correcciones_de_modificaciones():
    con = duckdb.connect()
    con.execute(
        """CREATE TABLE contratos AS SELECT * FROM (VALUES
             ('red', 1875.0, 1.0), ('total', 1000000.0, 9.0), ('pro', 12000.0, 12.0),
             ('mod', 100000.0, 12.0))
           t(id, importe_adjudicacion_sin_iva, duracion_meses)"""
    )
    con.execute(
        """CREATE TABLE modificaciones AS SELECT * FROM (VALUES
             -- reducción anotada en positivo: 1.875 − 1.400 = 475
             ('red', 'Modificación', 1400.0, 475.0, NULL, FALSE),
             -- el segundo registro trae el total anterior como importe de la modificación
             ('total', 'Ampliación', 100000.0, 1100000.0, NULL, FALSE),
             ('total', 'Modificación', 1100000.0, 1300000.0, NULL, FALSE),
             -- 12 meses más por el importe anual, aunque diga «modificación prevista»
             ('pro', 'Modificación prevista en los pliegos', 12000.0, 24000.0, 12.0, FALSE),
             -- modificado de verdad que también amplía el plazo
             ('mod', 'Modificación', 60000.0, 160000.0, 3.0, FALSE))
           t(contrato_id, nota, importe_modificacion_sin_iva, importe_final_sin_iva,
             duracion_modificacion_meses, es_prorroga)"""
    )
    con.execute("ALTER TABLE modificaciones ADD COLUMN es_revision_precios BOOLEAN DEFAULT FALSE")
    ejecutar_script(con, _MODIFICACIONES_CORRECCIONES_SQL)
    r = con.execute(
        """SELECT contrato_id, importe_modificacion_sin_iva, importe_modificacion_registrado,
                  es_prorroga FROM modificaciones ORDER BY contrato_id, importe_final_sin_iva"""
    ).fetchall()
    assert r == [
        ("mod", 60000.0, 60000.0, False),
        ("pro", 12000.0, 12000.0, True),
        ("red", -1400.0, 1400.0, False),
        ("total", 100000.0, 100000.0, False),
        ("total", 200000.0, 1100000.0, False),
    ]


def test_otras_entidades_locales_y_consorcio_autonomico(tmp_path):
    """Mancomunidad del inventario de Hacienda (EL:<NIF>), ente sin inventario (EL:<NIF del
    órgano>) y consorcio que PLACSP cuelga de una conselleria (Generalitat)."""
    manc = _org(
        "Presidencia de la Mancomunidad Bajo Segura",
        "m1",
        nif="P0300011D",
        jerarquia=["Mancomunidad Bajo Segura", "Alicante", "Comunidad Valenciana",
                   "ENTIDADES LOCALES"],
        cp="03300",
    )  # fmt: skip
    otra = _org(
        "Junta Directiva de la Asociación X",
        "a1",
        nif="P9999999Z",
        jerarquia=["Asociación X", "Comunidad Valenciana", "ENTIDADES LOCALES"],
    )
    chpc = _org(
        "Dirección Económica del Consorcio Hospitalario",
        "h1",
        nif="P1200001X",
        jerarquia=["Consellería de Sanidad Universal y Salud Pública", "Comunidad Valenciana",
                   "ENTIDADES LOCALES"],
        cp="12004",
    )  # fmt: skip
    res = [_res("1", 500.0, "B11111111")]
    AV = [{"tipo": "DOC_CN", "medio": None, "fechas": ["2024-02-01"]}]
    con = _construye(
        tmp_path,
        [_entrada("m", "2024-06-01", manc, res, avisos=AV),
         _entrada("a", "2024-06-01", otra, res, avisos=AV),
         _entrada("h", "2024-06-01", chpc, res, avisos=AV)],
    )  # fmt: skip
    adm = dict(con.execute("SELECT id, administracion FROM contratos").fetchall())
    amb = dict(con.execute("SELECT id, ambito FROM contratos").fetchall())
    assert adm["m"] == "EL:P0300011D"
    assert adm["a"] == "EL:P9999999Z"
    assert adm["h"] == "GVA" and amb["h"] == "autonomica"
    fichas = {
        r[0]: r[1:]
        for r in con.execute(
            "SELECT administracion, nombre, tipo, provincia, en_inventario "
            "FROM entidades_supramunicipales"
        ).fetchall()
    }
    assert fichas["EL:P0300011D"] == ("Mancomunidad Bajo Segura", "mancomunidad", "03", True)
    assert fichas["EL:P9999999Z"][1:] == ("otra", "46", False)
