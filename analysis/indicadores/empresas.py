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


def build_claves(con: duckdb.DuckDBPyConnection) -> None:
    """``claves_nombres``: denominación -> clave normalizada, calculada una sola vez por
    nombre distinto. La UDF de Python dentro de una condición de JOIN impide a DuckDB
    usar un hash join (se vuelve cuadrático con cientos de miles de contratos)."""
    registrar_udf(con)
    partes = []
    if _tiene(con, "adjudicaciones"):
        partes.append(
            "SELECT adjudicatario_nombre AS nombre FROM adjudicaciones "
            "WHERE adjudicatario_nombre IS NOT NULL"
        )
    if _tiene(con, "subvenciones"):
        partes.append(
            "SELECT beneficiario_nombre AS nombre FROM subvenciones "
            "WHERE NOT persona_fisica AND beneficiario_nombre IS NOT NULL"
        )
    if not partes:
        con.execute("CREATE OR REPLACE TABLE claves_nombres (nombre VARCHAR, clave VARCHAR)")
        return
    con.execute(
        f"""CREATE OR REPLACE TABLE claves_nombres AS
            SELECT nombre, clave_empresa(nombre) AS clave
            FROM ({" UNION ".join(partes)})"""
    )


def build(con: duckdb.DuckDBPyConnection) -> None:
    registrar_udf(con)
    build_claves(con)
    if _tiene(con, "entidades_sociales"):
        build_sociales(con)
    if not _tiene(con, "empresas_alias"):
        build_nif_bloques(con)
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
    build_nif_bloques(con)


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


def _primera_aparicion(con_contratos: bool = True) -> str:
    """CTE ``primera``: primera concesión o contrato de cada NIF de persona jurídica."""
    contratos = (
        """UNION ALL
           SELECT a.adjudicatario_nif, c.fecha_ref FROM adjudicaciones a
           JOIN contratos c ON c.id = a.contrato_id WHERE a.adjudicatario_nif IS NOT NULL"""
        if con_contratos
        else ""
    )
    return f"""primera AS (
        SELECT nif, min(f) AS f FROM (
            SELECT beneficiario_nif AS nif, fecha_concesion AS f FROM subvenciones
            WHERE beneficiario_nif IS NOT NULL AND NOT persona_fisica
            {contratos})
        GROUP BY nif)"""


def sql_sociales_subvenciones(con_contratos: bool = True) -> str:
    """Beneficiario (fundación o asociación) inscrito menos de un año antes de la concesión.
    Las asociaciones se casan por denominación y solo si el NIF del beneficiario es de
    asociación o fundación (letra G). Se descartan las entidades cuyo NIF es anterior a la
    inscripción (delegaciones de ONG estatales, fundaciones readaptadas, asociaciones que se
    inscriben tarde): numeración de otra época o concesiones o contratos más de 180 días
    antes (docs/analisis/revision_subvenciones.md, regla S1)."""
    return f"""
        WITH {_primera_aparicion(con_contratos)},
        cand AS (
            SELECT s.id, s.beneficiario_nif, s.fecha_concesion, x.fecha_inscripcion
            FROM subvenciones s JOIN cruce_sociales x ON x.nif = s.beneficiario_nif
            WHERE s.fecha_concesion BETWEEN x.fecha_inscripcion
                                        AND x.fecha_inscripcion + {DIAS_EMPRESA_RECIENTE}
            UNION
            SELECT s.id, s.beneficiario_nif, s.fecha_concesion, x.fecha_inscripcion
            FROM subvenciones s
            JOIN claves_nombres k ON k.nombre = s.beneficiario_nombre
            JOIN cruce_sociales x ON x.clave = k.clave
            WHERE NOT s.persona_fisica AND s.beneficiario_nif LIKE 'G%'
              AND s.fecha_concesion BETWEEN x.fecha_inscripcion
                                        AND x.fecha_inscripcion + {DIAS_EMPRESA_RECIENTE})
        SELECT c.id, min(c.fecha_concesion - c.fecha_inscripcion), {DIAS_EMPRESA_RECIENTE}
        FROM cand c LEFT JOIN primera p ON p.nif = c.beneficiario_nif
        WHERE NOT coalesce(p.f < c.fecha_inscripcion - {DIAS_NIF_PREVIO_SUBV}, FALSE)
          AND NOT {sql_nif_incoherente("c.beneficiario_nif", "c.fecha_inscripcion")}
        GROUP BY c.id"""


# Letra del NIF que corresponde a cada forma jurídica de la clave de denominación.
FORMA_LETRA = {"SL": "B", "SA": "A", "COOP": "F", "SC": "J", "CB": "E"}
DIAS_NIF_PREVIO = 90  # el NIF ya contrataba antes de la constitución: no es una empresa nueva
DIAS_NIF_PREVIO_SUBV = 180  # en subvenciones (desfase normal entre NIF e inscripción)


