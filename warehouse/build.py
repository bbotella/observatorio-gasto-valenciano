"""Construye data/warehouse.duckdb a partir de los extractos de data/raw/.

Cada tabla se reconstruye por completo (idempotente). Las fuentes que aún no se han
descargado se omiten con un aviso.

Uso:  uv run python -m warehouse.build [--solo contratos presupuestos ...]
"""

from __future__ import annotations

import argparse
import glob
import re
import sys
import traceback
from pathlib import Path

import duckdb
import polars as pl

from ingest.placsp import ORDEN_ESTADOS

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

-- Duración CODICE (DurationMeasure con unitCode ANN, MON o DAY) en meses.
CREATE OR REPLACE MACRO meses(x, unidad) AS (
    TRY_CAST(x AS DOUBLE) * CASE unidad WHEN 'ANN' THEN 12 WHEN 'MON' THEN 1
                                         WHEN 'DAY' THEN 1 / 30.4375 END);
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
    ediciones = []
    for d in sorted((RAW / "hacienda_eell").glob("*_cv")):
        if not (d / "_ok").exists():
            continue
        tipo = "Liquidaciones" if d.name.startswith("Liquidaciones") else "Presupuestos"
        anio = int(d.name.removeprefix(tipo).removesuffix("_cv"))
        datos = hacienda_eell.normalizar(hacienda_eell.cargar_tablas(d), anio, tipo)
        ficha = hacienda_eell.edicion(d)
        ediciones.append(
            {
                "tipo": tipo,
                "anio": anio,
                "avance": ficha.get("avance"),
                "fecha": ficha.get("fecha"),
                "sha256": ficha.get("sha256"),
                "url": hacienda_eell.url_access(anio, tipo),
                "municipios": hacienda_eell.contar_ayuntamientos(datos, tipo),
            }
        )
        partes.append(datos)
    if not partes:
        print("  (sin extractos de Hacienda)")
        return
    pres = pl.concat(partes, how="diagonal_relaxed")  # noqa: F841
    con.execute("CREATE OR REPLACE TABLE presupuestos_eell AS SELECT * FROM pres")
    cortes = pl.DataFrame(ediciones, infer_schema_length=None)  # noqa: F841
    con.execute("CREATE OR REPLACE TABLE ediciones_conprel AS SELECT * FROM cortes")


# ---------------------------------------------------------------------------
# Presupuesto de la Generalitat
# ---------------------------------------------------------------------------
def build_presupuesto_gva(con: duckdb.DuckDBPyConnection) -> None:
    """``presupuesto_gva``: ejecución de la Generalitat en formato largo.

    - Desde 2019: Sindicatura (Cuenta General, por capítulo y por sección) y Hacienda
      (consolidado), distinguidos por ``fuente``.
    - Desde 2024: NEFIS (dadesobertes.gva.es), con mayor detalle (programa, concepto).
    Las fuentes se solapan: no se deben sumar entre sí (filtrar por ``fuente``).
    """
    import datetime as dt

    from ingest import gva_ckan, gva_historico

    partes = [gva_historico.cargar_historico()]
    for anio in range(gva_ckan.PRIMER_ANIO_NEFIS, dt.date.today().year + 1):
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
-- El registro general tiene prioridad como conjunto. Conservar TODOS sus lotes.
-- La última fecha de emergencia y el indicador DANA pueden figurar en la otra fuente.
CREATE OR REPLACE TABLE regcon_lotes AS
SELECT * EXCLUDE (fecha_emergencia),
       bool_or(fuente='eco-contratos-dana') OVER w AS dana,
       max(fecha_emergencia) OVER w AS fecha_emergencia
FROM read_json('{path}', format='newline_delimited', union_by_name=true, sample_size=-1)
WINDOW w AS (PARTITION BY registro_id)
QUALIFY fuente='eco-gvo-contratos' OR NOT bool_or(fuente='eco-gvo-contratos') OVER w;

-- Son campos del contrato, repetidos en cada fila. Un cambio de esquema que
-- los haga variar entre lotes requiere revisión antes de publicar el total.
CREATE OR REPLACE TEMP TABLE _regcon_resumen AS
WITH por_registro AS (
    SELECT registro_id,
           first(l.rowid ORDER BY fecha_ok(fecha_adjudicacion), fecha_ok(fecha_formalizacion),
                 concepto, adjudicatario_nif, hash(l)) AS elegida,
           count(*) AS filas_registro,
           count(DISTINCT adjudicatario_nif) AS n_adjudicatarios,
           count(*) - count(adjudicatario_nif) AS sin_nif,
           count(DISTINCT concepto) AS conceptos,
           count(DISTINCT codigo_cpv) AS codigos,
           count(DISTINCT fecha_ok(fecha_adjudicacion)) AS fechas_adjudicacion,
           min(fecha_ok(fecha_adjudicacion)) AS adjudicacion,
           min(fecha_ok(fecha_formalizacion)) AS formalizacion,
           sum(importe_lote_sin_iva::DECIMAL(20,2)) AS suma_lotes,
           min(imp_adjud_sin_iva)::DECIMAL(20,2) AS total,
           min(numero_de_lotes) AS lotes,
           bool_and(coalesce(importe_lote_sin_iva >= 0
                    AND importe_total_lote::DECIMAL(20,2)
                     = importe_definitivo_lote::DECIMAL(20,2), false)) AS definitivos,
           count(DISTINCT (imp_adjud_sin_iva, expediente, numero_de_lotes, organo)) AS cabeceras
    FROM regcon_lotes l GROUP BY registro_id
)
SELECT *,
    CASE
        WHEN registro_id IS NULL OR cabeceras <> 1
            THEN error('REGCON: identificador ausente o datos de contrato incompatibles')
        WHEN total IS NULL THEN 'Falta importe'
        WHEN sin_nif > 0 THEN 'Falta identificación'
        WHEN lotes > filas_registro THEN 'Faltan lotes'
        WHEN n_adjudicatarios=1 THEN 'Único'
        WHEN suma_lotes IS DISTINCT FROM total THEN 'Suma distinta'
        WHEN NOT definitivos THEN 'Importes finales distintos o incompletos'
        WHEN total <= 0 THEN 'Sin cuantía positiva'
        WHEN lotes=filas_registro AND conceptos=filas_registro THEN 'Por lotes'
        WHEN lotes=0 AND filas_registro=n_adjudicatarios THEN 'Por adjudicatario'
        ELSE 'Desglose ambiguo'
    END AS reparto
FROM por_registro;

-- Una fila por contrato. Las consultas antiguas de un único adjudicatario
-- tampoco deben leer el nombre o NIF de un lote elegido arbitrariamente.
CREATE OR REPLACE TABLE regcon AS
SELECT l.* REPLACE (
        s.adjudicacion AS fecha_adjudicacion,
        s.formalizacion AS fecha_formalizacion,
        CASE WHEN s.n_adjudicatarios=1 AND s.sin_nif=0
             THEN l.adjudicatario_nif END AS adjudicatario_nif,
        CASE WHEN s.filas_registro=1 OR (s.n_adjudicatarios=1 AND s.sin_nif=0)
             THEN l.adjudicatario_nif_original END AS adjudicatario_nif_original,
        CASE WHEN s.filas_registro=1 OR (s.n_adjudicatarios=1 AND s.sin_nif=0)
             THEN l.adjudicatario_nombre END AS adjudicatario_nombre,
        CASE WHEN s.filas_registro=1 THEN l.concepto END AS concepto,
        CASE WHEN s.codigos=1 THEN l.codigo_cpv END AS codigo_cpv,
        CASE WHEN s.filas_registro=1 THEN l.importe_lote_sin_iva END AS importe_lote_sin_iva,
        CASE WHEN s.filas_registro=1 THEN l.importe_lote_iva END AS importe_lote_iva,
        CASE WHEN s.filas_registro=1 THEN l.importe_total_lote END AS importe_total_lote,
        CASE WHEN s.filas_registro=1 THEN l.importe_definitivo_lote END AS importe_definitivo_lote
       ),
       s.filas_registro, s.n_adjudicatarios, s.sin_nif, s.fechas_adjudicacion,
       s.suma_lotes::DOUBLE AS suma_lotes, s.reparto
FROM regcon_lotes l JOIN _regcon_resumen s ON l.rowid=s.elegida;
DROP TABLE _regcon_resumen;

-- Cada línea conserva su adjudicatario. Los importes de licitación por lote
-- solo equivalen a importes adjudicados cuando se ha verificado el desglose.
CREATE OR REPLACE VIEW regcon_desglose AS
SELECT l.*, r.reparto,
       CASE WHEN r.filas_registro=1 AND r.reparto='Único' THEN r.imp_adjud_sin_iva
            WHEN r.reparto IN ('Por lotes','Por adjudicatario')
            THEN l.importe_lote_sin_iva END AS importe_atribuible
