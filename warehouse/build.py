"""Construye data/warehouse.duckdb a partir de los extractos de data/raw/.

Cada tabla se reconstruye por completo (idempotente). Las fuentes que aún no se han
descargado se omiten con un aviso.

Uso:  uv run python -m warehouse.build [--solo contratos presupuestos ...]
"""

from __future__ import annotations

import argparse
import glob
from pathlib import Path

import duckdb
import polars as pl

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
DB_PATH = ROOT / "data" / "warehouse.duckdb"


def ejecutar_script(con: duckdb.DuckDBPyConnection, sql: str) -> None:
    """Ejecuta un script SQL sentencia a sentencia para que cualquier error se propague
    (con varias sentencias en un solo ``execute`` algunos errores pasan inadvertidos)."""
    for stmt in con.extract_statements(sql):
        con.execute(stmt)


def connect(path: Path = DB_PATH, read_only: bool = False) -> duckdb.DuckDBPyConnection:
    path.parent.mkdir(parents=True, exist_ok=True)
    return duckdb.connect(str(path), read_only=read_only)


# Fechas con errores de tecleo en origen (PLACSP, REGCON, REGIA): "0024-06-11" por 2024,
# "0205-02-13" por 2025... Los años de dos cifras se corrigen (+2000) si el resultado cae
# entre 2010 y el año siguiente ("0001-01-03" no: es basura). El resto de fechas fuera de
# 2000 – año siguiente se anulan y la fecha de referencia pasa a la siguiente disponible.
_MACROS_SQL = """
CREATE OR REPLACE MACRO fecha_ok(x) AS (
    CASE
        WHEN TRY_CAST(x AS DATE) IS NULL THEN NULL
        WHEN year(TRY_CAST(x AS DATE)) BETWEEN 2000 AND year(current_date) + 1
            THEN TRY_CAST(x AS DATE)
        WHEN year(TRY_CAST(x AS DATE)) < 100
         AND year(TRY_CAST(x AS DATE)) + 2000 BETWEEN 2010 AND year(current_date) + 1
            THEN (TRY_CAST(x AS DATE) + to_years(2000))::DATE
        ELSE NULL
    END);
"""


def crear_macros(con: duckdb.DuckDBPyConnection) -> None:
    ejecutar_script(con, _MACROS_SQL)


# ---------------------------------------------------------------------------
# Entidades
# ---------------------------------------------------------------------------
def build_entidades(con: duckdb.DuckDBPyConnection) -> None:
    from ingest import hacienda_eell

    ent = hacienda_eell.entidades_cv()  # noqa: F841 - usado por DuckDB
    con.execute("CREATE OR REPLACE TABLE entidades AS SELECT * FROM ent")
    _nombre_clave(con)


# ---------------------------------------------------------------------------
# Presupuestos de entidades locales (Hacienda / CONPREL)
# ---------------------------------------------------------------------------
def build_presupuestos(con: duckdb.DuckDBPyConnection) -> None:
    from ingest import hacienda_eell

    partes = []
    for d in sorted((RAW / "hacienda_eell").glob("*_cv")):
        if not (d / "_ok").exists():
            continue
        tipo = "Liquidaciones" if d.name.startswith("Liquidaciones") else "Presupuestos"
        anio = int(d.name.removeprefix(tipo).removesuffix("_cv"))
        partes.append(hacienda_eell.normalizar(hacienda_eell.cargar_tablas(d), anio, tipo))
    if not partes:
        print("  (sin extractos de Hacienda)")
        return
    pres = pl.concat(partes, how="diagonal_relaxed")  # noqa: F841
    con.execute("CREATE OR REPLACE TABLE presupuestos_eell AS SELECT * FROM pres")


# ---------------------------------------------------------------------------
# Presupuesto de la Generalitat
# ---------------------------------------------------------------------------
def build_presupuesto_gva(con: duckdb.DuckDBPyConnection) -> None:
    """``presupuesto_gva``: ejecución de la Generalitat en formato largo.

    - 2019-2025: Sindicatura (Cuenta General, por capítulo y por sección) y Hacienda
      (consolidado), distinguidos por ``fuente``.
    - 2024-2026: NEFIS (dadesobertes.gva.es), con mayor detalle (programa, concepto).
    Las fuentes se solapan: no se deben sumar entre sí (filtrar por ``fuente``).
    """
    import datetime as dt

    from ingest import gva_ckan, gva_historico

    partes = [gva_historico.cargar_historico(range(2019, dt.date.today().year))]
    for anio in range(2024, dt.date.today().year + 1):
        for tipo in ("gasto", "ingreso"):
            try:
                partes.append(gva_ckan.cargar_ejecucion_gva(anio, tipo))
            except Exception as e:  # noqa: BLE001 - un año aún no publicado no debe parar el resto
                print(f"  (NEFIS {anio} {tipo} no disponible: {type(e).__name__})")
    df = pl.concat(partes, how="diagonal_relaxed")  # noqa: F841
    con.execute("CREATE OR REPLACE TABLE presupuesto_gva AS SELECT * FROM df")


