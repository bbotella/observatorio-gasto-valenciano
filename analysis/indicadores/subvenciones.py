"""Indicadores de riesgo sobre subvenciones (BDNS).

Genera ``alertas_subvenciones`` (concesión × indicador), ``riesgo_subvenciones``
(puntuación por concesión) y ``alertas_concedentes`` (métricas por órgano concedente
y periodo). Requiere las tablas ``subvenciones`` e ``indicadores_def`` (esta la crea
``analysis.indicadores.contratos``; aquí se añaden filas).

Base legal: el régimen ordinario es la concurrencia competitiva (Ley 38/2003, art. 22.1);
la concesión directa es excepcional (art. 22.2; RD 887/2006, art. 67; en la Generalitat,
Ley 1/2015, art. 168).
"""

from __future__ import annotations

import re
import unicodedata
from pathlib import Path

import duckdb
import pandas as pd
import yaml

ROOT = Path(__file__).resolve().parents[2]
P = yaml.safe_load((ROOT / "config" / "periodos.yaml").read_text())

LGS = "BOE-A-2003-20977"
RLGS = "BOE-A-2006-13371"

RECURRENTE_MIN = 3  # concesiones directas del mismo órgano al mismo beneficiario en un año
PUBLICACION_TARDIA_DIAS = 180
# Línea reglada: convocatoria con al menos tantos beneficiarios distintos (decretos de bases
# con decenas o cientos de beneficiarios). La revisión proponía 20 concesiones; se usa la
# variante estricta que propone el mismo documento para no perder repartos entre pocas
# entidades elegidas (docs/analisis/revision_subvenciones.md, advertencia sobre D6 y T8).
LINEA_REGLADA_MIN = 50
CONTRATOS_MIN = 5_000  # € de contratos por debajo de los cuales la relación es anecdótica
# Ventana de los contratos alrededor de la concesión: sin ella contaban contratos de un
# acuerdo marco de 2019 para subvenciones de 2023-2025 (institutos tecnológicos del IVACE).
VENTANA_CONTRATOS_ANIOS = 3
CARGA_BLOQUE_MIN = 50  # altas del mismo órgano el mismo día: regularización en bloque
CANONICA_MIN = 10  # beneficiarios de una directa canónica que la hacen convocatoria (N5)
# Cruce entre organismos distintos de la Generalitat: solo importes grandes en los dos lados.
OTRO_ORGANISMO_MIN = 500_000

# Filtros comunes (revision_subvenciones.md): personas físicas, beneficiarios públicos,
# instrumentos financieros, líneas regladas, programas masivos y pagos de contratos
# registrados como subvención.
_PRIVADA = """NOT persona_fisica AND NOT coalesce(beneficiario_publico, FALSE)
    AND NOT coalesce(programa_masivo, FALSE) AND NOT coalesce(pago_contrato, FALSE)"""
_SIN_LINEA = f"""NOT coalesce(financiero, FALSE)
    AND coalesce(n_beneficiarios_conv, 0) < {LINEA_REGLADA_MIN}"""
# Reglas de la reevaluación (docs/analisis/reevaluacion_subvenciones.md):
# - N5: directa «canónica» (con bases propias) con 10 o más beneficiarios: es una
#   convocatoria pública registrada como directa;
# - N6: la entidad es intermediaria de una ayuda individual (copago farmacéutico de colectivos
#   vulnerables, becas de comedor, emergencia social).
_NO_CONVOCATORIA = f"""NOT (coalesce(tipo_convocatoria, '') ILIKE '%canónica%'
         AND coalesce(n_beneficiarios_conv, 0) >= {CANONICA_MIN})"""
_NO_INTERMEDIARIO = "NOT coalesce(intermediario, FALSE)"