FROM regcon_lotes l JOIN regcon r USING (registro_id);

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
SELECT registro_id AS contrato_id, min(adjudicatario_nombre) AS adjudicatario_nombre,
       adjudicatario_nif,
       CASE WHEN reparto='Único' THEN max(imp_adjud_sin_iva)
            ELSE sum(importe_atribuible::DECIMAL(20,2))::DOUBLE END AS importe_atribuible,
       count(*) AS filas, reparto
FROM regcon_desglose WHERE adjudicatario_nif IS NOT NULL
GROUP BY registro_id, adjudicatario_nif, reparto;

CREATE OR REPLACE VIEW regcon_por_proveedor AS
SELECT r.registro_id, r.expediente, r.organo, r.unidad, r.objeto, r.fecha_adjudicacion,
       r.procedimiento, r.tipo_tramitacion, r.codigo_cpv, r.reparto, r.filas_registro,
       a.adjudicatario_nif, a.adjudicatario_nombre, a.importe_atribuible, a.filas
FROM regcon r JOIN adjudicaciones_regcon a ON a.contrato_id=r.registro_id;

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
_CONTRATOS_SQL = f"""
CREATE OR REPLACE TABLE contratos_raw AS
SELECT * FROM read_json(
    {{files}}, format='newline_delimited', union_by_name=true,
    sample_size=-1, maximum_object_size=67108864, filename=true
) WITH ORDINALITY;

-- Una única versión para cabecera, adjudicatarios, resultados y modificaciones.
-- Hay entradas pendientes y resueltas con idéntico updated. Desempatar una sola
-- vez por estado y, si coincide, por posición en los extractos ordenados.
CREATE OR REPLACE TEMP TABLE _versiones AS
SELECT ordinality FROM contratos_raw
QUALIFY row_number() OVER (
    PARTITION BY id ORDER BY updated::TIMESTAMPTZ DESC NULLS LAST,
        list_position({list(ORDEN_ESTADOS)}, estado_code) DESC NULLS LAST,
        ordinality DESC
) = 1;
CREATE OR REPLACE TEMP VIEW _vigentes AS
SELECT * FROM contratos_raw SEMI JOIN _versiones USING (ordinality);

-- Una fila por expediente: la versión más reciente.
CREATE OR REPLACE TABLE contratos AS
SELECT
    id,
    CASE WHEN filename LIKE '%/menores/%' THEN 'menores' ELSE 'licitaciones' END AS feed,
    link, updated::TIMESTAMPTZ AS updated, expediente, estado_code, estado,
    organo.nombre        AS organo_nombre,
    organo.nif           AS organo_nif,
    organo.dir3          AS organo_dir3,
    -- ``organo_id`` se completa más abajo (_ORGANO_SQL) cuando falta el id de plataforma.
    organo.id_plataforma AS organo_id,
    organo.id_plataforma AS organo_id_plataforma,
    organo.municipio     AS organo_municipio,
    organo.codigo_postal AS organo_cp,
    organo.jerarquia     AS organo_jerarquia,
    -- Ámbito del órgano. Las entradas sin jerarquía que se atribuyen a la CV por el código
    -- postal (cv_motivo = 'cp') no son necesariamente estatales: 82.817 eran de ayuntamientos
    -- (NIF P, DIR3 L o nombre de entidad local) y otras de universidades valencianas
    -- (docs/analisis/revision_menores.md, error 2).
    CASE
        WHEN list_contains(organo.jerarquia, 'ENTIDADES LOCALES')
          -- empresas, fundaciones y consorcios municipales (EMT, aguas, patronatos…)
          OR list_contains(organo.jerarquia,
                           'SOCIEDADES, FUNDACIONES Y CONSORCIOS ENTIDADES LOCALES')
          OR organo.nif LIKE 'P%' OR organo.dir3 LIKE 'L%'
          OR (cv_motivo = 'cp' AND regexp_matches(coalesce(organo.nombre, ''),
                '{{re_local}}'))
          THEN 'local'
        WHEN cv_motivo = 'cp' AND NOT (coalesce(organo.dir3, '') LIKE 'U%'
                OR regexp_matches(coalesce(organo.nombre, ''), '(?i)universi'))
          THEN 'estatal_en_cv'
        ELSE 'autonomica'
    END AS ambito,
    CASE substr(organo.codigo_postal, 1, 2)
        WHEN '03' THEN 'Alicante' WHEN '12' THEN 'Castellón' WHEN '46' THEN 'Valencia'
    END AS provincia,
    objeto, tipo_contrato_code, tipo_contrato, subtipo_code,
    procedimiento_code, procedimiento, tramitacion_code, tramitacion,
    -- 1 establece acuerdo marco, 2 establece SDA, 3 basado en acuerdo marco, 4 basado en SDA
    sistema_contratacion_code,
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
    cv_motivo,
    -- Duración prevista (PlannedPeriod/DurationMeasure) en meses.
    meses(duracion, duracion_unidad) AS duracion_meses,
    -- Fechas de origen imposibles que ``fecha_ok`` anula o corrige (calidad de datos).
    list_filter([fecha_publicacion::VARCHAR, fecha_fin_ofertas::VARCHAR,
                 fecha_adjudicacion::VARCHAR, fecha_formalizacion::VARCHAR],
                lambda x: x IS NOT NULL AND TRY_CAST(x AS DATE) IS NOT NULL
                          AND fecha_ok(x) IS DISTINCT FROM TRY_CAST(x AS DATE))
      AS fechas_corregidas
FROM _vigentes;

-- Fecha del anuncio de licitación: el primer DOC_CN de *todas* las versiones. El parser toma
-- el primer DOC_CN, DOC_PIN o DOC_CD de la última versión (o, si no hay, cualquier aviso):
-- la última versión a veces ya no lista el DOC_CN original, el anuncio previo y los pliegos
-- adelantan la fecha y, sin anuncio de licitación, la fecha es la de la adjudicación
-- (docs/analisis/revision_ejecucion.md, error 2). ``fecha_publicacion`` pasa a ser el primer
-- DOC_CN cuando existe; ``fecha_anuncio_licitacion`` queda nula si no hay DOC_CN.
-- También se marca si hubo anuncio previo (DOC_PIN: reduce el plazo mínimo) y si el anuncio de
-- licitación se publicó en el DOUE (contrato armonizado).
CREATE OR REPLACE TEMP TABLE _anuncio AS
WITH a AS (SELECT id, unnest(avisos) AS a FROM contratos_raw WHERE len(avisos) > 0)
SELECT id,
       fecha_ok(min(f) FILTER (WHERE tipo = 'DOC_CN')) AS f,
       bool_or(tipo LIKE 'DOC_PIN%') AS pin,
       bool_or(tipo = 'DOC_CN' AND upper(coalesce(medio, '')) LIKE '%DOUE%') AS doue
FROM (SELECT id, a.tipo AS tipo, a.medio AS medio, unnest(a.fechas) AS f FROM a)
GROUP BY id;
ALTER TABLE contratos ADD COLUMN fecha_anuncio_licitacion DATE;
ALTER TABLE contratos ADD COLUMN con_anuncio_previo BOOLEAN;
ALTER TABLE contratos ADD COLUMN publicado_doue BOOLEAN;
UPDATE contratos c SET fecha_anuncio_licitacion = a.f,
       fecha_publicacion = coalesce(a.f, c.fecha_publicacion),
       con_anuncio_previo = a.pin, publicado_doue = a.doue
FROM _anuncio a WHERE a.id = c.id;

-- Fin de ofertas más tardío de todas las versiones. La última versión a veces adelanta el
-- fin de ofertas del anuncio (zonas verdes de Alicante: 17-11 en el anuncio y 1-11 después);
-- el indicador de plazo usa el más tardío (docs/analisis/reevaluacion_contratos.md, error 2).
ALTER TABLE contratos ADD COLUMN fecha_fin_ofertas_max DATE;
UPDATE contratos c SET fecha_fin_ofertas_max = v.f
FROM (SELECT id, max(fecha_ok(fecha_fin_ofertas)) AS f FROM contratos_raw GROUP BY id) v
WHERE v.id = c.id;

-- Importe adjudicado sin duplicados: el parser suma todos los resultados de la entrada,
-- pero un mismo lote puede aparecer varias veces (adjudicado y después formalizado; la UTE
-- y cada una de sus empresas). Se toma el máximo por lote y se suman los lotes; no
-- cuentan los resultados desiertos, desistidos o renunciados. Inflaba unos 1.000 M€.
-- Resultados sin lote con adjudicatarios e importes distintos: suelen ser contratos
-- distintos agrupados en una entrada (menores de una campaña, actuaciones de emergencia):
-- se suma el máximo de cada adjudicatario, salvo en los acuerdos marco o SDA (el importe
-- es el techo de cada proveedor) o si el mayor es la suma de los demás (UTE y sus cuotas)
-- (docs/analisis/revision_ejecucion.md, error 4). En los menores, si cada resultado cabe en
-- el presupuesto y la suma pasa de 1,5 veces el presupuesto, los resultados son las ofertas
-- pedidas y no contratos distintos: se toma el mayor (CP de Villena: tres ofertas de unos
-- 11.000 € sumaban 33.155 € con un presupuesto de 12.397 €;
-- docs/analisis/reevaluacion_contratos.md, error 1).
CREATE OR REPLACE TEMP TABLE _resultados AS
WITH d AS (
    SELECT id, resultados, sistema_contratacion_code AS sis,
           filename LIKE '%/menores/%' AS menor, presupuesto_sin_iva AS pres
    FROM _vigentes),
u AS (SELECT id, sis, menor, pres, unnest(resultados) AS r
      FROM d WHERE len(resultados) > 0),
v AS (
    SELECT id, sis, menor, pres, r.lote, r.resultado_code, r.importe_sin_iva, r.importe_con_iva,
           r.oferta_minima, r.oferta_maxima, r.motivo,
           coalesce(r.adjudicatarios[1].nif_norm, r.adjudicatarios[1].nombre, '') AS adj,
           coalesce(r.resultado_code, '') NOT IN ('3', '4', '5', '6', '7') AS valido
    FROM u),
-- Máximo por lote y, en los resultados sin lote, por adjudicatario.
la AS (
    SELECT id, any_value(sis) AS sis, any_value(menor) AS menor, any_value(pres) AS pres,
           coalesce(lote, '_') AS lote, adj, count(*) AS n,
           max(importe_sin_iva) FILTER (WHERE valido) AS imp,
           max(importe_con_iva) FILTER (WHERE valido) AS imp_iva,
           max(oferta_maxima) AS oferta_maxima,
           min(oferta_minima) FILTER (WHERE oferta_minima > 0) AS oferta_minima
    FROM v GROUP BY id, coalesce(lote, '_'), adj),
l AS (
    SELECT id, lote, sum(n) AS n,
           CASE WHEN lote = '_' AND count(imp) > 1
                     AND coalesce(any_value(sis), '') NOT IN ('1', '2')
                     AND count(DISTINCT imp) > 1
                     AND NOT abs(max(imp) - (sum(imp) - max(imp))) <= 0.01 * max(imp)
                     AND NOT coalesce(any_value(menor) AND any_value(pres) > 0
                                      AND max(imp) <= 1.05 * any_value(pres)
                                      AND sum(imp) > 1.5 * any_value(pres), FALSE)
                THEN sum(imp) ELSE max(imp) END AS imp,
           CASE WHEN lote = '_' AND count(imp_iva) > 1
                     AND coalesce(any_value(sis), '') NOT IN ('1', '2')
                     AND count(DISTINCT imp_iva) > 1
                     AND NOT abs(max(imp_iva) - (sum(imp_iva) - max(imp_iva)))
                             <= 0.01 * max(imp_iva)
                     AND NOT coalesce(any_value(menor) AND any_value(pres) > 0
                                      AND max(imp) <= 1.05 * any_value(pres)
                                      AND sum(imp) > 1.5 * any_value(pres), FALSE)
                THEN sum(imp_iva) ELSE max(imp_iva) END AS imp_iva,
           max(oferta_maxima) AS oferta_maxima, min(oferta_minima) AS oferta_minima
    FROM la GROUP BY id, lote),
m AS (
    SELECT id, string_agg(DISTINCT motivo, ' | ') AS motivo
    FROM v WHERE motivo IS NOT NULL AND trim(motivo) <> '' GROUP BY id),
de AS (
    SELECT id, bool_or(resultado_code IN ('3', '6', '7')) AS desierto FROM v GROUP BY id)
SELECT l.id, sum(n) AS n_resultados, sum(imp) AS imp, sum(imp_iva) AS imp_iva,
       max(imp) AS max_imp_resultado, max(oferta_maxima) AS oferta_maxima,
       min(oferta_minima) AS oferta_minima, any_value(m.motivo) AS motivo,
       any_value(de.desierto) AS desierto
FROM l LEFT JOIN m USING (id) LEFT JOIN de USING (id) GROUP BY l.id;

ALTER TABLE contratos ADD COLUMN importe_adjudicacion_sumado DOUBLE;
ALTER TABLE contratos ADD COLUMN importe_adjudicacion_con_iva DOUBLE;
ALTER TABLE contratos ADD COLUMN n_resultados INTEGER;
ALTER TABLE contratos ADD COLUMN max_importe_resultado_sin_iva DOUBLE;
ALTER TABLE contratos ADD COLUMN oferta_maxima DOUBLE;
ALTER TABLE contratos ADD COLUMN oferta_minima DOUBLE;
-- Motivo de adjudicación (TenderResult/Description de los resultados, concatenado): explica
-- exclusividades, emergencias o el criterio de adjudicación.
ALTER TABLE contratos ADD COLUMN motivo_resultado VARCHAR;
-- Algún lote desierto (TenderResultCode 3, 6 o 7).
ALTER TABLE contratos ADD COLUMN resultado_desierto BOOLEAN;
UPDATE contratos c SET importe_adjudicacion_sumado = c.importe_adjudicacion_sin_iva,
       importe_adjudicacion_sin_iva = r.imp, importe_adjudicacion_con_iva = r.imp_iva,
       n_resultados = r.n_resultados, max_importe_resultado_sin_iva = r.max_imp_resultado,
       oferta_maxima = r.oferta_maxima, oferta_minima = r.oferta_minima,
       motivo_resultado = left(r.motivo, 2000), resultado_desierto = r.desierto
FROM _resultados r WHERE r.id = c.id;

-- Fecha de referencia del contrato para asignarlo a un periodo.
ALTER TABLE contratos ADD COLUMN fecha_ref DATE;
UPDATE contratos SET fecha_ref = coalesce(fecha_adjudicacion, fecha_formalizacion,
                                          fecha_publicacion, updated::DATE);

-- Un adjudicatario por contrato y NIF (el parser deduplica por NIF y nombre: el mismo NIF
-- con dos grafías del nombre aparecía dos veces y su importe se sumaba dos veces en las
-- ventanas de fraccionamiento).
CREATE OR REPLACE TABLE adjudicaciones AS
WITH u AS (
    SELECT id, unnest(adjudicatarios) AS a,
           unnest(generate_series(1, len(adjudicatarios))) AS orden
    FROM _vigentes WHERE len(adjudicatarios) > 0),
a AS (
    SELECT id AS contrato_id, a.nombre AS adjudicatario_nombre,
           a.nif AS adjudicatario_nif_raw, a.nif_norm AS adjudicatario_nif, orden
    FROM u)
SELECT contrato_id, adjudicatario_nombre, adjudicatario_nif_raw, adjudicatario_nif
FROM a
QUALIFY row_number() OVER (
    PARTITION BY contrato_id, coalesce(adjudicatario_nif, upper(trim(adjudicatario_nombre)))
    ORDER BY orden) = 1;

-- Modificaciones de la última versión. ``numero_contrato`` es el ContractID del registro (el
-- número de contrato de PLACSP, que también lleva cada resultado: tabla ``resultados``).
CREATE OR REPLACE TABLE modificaciones AS
WITH u AS (SELECT id, unnest(modificaciones) AS m FROM _vigentes WHERE len(modificaciones) > 0)
SELECT id AS contrato_id, m.id AS id, m.contrato_id AS numero_contrato, m.nota,
       m.duracion_modificacion, m.duracion_final, m.duracion_unidad,
       m.importe_modificacion_sin_iva, m.importe_final_sin_iva,
       meses(m.duracion_modificacion, m.duracion_unidad) AS duracion_modificacion_meses,
       meses(m.duracion_final, m.duracion_unidad) AS duracion_final_meses
FROM u;

-- Resultados (TenderResult) de la última versión, uno por lote y adjudicatario: importe por
-- lote y número de contrato (ContractID) para reconstruir las modificaciones por lote.
CREATE OR REPLACE TABLE resultados AS
WITH u AS (SELECT id, unnest(resultados) AS r FROM _vigentes WHERE len(resultados) > 0)
SELECT id AS contrato_id, r.lote, r.resultado_code, r.contrato_id AS numero_contrato,
       r.importe_sin_iva, r.importe_con_iva, r.adjudicatarios[1].nif_norm AS adjudicatario_nif,
       coalesce(len(r.adjudicatarios) = 1, false) AS adjudicatario_unico,
       fecha_ok(r.fecha_formalizacion) AS fecha_formalizacion,
       fecha_ok(r.fecha_inicio_contrato) AS fecha_inicio_contrato
FROM u;

DROP VIEW _vigentes;
DROP TABLE _versiones;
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

-- Sector público local instrumental (EMT de València, Aigües de l'Horta, patronatos…): la
-- jerarquía es [Ente, (Ente matriz,) Municipio, Comunidad Valenciana, SOCIEDADES…LOCALES].
-- Se toma el primer nivel que sea un municipio y, si no hay, el municipio del órgano.
UPDATE contratos c SET codigo_ine = m.codigo_ine
FROM (SELECT id, min_by(nivel, i) AS nivel FROM (
        SELECT id, unnest(organo_jerarquia) AS nivel,
               generate_subscripts(organo_jerarquia, 1) AS i
        FROM contratos
        WHERE codigo_ine IS NULL AND list_contains(organo_jerarquia,
              'SOCIEDADES, FUNDACIONES Y CONSORCIOS ENTIDADES LOCALES')) u
      WHERE nombre_clave(nivel) IN (SELECT k FROM municipio_claves)
      GROUP BY id) j
JOIN municipio_claves m ON m.k = nombre_clave(j.nivel)
WHERE c.id = j.id AND c.codigo_ine IS NULL;
UPDATE contratos c SET codigo_ine = m.codigo_ine
FROM municipio_claves m
WHERE c.codigo_ine IS NULL AND c.ambito = 'local'
  AND list_contains(c.organo_jerarquia, 'SOCIEDADES, FUNDACIONES Y CONSORCIOS ENTIDADES LOCALES')
  AND m.k = nombre_clave(regexp_replace(c.organo_municipio, '\\s*\\(.*\\)$', ''));
-- Si la jerarquía no trae el municipio (p. ej. [Comunidad Valenciana, SOCIEDADES…]), se busca
-- en el nombre del órgano o del ente un nombre de municipio inequívoco (una sola coincidencia,
-- de al menos 5 letras): «Residencia de Mayores Rafelbunyol SAMP» -> Rafelbunyol.
UPDATE contratos c SET codigo_ine = j.codigo_ine
FROM (SELECT c.id, any_value(m.codigo_ine) AS codigo_ine
      FROM contratos c, municipio_claves m
      WHERE c.codigo_ine IS NULL AND c.ambito = 'local'
        AND list_contains(c.organo_jerarquia,
                          'SOCIEDADES, FUNDACIONES Y CONSORCIOS ENTIDADES LOCALES')
        AND NOT len(list_filter(c.organo_jerarquia,
                                lambda x: x LIKE 'Diputación Provincial de%')) > 0
        AND length(m.k) >= 5
        AND regexp_matches(upper(strip_accents(c.organo_nombre || ' | '
                                 || array_to_string(c.organo_jerarquia, ' | '))),
                           '(^|[^A-Z])' || regexp_escape(m.k) || '([^A-Z]|$)')
        AND m.k NOT IN ('CASTELLON', 'VALENCIA', 'ALICANTE', 'COMUNIDAD VALENCIANA')
      GROUP BY c.id HAVING count(DISTINCT m.codigo_ine) = 1) j
WHERE c.id = j.id;
-- Órganos del propio ayuntamiento sin jerarquía ni NIF («Junta de Gobierno del
-- Ayuntamiento de Onda»): municipio tras «Ayuntamiento de» / «Ajuntament de».
UPDATE contratos c SET codigo_ine = m.codigo_ine
FROM municipio_claves m
WHERE c.codigo_ine IS NULL AND c.ambito = 'local'
  AND m.k = nombre_clave(regexp_extract(c.organo_nombre,
        '(?:Ayuntamiento|Ajuntament|Excmo\\.? Ayuntamiento) d(?:e|el|''|’)\\s*(.+)$', 1));

-- Entes dependientes del Inventario de Entes del Sector Público Local (ingest/bdgel.py):
-- el NIF del ente lleva al NIF del ayuntamiento del que depende.
UPDATE contratos c SET codigo_ine = e.codigo_ine
FROM entes_locales_dependientes d JOIN entidades e ON e.nif = d.entidad_nif
WHERE c.codigo_ine IS NULL AND c.ambito = 'local' AND c.organo_nif = d.nif
  AND e.codigo_ine IS NOT NULL;

-- Consorcios adscritos a la Generalitat que PLACSP sitúa en el sector local (Consorcio
-- Hospitalario Provincial de Castellón): la jerarquía los cuelga de una conselleria.
UPDATE contratos SET ambito = 'autonomica'
WHERE ambito = 'local' AND codigo_ine IS NULL
  AND len(list_filter(organo_jerarquia,
                      lambda x: regexp_matches(x, '^Conseller(i|í)a d'))) > 0;

-- Otras entidades locales (mancomunidades, consorcios, áreas metropolitanas, entidades
-- locales menores): clave «EL:<NIF>» de la entidad según el inventario de Hacienda (la
-- propia o, si es un ente dependiente, la de la entidad de la que depende; si depende de
-- una diputación, la diputación). Sin inventario, el NIF del órgano o su id.
ALTER TABLE contratos ADD COLUMN administracion_entidad VARCHAR;
UPDATE contratos c SET administracion_entidad = 'EL:' || e.nif
FROM entidades_locales_bdgel e
WHERE c.ambito = 'local' AND c.codigo_ine IS NULL AND c.organo_nif = e.nif
  AND e.tipo NOT IN ('municipio', 'diputacion');
UPDATE contratos c SET administracion_entidad = CASE
        WHEN e.tipo = 'diputacion' THEN 'DIP' || e.provincia
        WHEN e.tipo = 'municipio' THEN NULL
        ELSE 'EL:' || coalesce(e.nif, d.nif) END
FROM entes_locales_dependientes d LEFT JOIN entidades_locales_bdgel e ON e.nif = d.entidad_nif
WHERE c.ambito = 'local' AND c.codigo_ine IS NULL AND c.administracion_entidad IS NULL
  AND c.organo_nif = d.nif;
UPDATE contratos SET administracion_entidad = 'EL:' || coalesce(organo_nif, 'ORG:' || organo_id)
WHERE ambito = 'local' AND codigo_ine IS NULL AND administracion_entidad IS NULL
  AND coalesce(organo_nif, organo_id) IS NOT NULL;

-- Administración a la que pertenece el órgano (clave común con subvenciones):
-- código INE del municipio, DIPPP para las diputaciones, EL:<NIF> para las demás entidades
-- locales o GVA.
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
    ELSE administracion_entidad
END;

-- Ficha de las otras entidades locales: nombre completo de PLACSP (el primer nivel de la
-- jerarquía, o el órgano), tipo del inventario o, si no está, por el nombre.
CREATE OR REPLACE TABLE entidades_supramunicipales AS
WITH c AS (
    SELECT administracion,
           mode(organo_jerarquia[1]) FILTER (WHERE organo_jerarquia[1] NOT IN
               ('Comunidad Valenciana', 'Ayuntamientos', 'Valencia', 'Alicante', 'Castellón')
               AND NOT regexp_matches(organo_jerarquia[1], '^Conseller')) AS ente,
           mode(organo_nombre) AS organo, mode(provincia) AS provincia,
           count(*) AS contratos, sum(importe_adjudicacion_sin_iva) AS importe
    FROM contratos WHERE administracion LIKE 'EL:%' GROUP BY administracion)
SELECT c.administracion, coalesce(c.ente, c.organo) AS nombre,
       coalesce(e.tipo, CASE WHEN d.tipo LIKE 'C%' THEN 'consorcio' END,
                CASE WHEN regexp_matches(upper(strip_accents(coalesce(c.ente, c.organo))),
                                         'MANCOMUN') THEN 'mancomunidad'
                     WHEN regexp_matches(upper(strip_accents(coalesce(c.ente, c.organo))),
                                         'CONSOR') THEN 'consorcio'
                     WHEN regexp_matches(upper(strip_accents(coalesce(c.ente, c.organo))),
                                         'METROPOLITANA') THEN 'area_metropolitana'
                     WHEN regexp_matches(upper(strip_accents(coalesce(c.ente, c.organo))),
                                         'ENTIDAD LOCAL MENOR') THEN 'entidad_local_menor'
                     ELSE 'otra' END) AS tipo,
       coalesce(e.provincia, d.provincia, CASE c.provincia WHEN 'Alicante' THEN '03'
                WHEN 'Castellón' THEN '12' WHEN 'Valencia' THEN '46' END) AS provincia,
       e.nif IS NOT NULL OR d.nif IS NOT NULL AS en_inventario,
       c.contratos, c.importe
FROM c
LEFT JOIN entidades_locales_bdgel e ON 'EL:' || e.nif = c.administracion
LEFT JOIN entes_locales_dependientes d ON 'EL:' || d.nif = c.administracion;
"""