# ---------------------------------------------------------------------------
# Registro Oficial de Contratos de la Generalitat (REGCON, vía GVA Oberta)
# ---------------------------------------------------------------------------
_REGCON_SQL = """
CREATE OR REPLACE TABLE regcon AS
-- Un registro puede venir en el dataset general y en el de la DANA: se conserva la fila
-- del general, pero la marca DANA y la fecha de emergencia se toman de cualquiera de las dos.
SELECT * EXCLUDE (rn, fecha_emergencia), fecha_emergencia_any AS fecha_emergencia FROM (
    SELECT *, row_number() OVER (PARTITION BY registro_id
                                 ORDER BY (fuente = 'eco-gvo-contratos') DESC) AS rn,
           bool_or(fuente = 'eco-contratos-dana') OVER (PARTITION BY registro_id) AS dana,
           max(fecha_emergencia) OVER (PARTITION BY registro_id) AS fecha_emergencia_any
    FROM read_json('{path}', format='newline_delimited', union_by_name=true,
                   sample_size=-1)
) WHERE rn = 1;

-- Misma forma que ``contratos`` (PLACSP) para reutilizar indicadores y comparaciones.
-- Los contratos basados en acuerdos marco o sistemas dinámicos se registran uno a uno
-- desde 2024: se marcan como 'derivado' para excluirlos de las tasas.
CREATE OR REPLACE VIEW contratos_regcon AS
SELECT
    registro_id AS id,
    CASE WHEN clase_de_contrato LIKE 'Menor%' THEN 'menores' ELSE 'licitaciones' END AS feed,
    coalesce(organo, '') || ' | ' || coalesce(unidad, '') AS organo_id,
    coalesce(organo, '') || CASE WHEN unidad IS NOT NULL THEN ' — ' || unidad ELSE '' END
      AS organo_nombre,
    organo AS organo_superior,
    'GVA' AS administracion, 'autonomica' AS ambito,
    lugar_ejecucion AS provincia,
    objeto, tipo AS tipo_contrato,
    CASE
        WHEN procedimiento ILIKE '%acuerdo marco%' OR procedimiento ILIKE '%sistema din%'
          THEN 'Derivado de acuerdo marco'
        WHEN clase_de_contrato LIKE 'Menor%' THEN 'Contrato menor'
        WHEN procedimiento ILIKE '%simplificado%' THEN 'Abierto simplificado'
        WHEN procedimiento = 'Abierto' THEN 'Abierto'
        WHEN procedimiento = 'Restringido' THEN 'Restringido'
        WHEN procedimiento ILIKE '%negociado%' THEN 'Negociado sin publicidad'
        WHEN procedimiento ILIKE '%negociaci%n%' THEN 'Licitación con negociación'
        ELSE coalesce(procedimiento, 'Sin informar')
    END AS procedimiento,
    procedimiento AS procedimiento_original,
    CASE tipo_tramitacion WHEN 'Urgente' THEN '2' WHEN 'De Emergencia' THEN '3' ELSE '1' END
      AS tramitacion_code,
    num_licitadores::INT AS n_ofertas_max,
    valor_estimado_sin_iva AS valor_estimado,
    importe_licit_sin_iva AS presupuesto_sin_iva,
    imp_adjud_sin_iva AS importe_adjudicacion_sin_iva,
    imp_total_adjud AS importe_adjudicacion_con_iva,
    imp_total_final_contrato AS importe_final_con_iva,
    fecha_ok(fecha_adjudicacion) AS fecha_adjudicacion,
    coalesce(fecha_ok(fecha_adjudicacion), fecha_ok(fecha_formalizacion),
             make_date(anio::INT, 1, 1)) AS fecha_ref,
    finan_con_fondos_europeos = 'Sí' AS fondos_europeos,
    causa_de_resolucion,
    url_placsp,
    dana
FROM regcon;

CREATE OR REPLACE VIEW adjudicaciones_regcon AS
SELECT registro_id AS contrato_id, adjudicatario_nombre, adjudicatario_nif
FROM regcon WHERE adjudicatario_nif IS NOT NULL;
"""


def build_regcon(con: duckdb.DuckDBPyConnection) -> None:
    # regcon_2019_AAAA.jsonl: el último año cambia cada enero.
    files = sorted((RAW / "gva_oberta").glob("regcon_2019_*.jsonl"))
    if not files:
        print("  (sin REGCON)")
        return
    ejecutar_script(con, _REGCON_SQL.format(path=files[-1]))


