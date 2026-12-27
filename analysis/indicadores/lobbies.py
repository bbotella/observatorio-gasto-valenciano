"""Cruce del Registro de Grupos de Interés (REGIA) con contratos y subvenciones de la GVA.

Una reunión de un grupo de interés con un alto cargo es legal y está registrada (Ley 25/2018
de la CV, reguladora de la actividad de los grupos de interés, y Decreto 172/2021). Lo que
interesa revisar es la secuencia *reunión → adjudicación o concesión al mismo NIF* en los
meses siguientes, sobre todo cuando:

- es el **primer contrato** del grupo con la Generalitat desde 2019 (no había relación
  previa), o
- el contrato o la ayuda **no es competitivo**: menor, negociado sin publicidad,
  emergencia o concesión directa.

Tablas:

- ``lobby_contratos``: contratos del Registro Oficial de Contratos de la Generalitat
  adjudicados a un NIF en los ``VENTANA_DIAS`` días posteriores a una reunión de ese NIF
  (se asocia la reunión inmediatamente anterior).
- ``lobby_subvenciones``: lo mismo con las concesiones de la BDNS de la Generalitat
  (si la tabla ``subvenciones`` existe).
- ``lobby_resumen``: una fila por grupo de interés, con reuniones, contratos y ayudas
  posteriores y las marcas anteriores.

El REGIA no identifica a los clientes de las consultoras de lobby: solo se cruza el NIF
del propio grupo registrado.
"""

from __future__ import annotations

import duckdb

VENTANA_DIAS = 365
NO_COMPETITIVO_CONTRATO = (
    "(c.procedimiento IN ('Contrato menor', 'Negociado sin publicidad') "
    "OR c.procedimiento LIKE 'Adjudicación directa%' OR c.tramitacion_code = '3')"
)


def _tablas(con: duckdb.DuckDBPyConnection) -> set[str]:
    return {
        t
        for (t,) in con.execute(
            "SELECT table_name FROM duckdb_tables() UNION SELECT view_name FROM duckdb_views()"
        ).fetchall()
    }