# Nombre de órgano de entidad local (para las entradas atribuidas a la CV por código postal).
RE_ORGANO_LOCAL = (
    r"(?i)ayuntamiento|ajuntament|alcald|concejal|regidor|mancomun|diputaci|"
    r"patronato municipal|patronat municipal|junta de gobierno local|pleno del|ple de l"
)

# Clave de órgano cuando falta el id de plataforma (todos los menores publicados hasta
# octubre de 2021 y otras 28.000 licitaciones: el CODICE antiguo no trae ID_PLATAFORMA). Si
# no se rellena, todos esos contratos forman un único «órgano» NULL en el fraccionamiento,
# en ``alertas_organos`` y en la comparación línea base / estudio
# (docs/analisis/revision_menores.md, error 1). Se rellena con el id de plataforma del mismo
# órgano en otras entradas: por DIR3 y nombre normalizado; si no hay DIR3, por nombre; si el
# DIR3 corresponde a un solo órgano, por DIR3. En otro caso, una clave sintética con el DIR3
# y el nombre normalizado («Alcaldía» y «Alcaldia» son el mismo órgano).
_ORGANO_SQL = """
CREATE OR REPLACE MACRO organo_nom(s) AS
    nullif(regexp_replace(lower(strip_accents(trim(s))), '\\s+', ' ', 'g'), '');
CREATE OR REPLACE TEMP TABLE _org_conocidos AS
SELECT DISTINCT organo_id_plataforma AS id, organo_dir3 AS dir3, organo_nom(organo_nombre) AS nom
FROM contratos WHERE organo_id_plataforma IS NOT NULL;
CREATE OR REPLACE TEMP TABLE _org_clave AS
WITH p AS (
    SELECT DISTINCT organo_dir3 AS dir3, organo_nom(organo_nombre) AS nom
    FROM contratos WHERE organo_id_plataforma IS NULL),
por_dir3_nom AS (
    SELECT dir3, nom, any_value(id) AS id FROM _org_conocidos
    WHERE dir3 IS NOT NULL AND nom IS NOT NULL GROUP BY ALL HAVING count(DISTINCT id) = 1),
por_nom AS (
    SELECT nom, any_value(id) AS id FROM _org_conocidos
    WHERE nom IS NOT NULL GROUP BY ALL HAVING count(DISTINCT id) = 1),
por_dir3 AS (
    SELECT dir3, any_value(id) AS id FROM _org_conocidos
    WHERE dir3 IS NOT NULL GROUP BY ALL HAVING count(DISTINCT id) = 1)
SELECT p.dir3, p.nom,
       coalesce(a.id, CASE WHEN p.dir3 IS NULL THEN b.id END, c.id,
                CASE WHEN p.dir3 IS NOT NULL THEN 'dir3:' || p.dir3 || '|' || coalesce(p.nom, '')
                     ELSE 'nom:' || p.nom END) AS clave
FROM p
LEFT JOIN por_dir3_nom a ON a.dir3 = p.dir3 AND a.nom = p.nom
LEFT JOIN por_nom b ON b.nom = p.nom
LEFT JOIN por_dir3 c ON c.dir3 = p.dir3;
UPDATE contratos c SET organo_id = k.clave
FROM _org_clave k
WHERE c.organo_id_plataforma IS NULL
  AND k.dir3 IS NOT DISTINCT FROM c.organo_dir3
  AND k.nom IS NOT DISTINCT FROM organo_nom(c.organo_nombre);
"""