# ---------------------------------------------------------------------------
# Contratos (PLACSP)
# ---------------------------------------------------------------------------
_CONTRATOS_SQL = """
CREATE OR REPLACE TABLE contratos_raw AS
SELECT * FROM read_json(
    {files}, format='newline_delimited', union_by_name=true,
    sample_size=-1, maximum_object_size=67108864, filename=true
);

-- Una fila por expediente: la versión más reciente.
CREATE OR REPLACE TABLE contratos AS
WITH dedup AS (
    SELECT *, row_number() OVER (PARTITION BY id ORDER BY updated DESC) AS rn
    FROM contratos_raw
)
SELECT
    id,
    CASE WHEN filename LIKE '%/menores/%' THEN 'menores' ELSE 'licitaciones' END AS feed,
    link, updated::TIMESTAMPTZ AS updated, expediente, estado_code, estado,
    organo.nombre        AS organo_nombre,
    organo.nif           AS organo_nif,
    organo.dir3          AS organo_dir3,
    organo.id_plataforma AS organo_id,
    organo.municipio     AS organo_municipio,
    organo.codigo_postal AS organo_cp,
    organo.jerarquia     AS organo_jerarquia,
    CASE
        WHEN list_contains(organo.jerarquia, 'ENTIDADES LOCALES') THEN 'local'
        WHEN cv_motivo = 'cp' THEN 'estatal_en_cv'
        ELSE 'autonomica'
    END AS ambito,
    CASE substr(organo.codigo_postal, 1, 2)
        WHEN '03' THEN 'Alicante' WHEN '12' THEN 'Castellón' WHEN '46' THEN 'Valencia'
    END AS provincia,
    objeto, tipo_contrato_code, tipo_contrato, subtipo_code,
    procedimiento_code, procedimiento, tramitacion_code, tramitacion,
    sujeto_regulacion_armonizada,
    cpv, cpv[1] AS cpv_principal, substr(cpv[1], 1, 2) AS cpv_division,
    presupuesto_sin_iva, presupuesto_con_iva, valor_estimado,
    importe_adjudicacion_sin_iva,
    n_ofertas_min, n_ofertas_max,
    fecha_ok(fecha_publicacion)                AS fecha_publicacion,
    fecha_ok(fecha_fin_ofertas)                AS fecha_fin_ofertas,
    fecha_ok(fecha_adjudicacion)               AS fecha_adjudicacion,
    fecha_ok(fecha_formalizacion)              AS fecha_formalizacion,
    len(adjudicatarios) AS n_adjudicatarios,
    len(lotes)          AS n_lotes,
    len(modificaciones) AS n_modificaciones,
    cv_motivo
FROM dedup WHERE rn = 1;

-- Importe adjudicado sin duplicados: el parser suma todos los resultados de la entrada,
-- pero un mismo lote puede aparecer varias veces (adjudicado y después formalizado; la UTE
-- y cada una de sus empresas). Se toma el máximo por lote y se suman los lotes; no
-- cuentan los resultados desiertos, desistidos o renunciados. Inflaba unos 1.000 M€.
CREATE OR REPLACE TEMP TABLE _resultados AS
WITH d AS (
    SELECT id, resultados,
           row_number() OVER (PARTITION BY id ORDER BY updated DESC) AS rn
    FROM contratos_raw),
u AS (SELECT id, unnest(resultados) AS r FROM d WHERE rn = 1 AND len(resultados) > 0),
l AS (
    SELECT id, coalesce(r.lote, '_') AS lote, count(*) AS n,
           max(r.importe_sin_iva) FILTER (WHERE coalesce(r.resultado_code, '')
                                          NOT IN ('3', '4', '5', '6', '7')) AS imp,
           max(r.importe_con_iva) FILTER (WHERE coalesce(r.resultado_code, '')
                                          NOT IN ('3', '4', '5', '6', '7')) AS imp_iva,
           max(r.oferta_maxima) AS oferta_maxima
    FROM u GROUP BY 1, 2)
SELECT id, sum(n) AS n_resultados, sum(imp) AS imp, sum(imp_iva) AS imp_iva,
       max(imp) AS max_imp_resultado, max(oferta_maxima) AS oferta_maxima
FROM l GROUP BY id;

ALTER TABLE contratos ADD COLUMN importe_adjudicacion_sumado DOUBLE;
ALTER TABLE contratos ADD COLUMN importe_adjudicacion_con_iva DOUBLE;
ALTER TABLE contratos ADD COLUMN n_resultados INTEGER;
ALTER TABLE contratos ADD COLUMN max_importe_resultado_sin_iva DOUBLE;
ALTER TABLE contratos ADD COLUMN oferta_maxima DOUBLE;
UPDATE contratos c SET importe_adjudicacion_sumado = c.importe_adjudicacion_sin_iva,
       importe_adjudicacion_sin_iva = r.imp, importe_adjudicacion_con_iva = r.imp_iva,
       n_resultados = r.n_resultados, max_importe_resultado_sin_iva = r.max_imp_resultado,
       oferta_maxima = r.oferta_maxima
FROM _resultados r WHERE r.id = c.id;

-- Fecha de referencia del contrato para asignarlo a un periodo.
ALTER TABLE contratos ADD COLUMN fecha_ref DATE;
UPDATE contratos SET fecha_ref = coalesce(fecha_adjudicacion, fecha_formalizacion,
                                          fecha_publicacion, updated::DATE);

CREATE OR REPLACE TABLE adjudicaciones AS
WITH dedup AS (
    SELECT id, adjudicatarios, row_number() OVER (PARTITION BY id ORDER BY updated DESC) AS rn
    FROM contratos_raw
)
SELECT id AS contrato_id, a.nombre AS adjudicatario_nombre, a.nif AS adjudicatario_nif_raw,
       a.nif_norm AS adjudicatario_nif
FROM dedup, unnest(adjudicatarios) AS t(a)
WHERE rn = 1;

CREATE OR REPLACE TABLE modificaciones AS
WITH dedup AS (
    SELECT id, modificaciones, row_number() OVER (PARTITION BY id ORDER BY updated DESC) AS rn
    FROM contratos_raw
)
SELECT id AS contrato_id, unnest(modificaciones, recursive := true)
FROM dedup WHERE rn = 1 AND len(modificaciones) > 0;

DROP TABLE contratos_raw;

-- Vinculación órgano -> municipio por NIF del ayuntamiento (P + provincia + municipio...).
ALTER TABLE contratos ADD COLUMN codigo_ine VARCHAR;
UPDATE contratos c SET codigo_ine = e.codigo_ine FROM entidades e WHERE c.organo_nif = e.nif;

-- Organismos autónomos y entes municipales: en la jerarquía de PLACSP el municipio es el
-- nivel inmediatamente anterior a 'Ayuntamientos' ([Ente, Municipio, Ayuntamientos,
-- Provincia, ...]). No se usan otros niveles: la provincia se llama igual que la capital.
UPDATE contratos c SET codigo_ine = m.codigo_ine
FROM (SELECT id, organo_jerarquia[list_position(organo_jerarquia, 'Ayuntamientos') - 1] AS nivel
      FROM contratos
      WHERE codigo_ine IS NULL AND ambito = 'local'
        AND list_position(organo_jerarquia, 'Ayuntamientos') > 1) j
JOIN municipio_claves m ON m.k = nombre_clave(j.nivel)
WHERE c.id = j.id AND c.codigo_ine IS NULL;

-- Administración a la que pertenece el órgano (clave común con subvenciones):
-- código INE del municipio, DIPPP para las diputaciones o GVA.
ALTER TABLE contratos ADD COLUMN administracion VARCHAR;
UPDATE contratos SET administracion = CASE
    WHEN organo_dir3 IN ('L02000003', 'L02000012', 'L02000046')
      THEN 'DIP' || substr(organo_dir3, 8, 2)
    WHEN len(list_filter(organo_jerarquia, lambda x: x LIKE 'Diputación Provincial de%')) > 0
      THEN 'DIP' || CASE
          WHEN list_contains(organo_jerarquia, 'Diputación Provincial de Alicante') THEN '03'
          WHEN list_contains(organo_jerarquia, 'Diputación Provincial de Castellón') THEN '12'
          ELSE '46' END
    WHEN codigo_ine IS NOT NULL THEN codigo_ine
    WHEN ambito = 'autonomica' THEN 'GVA'
END;
"""


