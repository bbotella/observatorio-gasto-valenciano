"""Cruces entre fuentes de contratación: PLACSP, TED (DOUE) y el Registro de Contratos de
la Generalitat (REGCON).

1. **PLACSP × TED** (``placsp_sara_ted``): licitaciones de PLACSP sujetas a regulación
   armonizada (SARA) publicadas desde 2024, con su anuncio en el DOUE si existe. Los
   contratos SARA deben anunciarse en el DOUE (LCSP art. 135); que no aparezca un anuncio
   puede deberse a un expediente escrito de forma distinta en ambas fuentes, a un NUTS mal
   declarado (el filtro de TED es territorial) o a una omisión real. Clave: NIF del órgano
   + expediente normalizado (solo eForms, obligatorio desde 25-10-2023), y como respaldo
   el expediente solo si es suficientemente distintivo (≥ 8 caracteres) y único en TED.
2. **REGCON × PLACSP** (``regcon_placsp``): contratos no menores inscritos en el REGCON
   (Generalitat) frente a PLACSP, por expediente normalizado entre órganos autonómicos.
   La publicación en el perfil de contratante, alojado en PLACSP, es obligatoria
   (art. 63). Se comparan además adjudicatario e importe.

Las tablas resumen (``*_resumen``) agregan por año y por órgano. Indicadores para
revisar, no prueba de incumplimiento.

Uso:  uv run python -m analysis.cruces_contratos
"""

from __future__ import annotations

import duckdb

from warehouse.build import connect

DESDE_EFORMS = "2024-01-01"
MIN_LARGO_EXPEDIENTE = 8
# Umbral SARA más bajo (suministros y servicios de la Administración General del Estado,
# 2024-2025): por debajo, la marca SARA de PLACSP es incoherente.
UMBRAL_SARA_MIN = 140_000
# Contratos que no llevan anuncio propio en el DOUE (basados en acuerdos marco, prórrogas).
SIN_DOUE_PROPIO = (
    r"(?i)acuerdo marco|\bA\.?M\.? ?[0-9]|basad[oa]s? en|AMARCO|\bBAM\b|"
    r"pr[oó]rroga|PRORR|sistema din[aá]mico"
)
# Sufijo de lote o anotaciones del REGCON: "CMAYOR/2024/19Y02/0145/L04",
# "802/2024 L8,L10", "113/2024 LOTE 1 bioquímica", "CMAYOR/... (CNMY22/DGTIC/42)".
SUFIJO_REGCON = r"(?i)\s*\(.*$|[\s/_-]+(LOTES?|L)\s*\.?\s*[0-9].*$"


def norm_exp(col: str) -> str:
    """Expediente normalizado: mayúsculas, sin espacios ni separadores."""
    return f"regexp_replace(upper(coalesce({col}, '')), '[^A-Z0-9]', '', 'g')"


def _tiene(con: duckdb.DuckDBPyConnection, nombre: str) -> bool:
    return bool(
        con.execute(
            """SELECT count(*) FROM (SELECT table_name FROM duckdb_tables()
                                     UNION ALL SELECT view_name FROM duckdb_views())
               WHERE table_name = ?""",
            [nombre],
        ).fetchall()[0][0]
    )