def build(con: duckdb.DuckDBPyConnection) -> None:
    t = _tablas(con)
    if not {"regia_grupos", "regia_reuniones"} <= t:
        return
    con.execute(
        """CREATE OR REPLACE TEMP TABLE _reuniones AS
           SELECT g.nif, any_value(g.nombre) AS grupo, r.id_reunion, r.fecha, r.cargos,
                  r.asuntos
           FROM regia_grupos g JOIN regia_reuniones r USING (id_reunion)
           WHERE r.fecha BETWEEN DATE '2019-01-01' AND current_date
           GROUP BY ALL"""
    )
    con.execute(
        """CREATE OR REPLACE TEMP TABLE _primera AS
           SELECT nif, min(fecha) AS primera_reunion, count(*) AS n_reuniones
           FROM _reuniones GROUP BY nif"""
    )

    if {"contratos_regcon", "adjudicaciones_regcon"} <= t:
        con.execute(
            f"""CREATE OR REPLACE TABLE lobby_contratos AS
            WITH ad AS (
                SELECT a.adjudicatario_nif AS nif, a.importe_atribuible, c.*,
                       {NO_COMPETITIVO_CONTRATO} AS no_competitivo
                FROM adjudicaciones_regcon a JOIN contratos_regcon c ON c.id = a.contrato_id
                WHERE c.fecha_ref BETWEEN DATE '2019-01-01' AND current_date
                  AND a.adjudicatario_nif IN (SELECT nif FROM _primera)),
            previos AS (
                SELECT p.nif, count(ad.id) AS n_previos
                FROM _primera p LEFT JOIN ad ON ad.nif = p.nif
                                            AND ad.fecha_ref < p.primera_reunion
                GROUP BY p.nif),
            pares AS (
                SELECT ad.*, r.id_reunion, r.fecha AS fecha_reunion, r.cargos, r.asuntos,
                       r.grupo,
                       row_number() OVER (PARTITION BY ad.id, ad.nif
                                          ORDER BY r.fecha DESC) AS rn
                FROM ad JOIN _reuniones r
                  ON r.nif = ad.nif AND ad.fecha_ref >= r.fecha
                 AND ad.fecha_ref <= r.fecha + {VENTANA_DIAS})
            SELECT p.nif, p.grupo, p.id_reunion, p.fecha_reunion, p.cargos, p.asuntos,
                   p.id AS contrato_id, p.organo_nombre, p.objeto, p.procedimiento,
                   p.tramitacion_code, p.importe_atribuible AS importe,
                   p.fecha_ref AS fecha, p.fecha_ref - p.fecha_reunion AS dias,
                   p.no_competitivo, pv.n_previos = 0 AS sin_relacion_previa
            FROM pares p JOIN previos pv USING (nif)
            WHERE p.rn = 1"""
        )

    if "subvenciones" in t:
        con.execute(
            f"""CREATE OR REPLACE TABLE lobby_subvenciones AS
            WITH s AS (
                SELECT s.* FROM subvenciones s
                WHERE s.administracion = 'GVA'
                  AND s.beneficiario_nif IN (SELECT nif FROM _primera)
                  AND s.fecha_concesion BETWEEN DATE '2019-01-01' AND current_date),
            previos AS (
                SELECT p.nif, count(s.id) AS n_previos
                FROM _primera p LEFT JOIN s ON s.beneficiario_nif = p.nif
                                           AND s.fecha_concesion < p.primera_reunion
                GROUP BY p.nif),
            pares AS (
                SELECT s.*, r.id_reunion, r.fecha AS fecha_reunion, r.cargos, r.asuntos,
                       r.grupo,
                       row_number() OVER (PARTITION BY s.id ORDER BY r.fecha DESC) AS rn
                FROM s JOIN _reuniones r
                  ON r.nif = s.beneficiario_nif AND s.fecha_concesion >= r.fecha
                 AND s.fecha_concesion <= r.fecha + {VENTANA_DIAS})
            SELECT p.beneficiario_nif AS nif, p.grupo, p.id_reunion, p.fecha_reunion,
                   p.cargos, p.asuntos, p.id AS concesion_id, p.nivel3 AS concedente,
                   p.convocatoria, p.importe, p.fecha_concesion AS fecha,
                   p.fecha_concesion - p.fecha_reunion AS dias,
                   coalesce(p.concesion_directa, FALSE) AS no_competitivo,
                   pv.n_previos = 0 AS sin_relacion_previa
            FROM pares p JOIN previos pv ON pv.nif = p.beneficiario_nif
            WHERE p.rn = 1 AND NOT coalesce(p.programa_masivo, FALSE)"""
        )

    t = _tablas(con)
    partes = []
    for tabla, tipo in (("lobby_contratos", "contrato"), ("lobby_subvenciones", "subvencion")):
        if tabla in t:
            partes.append(
                f"""SELECT nif, '{tipo}' AS tipo, importe, no_competitivo,
                           sin_relacion_previa FROM {tabla}"""
            )
    union = " UNION ALL ".join(partes) or (
        "SELECT NULL::VARCHAR AS nif, NULL::VARCHAR AS tipo, NULL::DOUBLE AS importe, "
        "NULL::BOOLEAN AS no_competitivo, NULL::BOOLEAN AS sin_relacion_previa WHERE FALSE"
    )
    con.execute(
        f"""CREATE OR REPLACE TABLE lobby_resumen AS
        WITH x AS ({union})
        SELECT p.nif, (SELECT any_value(grupo) FROM _reuniones r WHERE r.nif = p.nif) AS grupo,
               p.n_reuniones, p.primera_reunion,
               count(*) FILTER (WHERE x.tipo = 'contrato') AS contratos_posteriores,
               coalesce(sum(x.importe) FILTER (WHERE x.tipo = 'contrato'), 0)
                 AS importe_contratos,
               count(*) FILTER (WHERE x.tipo = 'subvencion') AS ayudas_posteriores,
               coalesce(sum(x.importe) FILTER (WHERE x.tipo = 'subvencion'), 0)
                 AS importe_ayudas,
               count(*) FILTER (WHERE x.no_competitivo) AS no_competitivos,
               coalesce(bool_or(x.sin_relacion_previa), FALSE) AS sin_relacion_previa
        FROM _primera p LEFT JOIN x USING (nif)
        GROUP BY ALL"""
    )