def build_contratos(con: duckdb.DuckDBPyConnection) -> None:
    files = sorted(glob.glob(str(RAW / "placsp" / "cv" / "*" / "*.jsonl.gz")))
    if not files:
        print("  (sin extractos PLACSP)")
        return
    ejecutar_script(con, _CONTRATOS_SQL.format(files=files))


# ---------------------------------------------------------------------------
# Subvenciones (BDNS)
# ---------------------------------------------------------------------------
_SUBVENCIONES_SQL = """
CREATE OR REPLACE TABLE convocatorias AS
SELECT * EXCLUDE (rn) FROM (
    SELECT *, row_number() OVER (PARTITION BY num_convocatoria ORDER BY id DESC) AS rn
    FROM read_json('{detalles}', format='newline_delimited', union_by_name=true,
                   sample_size=-1)
) WHERE rn = 1;

CREATE OR REPLACE TABLE subvenciones AS
SELECT DISTINCT ON (s.id)
    s.id, s.cod_concesion,
    fecha_ok(s.fecha_concesion)         AS fecha_concesion,
    fecha_ok(s.fecha_alta)              AS fecha_alta,
    s.beneficiario_nif, s.beneficiario_nombre,
    -- NIF enmascarado (desde 2025) o con forma de DNI/NIE: persona física.
    coalesce(s.persona_fisica, FALSE)
      OR regexp_matches(coalesce(s.beneficiario_nif, ''), '^([0-9]{{8}}|[XYZ][0-9]{{7}})[A-Z]$')
      AS persona_fisica,
    s.importe::DOUBLE AS importe, s.ayuda_equivalente::DOUBLE AS ayuda_equivalente,
    s.instrumento, s.num_convocatoria::VARCHAR AS num_convocatoria, s.convocatoria,
    s.nivel1, s.nivel2, s.nivel3,
    CASE s.nivel1 WHEN 'AUTONOMICA' THEN 'autonomica' WHEN 'LOCAL' THEN 'local'
                  ELSE 'otros' END AS ambito,
    c.tipo_convocatoria, c.concesion_directa, c.instrumental, c.nominativa, c.finalidad,
    s.url_bases
FROM read_json({files}, format='newline_delimited', union_by_name=true, sample_size=-1) s
LEFT JOIN convocatorias c ON c.num_convocatoria::VARCHAR = s.num_convocatoria::VARCHAR;

-- Programas masivos (líneas regladas con miles de beneficiarios: PAC, bonos, DANA…) y
-- ayudas vinculadas a la DANA de octubre de 2024, para analizarlos por separado.
ALTER TABLE subvenciones ADD COLUMN programa_masivo BOOLEAN;
ALTER TABLE subvenciones ADD COLUMN dana BOOLEAN;
UPDATE subvenciones s SET programa_masivo = coalesce(m.n >= {masivo}, false),
    dana = regexp_matches(upper(strip_accents(coalesce(s.convocatoria, ''))),
                          '\bDANA\b|CODANA|INUNDACI|DEPRESION AISLADA')
FROM (SELECT num_convocatoria, count(*) AS n FROM subvenciones GROUP BY 1) m
WHERE m.num_convocatoria IS NOT DISTINCT FROM s.num_convocatoria;

-- Municipio de la entidad local concedente (nivel2 = nombre del municipio en mayúsculas).
ALTER TABLE subvenciones ADD COLUMN codigo_ine VARCHAR;
UPDATE subvenciones s SET codigo_ine = m.codigo_ine
FROM (SELECT DISTINCT nivel2, unnest(string_split(nivel2, '/')) AS parte
      FROM subvenciones WHERE ambito = 'local') p
JOIN municipio_claves m ON m.k = nombre_clave(p.parte)
WHERE s.ambito = 'local' AND s.nivel2 = p.nivel2;

ALTER TABLE subvenciones ADD COLUMN administracion VARCHAR;
UPDATE subvenciones SET administracion = CASE
    WHEN upper(strip_accents(nivel2)) LIKE 'DIPUTACION%ALICANTE%' THEN 'DIP03'
    WHEN upper(strip_accents(nivel2)) LIKE 'DIPUTACION%CASTELL%' THEN 'DIP12'
    WHEN upper(strip_accents(nivel2)) LIKE 'DIPUTACION%VALENCIA%' THEN 'DIP46'
    WHEN codigo_ine IS NOT NULL THEN codigo_ine
    WHEN ambito = 'autonomica' THEN 'GVA'
END;
"""