def build_ted(con: duckdb.DuckDBPyConnection) -> None:
    con.execute(
        f"""CREATE OR REPLACE TEMP TABLE _ted_exp AS
            SELECT {norm_exp("expediente")} AS exp, comprador_nif AS nif,
                   left(cpv_principal, 5) AS cpv5,
                   min(fecha_publicacion::DATE) AS fecha_doue, any_value(publicacion) AS publicacion
            FROM ted
            WHERE esquema = 'eforms' AND expediente IS NOT NULL
            GROUP BY ALL"""
    )
    con.execute(
        f"""CREATE OR REPLACE TABLE placsp_sara_ted AS
        WITH p AS (
            SELECT id, organo_nombre, organo_nif, administracion, ambito, expediente,
                   {norm_exp("expediente")} AS exp, objeto, tipo_contrato, procedimiento,
                   estado, valor_estimado, importe_adjudicacion_sin_iva,
                   left(cpv_principal, 5) AS cpv5, fecha_publicacion, link
            FROM contratos
            WHERE feed = 'licitaciones' AND sujeto_regulacion_armonizada
              AND fecha_publicacion >= DATE '{DESDE_EFORMS}'
              AND ambito <> 'estatal_en_cv'
              -- Sin anuncio propio en el DOUE: basados en acuerdos marco (se anunció el
              -- acuerdo), prórrogas y negociados sin publicidad. Los simplificados o con
              -- valor bajo el umbral mínimo marcados SARA son errores de la fuente.
              AND procedimiento NOT IN ('Derivado de acuerdo marco', 'Abierto simplificado')
              AND procedimiento NOT ILIKE '%negociado sin publicidad%'
              AND NOT regexp_matches(coalesce(objeto, '') || ' ' || coalesce(expediente, ''),
                                     '{SIN_DOUE_PROPIO}')
              AND coalesce(valor_estimado, 0) >= {UMBRAL_SARA_MIN}
              -- Solo anuncio previo: aún no hay licitación que anunciar.
              AND estado <> 'Anuncio previo'
              -- Expedientes de 2022 o antes: la licitación se anunció con el esquema antiguo
              -- de TED, que no trae expediente (no se puede cruzar por esta vía).
              AND coalesce(TRY_CAST(regexp_extract(expediente, '(20[1-9][0-9])', 1) AS INT),
                           2099) >= 2023),
        por_nif AS (
            SELECT p.id, min(t.fecha_doue) AS fecha_doue, any_value(t.publicacion) AS pub
            FROM p JOIN _ted_exp t ON t.exp = p.exp AND t.nif = p.organo_nif
            WHERE p.exp <> '' GROUP BY 1),
        unicos AS (
            SELECT exp, min(fecha_doue) AS fecha_doue, any_value(publicacion) AS pub
            FROM _ted_exp GROUP BY exp HAVING count(DISTINCT nif) = 1),
        por_exp AS (
            SELECT p.id, u.fecha_doue, u.pub FROM p JOIN unicos u USING (exp)
            WHERE length(p.exp) >= {MIN_LARGO_EXPEDIENTE}),
        por_cpv AS (
            -- Entidades del sector público de la GVA que publican en TED con el NIF de la
            -- Generalitat: mismo expediente y mismo CPV (5 dígitos).
            SELECT p.id, min(t.fecha_doue) AS fecha_doue, any_value(t.publicacion) AS pub
            FROM p JOIN _ted_exp t ON t.exp = p.exp AND t.cpv5 = p.cpv5
            WHERE p.exp <> '' GROUP BY 1),
        por_antiguo AS (
            -- Anuncios del esquema antiguo publicados aún en 2024 (sin expediente ni NIF):
            -- misma división CPV, publicación a ±10 días y valor a ±5 %.
            SELECT p.id, min(t.fecha_publicacion::DATE) AS fecha_doue,
                   any_value(t.publicacion) AS pub
            FROM p JOIN ted t
              ON t.esquema = 'antiguo' AND left(t.cpv_principal, 2) = left(p.cpv5, 2)
             AND abs(t.fecha_publicacion::DATE - p.fecha_publicacion) <= 10
             AND abs(t.valor_total - p.valor_estimado) <= 0.05 * p.valor_estimado
            GROUP BY 1)
        SELECT p.* EXCLUDE (exp, cpv5),
               coalesce(n.pub, e.pub, k.pub, a.pub) AS ted_publicacion,
               coalesce(n.fecha_doue, e.fecha_doue, k.fecha_doue, a.fecha_doue) AS ted_fecha,
               CASE WHEN n.id IS NOT NULL THEN 'nif_expediente'
                    WHEN e.id IS NOT NULL THEN 'expediente'
                    WHEN k.id IS NOT NULL THEN 'expediente_cpv'
                    WHEN a.id IS NOT NULL THEN 'antiguo_cpv_fecha_valor' END AS cruce,
               n.id IS NULL AND e.id IS NULL AND k.id IS NULL AND a.id IS NULL AS sin_ted
        FROM p LEFT JOIN por_nif n USING (id) LEFT JOIN por_exp e USING (id)
        LEFT JOIN por_cpv k USING (id) LEFT JOIN por_antiguo a USING (id)"""
    )
    con.execute(
        """CREATE OR REPLACE TABLE placsp_sara_ted_resumen AS
           SELECT year(fecha_publicacion) AS anio,
                  CASE WHEN administracion IN ('GVA', 'DIP03', 'DIP12', 'DIP46')
                       THEN administracion WHEN administracion IS NULL THEN 'otros'
                       ELSE 'ayuntamientos' END AS administracion,
                  count(*) AS sara,
                  count(*) FILTER (WHERE sin_ted) AS sin_ted,
                  round(100.0 * count(*) FILTER (WHERE sin_ted) / count(*), 1) AS pct_sin_ted,
                  sum(valor_estimado) FILTER (WHERE sin_ted) AS valor_sin_ted
           FROM placsp_sara_ted GROUP BY ALL ORDER BY 1, 2"""
    )