def build_nif_bloques(con: duckdb.DuckDBPyConnection) -> None:
    """``nif_bloques``: año aproximado de asignación de los NIF de sociedades por prefijo.

    Desde 2019 la AEAT asigna los NIF de personas jurídicas en series nacionales correlativas
    (posiciones 2 a 5): el año de cada prefijo de 4 cifras se calibra con las sociedades cuya
    constitución da el BORME. Un NIF de un bloque de 2 cifras que no aparece desde 2019 es
    anterior. Sirve para descartar cruces por denominación con una sociedad homónima o
    refundada (docs/analisis/revision_ejecucion.md y revision_subvenciones.md)."""
    partes = []
    if not _tiene(con, "cruce_empresas"):
        pass
    elif _tiene(con, "adjudicaciones"):
        partes.append(
            """SELECT a.adjudicatario_nif AS nif, x.fecha_constitucion AS fc
               FROM adjudicaciones a JOIN claves_nombres k ON k.nombre = a.adjudicatario_nombre
               JOIN cruce_empresas x ON x.clave = k.clave"""
        )
    if _tiene(con, "subvenciones") and _tiene(con, "cruce_empresas"):
        partes.append(
            """SELECT s.beneficiario_nif AS nif, x.fecha_constitucion AS fc
               FROM subvenciones s JOIN claves_nombres k ON k.nombre = s.beneficiario_nombre
               JOIN cruce_empresas x ON x.clave = k.clave WHERE NOT s.persona_fisica"""
        )
    if not partes:
        con.execute("CREATE OR REPLACE TABLE nif_bloques (prefijo VARCHAR, n BIGINT, anio DOUBLE)")
        return
    con.execute(
        f"""CREATE OR REPLACE TABLE nif_bloques AS
            WITH m AS (
                SELECT DISTINCT nif, fc FROM ({" UNION ALL ".join(partes)})
                WHERE regexp_matches(nif, '^[AB][0-9]{{8}}$') AND fc IS NOT NULL
                  AND year(fc) >= 2019)
            SELECT substr(nif, 2, 4) AS prefijo, count(*) AS n, median(year(fc)) AS anio
            FROM m GROUP BY 1 HAVING count(*) >= 3"""
    )


def sql_nif_incoherente(nif: str, fecha: str) -> str:
    """Condición SQL: la numeración del NIF de sociedad es de otra época que ``fecha``
    (bloque no usado desde 2019, o calibrado en un año anterior a ``fecha`` − 1). Solo se
    aplica a fechas desde 2020, cuando los bloques de la serie nacional son informativos."""
    return f"""(year({fecha}) >= 2020
        AND regexp_matches(coalesce({nif}, ''), '^[A-W][0-9]{{7}}[0-9A-J]$')
        AND (coalesce((SELECT b.anio FROM nif_bloques b WHERE b.prefijo = substr({nif}, 2, 4))
                      < year({fecha}) - 1, FALSE)
             OR (NOT EXISTS (SELECT 1 FROM nif_bloques b WHERE b.prefijo = substr({nif}, 2, 4))
                 AND NOT EXISTS (SELECT 1 FROM nif_bloques b
                                 WHERE substr(b.prefijo, 1, 2) = substr({nif}, 2, 2)))))"""