def _nombre_clave(con: duckdb.DuckDBPyConnection) -> None:
    """Macro ``nombre_clave`` (un nombre: sin tildes, mayúsculas, con el artículo pospuesto
    al principio: "Vila Joiosa, la" -> "LA VILA JOIOSA") y tabla ``municipio_claves`` con
    todas las variantes de cada municipio (las dos lenguas, en el INE y en el DIR3)."""
    con.execute(
        r"""CREATE OR REPLACE MACRO nombre_clave(s) AS (
            WITH t AS (SELECT upper(strip_accents(trim(s))) AS u)
            SELECT CASE
                WHEN regexp_matches(u, ',\s*(EL|LA|LOS|LAS|L''|ELS|LES)$')
                THEN regexp_extract(u, ',\s*(EL|LA|LOS|LAS|L''|ELS|LES)$', 1)
                     || CASE WHEN u LIKE '%''' THEN '' ELSE ' ' END
                     || regexp_replace(u, ',\s*(EL|LA|LOS|LAS|L''|ELS|LES)$', '')
                ELSE u END FROM t)"""
    )
    con.execute(
        r"""CREATE OR REPLACE TABLE municipio_claves AS
            SELECT DISTINCT codigo_ine, nombre_clave(parte) AS k FROM (
                SELECT codigo_ine, unnest(string_split(nombre, '/')) AS parte FROM entidades
                UNION ALL
                SELECT codigo_ine, unnest(string_split(
                    regexp_replace(nombre_dir3, '^Ayuntamiento de ', '', 'i'), '/'))
                FROM entidades WHERE nombre_dir3 IS NOT NULL)"""
    )


PROGRAMA_MASIVO_MIN = 1000  # concesiones por convocatoria


def build_subvenciones(con: duckdb.DuckDBPyConnection) -> None:
    files = sorted(glob.glob(str(RAW / "bdns" / "concesiones_*.jsonl")))
    detalles = RAW / "bdns" / "convocatorias_detalle.jsonl"
    if not files or not detalles.exists():
        print("  (sin concesiones o sin detalles de convocatorias BDNS)")
        return
    _nombre_clave(con)
    ejecutar_script(
        con, _SUBVENCIONES_SQL.format(files=files, detalles=detalles, masivo=PROGRAMA_MASIVO_MIN)
    )


# ---------------------------------------------------------------------------
# Municipios afectados por la DANA de octubre de 2024
# ---------------------------------------------------------------------------
def build_municipios_dana(con: duckdb.DuckDBPyConnection) -> None:
    """``municipios_dana``: listado oficial de municipios afectados por la DANA del
    29-10-2024 (Decretos 163/2024 y 164/2024 y ampliaciones; capas del ICV, ver
    ``ingest.dana_municipios``): 103 municipios, todos de la provincia de Valencia, con la
    tanda de inclusión y el nivel de riesgo por inundación. Sirve para separar el efecto de
    la reconstrucción en los indicadores.

    ``municipios_dana_bdns`` conserva la aproximación anterior (ayuntamientos que reciben
    ayudas DANA en la BDNS), más amplia: incluye municipios de Castellón con daños menores."""
    _municipios_dana_bdns(con)
    path = ROOT / "data" / "semillas" / "dana" / "municipios_afectados.csv"
    if not path.exists():
        print("  (sin listado oficial: se usa la aproximación de la BDNS)")
        con.execute("CREATE OR REPLACE TABLE municipios_dana AS SELECT * FROM municipios_dana_bdns")
        return
    con.execute(
        f"""CREATE OR REPLACE TABLE municipios_dana AS
            SELECT * FROM read_csv('{path}', types={{'codigo_ine': 'VARCHAR'}})"""
    )


def _municipios_dana_bdns(con: duckdb.DuckDBPyConnection) -> None:
    """``municipios_dana_bdns``: municipios beneficiarios (por NIF del ayuntamiento) de alguna
    ayuda de la BDNS cuya convocatoria cita la DANA (palabra completa: no "ciudaDANA") y
    va dirigida a zonas afectadas, a la recuperación o a paliar daños, desde el 29-10-2024."""
    files = sorted(glob.glob(str(RAW / "bdns" / "concesiones_202[4-9]*.jsonl")))
    if not files:
        print("  (sin concesiones BDNS)")
        con.execute(
            "CREATE OR REPLACE TABLE municipios_dana_bdns (codigo_ine VARCHAR, nombre VARCHAR)"
        )
        return
    con.execute(
        f"""CREATE OR REPLACE TABLE municipios_dana_bdns AS
            SELECT e.codigo_ine, any_value(e.nombre) AS nombre,
                   count(DISTINCT s.num_convocatoria) AS n_convocatorias,
                   sum(s.importe) AS importe, min(s.fecha_concesion::DATE) AS primera
            FROM read_json({files}, format='newline_delimited', union_by_name=true,
                           sample_size=-1) s
            JOIN entidades e ON e.nif = s.beneficiario_nif
            WHERE regexp_matches(upper(strip_accents(s.convocatoria)), '\\bDANA\\b')
              AND regexp_matches(upper(strip_accents(s.convocatoria)),
                                 'AFECTAD|RECUPERACI|PALIAR|DANOS|RECONSTRUCCI')
              AND s.fecha_concesion::DATE >= DATE '2024-10-29'
            GROUP BY e.codigo_ine"""
    )


