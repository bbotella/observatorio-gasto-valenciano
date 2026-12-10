"""Cruce de adjudicatarios y beneficiarios con el BORME (por denominación normalizada).

Crea ``cruce_empresas``: clave de denominación -> hoja registral y fecha de constitución,
solo para claves que apuntan a una única hoja (las ambiguas se descartan para no
atribuir datos de un homónimo). Lo usan los indicadores ``empresa_reciente`` de
contratos y subvenciones.
"""

from __future__ import annotations

import duckdb

from normalize.empresas import clave_empresa

DIAS_EMPRESA_RECIENTE = 365


def registrar_udf(con: duckdb.DuckDBPyConnection) -> None:
    ya = con.execute(
        "SELECT count(*) FROM duckdb_functions() WHERE function_name = 'clave_empresa'"
    ).fetchall()[0][0]
    if not ya:
        con.create_function(
            "clave_empresa", clave_empresa, ["VARCHAR"], "VARCHAR", null_handling="special"
        )


def build(con: duckdb.DuckDBPyConnection) -> None:
    registrar_udf(con)
    if _tiene(con, "entidades_sociales"):
        build_sociales(con)
    if not _tiene(con, "empresas_alias"):
        return
    con.execute(
        """CREATE OR REPLACE TABLE cruce_empresas AS
           WITH unicas AS (
               SELECT clave, any_value(hoja) AS hoja
               FROM empresas_alias GROUP BY clave HAVING count(DISTINCT hoja) = 1)
           SELECT u.clave, u.hoja, e.denominacion, e.provincia, e.fecha_constitucion,
                  e.capital
           FROM unicas u JOIN empresas e USING (hoja)"""
    )


def _tiene(con: duckdb.DuckDBPyConnection, tabla: str) -> bool:
    return bool(
        con.execute(
            "SELECT count(*) FROM duckdb_tables() WHERE table_name = ?", [tabla]
        ).fetchone()[0]
    )


def build_sociales(con: duckdb.DuckDBPyConnection) -> None:
    """``cruce_sociales``: fecha de inscripción de fundaciones (por NIF) y asociaciones
    (por denominación normalizada, solo claves únicas en el registro)."""
    registrar_udf(con)
    con.execute(
        """CREATE OR REPLACE TABLE cruce_sociales AS
           SELECT nif, NULL::VARCHAR AS clave, tipo, nombre, fecha_inscripcion
           FROM entidades_sociales
           WHERE nif IS NOT NULL AND fecha_inscripcion IS NOT NULL
           QUALIFY count(*) OVER (PARTITION BY nif) = 1
           UNION ALL
           SELECT NULL, clave, 'asociacion', any_value(nombre), any_value(fecha_inscripcion)
           FROM (SELECT *, clave_empresa(nombre) AS clave FROM entidades_sociales
                 WHERE tipo = 'asociacion' AND fecha_inscripcion IS NOT NULL)
           WHERE clave IS NOT NULL
           GROUP BY clave HAVING count(*) = 1"""
    )


def sql_sociales_subvenciones() -> str:
    """Beneficiario (fundación o asociación) inscrito menos de un año antes de la concesión.
    Las asociaciones se casan por denominación y solo si el NIF del beneficiario es de
    asociación o fundación (letra G)."""
    return f"""
        SELECT s.id, s.fecha_concesion - x.fecha_inscripcion, {DIAS_EMPRESA_RECIENTE}
        FROM subvenciones s JOIN cruce_sociales x ON x.nif = s.beneficiario_nif
        WHERE s.fecha_concesion BETWEEN x.fecha_inscripcion
                                    AND x.fecha_inscripcion + {DIAS_EMPRESA_RECIENTE}
        UNION
        SELECT s.id, s.fecha_concesion - x.fecha_inscripcion, {DIAS_EMPRESA_RECIENTE}
        FROM subvenciones s JOIN cruce_sociales x
          ON x.clave = clave_empresa(s.beneficiario_nombre)
        WHERE NOT s.persona_fisica AND s.beneficiario_nif LIKE 'G%'
          AND s.fecha_concesion BETWEEN x.fecha_inscripcion
                                    AND x.fecha_inscripcion + {DIAS_EMPRESA_RECIENTE}"""


def sql_contratos() -> str:
    return f"""
        SELECT DISTINCT c.id, c.fecha_ref - x.fecha_constitucion, {DIAS_EMPRESA_RECIENTE}
        FROM contratos c
        JOIN adjudicaciones a ON a.contrato_id = c.id
        JOIN cruce_empresas x ON x.clave = clave_empresa(a.adjudicatario_nombre)
        WHERE x.fecha_constitucion IS NOT NULL
          AND c.fecha_ref BETWEEN x.fecha_constitucion
                              AND x.fecha_constitucion + {DIAS_EMPRESA_RECIENTE}"""


def sql_subvenciones() -> str:
    return f"""
        SELECT DISTINCT s.id, s.fecha_concesion - x.fecha_constitucion, {DIAS_EMPRESA_RECIENTE}
        FROM subvenciones s
        JOIN cruce_empresas x ON x.clave = clave_empresa(s.beneficiario_nombre)
        WHERE NOT s.persona_fisica AND x.fecha_constitucion IS NOT NULL
          AND s.fecha_concesion BETWEEN x.fecha_constitucion
                                    AND x.fecha_constitucion + {DIAS_EMPRESA_RECIENTE}"""