# Modificaciones: PLACSP republica el mismo registro en versiones posteriores o una vez por
# lote o empresa (el 13 % de los registros estaban repetidos) y mezcla las prórrogas (art. 29)
# y las revisiones de precios (art. 103) con los modificados del art. 205
# (docs/analisis/revision_ejecucion.md, error 1). Se conserva un registro por contrato,
# importe de modificación e importe final, y se marcan las prórrogas y revisiones.
RE_MOD_PRORROGA = (
    r"(?i)pr[oòó]rr?[oò]?g|continuidad|continu[iï]tat|ampliaci[oó]n (del )?plazo|art\.? ?29\b"
)
RE_MOD_MODIFICADO = (
    r"(?i)modific|ampliar|ampliaci[oó]n de(l)? (alcance|objeto|presupuesto)|incremento|"
    r"nuevas necesidades|no previst|adicional"
)
RE_MOD_REVISION = (
    r"(?i)revisi[oó]n? de(l)? preu|revisi[oó]n de precio|actualizaci[oó]n de precio|\bIPC\b|"
    r"convenios? colectivos?"
)
_MODIFICACIONES_SQL = f"""
CREATE OR REPLACE TABLE modificaciones AS
SELECT * EXCLUDE (rn),
       regexp_matches(coalesce(nota, ''), '{RE_MOD_PRORROGA}')
         OR (NOT regexp_matches(coalesce(nota, ''), '{RE_MOD_MODIFICADO}')
             AND coalesce(TRY_CAST(duracion_modificacion AS DOUBLE), 0) > 0) AS es_prorroga,
       regexp_matches(coalesce(nota, ''), '{RE_MOD_REVISION}') AS es_revision_precios
FROM (SELECT *, row_number() OVER (
          PARTITION BY contrato_id, importe_modificacion_sin_iva, importe_final_sin_iva,
                       -- sin importes, solo si también coinciden la nota y la duración
                       CASE WHEN importe_modificacion_sin_iva IS NULL
                            THEN coalesce(nota, '') || '|' || coalesce(duracion_modificacion, '')
                       END
          ORDER BY id) AS rn
      FROM modificaciones)
WHERE rn = 1;
"""