# ---------------------------------------------------------------------------
# Empresas (BORME)
# ---------------------------------------------------------------------------
def build_empresas(con: duckdb.DuckDBPyConnection) -> None:
    """Tablas ``borme_inscripciones``, ``empresas`` (una por hoja registral) y
    ``empresas_alias`` (clave de denominación -> hoja, incluidas denominaciones anteriores)."""
    import json

    from normalize.empresas import clave_empresa

    files = sorted(glob.glob(str(RAW / "borme" / "*" / "*.jsonl")))
    if not files:
        print("  (sin BORME)")
        return
    ins, alias, cargos = [], [], []
    for f in files:
        for line in open(f, encoding="utf-8"):
            r = json.loads(line)
            hoja = r.get("hoja_registral")
            if not hoja:
                continue
            const = r.get("constitucion") or {}
            ins.append(
                {
                    "hoja": hoja,
                    "provincia": r.get("provincia"),
                    "empresa": r.get("empresa"),
                    "fecha_borme": r.get("fecha_borme"),
                    "fecha_inscripcion": r.get("fecha_inscripcion"),
                    "tipos_acto": r.get("tipos_acto") or [],
                    "constitucion": "Constitución" in (r.get("tipos_acto") or []),
                    "capital": const.get("capital"),
                    "objeto_social": const.get("objeto_social"),
                    "domicilio": const.get("domicilio"),
                    "documento": r.get("documento"),
                }
            )
            alias.append((clave_empresa(r.get("empresa")), hoja, r.get("fecha_borme")))
            for a in r.get("actos") or []:
                if a.get("tipo") == "Cambio de denominación social":
                    alias.append((clave_empresa(a.get("texto")), hoja, r.get("fecha_borme")))
            for tipo in ("nombramientos", "ceses"):
                for c in r.get(tipo) or []:
                    cargos.append(
                        (hoja, tipo, c.get("cargo"), c.get("nombre"), r.get("fecha_borme"))
                    )
    ins_df = pl.DataFrame(ins, infer_schema_length=None)  # noqa: F841
    alias_df = pl.DataFrame(  # noqa: F841
        alias, schema=["clave", "hoja", "fecha_borme"], orient="row"
    ).drop_nulls("clave")
    cargos_df = pl.DataFrame(  # noqa: F841
        cargos, schema=["hoja", "tipo", "cargo", "nombre", "fecha_borme"], orient="row"
    )
    con.execute(
        """CREATE OR REPLACE TABLE borme_inscripciones AS
           SELECT * REPLACE (fecha_borme::DATE AS fecha_borme,
                             TRY_CAST(fecha_inscripcion AS DATE) AS fecha_inscripcion)
           FROM ins_df"""
    )
    con.execute(
        """CREATE OR REPLACE TABLE empresas_alias AS
           SELECT clave, hoja, min(fecha_borme::DATE) AS desde
           FROM alias_df GROUP BY ALL"""
    )
    con.execute(
        """CREATE OR REPLACE TABLE borme_cargos AS
           SELECT * REPLACE (fecha_borme::DATE AS fecha_borme) FROM cargos_df"""
    )
    con.execute(
        """CREATE OR REPLACE TABLE empresas AS
           SELECT hoja, arg_max(empresa, fecha_borme) AS denominacion,
                  any_value(provincia) AS provincia,
                  min(coalesce(fecha_inscripcion, fecha_borme)) FILTER (WHERE constitucion)
                    AS fecha_constitucion,
                  any_value(capital) FILTER (WHERE constitucion) AS capital,
                  any_value(objeto_social) FILTER (WHERE constitucion) AS objeto_social,
                  count(*) AS n_inscripciones,
                  min(fecha_borme) AS primera_aparicion
           FROM borme_inscripciones GROUP BY hoja"""
    )


# ---------------------------------------------------------------------------
# Corpus legal
# ---------------------------------------------------------------------------
def build_regia(con: duckdb.DuckDBPyConnection) -> None:
    """Registro de Grupos de Interés de la CV (REGIA): reuniones con altos cargos.

    ``regia_reuniones`` (una fila por reunión), ``regia_grupos`` (grupos de interés
    asistentes, con NIF) y ``regia_cargos`` (cargos de la Generalitat asistentes)."""
    path = RAW / "gva_oberta" / "regia_actividades.jsonl"
    if not path.exists():
        print("  (sin REGIA)")
        return
    ejecutar_script(
        con,
        f"""
        CREATE OR REPLACE TEMP TABLE _regia AS
        SELECT * FROM read_json('{path}', format='newline_delimited', sample_size=-1);
        CREATE OR REPLACE TABLE regia_reuniones AS
        SELECT DISTINCT ON (id_reunion) id_reunion, fecha_ok(fecha) AS fecha, tipo,
               asuntos, huella_normativa, array_to_string(cargos, '; ') AS cargos
        FROM _regia ORDER BY id_reunion;
        CREATE OR REPLACE TABLE regia_grupos AS
        SELECT DISTINCT id_reunion, upper(trim(g.nif)) AS nif, trim(g.nombre) AS nombre,
               g.num_regia
        FROM (SELECT id_reunion, unnest(grupos) AS g FROM _regia)
        WHERE g.nif IS NOT NULL AND trim(g.nif) <> '';
        CREATE OR REPLACE TABLE regia_cargos AS
        SELECT DISTINCT id_reunion, trim(c) AS cargo
        FROM (SELECT id_reunion, unnest(cargos) AS c FROM _regia);
        """,
    )