# Pesos (docs/analisis/reevaluacion_subvenciones.md, «Pesos propuestos»): log-odds de la
# precisión medida en la reevaluación. Desde el 12-12-2026 con la **misma escala que los
# contratos** (10 % → 0, 50 % → 0,5, 90 % → 1; docs/analisis/revision_pesos_fable.md): antes
# un 5 % valía 0 y un 75 % valía 1, con suelo 0,1, y un 25 % de precisión pesaba el doble que
# en contratos. Los pesos se convirtieron conservando la precisión de la que salían. Los
# indicadores anidados en la directa (publicación tardía, contratista de otro organismo)
# llevan solo el incremento.
INDICADORES: list[tuple[str, str, str, str, float, str]] = [
    (
        "directa_no_nominativa",
        "Concesión directa a una entidad privada que no es nominativa, prevista en una ley ni "
        "parte de una línea reglada (posible excepcional, art. 22.2.c)",
        LGS,
        "Artículo 22",
        0.3,
        f"""SELECT id, importe, NULL FROM subvenciones
           WHERE concesion_directa AND {_PRIVADA} AND {_SIN_LINEA}
             AND NOT coalesce(nominativa, FALSE) AND NOT coalesce(prevista_en_ley, FALSE)
             AND {_NO_CONVOCATORIA} AND {_NO_INTERMEDIARIO}""",
    ),
    (
        "beneficiario_recurrente_directa",
        f"Entidad privada con al menos {RECURRENTE_MIN} concesiones directas del mismo órgano "
        "en un mismo año natural",
        RLGS,
        "Artículo 67",
        0.2,
        # Por año natural: en el periodo de estudio (41 meses) una nominativa anual repetida
        # tres años bastaba para saltar. El órgano es nivel3 o, si falta (universidades y
        # Cámara de Comercio, nivel «OTROS»), nivel2.
        # N4: si todas las concesiones del grupo en el año son nominativas, son las del
        # presupuesto pagadas por partes o por objetos distintos, no un fraccionamiento.
        f"""SELECT id, n, {RECURRENTE_MIN} FROM (
              SELECT id, count(*) OVER g AS n,
                     bool_and(coalesce(nominativa, FALSE)) OVER g AS todas_nominativas
              FROM subvenciones
              WHERE concesion_directa AND beneficiario_nif IS NOT NULL AND {_PRIVADA}
                AND {_SIN_LINEA} AND NOT coalesce(prevista_en_ley, FALSE)
                AND {_NO_INTERMEDIARIO}
              WINDOW g AS (PARTITION BY coalesce(nivel3, nivel2), beneficiario_nif,
                                        year(fecha_concesion)))
            WHERE n >= {RECURRENTE_MIN} AND NOT todas_nominativas""",
    ),
    (
        "publicacion_tardia",
        f"Concesión directa a una entidad privada comunicada a la BDNS más de "
        f"{PUBLICACION_TARDIA_DIAS} días después de concederse",
        LGS,
        "Artículo 20",
        # incremento sobre la directa (0,3): total 0,4
        0.1,
        # En concurrencia la resolución se publica en el diario oficial; las nominativas,
        # las previstas en ley, las líneas y las cargas en bloque son regularizaciones.
        f"""SELECT id, fecha_alta - fecha_concesion, {PUBLICACION_TARDIA_DIAS} FROM (
              SELECT *, count(*) OVER (PARTITION BY coalesce(nivel3, nivel2), fecha_alta)
                          AS lote_n,
                        count(DISTINCT date_trunc('month', fecha_concesion))
                          OVER (PARTITION BY coalesce(nivel3, nivel2), fecha_alta) AS lote_meses
              FROM subvenciones)
            WHERE fecha_alta - fecha_concesion > {PUBLICACION_TARDIA_DIAS}
              AND concesion_directa AND {_PRIVADA} AND {_SIN_LINEA}
              AND NOT coalesce(nominativa, FALSE) AND NOT coalesce(prevista_en_ley, FALSE)
              AND {_NO_CONVOCATORIA} AND {_NO_INTERMEDIARIO}
              AND NOT (lote_n >= {CARGA_BLOQUE_MIN} AND lote_meses >= 2)""",
    ),
]


# Contratos por adjudicatario, administración y organismo (``analysis.organismos_gva``). En la
# Generalitat la clave es el organismo; en el resto, la propia administración. Las universidades
# contratan por su cuenta (``UNIV``). Se descartan los contratos cuyo adjudicatario es el propio
# órgano (error de registro). PLACSP y REGCON se agregan por separado y se toma el mayor de los
# dos importes para no contar dos veces el mismo contrato.
_CONTRATISTAS = """
contratos_org AS (
    SELECT 'placsp' AS fuente, c.id AS contrato_id, a.adjudicatario_nif AS nif,
           CASE WHEN c.administracion = 'GVA'
                     AND (coalesce(c.organo_dir3, '') LIKE 'U%'
                          OR regexp_matches(coalesce(c.organo_nombre, ''), '(?i)universi'))
                THEN 'UNIV' ELSE c.administracion END AS administracion,
           c.organo_nombre, c.organo_nif, coalesce(c.importe_adjudicacion_sin_iva, 0) AS importe,
           c.fecha_ref AS fecha, c.objeto
    FROM adjudicaciones a JOIN contratos c ON c.id = a.contrato_id
    WHERE a.adjudicatario_nif IS NOT NULL
      AND a.adjudicatario_nif IS DISTINCT FROM c.organo_nif
    {regcon}),
contratos_clave AS (
    SELECT k.*, CASE WHEN k.administracion = 'GVA' THEN coalesce(o.clave, 'GVA:sin_area')
                     ELSE k.administracion END AS clave
    FROM contratos_org k
    LEFT JOIN organismos_gva o
      ON k.administracion = 'GVA' AND o.fuente = k.fuente AND o.nombre = k.organo_nombre
         AND o.nif IS NOT DISTINCT FROM k.organo_nif),
contratistas AS (
    SELECT nif, administracion, clave, max(importe) AS importe
    FROM (SELECT fuente, nif, administracion, clave, sum(importe) AS importe
          FROM contratos_clave GROUP BY nif, administracion, clave, fuente)
    GROUP BY ALL),
concedentes AS (
    SELECT s.id, CASE WHEN s.administracion = 'GVA' THEN coalesce(o.clave, 'GVA:sin_area')
                      ELSE s.administracion END AS clave
    FROM subvenciones s
    LEFT JOIN organismos_gva o
      ON s.administracion = 'GVA' AND o.fuente = 'bdns'
         AND o.nombre = coalesce(s.nivel3, s.nivel2))"""