# Correcciones de los registros de modificación que necesitan el contrato (importe adjudicado
# y duración): se aplican tras ``_MODIFICACIONES_SQL``.
_MODIFICACIONES_CORRECCIONES_SQL = """
-- Importes mal registrados (docs/analisis/reevaluacion_contratos.md, error 4). Se conserva
-- el importe original en ``importe_modificacion_registrado``.
ALTER TABLE modificaciones ADD COLUMN importe_modificacion_registrado DOUBLE;
UPDATE modificaciones SET importe_modificacion_registrado = importe_modificacion_sin_iva;
-- Reducción anotada con signo positivo: el importe final es el adjudicado menos la
-- modificación (actuación de 1.875 € con «modificación» de 1.400 € y final de 475 €).
UPDATE modificaciones m SET importe_modificacion_sin_iva = -m.importe_modificacion_sin_iva
FROM contratos c
WHERE c.id = m.contrato_id AND m.importe_modificacion_sin_iva > 0
  AND m.importe_final_sin_iva < m.importe_modificacion_sin_iva
  AND abs(m.importe_final_sin_iva - (c.importe_adjudicacion_sin_iva
                                     - m.importe_modificacion_sin_iva))
      <= 0.01 * c.importe_adjudicacion_sin_iva;
-- El «importe de la modificación» es el total vigente antes de modificar (coincide con el
-- importe final de otro registro): el incremento es la diferencia (albergue de Torrevieja:
-- «modificación» de 1,17 M€, que era el total anterior, con un final de 1,41 M€).
UPDATE modificaciones m SET importe_modificacion_sin_iva
    = m.importe_final_sin_iva - m.importe_modificacion_sin_iva
WHERE m.importe_modificacion_sin_iva > 0
  AND m.importe_final_sin_iva > m.importe_modificacion_sin_iva
  AND EXISTS (SELECT 1 FROM modificaciones o
              WHERE o.contrato_id = m.contrato_id AND o.rowid <> m.rowid
                AND abs(o.importe_final_sin_iva - m.importe_modificacion_sin_iva)
                    <= 0.001 * m.importe_modificacion_sin_iva);
-- Prórroga sin nota: el registro añade duración y su importe es la parte proporcional del
-- adjudicado o del importe vigente (seguros e indumentaria que añaden 12 meses por el
-- importe anual, aunque la nota diga «modificación prevista»).
UPDATE modificaciones m SET es_prorroga = TRUE
FROM contratos c
WHERE c.id = m.contrato_id AND NOT m.es_prorroga AND NOT m.es_revision_precios
  AND m.duracion_modificacion_meses > 0 AND c.duracion_meses > 0
  AND m.importe_modificacion_sin_iva > 0
  AND (abs(m.importe_modificacion_sin_iva / nullif(c.importe_adjudicacion_sin_iva, 0)
           - m.duracion_modificacion_meses / c.duracion_meses)
         <= 0.1 * m.duracion_modificacion_meses / c.duracion_meses
       OR abs(m.importe_modificacion_sin_iva
                / nullif(m.importe_final_sin_iva - m.importe_modificacion_sin_iva, 0)
              - m.duracion_modificacion_meses / c.duracion_meses)
         <= 0.1 * m.duracion_modificacion_meses / c.duracion_meses);
"""


SEMILLA_BDGEL = ROOT / "data" / "semillas" / "bdgel" / "entes_dependientes_cv.parquet"
SEMILLA_BDGEL_ENTIDADES = ROOT / "data" / "semillas" / "bdgel" / "entidades_locales_cv.parquet"