def build_registros(con: duckdb.DuckDBPyConnection) -> None:
    """Fundaciones, asociaciones y cooperativas inscritas en los registros de la GVA."""
    path = RAW / "registros" / "entidades_sociales.parquet"
    if not path.exists():
        print("  (sin registros de entidades)")
        return
    con.execute(f"CREATE OR REPLACE TABLE entidades_sociales AS SELECT * FROM '{path}'")


def build_subvenciones_gva(con: duckdb.DuckDBPyConnection) -> None:
    """Ayudas concedidas por la Generalitat según GVA Oberta (con pagos y reintegros)."""
    files = sorted(glob.glob(str(RAW / "gva_subv" / "*.parquet")))
    if not files:
        print("  (sin ayudas de GVA Oberta)")
        return
    con.execute(
        f"""CREATE OR REPLACE TABLE subvenciones_gva AS
            SELECT *, beneficiario_nif IS NULL AS persona_fisica,
                   tipo_concesion = 'Directa' AS concesion_directa,
                   regexp_extract(filename, '(\\d{{6}})\\.parquet$', 1) AS fichero_mes
            FROM read_parquet({files}, union_by_name=true, filename=true)"""
    )


def build_electoral(con: duckdb.DuckDBPyConnection) -> None:
    """Partido gobernante por municipio y legislatura (ICV) y resultados locales."""
    d = RAW / "electoral"
    if not (d / "partido_gobernante.csv").exists():
        print("  (sin datos electorales)")
        return
    con.execute(
        f"""CREATE OR REPLACE TABLE gobierno_municipal AS
            SELECT * FROM read_csv('{d / "partido_gobernante.csv"}',
                                   types={{'cod_ine': 'VARCHAR'}})"""
    )
    con.execute(
        f"""CREATE OR REPLACE TABLE elecciones_locales AS
            SELECT * FROM read_csv('{d / "locales.csv"}', types={{'cod_ine': 'VARCHAR'}})"""
    )


def build_ted(con: duckdb.DuckDBPyConnection) -> None:
    """Anuncios de TED (contratos armonizados) con comprador o ejecución en la CV."""
    import gzip
    import json

    from ingest import ted

    files = sorted(glob.glob(str(RAW / "ted" / "*.jsonl.gz")))
    if not files:
        print("  (sin TED)")
        return
    filas = []
    for f in files:
        with gzip.open(f, "rt", encoding="utf-8") as fh:
            filas.extend(ted.normalizar(json.loads(linea)) for linea in fh if linea.strip())
    df = pl.DataFrame(filas, infer_schema_length=None)  # noqa: F841
    con.execute("CREATE OR REPLACE TABLE ted AS SELECT * FROM df")
    ejecutar_script(con, _TED_IMPORTES_SQL)


# El importe de los anuncios de adjudicación de TED no se puede sumar tal cual:
# - en los acuerdos marco es el techo teórico del acuerdo (hasta decenas de miles de millones
#   en los nacionales de TRAGSA, INGESA o la central de compras del Estado), no un gasto;
# - hay errores de unidades en origen (p. ej. 12.000 M€ con un valor estimado de 12 M€);
# - el total declarado a veces no cuadra con la suma de las ofertas ganadoras;
# - un mismo procedimiento se republica a veces con el mismo importe (correcciones).
# ``importe_limpio`` deja NULL esos casos y ``duplicado`` marca las republicaciones.
_TED_IMPORTES_SQL = """
ALTER TABLE ted ADD COLUMN IF NOT EXISTS marco BOOLEAN;
UPDATE ted SET marco = coalesce(acuerdo_marco, FALSE)
    OR regexp_matches(coalesce(titulo, ''),
                      '(?i)acuerdo[s]? marco|acord[s]? marc|framework agreement');
ALTER TABLE ted ADD COLUMN IF NOT EXISTS duplicado BOOLEAN;
UPDATE ted SET duplicado = FALSE;
UPDATE ted SET duplicado = TRUE
FROM (SELECT publicacion FROM (
        SELECT publicacion, row_number() OVER (
                 PARTITION BY id_procedimiento, importe_adjudicado
                 ORDER BY fecha_publicacion DESC, publicacion DESC) AS rn
        FROM ted
        WHERE tipo_formulario = 'result' AND id_procedimiento IS NOT NULL
          AND importe_adjudicado IS NOT NULL)
      WHERE rn > 1) d
WHERE ted.publicacion = d.publicacion;
ALTER TABLE ted ADD COLUMN IF NOT EXISTS importe_limpio DOUBLE;
UPDATE ted SET importe_limpio = CASE
    WHEN tipo_formulario <> 'result' OR marco OR duplicado THEN NULL
    WHEN valor_estimado > 0 AND importe_adjudicado > 10 * valor_estimado THEN NULL
    -- Importe muy superior a la suma de las ofertas ganadoras (p. ej. 58.723 M€ frente a
    -- 113 M€ en un suministro de medicamentos): el total declarado no es fiable.
    WHEN importe_ofertas_ganadoras IS NOT NULL
         AND importe_adjudicado > 10 * importe_ofertas_ganadoras THEN NULL
    ELSE importe_adjudicado END;
"""


def build_control_interno(con: duckdb.DuckDBPyConnection) -> None:
    """Informes de control interno de EELL de la Sindicatura (reparos: ACO, OFP, AI)."""
    path = RAW / "sindicatura" / "control_intern.csv"
    if not path.exists():
        # sindicom.gva.es no responde desde GitHub Actions: copia versionada en el repositorio
        # (solo entidades públicas), que se actualiza al descargar en local.
        path = ROOT / "data" / "semillas" / "sindicatura" / "control_intern.csv"
    if not path.exists():
        print("  (sin informes de control interno)")
        return
    con.execute(
        f"""CREATE OR REPLACE TABLE control_interno_eell AS
            SELECT * FROM read_csv('{path}', types={{'codigo_ine': 'VARCHAR'}})"""
    )