_REGCON = """
    UNION ALL
    SELECT 'regcon', r.id, a.adjudicatario_nif, r.administracion, r.organo_nombre, NULL,
           coalesce(r.importe_adjudicacion_sin_iva, 0), r.fecha_ref, r.objeto
    FROM adjudicaciones_regcon a JOIN contratos_regcon r ON r.id = a.contrato_id
    WHERE a.adjudicatario_nif IS NOT NULL AND r.administracion = 'GVA'"""

_DIRECTA_PRIVADA = (
    f"s.concesion_directa AND {_PRIVADA.replace('persona_fisica', 's.persona_fisica')}"
    f" AND {_SIN_LINEA}"
)


def sql_contratista(con_regcon: bool) -> str:
    """Beneficiario de una concesión directa que es adjudicatario del mismo organismo: la
    misma administración local o, en la Generalitat, el mismo organismo o área de gobierno,
    con contratos adjudicados en los ``VENTANA_CONTRATOS_ANIOS`` años anteriores o
    posteriores a la concesión (docs/analisis/reevaluacion_subvenciones.md, error 7)."""
    return f"""WITH {_CONTRATISTAS.format(regcon=_REGCON if con_regcon else "")},
        directas AS (SELECT s.* FROM subvenciones s WHERE {_DIRECTA_PRIVADA}),
        importes AS (
            SELECT s.id, k.clave, k.fuente, sum(k.importe) AS importe
            FROM directas s JOIN concedentes g ON g.id = s.id
            JOIN contratos_clave k ON k.clave = g.clave AND k.nif = s.beneficiario_nif
                                  AND k.administracion = s.administracion
            WHERE abs(date_diff('day', k.fecha, s.fecha_concesion))
                  <= {VENTANA_CONTRATOS_ANIOS} * 366
            GROUP BY ALL)
        SELECT DISTINCT id, NULL::DOUBLE, NULL::DOUBLE FROM importes
        WHERE importe >= {CONTRATOS_MIN}"""


# Línea de concesión directa recurrente (docs/analisis/reevaluacion_subvenciones.md,
# «Validación con la Sindicatura»): decreto del Consell de bases y concesión directa que se
# repite en otro ejercicio con el mismo objeto. La Sindicatura (LABORA 2024, línea S0456 de
# centros especiales de empleo) y la IGG consideran que una línea que se repite cada año
# debe convocarse en concurrencia, aunque tenga decenas de beneficiarios.
LINEA_SIMILITUD = 0.5  # Jaccard de las palabras del título (sin la cabecera del decreto)
LINEA_PALABRAS_COMUNES = 4
_RE_DECRETO = r"^\s*decre(to|t)\b"
_RE_CONCESION = r"conce(sion|ssio|de)"
# Ayudas urgentes por catástrofes (cada decreto es un episodio distinto) y decretos-ley.
_RE_NO_LINEA = (
    r"urgen|\bdana\b|temporal|inundaci|incendi|pluges|lluvia|catastrof|emergencia"
    r"|decreto.ley|decret.llei"
)
_STOP_LINEA = set(
    """de del la las el los y e o u a al en con para por sin sobre per i amb dels les els d l
    un una uno decreto decret consell aprobacion aprueban aprueba aprova bases reguladoras
    reguladores procedimiento concesion concessio directa directe subvencion subvenciones
    subvencio subvencions ayudas ayuda ajudes que se publicas publica destinadas destinada
    enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre
    gener febrer marc maig juny juliol setembre novembre desembre regula concede
    directas directos directes convocatoria convocatories convocan establecen durante durant
    ejercicio""".split()
)
TITULO_CORTADO = 250  # la BDNS corta los títulos: la última palabra puede ser un trozo