def _entes_locales(con: duckdb.DuckDBPyConnection) -> None:
    """``entes_locales_dependientes``: sociedades, fundaciones, consorcios y organismos de
    las entidades locales de la CV según el inventario de Hacienda (``ingest.bdgel``);
    vacía si no está la copia versionada."""
    if SEMILLA_BDGEL.exists():
        con.execute(
            f"CREATE OR REPLACE TABLE entes_locales_dependientes AS "
            f"SELECT * FROM read_parquet('{SEMILLA_BDGEL}')"
        )
    else:
        con.execute(
            """CREATE OR REPLACE TABLE entes_locales_dependientes (nif VARCHAR, nombre VARCHAR,
               tipo VARCHAR, clasificacion VARCHAR, participacion_mayoritaria VARCHAR,
               entidad_nif VARCHAR, entidad_nombre VARCHAR, provincia VARCHAR)"""
        )
    if SEMILLA_BDGEL_ENTIDADES.exists():
        con.execute(
            f"CREATE OR REPLACE TABLE entidades_locales_bdgel AS "
            f"SELECT * FROM read_parquet('{SEMILLA_BDGEL_ENTIDADES}')"
        )
    else:
        con.execute(
            """CREATE OR REPLACE TABLE entidades_locales_bdgel (nif VARCHAR, nombre VARCHAR,
               tipo VARCHAR, provincia VARCHAR)"""
        )


def build_contratos(con: duckdb.DuckDBPyConnection) -> None:
    files = sorted(glob.glob(str(RAW / "placsp" / "cv" / "*" / "*.jsonl.gz")))
    if not files:
        print("  (sin extractos PLACSP)")
        return
    _nombre_clave(con)
    _entes_locales(con)
    ejecutar_script(con, _CONTRATOS_SQL.format(files=files, re_local=RE_ORGANO_LOCAL))
    ejecutar_script(con, _ORGANO_SQL)
    ejecutar_script(con, _MODIFICACIONES_SQL)
    ejecutar_script(con, _MODIFICACIONES_CORRECCIONES_SQL)
    _criterios(con)
    _financiacion_ue(con)


SEMILLA_FINANCIACION = ROOT / "data" / "semillas" / "placsp" / "financiacion_ue.parquet"


def _financiacion_ue(con: duckdb.DuckDBPyConnection) -> None:
    """``financiacion_ue``: códigos de financiación con fondos de la UE (``FundingProgramCode``)
    de la versión más reciente de cada expediente: extractos nuevos (clave ``financiacion_ue``)
    y semilla histórica de ``ingest.placsp_financiacion``."""
    partes = ["SELECT NULL::VARCHAR AS id, NULL::VARCHAR AS updated, NULL::VARCHAR[] AS codigos "
              "WHERE FALSE"]  # fmt: skip
    raw = {c for (c,) in con.execute(
        "SELECT column_name FROM duckdb_columns() WHERE table_name = 'contratos_raw'"
    ).fetchall()}  # fmt: skip
    if "financiacion_ue" in raw:
        partes.append(
            "SELECT id, updated::VARCHAR, financiacion_ue FROM contratos_raw "
            "WHERE len(financiacion_ue) > 0"
        )
    if SEMILLA_FINANCIACION.exists():
        partes.append(
            f"SELECT id, updated::VARCHAR, codigos FROM read_parquet('{SEMILLA_FINANCIACION}')"
        )
    con.execute(
        f"""CREATE OR REPLACE TABLE financiacion_ue AS
            SELECT id AS contrato_id, arg_max(codigos, updated) AS codigos,
                   list_has_any(arg_max(codigos, updated), ['EU', 'PRTR', 'FEDER', 'FSE', 'FSE+',
                       'REU', 'FEADER', 'FEMP', 'FEMPA', 'OFE', 'FTJ', 'MRR']) AS fondos_ue,
                   list_contains(arg_max(codigos, updated), 'PRTR') AS prtr
            FROM ({" UNION ALL ".join(partes)}) u
            WHERE id IN (SELECT id FROM contratos)
            GROUP BY id"""
    )


SEMILLA_CRITERIOS = ROOT / "data" / "semillas" / "placsp" / "criterios_adjudicacion.parquet"


def _criterios(con: duckdb.DuckDBPyConnection) -> None:
    """``criterios_adjudicacion``: criterios de la versión más reciente de cada expediente
    (extractos nuevos con la clave ``criterios`` y semilla histórica de
    ``ingest.placsp_criterios``). ``tipo``: OBJ / SUBJ (solo en los feeds recientes)."""
    partes = [
        "SELECT NULL::VARCHAR AS id, NULL::VARCHAR AS updated, NULL::VARCHAR AS lote, "
        "NULL::VARCHAR AS tipo, NULL::VARCHAR AS subtipo, NULL::VARCHAR AS descripcion, "
        "NULL::DOUBLE AS peso WHERE FALSE"
    ]
    raw = {c for (c,) in con.execute(
        "SELECT column_name FROM duckdb_columns() WHERE table_name = 'contratos_raw'"
    ).fetchall()}  # fmt: skip
    if "criterios" in raw:
        partes.append(
            """SELECT id, updated::VARCHAR, c.lote, c.tipo, c.subtipo, c.descripcion, c.peso
               FROM (SELECT id, updated, unnest(criterios) AS c FROM contratos_raw
                     WHERE len(criterios) > 0)"""
        )
    if SEMILLA_CRITERIOS.exists():
        partes.append(
            f"SELECT id, updated::VARCHAR, lote, tipo, subtipo, descripcion, peso "
            f"FROM read_parquet('{SEMILLA_CRITERIOS}')"
        )
    union = " UNION ALL ".join(partes)
    con.execute(
        f"""CREATE OR REPLACE TABLE criterios_adjudicacion AS
            WITH u AS ({union}),
            v AS (SELECT *, max(updated) OVER (PARTITION BY id) AS ultima FROM u)
            SELECT DISTINCT v.id AS contrato_id, v.lote, v.tipo, v.subtipo, v.descripcion,
                   v.peso
            FROM v JOIN contratos c ON c.id = v.id
            WHERE v.updated = v.ultima"""
    )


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

-- Un cambio de fecha puede dejar el mismo ID en dos ficheros mensuales.
-- Prima la última alta de BDNS, incluso si corrige la concesión hacia atrás.
-- Ante la misma alta, desempata la última fila en el archivo mensual ordenado.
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
FROM read_json({files}, format='newline_delimited', union_by_name=true, sample_size=-1)
     WITH ORDINALITY s
LEFT JOIN convocatorias c ON c.num_convocatoria::VARCHAR = s.num_convocatoria::VARCHAR
ORDER BY s.id, fecha_ok(s.fecha_alta) DESC NULLS LAST, s.ordinality DESC;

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

# Otras entidades locales de la BDNS (mancomunidades, consorcios…): por el nombre del
# concedente igual al de la entidad en PLACSP. Se aplica si existe la tabla de contratos.
_SUBVENCIONES_SUPRAMUNICIPALES_SQL = """
UPDATE subvenciones s SET administracion = e.administracion
FROM (SELECT any_value(administracion) AS administracion,
             regexp_replace(upper(strip_accents(nombre)), '[^A-Z0-9]', '', 'g') AS k
      FROM entidades_supramunicipales GROUP BY k HAVING count(*) = 1) e
WHERE s.administracion IS NULL AND s.ambito = 'local'
  AND regexp_replace(upper(strip_accents(s.nivel2)), '[^A-Z0-9]', '', 'g') = e.k;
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
                FROM entidades WHERE nombre_dir3 IS NOT NULL
                UNION ALL
                -- exónimos y erratas vistos en PLACSP que no están en el INE ni el DIR3
                SELECT codigo_ine, alias FROM (VALUES
                    ('03047', 'CALPE'), ('03119', 'SAN JUAN DE ALICANTE'),
                    ('03042', 'EL POBLE NOU DE BENIITATXELL'), ('03042', 'BENITACHELL'),
                    ('03082', 'XABIA/JAVEA')) a(codigo_ine, alias)
                WHERE codigo_ine IN (SELECT codigo_ine FROM entidades))"""
    )


PROGRAMA_MASIVO_MIN = 1000  # concesiones por convocatoria