def build_altos_cargos(con: duckdb.DuckDBPyConnection) -> None:
    """Altos cargos de la Generalitat (DOGV/BOE, ``ingest.altos_cargos``): nombramientos y
    ceses, periodos en el cargo y retribuciones por categoría (leyes de presupuestos). Se
    leen de data/raw o, si faltan, de la copia versionada en data/semillas/altos_cargos."""
    for nombre, tabla in (
        ("periodos", "altos_cargos_periodos"),
        ("nombramientos", "altos_cargos_actos"),
        ("retribuciones", "altos_cargos_retribuciones"),
    ):
        path = RAW / "altos_cargos" / f"{nombre}.jsonl"
        if not path.exists():
            path = ROOT / "data" / "semillas" / "altos_cargos" / f"{nombre}.jsonl"
        if not path.exists():
            print(f"  (sin {nombre} de altos cargos)")
            continue
        con.execute(
            f"""CREATE OR REPLACE TABLE {tabla} AS
                SELECT * FROM read_json('{path}', format='newline_delimited',
                                        union_by_name=true, sample_size=-1)"""
        )


def build_declaraciones(con: duckdb.DuckDBPyConnection) -> None:
    """Declaraciones de actividades y bienes de diputados de Les Corts (BOCV,
    ``ingest.declaraciones_bienes``). Solo en local: no se versionan. Tablas planas de
    actividades y participaciones societarias declaradas."""
    path = RAW / "declaraciones" / "declaraciones.jsonl"
    if not path.exists():
        print("  (sin declaraciones)")
        return
    con.execute(
        f"""CREATE OR REPLACE TABLE declaraciones AS
            SELECT row_number() OVER () AS declaracion_id, *
            FROM read_json('{path}', format='newline_delimited', union_by_name=true,
                           sample_size=-1)"""
    )
    con.execute(
        """CREATE OR REPLACE TABLE declaraciones_participaciones AS
           SELECT declaracion_id, persona, cargo, tipo, fecha_declaracion,
                  p.sociedad, p.nif, p.porcentaje
           FROM declaraciones, unnest(participaciones) AS t(p)"""
    )
    con.execute(
        """CREATE OR REPLACE TABLE declaraciones_actividades AS
           SELECT declaracion_id, persona, cargo, tipo, fecha_declaracion,
                  a.categoria, a.cargo AS cargo_actividad, a.entidad
           FROM declaraciones, unnest(actividades) AS t(a)"""
    )


def build_gvaoberta_manual(con: duckdb.DuckDBPyConnection) -> None:
    """Datos de GVA Oberta descargados a mano (``docs/fuentes/gvaoberta_manual.md``): agenda
    de altos cargos, convenios, compatibilidades, encargos a medios propios y retribuciones,
    procesados por ``ingest.gvaoberta_manual``, ``ingest.compatibilidades``,
    ``ingest.encargos`` e ``ingest.retribuciones``. Solo en local."""
    d = RAW / "gvaoberta_proc"
    for fichero, tabla in (
        ("agenda", "agenda_altos_cargos"),
        ("convenios", "convenios_gva"),
        ("convenios_partes", "convenios_gva_partes"),
        ("compatibilidades", "compatibilidades"),
        ("encargos", "encargos_medios_propios"),
        ("retribuciones_puestos", "retribuciones_puestos"),
        ("retribuciones_nombramientos", "retribuciones_nombramientos"),
    ):
        path = d / f"{fichero}.parquet"
        if path.exists():
            con.execute(f"CREATE OR REPLACE TABLE {tabla} AS SELECT * FROM read_parquet('{path}')")
        else:
            print(f"  (sin {fichero} de GVA Oberta)")


def build_legal(con: duckdb.DuckDBPyConnection) -> None:
    files = sorted(glob.glob(str(RAW / "legal" / "*.jsonl")))
    if not files:
        print("  (sin corpus legal)")
        return
    con.execute(
        f"""CREATE OR REPLACE TABLE articulos AS
            SELECT * FROM read_json({files}, format='newline_delimited', union_by_name=true)"""
    )


ETAPAS = {
    "entidades": build_entidades,
    "presupuestos": build_presupuestos,
    "presupuesto_gva": build_presupuesto_gva,
    "contratos": build_contratos,
    "regcon": build_regcon,
    "subvenciones": build_subvenciones,
    "municipios_dana": build_municipios_dana,
    "empresas": build_empresas,
    "regia": build_regia,
    "registros": build_registros,
    "subvenciones_gva": build_subvenciones_gva,
    "electoral": build_electoral,
    "ted": build_ted,
    "control_interno": build_control_interno,
    "legal": build_legal,
    "altos_cargos": build_altos_cargos,
    "declaraciones": build_declaraciones,
    "gvaoberta_manual": build_gvaoberta_manual,
}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--solo", nargs="+", choices=list(ETAPAS))
    a = ap.parse_args()
    with connect() as con:
        crear_macros(con)
        for nombre in a.solo or ETAPAS:
            print(f"- {nombre}", flush=True)
            ETAPAS[nombre](con)
        for (t,) in con.execute("SELECT table_name FROM duckdb_tables() ORDER BY 1").fetchall():
            n = con.execute(f'SELECT count(*) FROM "{t}"').fetchone()[0]
            print(f"  {t}: {n:,} filas")


if __name__ == "__main__":
    main()