def _palabras(s: str | None) -> frozenset[str]:
    if not isinstance(s, str):
        return frozenset()
    if len(s) >= TITULO_CORTADO:
        s = s.rsplit(" ", 1)[0]
    s = "".join(c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c))
    return frozenset(w for w in re.findall(r"[a-z]{3,}", s.lower()) if w not in _STOP_LINEA)


def lineas_recurrentes(conv: pd.DataFrame) -> pd.DataFrame:
    """``conv``: una fila por convocatoria (``num_convocatoria``, ``organo``, ``anio``,
    ``titulo``). Devuelve las convocatorias que repiten una línea concedida en un ejercicio
    anterior: (``num_convocatoria``, ``anteriores``: ejercicios previos). Cuenta solo el
    parecido directo con un decreto anterior del mismo órgano (Jaccard ≥ ``LINEA_SIMILITUD``
    y al menos ``LINEA_PALABRAS_COMUNES`` palabras en común), sin cadenas transitivas A~B~C
    entre objetos distintos (revision_subvenciones.md, línea directa recurrente)."""
    filas = []
    for _, g in conv.groupby("organo", sort=False):
        g = g.reset_index(drop=True)
        toks = [_palabras(t) for t in g["titulo"]]
        anios = g["anio"].tolist()
        for i in range(len(g)):
            previos = set()
            for j in range(len(g)):
                if anios[j] >= anios[i]:
                    continue
                comun = toks[i] & toks[j]
                if (
                    len(comun) >= LINEA_PALABRAS_COMUNES
                    and len(comun) / len(toks[i] | toks[j]) >= LINEA_SIMILITUD
                ):
                    previos.add(anios[j])
            if previos:
                filas.append((str(g.loc[i, "num_convocatoria"]), len(previos)))
    return pd.DataFrame(filas, columns=["num_convocatoria", "anteriores"])


def build_linea_recurrente(con: duckdb.DuckDBPyConnection) -> str:
    """Registra ``_lineas`` (convocatorias de una línea directa repetida) y devuelve el SQL
    del indicador: concesiones a entidades privadas de esas convocatorias."""
    conv = con.execute(
        f"""SELECT num_convocatoria, coalesce(nivel3, nivel2) AS organo,
                   min(year(fecha_concesion)) AS anio, any_value(convocatoria) AS titulo
            FROM subvenciones
            WHERE concesion_directa AND ambito = 'autonomica' AND num_convocatoria IS NOT NULL
              AND regexp_matches(lower(strip_accents(coalesce(convocatoria, ''))), '{_RE_DECRETO}')
              AND regexp_matches(lower(strip_accents(convocatoria)), '{_RE_CONCESION}')
              AND NOT regexp_matches(lower(strip_accents(convocatoria)), '{_RE_NO_LINEA}')
            GROUP BY ALL"""
    ).df()
    lineas = lineas_recurrentes(conv) if len(conv) else None
    if lineas is None or lineas.empty:
        lineas = pd.DataFrame(
            {"num_convocatoria": pd.Series(dtype="string"), "anteriores": pd.Series(dtype="int")}
        )
    con.register("_lineas_df", lineas)
    con.execute("CREATE OR REPLACE TEMP TABLE _lineas AS SELECT * FROM _lineas_df")
    con.unregister("_lineas_df")
    privada = _PRIVADA.replace("persona_fisica", "s.persona_fisica")
    return f"""SELECT s.id, l.anteriores, 1 FROM subvenciones s
               JOIN _lineas l ON l.num_convocatoria = s.num_convocatoria
               WHERE s.concesion_directa AND {privada}
                 AND NOT coalesce(s.financiero, FALSE) AND {_NO_INTERMEDIARIO}"""