# Patrones de texto de la revisión de subvenciones (docs/analisis/revision_subvenciones.md,
# ``analysis/revision_subvenciones.py``), sobre texto en minúsculas y sin tildes.
# Nominativa: la marca de ``ingest/bdns.py`` solo busca «nominativ» en el tipo y la
# descripción, sin quitar tildes («NÓMINATIVA») ni leer las bases reguladoras (ley de
# presupuestos de la Generalitat, bases de ejecución del presupuesto municipal).
RE_SUBV_NOMINATIVA = r"nominativ|nominal|nominad|subvencions? nominatives"
# Abreviaturas y erratas («SUB. NOM.», «subv. nomin.», «conces. subv. nomina.», «nomiativa»):
# docs/analisis/reevaluacion_subvenciones.md, regla N1.
RE_SUBV_NOMINATIVA_ABREV = r"\bnom\.|\bnomin\.|\bnomina\.|nomiativ|subv?\.? ?nom\b"
RE_SUBV_PRESUPUESTO = (
    r"ley\s*\d+/\d{4}.{0,80}presupuest|llei\s*\d+/\d{4}.{0,80}pressupost"
    r"|presupuestos? (general|municipal|de la generalitat|del ayuntamiento|de la diputacion)"
    r"|pressupost(os)? (general|municipal|de la generalitat)"
    r"|bases? de (la )?ejecucion|bases? d.execucio|anexo de subvenciones|estado de gastos"
    r"|^presupuesto|aprobacion definitiva.{0,30}presupuesto|presupuesto \d{4}"
)
# Prevista en una ley (art. 22.2.b LGS): Fondo de Cooperación Municipal, grupos políticos,
# justicia gratuita.
RE_SUBV_LEY = (
    r"fondo de cooperacion municipal|fons de cooperacio|grupos? (politic|municipal)"
    r"|grups? (politic|municipal)|asignacion(es)? (a los )?grupos|asistencia juridica gratuita"
    r"|justicia gratuita|turno de oficio|torn d.ofici|73\.3|22\.?\s*2\.?\s*b\b"
    r"|fondo (autonomico|de financiacion) |fons (autonomic|de financament)"
)
RE_SUBV_LEY_BENEFICIARIO = (
    r"^grup(o)?s? (municipal|politic|polit)|grupo pol|grup pol|grupo municipal"
    r"|colegios de (la )?(abogac|abogad|procurad)|col.legis d.(advoca|procura)"
)
# Pagos de un contrato (compensación a la concesionaria, liquidaciones, prórrogas).
RE_SUBV_CONTRATO = (
    r"contrato (de|del) (servicio|gestion|concesion|transporte)|explotacion del (servicio|contrato)"
    r"|liquidacion.{0,60}contrato|prorroga.{0,40}contrato|subvencion de explotacion"
    r"|deficit de explotacion|compensacion.{0,40}(servicio publico|obligacion)"
    # déficit o tarifa de un servicio concedido (autobuses de Alcoi; regla N3)
    r"|deficit (del|de la|de) (transporte|servicio)|compensacion (de la )?tarifa"
    r"|tarifa del servicio de transporte"
)
# Ayudas a la creación de empresas, al empleo o a jóvenes agricultores: que el beneficiario
# sea una empresa nueva es la condición de la ayuda, no un riesgo.
RE_SUBV_EMPRENDE = (
    r"empren|inicio de (la )?actividad|nueva creacion|autoemple|creacion de empresas"
    r"|jovenes agricultor|primera instalacion|incorporacion de jovenes|start.?up|autonom"
    r"|emprenedor|nou empresari|fomento del empleo|economia social|contratacion"
)
# Beneficiarios públicos: administraciones, sus organismos, universidades y empresas públicas.
RE_SUBV_PUBLICA = (
    r"^(excmo\.? |excm\.? |il\.?lm\.? )?(ayuntamiento|ajuntament|diputacio|universi|consorci"
    r"|mancomun|generalitat|conselleria|entidad local|entitat local|patronat|organismo aut)"
    r"|universi(dad|tat)|institut valencia|instituto valenciano|agencia valenciana"
    r"|fundacio(n)? de la (comunitat|comunidad) valencia|palau de les arts|emtre"
    r"|entidad metropolitana|^consorcio|^mancomunidad|ministerio|csic|vaersa"
    r"|valenciana d.estrategies i recursos|empresa municipal|sociedad municipal"
    r"|promociones e iniciativas municipales|uned|^ceip|^ies |^cp |^colegio publico"
    r"|circuito del motor|circuit (del motor|de la comunitat)"
    r"|ciudad de las artes|ciutat de les arts"
    r"|ferrocarrils de la generalitat|mitjans de comunicacio|entidad publica|entitat publica"
    r"|gestion integral de servicios de emergencia"
)
# Corporaciones de derecho público (NIF Q que no son administración).
RE_SUBV_CORPORACION = (
    r"colegio oficial|colegio de (la )?(abogac|abogad|procurad|farmac|medic|arquitect|ingenier"
    r"|economist|psicolog|enfermer|graduad|gestor|notari|veterin|odonto|fisioter|trabajo social)"
    r"|col\.? ?of\b|col.legi oficial|camara (oficial|de comercio)|cambra (oficial|de comer)"
    r"|cruz roja|creu roja|cofradia|regantes|consejo valenciano de colegios"
    r"|consell valencia de col"
)

# La entidad es intermediaria de una ayuda individual: copago farmacéutico de colectivos
# vulnerables, becas de comedor pagadas al proveedor, ayudas de emergencia social (regla N6).
RE_SUBV_INTERMEDIARIO = (
    r"colectivos de personas|becas? de comedor|emergencia social|necesidades basicas"
    r"|ayudas? de urgencia|copago|compensar gastos.{0,40}(proteccion|salud)"
)

_SUBVENCIONES_MARCAS_SQL = f"""
CREATE OR REPLACE TEMP TABLE _conv_texto AS
SELECT s.num_convocatoria,
       lower(strip_accents(coalesce(any_value(c.tipo_convocatoria), '') || ' | '
             || coalesce(any_value(s.convocatoria), '') || ' | '
             || coalesce(any_value(c.descripcion), '') || ' | '
             || coalesce(any_value(c.bases_reguladoras), ''))) AS texto,
       lower(strip_accents(coalesce(any_value(c.bases_reguladoras), ''))) AS bases,
       lower(strip_accents(coalesce(any_value(s.convocatoria), '') || ' | '
             || coalesce(any_value(c.descripcion), ''))) AS titulo,
       count(DISTINCT coalesce(s.beneficiario_nif, s.beneficiario_nombre)) AS n_beneficiarios
FROM subvenciones s LEFT JOIN convocatorias c ON c.num_convocatoria = s.num_convocatoria
GROUP BY s.num_convocatoria;

ALTER TABLE subvenciones ADD COLUMN prevista_en_ley BOOLEAN;
ALTER TABLE subvenciones ADD COLUMN beneficiario_publico BOOLEAN;
ALTER TABLE subvenciones ADD COLUMN pago_contrato BOOLEAN;
ALTER TABLE subvenciones ADD COLUMN financiero BOOLEAN;
ALTER TABLE subvenciones ADD COLUMN n_beneficiarios_conv INTEGER;
ALTER TABLE subvenciones ADD COLUMN emprende BOOLEAN;
ALTER TABLE subvenciones ADD COLUMN intermediario BOOLEAN;
UPDATE subvenciones s SET
    nominativa = coalesce(s.concesion_directa, FALSE) AND (
        coalesce(s.nominativa, FALSE)
        OR regexp_matches(t.texto, '{RE_SUBV_NOMINATIVA}')
        OR regexp_matches(t.texto, '{RE_SUBV_NOMINATIVA_ABREV}')
        OR regexp_matches(t.bases, '{RE_SUBV_PRESUPUESTO}')
        OR regexp_matches(t.texto, 'ley\\s*\\d+/\\d{{4}}.{{0,80}}presupuest')),
    prevista_en_ley = regexp_matches(t.texto, '{RE_SUBV_LEY}')
        OR (NOT s.persona_fisica AND regexp_matches(
                lower(strip_accents(coalesce(s.beneficiario_nombre, ''))),
                '{RE_SUBV_LEY_BENEFICIARIO}')),
    pago_contrato = NOT s.persona_fisica AND regexp_matches(t.titulo, '{RE_SUBV_CONTRATO}'),
    emprende = regexp_matches(t.texto, '{RE_SUBV_EMPRENDE}'),
    intermediario = regexp_matches(t.texto, '{RE_SUBV_INTERMEDIARIO}'),
    n_beneficiarios_conv = t.n_beneficiarios
FROM _conv_texto t WHERE t.num_convocatoria IS NOT DISTINCT FROM s.num_convocatoria;

UPDATE subvenciones SET
    financiero = regexp_matches(coalesce(instrumento, ''), 'PRÉSTAMO|GARANTÍA|PRESTAMO|GARANTIA'),
    beneficiario_publico = NOT persona_fisica AND (
        substr(coalesce(beneficiario_nif, ''), 1, 1) IN ('P', 'S')
        OR (beneficiario_nif LIKE 'Q%' AND NOT regexp_matches(
                lower(strip_accents(coalesce(beneficiario_nombre, ''))), '{RE_SUBV_CORPORACION}'))
        OR regexp_matches(lower(strip_accents(coalesce(beneficiario_nombre, ''))),
                          '{RE_SUBV_PUBLICA}')
        -- fundaciones de investigación sanitaria del sector público de la Generalitat
        -- (ISSLAFE, INCLIVA, FISABIO, FIHGUV, ISABIAL, Hospital Provincial de Castellón)
        OR beneficiario_nif IN ('G97067557', 'G96886080', 'G98073760', 'G96792221',
                                'G42641308', 'G12633228')
        -- ValgrAI: entidad del sector público según la Sindicatura (contratación de la
        -- Administración de la Generalitat, 2022)
        OR beneficiario_nif = 'G16913162'
        -- Inventario de Entes del Sector Público Local (Hacienda): sociedades y fundaciones
        -- municipales y provinciales con forma privada
        OR beneficiario_nif IN (SELECT nif FROM entes_locales_dependientes));
"""