def build_regcon(con: duckdb.DuckDBPyConnection) -> None:
    con.execute(
        f"""CREATE OR REPLACE TABLE regcon_placsp AS
        WITH r AS (
            SELECT registro_id, anio, expediente,
                   {norm_exp(f"regexp_replace(expediente, '{SUFIJO_REGCON}', '')")} AS exp,
                   organo,
                   unidad, objeto, tipo, procedimiento, tipo_tramitacion, clase_de_contrato,
                   imp_adjud_sin_iva, adjudicatario_nif, adjudicatario_nombre,
                   fecha_adjudicacion::DATE AS fecha_adjudicacion, url_placsp, dana
            FROM regcon
            WHERE clase_de_contrato NOT LIKE 'Menor%'
              AND procedimiento NOT ILIKE '%acuerdo marco%'
              AND procedimiento NOT ILIKE '%sistema din%'
              AND coalesce(exp_acuerdo_marco_o_sda, '') NOT IN ('Sí', 'Si')),
        p AS (
            SELECT {norm_exp("expediente")} AS exp, list(id) AS ids,
                   list(DISTINCT a.adjudicatario_nif) AS nifs,
                   sum(importe_adjudicacion_sin_iva) AS importe_placsp
            FROM contratos c LEFT JOIN adjudicaciones a ON a.contrato_id = c.id
            WHERE ambito = 'autonomica' AND expediente IS NOT NULL
            GROUP BY 1)
        SELECT r.* EXCLUDE (exp),
               p.exp IS NOT NULL OR r.url_placsp IS NOT NULL AS en_placsp,
               p.ids[1] AS placsp_id,
               CASE WHEN p.exp IS NULL OR r.adjudicatario_nif IS NULL THEN NULL
                    ELSE list_contains(p.nifs, r.adjudicatario_nif) END AS mismo_adjudicatario
        FROM r LEFT JOIN p ON p.exp = r.exp AND r.exp <> ''"""
    )
    con.execute(
        """CREATE OR REPLACE TABLE regcon_placsp_resumen AS
           SELECT anio, procedimiento, count(*) AS contratos,
                  count(*) FILTER (WHERE NOT en_placsp) AS sin_placsp,
                  round(100.0 * count(*) FILTER (WHERE NOT en_placsp) / count(*), 1)
                    AS pct_sin_placsp,
                  sum(imp_adjud_sin_iva) FILTER (WHERE NOT en_placsp) AS importe_sin_placsp,
                  count(*) FILTER (WHERE mismo_adjudicatario = FALSE) AS adjudicatario_distinto
           FROM regcon_placsp GROUP BY ALL ORDER BY 1, 3 DESC"""
    )


def build(con: duckdb.DuckDBPyConnection) -> None:
    if _tiene(con, "ted") and _tiene(con, "contratos"):
        build_ted(con)
    if _tiene(con, "regcon") and _tiene(con, "contratos"):
        build_regcon(con)


def main() -> None:
    with connect() as con:
        build(con)
    with connect(read_only=True) as con:
        if _tiene(con, "placsp_sara_ted_resumen"):
            print(con.sql("SELECT * FROM placsp_sara_ted_resumen"))
        if _tiene(con, "regcon_placsp_resumen"):
            print(
                con.sql(
                    """SELECT anio, sum(contratos) n, sum(sin_placsp) sin_placsp,
                              round(100.0*sum(sin_placsp)/sum(contratos),1) pct,
                              round(sum(importe_sin_placsp)/1e6,1) meur,
                              sum(adjudicatario_distinto) adj_distinto
                       FROM regcon_placsp_resumen GROUP BY 1 ORDER BY 1"""
                )
            )


if __name__ == "__main__":
    main()