def sql_otro_organismo(con_regcon: bool) -> str:
    """Concesión directa grande de la Generalitat a un adjudicatario de contratos grandes de
    otros organismos de la Generalitat (y no del concedente)."""
    return f"""WITH {_CONTRATISTAS.format(regcon=_REGCON if con_regcon else "")},
        mismo AS (
            SELECT DISTINCT s.id FROM subvenciones s JOIN concedentes g ON g.id = s.id
            JOIN contratistas k ON k.nif = s.beneficiario_nif
                               AND k.administracion = s.administracion AND k.clave = g.clave
            WHERE k.importe >= {CONTRATOS_MIN}),
        -- Contratos de la Generalitat sin ninguna clave del concedente, una vez por contrato
        -- (un órgano puede tener varias claves); el mayor de PLACSP y REGCON.
        -- N7: sin contratos genéricos (basados en acuerdos marco, concesiones en las que el
        -- contratista paga canon y vehículos de serie), que no dicen nada de la relación.
        por_contrato AS (
            SELECT fuente, contrato_id, nif, any_value(importe) AS importe, list(clave) AS claves
            FROM contratos_clave
            WHERE administracion = 'GVA'
              AND NOT regexp_matches(coalesce(objeto, ''),
                                     '(?i)acuerdo marco|concesi[oó]n|veh[ií]culos?')
            GROUP BY fuente, contrato_id, nif),
        claves_concedente AS (SELECT id, list(clave) AS claves FROM concedentes GROUP BY id),
        otros AS (
            SELECT id, max(importe) AS importe FROM (
                SELECT s.id, k.fuente, sum(k.importe) AS importe
                FROM subvenciones s JOIN claves_concedente g ON g.id = s.id
                JOIN por_contrato k ON k.nif = s.beneficiario_nif
                WHERE s.administracion = 'GVA' AND NOT list_has_any(k.claves, g.claves)
                GROUP BY ALL)
            GROUP BY id)
        SELECT s.id, o.importe, {OTRO_ORGANISMO_MIN}
        FROM subvenciones s JOIN otros o ON o.id = s.id
        WHERE {_DIRECTA_PRIVADA} AND s.importe >= {OTRO_ORGANISMO_MIN}
          AND o.importe >= {OTRO_ORGANISMO_MIN}
          AND s.id NOT IN (SELECT id FROM mismo)"""


# Marcas que calcula el almacén (warehouse.build); si faltan (tablas de prueba), vacías.
_COLUMNAS_OPCIONALES = {
    "beneficiario_publico": "BOOLEAN", "prevista_en_ley": "BOOLEAN", "pago_contrato": "BOOLEAN",
    "financiero": "BOOLEAN", "n_beneficiarios_conv": "INTEGER", "emprende": "BOOLEAN",
    "programa_masivo": "BOOLEAN", "nivel2": "VARCHAR", "intermediario": "BOOLEAN",
    "tipo_convocatoria": "VARCHAR", "num_convocatoria": "VARCHAR", "convocatoria": "VARCHAR",
}  # fmt: skip


def _tiene(con: duckdb.DuckDBPyConnection, tabla: str) -> bool:
    q = "SELECT count(*) FROM duckdb_tables() WHERE table_name = ?"
    return bool(con.execute(q, [tabla]).fetchone()[0])


def build_omision_bdns(con: duckdb.DuckDBPyConnection) -> None:
    """``omision_bdns``: ayuntamientos que contratan (PLACSP) y no tienen ninguna concesión
    en la BDNS en algún año completo de la serie (docs/analisis/reevaluacion_subvenciones.md,
    error 4: la Sindicatura confirma que Xirivella no comunicó sus nominativas de 2022). Una
    fila por ayuntamiento, con los años sin concesiones, sus contratos y, como contexto, las
    transferencias corrientes y de capital reconocidas (capítulos 4 y 7, que incluyen las
    transferencias a otras administraciones). No es una alerta por concesión: es una omisión
    a comprobar en el registro del propio ayuntamiento."""
    if not all(_tiene(con, t) for t in ("contratos", "entidades", "convocatorias")):
        return
    transf = "NULL::DOUBLE"
    if _tiene(con, "presupuestos_eell"):
        transf = """(SELECT sum(p.importe) FROM presupuestos_eell p
                     WHERE p.codigo_ine = a.codigo_ine AND p.anio = a.anio
                       AND p.tipo = 'gasto' AND p.clasificacion = 'economica' AND p.nivel = 1
                       AND p.fase = 'reconocido' AND p.codigo IN ('4', '7')
                       AND p.entidad_codigo LIKE '%AA000')"""
    con.execute(
        f"""CREATE OR REPLACE TABLE omision_bdns AS
        WITH cobertura AS (  -- años completos de la BDNS
            SELECT y AS anio FROM (
                SELECT year(fecha_concesion) AS y, min(fecha_concesion) AS d0,
                       max(fecha_concesion) AS d1
                FROM subvenciones WHERE fecha_concesion IS NOT NULL GROUP BY 1)
            WHERE d0 <= make_date(y, 1, 7) AND d1 >= make_date(y, 12, 24)),
        ctr AS (
            SELECT administracion AS codigo_ine, year(fecha_ref) AS anio, count(*) AS contratos,
                   sum(coalesce(importe_adjudicacion_sin_iva, 0)) AS importe_contratos
            FROM contratos WHERE regexp_matches(coalesce(administracion, ''), '^[0-9]{{5}}$')
            GROUP BY ALL),
        sub AS (
            SELECT administracion AS codigo_ine, year(fecha_concesion) AS anio,
                   count(*) AS concesiones
            FROM subvenciones WHERE ambito = 'local' GROUP BY ALL),
        a AS (
            SELECT c.codigo_ine, c.anio, c.contratos, c.importe_contratos,
                   coalesce(s.concesiones, 0) AS concesiones
            FROM ctr c JOIN cobertura USING (anio)
            LEFT JOIN sub s USING (codigo_ine, anio)),
        -- convocatorias que el ayuntamiento sí registra en la BDNS (prueba de que usa el
        -- registro: las concesiones que faltan no son un hueco de la descarga). Nombres
        -- bilingües («SAGUNTO/SAGUNT»): basta con que coincida una de las dos formas.
        conv AS (
            SELECT e.codigo_ine, year(c.fecha_recepcion) AS anio, count(*) AS convocatorias
            FROM convocatorias c
            JOIN entidades e ON e.codigo_ine IS NOT NULL AND list_has_any(
                 list_transform(string_split(lower(strip_accents(e.nombre)), '/'),
                                lambda x: trim(x)),
                 list_transform(string_split(lower(strip_accents(c.nivel2)), '/'),
                                lambda x: trim(x)))
            WHERE c.nivel3 ILIKE 'AYUNTAMIENTO%'
            GROUP BY ALL),
        b AS (SELECT a.*, {transf} AS transferencias, coalesce(v.convocatorias, 0)
                     AS convocatorias
              FROM a LEFT JOIN conv v USING (codigo_ine, anio))
        SELECT b.codigo_ine, any_value(e.nombre) AS municipio, any_value(e.provincia) AS provincia,
               any_value(e.poblacion) AS poblacion,
               count(*) AS anios_completos,
               count(*) FILTER (WHERE concesiones = 0) AS anios_sin_concesiones,
               list(anio ORDER BY anio) FILTER (WHERE concesiones = 0) AS anios,
               sum(contratos) FILTER (WHERE concesiones = 0) AS contratos,
               sum(importe_contratos) FILTER (WHERE concesiones = 0) AS importe_contratos,
               sum(transferencias) FILTER (WHERE concesiones = 0) AS transferencias_cap4_7,
               sum(concesiones) AS concesiones_otros_anios,
               sum(convocatorias) FILTER (WHERE concesiones = 0)
                 AS convocatorias_anios_sin_concesiones,
               sum(convocatorias) AS convocatorias_total
        FROM b JOIN entidades e USING (codigo_ine)
        GROUP BY b.codigo_ine
        HAVING count(*) FILTER (WHERE concesiones = 0) > 0
        ORDER BY anios_sin_concesiones DESC, poblacion DESC"""
    )