# Regla N2 (docs/analisis/reevaluacion_subvenciones.md): el beneficiario es órgano de
# contratación en PLACSP, luego es sector público aunque tenga forma privada (FVMP, Fira
# València, fundaciones universitarias, aeropuerto de Castellón...). Se aplica si existe la
# tabla ``contratos``.
_SUBVENCIONES_PODER_ADJUDICADOR_SQL = """
UPDATE subvenciones SET beneficiario_publico = TRUE
WHERE NOT persona_fisica AND NOT coalesce(beneficiario_publico, FALSE)
  AND beneficiario_nif IN (SELECT DISTINCT organo_nif FROM contratos
                           WHERE organo_nif IS NOT NULL);
"""


def build_subvenciones(con: duckdb.DuckDBPyConnection) -> None:
    files = sorted(glob.glob(str(RAW / "bdns" / "concesiones_*.jsonl")))
    detalles = RAW / "bdns" / "convocatorias_detalle.jsonl"
    if not files or not detalles.exists():
        print("  (sin concesiones o sin detalles de convocatorias BDNS)")
        return
    _nombre_clave(con)
    _entes_locales(con)
    ejecutar_script(
        con, _SUBVENCIONES_SQL.format(files=files, detalles=detalles, masivo=PROGRAMA_MASIVO_MIN)
    )
    ejecutar_script(con, _SUBVENCIONES_MARCAS_SQL)
    if con.execute(
        "SELECT count(*) FROM duckdb_tables() WHERE table_name = 'contratos'"
    ).fetchone()[0]:
        ejecutar_script(con, _SUBVENCIONES_PODER_ADJUDICADOR_SQL)
        if con.execute(
            "SELECT count(*) FROM duckdb_tables() WHERE table_name = 'entidades_supramunicipales'"
        ).fetchone()[0]:
            ejecutar_script(con, _SUBVENCIONES_SUPRAMUNICIPALES_SQL)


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
    files = sorted(
        str(p)
        for p in (RAW / "bdns").glob("concesiones_??????.jsonl")
        if p.stem[-6:].isdigit() and p.stem[-6:] >= "202410"
    )
    # En la construcción normal se usa la misma versión de cada ayuda que en el
    # resto del almacén. La lectura directa sirve para la carga aislada sin detalles.
    existe = con.execute(
        "SELECT count(*) FROM duckdb_tables() WHERE table_name = 'subvenciones'"
    ).fetchone()[0]
    if not files and not existe:
        print("  (sin concesiones BDNS)")
        con.execute(
            "CREATE OR REPLACE TABLE municipios_dana_bdns (codigo_ine VARCHAR, nombre VARCHAR)"
        )
        return
    origen = (
        "subvenciones"
        if existe
        else f"read_json({files}, format='newline_delimited', union_by_name=true, sample_size=-1)"
    )
    con.execute(
        f"""CREATE OR REPLACE TABLE municipios_dana_bdns AS
            SELECT e.codigo_ine, any_value(e.nombre) AS nombre,
                   count(DISTINCT s.num_convocatoria) AS n_convocatorias,
                   sum(s.importe) AS importe, min(s.fecha_concesion::DATE) AS primera
            FROM {origen} s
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
    # La copia versionada se actualiza de forma atómica tras verificar las dos series.
    path = ROOT / "data" / "semillas" / "sindicatura" / "control_intern.csv"
    if not path.exists():
        path = RAW / "sindicatura" / "control_intern.csv"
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


# Financiación de los partidos (docs/fuentes/financiacion_partidos.md): semillas de
# ingest.sindicatura_partidos, ingest.tcu_partidos, ingest.partidos_transparencia e
# ingest.financiacion_publica_partidos. Una tabla por fichero, con prefijo por fuente.
SEMILLAS_PARTIDOS = {
    "sindicatura_partidos": "sind",
    "tcu_partidos": "tcu",
    "partidos": "partidos",
    "financiacion_publica_partidos": "fpp",
}


def build_partidos(con: duckdb.DuckDBPyConnection) -> None:
    for carpeta, prefijo in SEMILLAS_PARTIDOS.items():
        d = ROOT / "data" / "semillas" / carpeta
        for path in sorted(d.glob("*.parquet")) + sorted(d.glob("*.jsonl")):
            tabla = f"{prefijo}_{path.stem}"
            lector = (
                f"read_parquet('{path}')"
                if path.suffix == ".parquet"
                else f"read_json('{path}', format='newline_delimited', sample_size=-1)"
            )
            con.execute(f"CREATE OR REPLACE TABLE {tabla} AS SELECT * FROM {lector}")
    _partidos_ocr(con)


def _partidos_ocr(con: duckdb.DuckDBPyConnection) -> None:
    """Transcripciones de PDF escaneados (``data/semillas/ocr``, ``docs/fuentes/ocr.md``):
    ``<tabla>_ocr.jsonl`` añade filas a ``<tabla>``; ``<tabla>_<año>_complemento_ocr.jsonl``
    completa los campos vacíos de las filas existentes (misma elección y formación)."""
    d = ROOT / "data" / "semillas" / "ocr"
    tablas = {t for (t,) in con.execute("SELECT table_name FROM duckdb_tables()").fetchall()}
    for path in sorted(d.glob("*_ocr.jsonl")):
        lector = f"read_json('{path}', format='newline_delimited', sample_size=-1)"
        nombre = path.stem.removesuffix("_ocr")
        if "_complemento" in nombre:
            tabla = re.sub(r"_\d{4}_complemento$", "", nombre)
            if tabla not in tablas:
                continue
            comunes = [c for (c, *_) in con.execute(f"DESCRIBE SELECT * FROM {lector}").fetchall()
                       if c not in ("eleccion", "formacion")]  # fmt: skip
            cols = {c for (c, *_) in con.execute(f"DESCRIBE {tabla}").fetchall()}
            sets = ", ".join(f"{c} = coalesce(t.{c}, o.{c})" for c in comunes if c in cols)
            con.execute(
                f"""UPDATE {tabla} t SET {sets} FROM {lector} o
                    WHERE t.eleccion = o.eleccion AND t.formacion = o.formacion"""
            )
        elif nombre in tablas:
            con.execute(
                f"""CREATE OR REPLACE TABLE {nombre} AS
                    SELECT * FROM {nombre} UNION ALL BY NAME SELECT * FROM {lector}"""
            )


# Textos con la codificación rota en origen (warehouse/texto.py): se reparan al final.
TEXTOS_A_REPARAR = (
    ("subvenciones", "beneficiario_nombre"),
    ("subvenciones", "convocatoria"),
    ("adjudicaciones", "adjudicatario_nombre"),
    ("contratos", "objeto"),
    ("contratos", "motivo_resultado"),
    ("convocatorias", "descripcion"),
    ("convenios_gva", "titulo"),
    ("convenios_gva", "objeto"),
    ("convenios_gva", "entidad_externa"),
    ("convenios_gva_partes", "entidad"),
    ("entidades_sociales", "nombre"),
    ("agenda_altos_cargos", "titulo"),
    ("regcon", "objeto"),
    ("regcon", "adjudicatario_nombre"),
    ("regcon_lotes", "adjudicatario_nombre"),
    ("criterios_adjudicacion", "descripcion"),
)


def reparar_textos(con: duckdb.DuckDBPyConnection) -> None:
    from warehouse.texto import arregla

    try:
        con.create_function("_arregla", arregla, ["VARCHAR"], "VARCHAR", side_effects=False)
    except duckdb.CatalogException:
        pass
    tablas = {t for (t,) in con.execute("SELECT table_name FROM duckdb_tables()").fetchall()}
    for tabla, col in TEXTOS_A_REPARAR:
        if tabla not in tablas:
            continue
        cols = {c for (c, *_) in con.execute(f"DESCRIBE {tabla}").fetchall()}
        if col in cols:
            con.execute(
                f"""UPDATE {tabla} SET {col} = _arregla({col})
                    WHERE regexp_matches({col}, '[ÃÂ�]')"""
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
    "partidos": build_partidos,
}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--solo", nargs="+", choices=list(ETAPAS))
    a = ap.parse_args()
    with connect() as con:
        crear_macros(con)
        fallidas = []
        for nombre in a.solo or ETAPAS:
            print(f"- {nombre}", flush=True)
            try:
                ETAPAS[nombre](con)
            except Exception:  # noqa: BLE001 - una etapa rota no debe impedir las demás
                traceback.print_exc()
                fallidas.append(nombre)
        reparar_textos(con)
        for (t,) in con.execute("SELECT table_name FROM duckdb_tables() ORDER BY 1").fetchall():
            n = con.execute(f'SELECT count(*) FROM "{t}"').fetchone()[0]
            print(f"  {t}: {n:,} filas")
    if fallidas:
        sys.exit(f"Etapas fallidas: {', '.join(fallidas)}")


if __name__ == "__main__":
    main()
