"""Autorizaciones de compatibilidad ↔ contratistas y beneficiarios de la Generalitat.

Un empleado público autorizado a trabajar en una empresa privada no es una irregularidad:
la autorización es precisamente el control. Interesa saber si esa empresa **contrata con o
recibe ayudas de la misma conselleria** en la que trabaja el empleado (Ley 53/1984, art. 12:
no se autorizan actividades privadas relacionadas con los asuntos en que intervenga).

- ``compatibilidades_cruces`` (interna: incluye el nombre del empleado, no se publica):
  autorización ↔ contratos (REGCON) y ayudas (GVA Oberta) a la misma entidad, por
  denominación normalizada, con marca ``misma_conselleria``.
- ``compatibilidades_entidades`` (publicable, sin personas): por entidad privada, número de
  autorizaciones y gasto de la Generalitat que recibe, total y de la misma conselleria.

Solo se cruzan entidades con forma de sociedad o entidad (no autónomos con su propio nombre).

Uso:  uv run python -m analysis.compatibilidades
"""

from __future__ import annotations

import duckdb

from analysis.indicadores import empresas
from warehouse.build import connect

ENTIDAD = (
    r"(?i)\b(S\.?\s?L\.?|S\.?\s?A\.?|S\.?L\.?U|S\.?A\.?U|S\.?L\.?P|SOCIEDAD|COOP|FUNDACI|"
    r"ASOCIACI|ASSOCIACI|HOSPITAL|CL[IÍ]NICA|INSTITUT|CENTRO|ESCOLA|ESCUELA|GRUPO|C\.?B\.?)\b"
)
SANIDAD = "(?i)sanidad|sanitat|salud|hospital"


def _sin_prefijo(col: str) -> str:
    """Nombre del órgano sin «Conselleria de», «Institut Valencià de»…: si no, cualquier
    pareja de consellerias se parece (Sanitat ~ Hacienda)."""
    return (
        f"regexp_replace(lower(strip_accents(coalesce({col}, ''))), "
        "'^(vicepresidencia [a-z]+ y )?(conselleria|conseller[ií]a|institut[o]?|agencia|"
        "servei|servicio)( valencian?[oa]?)?( d[e'']? ?(la |l'')?)?', '')"
    )


def build(con: duckdb.DuckDBPyConnection) -> None:
    empresas.registrar_udf(con)
    con.execute(
        f"""CREATE OR REPLACE TEMP TABLE _comp AS
            SELECT *, clave_empresa(entidad) AS clave,
                   CASE WHEN ambito = 'sanidad' THEN 'SANIDAD' ELSE organismo END AS consell
            FROM compatibilidades
            WHERE tipo_actividad = 'privada' AND entidad IS NOT NULL
              AND NOT coalesce(entidad_es_propia, FALSE)
              AND regexp_matches(entidad, '{ENTIDAD}')"""
    )
    con.execute(
        """CREATE OR REPLACE TEMP TABLE _gasto AS
           SELECT 'contrato' AS tipo, adjudicatario_nombre AS nombre,
                  adjudicatario_nif AS nif, organo, fecha_adjudicacion::DATE AS fecha,
                  importe_atribuible AS importe
           FROM regcon_por_proveedor WHERE adjudicatario_nombre IS NOT NULL
           UNION ALL
           SELECT 'subvencion', beneficiario_nombre, beneficiario_nif, conselleria,
                  fecha_concesion, importe
           FROM subvenciones_gva
           WHERE NOT coalesce(persona_fisica, FALSE) AND beneficiario_nombre IS NOT NULL"""
    )
    con.execute(
        """CREATE OR REPLACE TEMP TABLE _gk AS
           SELECT nombre, clave_empresa(nombre) AS clave
           FROM (SELECT DISTINCT nombre FROM _gasto)"""
    )
    con.execute(
        f"""CREATE OR REPLACE TABLE compatibilidades_cruces AS
            SELECT c.anio, c.trimestre, c.ambito, c.organismo, c.puesto, c.actividad,
                   c.entidad, c.persona, g.tipo, g.nombre AS beneficiario, g.nif, g.organo,
                   g.fecha, g.importe,
                   CASE WHEN c.ambito = 'sanidad'
                        THEN regexp_matches(coalesce(g.organo, ''), '{SANIDAD}')
                        ELSE jaro_winkler_similarity({_sin_prefijo("c.organismo")},
                                                     {_sin_prefijo("g.organo")}) > 0.85
                   END AS misma_conselleria
            FROM _comp c
            JOIN _gk k ON k.clave = c.clave AND c.clave IS NOT NULL
            JOIN _gasto g ON g.nombre = k.nombre
            WHERE g.fecha >= DATE '2019-01-01'"""
    )
    con.execute(
        """CREATE OR REPLACE TABLE compatibilidades_entidades AS
           WITH a AS (SELECT entidad, clave, count(*) AS autorizaciones,
                             string_agg(DISTINCT ambito, ', ') AS ambitos
                      FROM _comp GROUP BY entidad, clave),
                g AS (SELECT entidad, any_value(nif) AS nif,
                             count(*) FILTER (WHERE tipo = 'contrato') AS contratos,
                             sum(importe) FILTER (WHERE tipo = 'contrato') AS importe_contratos,
                             count(*) FILTER (WHERE tipo = 'subvencion') AS ayudas,
                             sum(importe) FILTER (WHERE tipo = 'subvencion') AS importe_ayudas,
                             sum(importe) FILTER (WHERE misma_conselleria)
                               AS importe_misma_conselleria
                      FROM (SELECT DISTINCT entidad, tipo, nif, organo, fecha, importe,
                                            misma_conselleria
                            FROM compatibilidades_cruces) GROUP BY entidad)
           SELECT a.entidad, a.autorizaciones, a.ambitos, g.nif, g.contratos,
                  g.importe_contratos, g.ayudas, g.importe_ayudas, g.importe_misma_conselleria
           FROM a JOIN g USING (entidad)
           ORDER BY coalesce(g.importe_misma_conselleria, 0) DESC"""
    )


def main() -> None:
    with connect() as con:
        hay = con.execute(
            "SELECT count(*) FROM duckdb_tables() WHERE table_name = 'compatibilidades'"
        ).fetchone()[0]
        if not hay:
            # datos de la descarga manual de GVA Oberta: no están en GitHub Actions; se
            # conservan los resultados ya publicados
            print("  (sin compatibilidades: descarga manual de GVA Oberta no disponible)")
            return
        build(con)
        print(
            con.sql(
                """SELECT count(*) entidades, sum(autorizaciones) autorizaciones,
                          count(*) FILTER (WHERE importe_misma_conselleria > 0) misma_conselleria,
                          round(sum(importe_misma_conselleria)/1e6, 2) meur_misma
                   FROM compatibilidades_entidades"""
            )
        )
        print(
            con.sql(
                """SELECT entidad, autorizaciones, ambitos, contratos,
                          round(importe_contratos/1e3) k_contr, ayudas,
                          round(importe_misma_conselleria/1e3) k_misma
                   FROM compatibilidades_entidades LIMIT 15"""
            )
        )


if __name__ == "__main__":
    main()