def build(con: duckdb.DuckDBPyConnection) -> None:
    estudio = P["estudio"]["inicio"]
    con.execute(
        """CREATE TABLE IF NOT EXISTS indicadores_def (
             indicador VARCHAR PRIMARY KEY, descripcion VARCHAR, norma VARCHAR,
             articulo VARCHAR, peso DOUBLE)"""
    )
    con.execute(
        """CREATE OR REPLACE TABLE alertas_subvenciones (
             subvencion_id BIGINT, indicador VARCHAR, valor DOUBLE, umbral DOUBLE)"""
    )
    tiene_contratos = bool(
        con.execute(
            "SELECT count(*) FROM duckdb_tables() WHERE table_name = 'adjudicaciones'"
        ).fetchone()[0]
    )
    for col, tipo in _COLUMNAS_OPCIONALES.items():
        con.execute(f"ALTER TABLE subvenciones ADD COLUMN IF NOT EXISTS {col} {tipo}")
    indicadores = list(INDICADORES)
    indicadores.append(
        (
            "linea_directa_recurrente",
            "Concesión directa a una entidad privada por un decreto de bases que repite una "
            "línea de concesión directa de un ejercicio anterior (la Sindicatura y la IGG piden "
            "convocarla en concurrencia)",
            LGS,
            "Artículo 22",
            # Primera revisión: 30 de 30 señales (2 decretos de una sola línea, LABORA, CEE).
            # Segunda revisión a ciegas: 0 de 30, porque el RD 357/2006 ampara la concesión
            # directa a los CEE y la «concurrencia» de 2025 reparte igual. Informativo
            # (segunda_revision_ciega.md)
            0.0,
            build_linea_recurrente(con),
        )
    )
    if tiene_contratos:
        from analysis import organismos_gva

        organismos_gva.build(con)
        con_regcon = organismos_gva._tiene(con, "contratos_regcon")
        indicadores += [
            (
                "beneficiario_tambien_contratista",
                "Entidad privada beneficiaria de concesión directa que también es adjudicataria "
                f"de contratos (≥ {CONTRATOS_MIN:,} € en los {VENTANA_CONTRATOS_ANIOS} años "
                "anteriores o posteriores) del mismo organismo: la misma administración local "
                "o, en la Generalitat, el mismo organismo o área de gobierno".replace(",", "."),
                LGS,
                "Artículo 22",
                # precisión 73 %; con la escala de contratos y la cota prudente, 0,55
                0.55,
                sql_contratista(con_regcon),
            ),
            (
                "beneficiario_contratista_otro_organismo",
                f"Concesión directa de la Generalitat de al menos {OTRO_ORGANISMO_MIN:,} € a una "
                "entidad privada que es adjudicataria de al menos "
                f"{OTRO_ORGANISMO_MIN:,} € en contratos de otros organismos de la "
                "Generalitat".replace(",", "."),
                LGS,
                "Artículo 22",
                # incremento sobre la directa (0,3): total 0,4
                0.1,
                sql_otro_organismo(con_regcon),
            ),
        ]
    if con.execute(
        "SELECT count(*) FROM duckdb_tables() WHERE table_name = 'cruce_empresas'"
    ).fetchone()[0]:
        from analysis.indicadores import empresas

        empresas.registrar_udf(con)
        indicadores.append(
            (
                "empresa_reciente_subvencion",
                "Beneficiario constituido menos de un año antes de la concesión directa o de "
                "una concesión en concurrencia de 500.000 € o más (cruce con el BORME por "
                "denominación, con el NIF verificado; sin líneas regladas ni ayudas a la "
                "creación de empresas o al empleo)",
                LGS,
                "Artículo 13",
                # Con E4, 4 señales y 3 legítimos en la muestra (precisión ponderada 49 %, n
                # efectiva 3): 0,5 con la escala de contratos.
                0.5,
                empresas.sql_subvenciones(tiene_contratos),
            )
        )
    if con.execute(
        "SELECT count(*) FROM duckdb_tables() WHERE table_name = 'cruce_sociales'"
    ).fetchone()[0]:
        from analysis.indicadores import empresas

        empresas.registrar_udf(con)
        indicadores.append(
            (
                "entidad_reciente_subvencion",
                "Fundación o asociación inscrita en el registro autonómico menos de un año "
                "antes de la concesión y sin rastro anterior del NIF (asociaciones: cruce por "
                "denominación, a revisar)",
                LGS,
                "Artículo 13",
                0.1,
                empresas.sql_sociales_subvenciones(tiene_contratos),
            )
        )
    for cod, desc, norma, art, peso, sql in indicadores:
        con.execute("DELETE FROM indicadores_def WHERE indicador = ?", [cod])
        con.execute(
            "INSERT INTO indicadores_def VALUES (?, ?, ?, ?, ?)", [cod, desc, norma, art, peso]
        )
        con.execute(
            f"""INSERT INTO alertas_subvenciones
                SELECT t.c0, '{cod}', t.c1::DOUBLE, t.c2::DOUBLE
                FROM ({sql.replace("{estudio}", str(estudio))}) AS t(c0, c1, c2)"""
        )

    con.execute(
        f"""CREATE OR REPLACE TABLE riesgo_subvenciones AS
            SELECT s.id AS subvencion_id, s.nivel1, s.nivel2, s.nivel3, s.ambito, s.codigo_ine,
                   s.beneficiario_nif, s.beneficiario_nombre, s.importe, s.fecha_concesion,
                   s.convocatoria, s.tipo_convocatoria, s.concesion_directa,
                   CASE WHEN s.fecha_concesion >= DATE '{estudio}' THEN 'estudio'
                        ELSE 'linea_base' END AS periodo,
                   coalesce(sum(d.peso), 0) AS puntuacion,
                   list(DISTINCT a.indicador ORDER BY a.indicador)
                     FILTER (WHERE a.indicador IS NOT NULL) AS indicadores
            FROM subvenciones s
            LEFT JOIN (SELECT DISTINCT subvencion_id, indicador FROM alertas_subvenciones) a
                   ON a.subvencion_id = s.id
            LEFT JOIN indicadores_def d USING (indicador)
            GROUP BY ALL"""
    )

    build_omision_bdns(con)
    build_matices(con)

    con.execute(
        """CREATE OR REPLACE TABLE alertas_concedentes AS
        WITH imp AS (
            SELECT coalesce(nivel3, nivel2) AS nivel3, periodo, beneficiario_nif,
                   sum(importe) AS importe
            FROM riesgo_subvenciones
            WHERE beneficiario_nif IS NOT NULL AND importe > 0
            GROUP BY ALL),
        cuotas AS (
            SELECT nivel3, periodo,
                   importe / sum(importe) OVER (PARTITION BY nivel3, periodo) AS cuota
            FROM imp),
        conc AS (
            SELECT nivel3, periodo, count(*) AS n_beneficiarios,
                   sum(cuota * cuota) AS hhi, max(cuota) AS cuota_mayor
            FROM cuotas GROUP BY ALL)
        SELECT coalesce(r.nivel3, r.nivel2) AS nivel3, any_value(r.nivel2) AS nivel2,
               any_value(r.ambito) AS ambito,
               any_value(r.codigo_ine) AS codigo_ine, r.periodo,
               count(*) AS n_concesiones, sum(r.importe) AS importe,
               sum(r.importe) FILTER (WHERE r.concesion_directa) AS importe_directa,
               sum(r.importe) FILTER (WHERE r.concesion_directa)
                 / nullif(sum(r.importe), 0) AS cuota_directa,
               avg(r.puntuacion) AS puntuacion_media,
               count(*) FILTER (WHERE r.puntuacion > 0) AS n_con_alertas,
               c.n_beneficiarios, c.hhi, c.cuota_mayor
        FROM riesgo_subvenciones r
        LEFT JOIN conc c ON c.nivel3 = coalesce(r.nivel3, r.nivel2) AND c.periodo = r.periodo
        GROUP BY coalesce(r.nivel3, r.nivel2), r.periodo, c.n_beneficiarios, c.hhi, c.cuota_mayor"""
    )