def sql_contratos(sin_concurrencia: float | None = None) -> str:
    """Adjudicatario constituido menos de un año antes de la adjudicación, con las reglas
    básicas de la revisión (docs/analisis/revision_ejecucion.md): el NIF no contrataba más de
    90 días antes de la constitución (E1), su numeración casa con la fecha (E2), la forma
    jurídica casa con la letra (E3) y no es una compraventa, concesión o préstamo (E4).

    Con ``sin_concurrencia`` (importe), solo las adjudicaciones sin concurrencia (negociado,
    una sola oferta o contrato menor) en las que el contrato, o lo adjudicado por el mismo
    órgano a la empresa en su primer año, alcanza ese importe."""
    from analysis.indicadores import reglas as R
    from analysis.indicadores.contratos import RE_AL_ALZA_SQL, TIPOS_AL_ALZA

    al_alza = ", ".join(f"'{t}'" for t in TIPOS_AL_ALZA)
    letras = " ".join(f"WHEN '{f}' THEN '{letra}'" for f, letra in FORMA_LETRA.items())
    extra = ""
    if sin_concurrencia is not None:
        extra = f"""
          AND NOT (c.feed = 'licitaciones' AND coalesce(c.n_ofertas_max, 0) >= 2
                   AND c.procedimiento IN ('Abierto', 'Abierto simplificado', 'Restringido'))
          AND greatest(coalesce(c.importe_adjudicacion_sin_iva, 0), (
                SELECT sum(coalesce(c2.importe_adjudicacion_sin_iva, 0))
                FROM contratos c2 JOIN adjudicaciones a2 ON a2.contrato_id = c2.id
                WHERE a2.adjudicatario_nif = a.adjudicatario_nif
                  AND c2.organo_id = c.organo_id
                  AND c2.fecha_ref BETWEEN x.fecha_constitucion
                                       AND x.fecha_constitucion + {DIAS_EMPRESA_RECIENTE}))
              >= {sin_concurrencia}"""
    return f"""
        WITH primera AS (
            SELECT a.adjudicatario_nif AS nif, min(c.fecha_ref) AS f
            FROM adjudicaciones a JOIN contratos c ON c.id = a.contrato_id
            WHERE a.adjudicatario_nif IS NOT NULL GROUP BY 1)
        SELECT DISTINCT c.id, c.fecha_ref - x.fecha_constitucion, {DIAS_EMPRESA_RECIENTE}
        FROM contratos c
        JOIN adjudicaciones a ON a.contrato_id = c.id
        JOIN claves_nombres k ON k.nombre = a.adjudicatario_nombre
        JOIN cruce_empresas x ON x.clave = k.clave
        LEFT JOIN primera p ON p.nif = a.adjudicatario_nif
        WHERE x.fecha_constitucion IS NOT NULL
          AND c.fecha_ref BETWEEN x.fecha_constitucion
                              AND x.fecha_constitucion + {DIAS_EMPRESA_RECIENTE}
          -- E1: el NIF ya contrataba antes de la constitución
          AND NOT coalesce(p.f < x.fecha_constitucion - {DIAS_NIF_PREVIO}, FALSE)
          -- E2: numeración del NIF de otra época
          AND NOT {sql_nif_incoherente("a.adjudicatario_nif", "x.fecha_constitucion")}
          -- E3: la forma jurídica no casa con la letra del NIF
          AND NOT coalesce(CASE split_part(k.clave, '|', 2) {letras} END
                           <> substr(a.adjudicatario_nif, 1, 1), FALSE)
          -- E4: compraventas, concesiones, préstamos (sociedades vehículo)
          AND coalesce(c.tipo_contrato, '') NOT IN ({al_alza})
          AND NOT regexp_matches(coalesce(c.objeto, ''), {R.sql(R.RE_FINANCIERO)})
          AND NOT regexp_matches(coalesce(c.objeto, ''), {R.sql(R.RE_INMUEBLE)})
          AND NOT regexp_matches(coalesce(c.objeto, ''), '{RE_AL_ALZA_SQL}', 'i'){extra}"""


CONCURRENCIA_MIN_EMPRESA = 500_000  # E4 (docs/analisis/revision_subvenciones.md)


def sql_subvenciones(con_contratos: bool = True) -> str:
    """Beneficiario constituido menos de un año antes de la concesión, sin cruces incoherentes
    (NIF de otra época o con concesiones o contratos más de 180 días antes: E1), programas
    masivos, líneas regladas o préstamos (E2) ni ayudas a la creación de empresas o al empleo
    (E3) ni concesiones en concurrencia competitiva por menos de 500.000 € (E4)
    (docs/analisis/revision_subvenciones.md). Como en contratos, también se descarta el
    cruce cuya forma jurídica no casa con la letra del NIF (SL↔B, SA↔A, cooperativa↔F...):
    es una homónima de otra forma o el beneficiario no es la sociedad del BORME."""
    letras = " ".join(f"WHEN '{f}' THEN '{letra}'" for f, letra in FORMA_LETRA.items())
    return f"""
        WITH {_primera_aparicion(con_contratos)}
        SELECT s.id, min(s.fecha_concesion - x.fecha_constitucion), {DIAS_EMPRESA_RECIENTE}
        FROM subvenciones s
        JOIN claves_nombres k ON k.nombre = s.beneficiario_nombre
        JOIN cruce_empresas x ON x.clave = k.clave
        LEFT JOIN primera p ON p.nif = s.beneficiario_nif
        WHERE NOT s.persona_fisica AND x.fecha_constitucion IS NOT NULL
          AND s.fecha_concesion BETWEEN x.fecha_constitucion
                                    AND x.fecha_constitucion + {DIAS_EMPRESA_RECIENTE}
          AND NOT coalesce(p.f < x.fecha_constitucion - {DIAS_NIF_PREVIO_SUBV}, FALSE)
          AND NOT {sql_nif_incoherente("s.beneficiario_nif", "x.fecha_constitucion")}
          AND NOT coalesce(CASE split_part(k.clave, '|', 2) {letras} END
                           <> substr(s.beneficiario_nif, 1, 1), FALSE)
          AND NOT coalesce(s.programa_masivo, FALSE) AND NOT coalesce(s.financiero, FALSE)
          AND coalesce(s.n_beneficiarios_conv, 0) < 100
          AND NOT coalesce(s.emprende, FALSE)
          -- E4: en concurrencia competitiva por menos de 500.000 € la
          -- empresa compitió con otras (reevaluación: 24 de 24 legítimas, ninguna señal)
          AND (coalesce(s.concesion_directa, FALSE)
               OR s.importe >= {CONCURRENCIA_MIN_EMPRESA})
        GROUP BY s.id"""