# Matices: umbrales de gravedad y reglas opcionales de las revisiones que no quitan la alerta
# pero la explican (docs/analisis/revision_subvenciones.md y reevaluacion_subvenciones.md).
# Condiciones sobre ``subvenciones`` (alias ``s``); texto fijo, sin datos personales.
LINEA_MEDIA_MIN = 20  # D6 de la revisión: 20 o más beneficiarios (la regla aplicada exige 50)
_MATICES = [
    ("directa_no_nominativa", "D6",
     f"Convocatoria con {LINEA_MEDIA_MIN} a {LINEA_REGLADA_MIN - 1} beneficiarios: puede ser "
     "una línea reglada con bases abiertas",
     f"coalesce(s.n_beneficiarios_conv, 0) BETWEEN {LINEA_MEDIA_MIN} AND {LINEA_REGLADA_MIN - 1}"),
    ("publicacion_tardia", "T8",
     f"Convocatoria con {LINEA_MEDIA_MIN} a {LINEA_REGLADA_MIN - 1} beneficiarios: puede ser "
     "una línea reglada registrada en bloque",
     f"coalesce(s.n_beneficiarios_conv, 0) BETWEEN {LINEA_MEDIA_MIN} AND {LINEA_REGLADA_MIN - 1}"),
    ("beneficiario_recurrente_directa", "N4b",
     "Menos de tres convocatorias distintas en el año: pueden ser pagos parciales de un mismo "
     "convenio",
     f"""(SELECT count(DISTINCT x.num_convocatoria) FROM subvenciones x
          WHERE x.beneficiario_nif = s.beneficiario_nif
            AND coalesce(x.nivel3, x.nivel2) = coalesce(s.nivel3, s.nivel2)
            AND year(x.fecha_concesion) = year(s.fecha_concesion)
            AND coalesce(x.concesion_directa, FALSE)) < {RECURRENTE_MIN}"""),
    ("empresa_reciente_subvencion", "E5",
     "Concesión directa por menos de 15.000 €: premios, bonos o ayudas menores",
     "coalesce(s.concesion_directa, FALSE) AND s.importe < 15000"),
    ("entidad_reciente_subvencion", "S2",
     "Concurrencia competitiva por menos de 50.000 €: la entidad compitió con otras",
     "NOT coalesce(s.concesion_directa, FALSE) AND s.importe < 50000"),
    ("entidad_reciente_subvencion", "S3", "Concesión directa por menos de 15.000 €",
     "coalesce(s.concesion_directa, FALSE) AND s.importe < 15000"),
]  # fmt: skip


def build_matices(con: duckdb.DuckDBPyConnection) -> None:
    """Tabla ``matices_subvenciones`` (subvencion_id, indicador, regla, matiz)."""

    def lit(t: str) -> str:
        return "'" + t.replace("'", "''") + "'"

    partes = [
        f"""SELECT a.subvencion_id, '{ind}' AS indicador, '{regla}' AS regla,
                   {lit(texto)} AS matiz
            FROM alertas_subvenciones a JOIN subvenciones s ON s.id = a.subvencion_id
            WHERE a.indicador = '{ind}' AND ({cond})"""
        for ind, regla, texto, cond in _MATICES
    ]
    partes.append(
        """SELECT a.subvencion_id, a.indicador, 'INF',
                  a.indicador || ': indicador informativo, no suma a la puntuación'
           FROM alertas_subvenciones a JOIN indicadores_def d USING (indicador)
           WHERE d.peso = 0"""
    )
    con.execute(
        "CREATE OR REPLACE TABLE matices_subvenciones AS SELECT DISTINCT * FROM ("
        + " UNION ALL ".join(partes)
        + ")"
    )
