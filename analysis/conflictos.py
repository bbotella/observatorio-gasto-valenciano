"""Posibles conflictos de interés: cargos públicos ↔ empresas ↔ contratos y subvenciones.

1. ``coincidencias_borme``: altos cargos de la Generalitat (``altos_cargos_periodos``) y
   diputados de Les Corts (``declaraciones``) cuyo nombre completo coincide con el de un
   administrador o apoderado inscrito en el BORME (provincias de la CV, desde 2019). La
   coincidencia es por nombre y dos apellidos, sin DNI: **puede ser un homónimo**. Se marca
   ``nombre_repetido`` cuando el nombre aparece en muchas hojas registrales distintas.
2. ``conflictos_contratos``: empresas de esas coincidencias que reciben contratos de la
   Generalitat (REGCON) o subvenciones (GVA Oberta) mientras la persona ocupa el cargo o en
   los dos años siguientes al cese («puertas giratorias»).
3. ``conflictos_declaraciones``: sociedades en las que un diputado declara participación o
   actividad privada y que son adjudicatarias o beneficiarias de la Generalitat.

Son **coincidencias a verificar** con fuentes primarias (BORME, expedientes), no hallazgos.
No se publican en el portal: solo se usan para investigar.

Uso:  uv run python -m analysis.conflictos
"""

from __future__ import annotations

import duckdb

from analysis.indicadores import empresas
from warehouse.build import connect

ANIOS_PUERTA_GIRATORIA = 2
MAX_HOJAS_NOMBRE = 5  # más hojas registrales con el mismo nombre: probable homónimo
# Sociedades con 3 o más altos cargos en su consejo: empresas públicas o participadas por la
# Generalitat (VAERSA, CIEGSA…), donde los altos cargos son consejeros por razón del cargo.
MIN_CARGOS_CONSEJO_PUBLICO = 3
# Entidades públicas por denominación (no son conflicto: el cargo actúa en representación).
PUBLICO = (
    "(?i)MUNICIPAL|CONSORCI|GENERALITAT|DIPUTACI|AYUNTAMIENTO|AJUNTAMENT|PROVINCIAL|"
    "UNIVERSI|HOSPITAL|RECIPLASA|GESTION INTEGRAL DE RESIDUOS SOLIDOS"
)


def _tabla(con: duckdb.DuckDBPyConnection, nombre: str) -> bool:
    return bool(
        con.execute(
            "SELECT count(*) FROM duckdb_tables() WHERE table_name = ?", [nombre]
        ).fetchall()[0][0]
    )


def _clave_persona(col: str) -> str:
    """Nombre completo como conjunto ordenado de palabras (el BORME pone los apellidos
    delante del nombre): sin tildes, mayúsculas, sin partículas."""
    return f"""array_to_string(list_sort(list_filter(
        string_split(regexp_replace(upper(strip_accents({col})), '[^A-Z ]', ' ', 'g'), ' '),
        lambda w: length(w) > 1 AND w NOT IN ('DE', 'DEL', 'LA', 'LAS', 'LOS', 'Y', 'I'))),
        ' ')"""


def build(con: duckdb.DuckDBPyConnection) -> None:
    personas = []
    if _tabla(con, "altos_cargos_periodos"):
        personas.append(
            """SELECT persona, cargo_texto AS cargo, 'alto_cargo' AS ambito,
                      coalesce(desde, DATE '2019-01-01') AS desde,
                      coalesce(hasta, current_date) AS hasta
               FROM altos_cargos_periodos"""
        )
    if _tabla(con, "declaraciones"):
        personas.append(
            """SELECT persona, any_value(cargo) AS cargo, 'diputado' AS ambito,
                      min(fecha_declaracion::DATE) AS desde,
                      coalesce(max(fecha_declaracion::DATE) FILTER (WHERE tipo = 'cese'),
                               current_date) AS hasta
               FROM declaraciones GROUP BY persona"""
        )
    if not personas or not _tabla(con, "borme_cargos"):
        print("  (sin cargos públicos o sin BORME)")
        return
    con.execute(
        f"""CREATE OR REPLACE TEMP TABLE _personas AS
            SELECT *, {_clave_persona("persona")} AS clave
            FROM ({" UNION ALL ".join(personas)})
            WHERE length(persona) > 8"""
    )
    con.execute(
        f"""CREATE OR REPLACE TEMP TABLE _borme AS
            SELECT b.*, {_clave_persona("b.nombre")} AS clave
            FROM borme_cargos b"""
    )
    con.execute(
        f"""CREATE OR REPLACE TABLE coincidencias_borme AS
        WITH hojas AS (SELECT clave, count(DISTINCT hoja) AS n_hojas FROM _borme GROUP BY 1)
        SELECT p.persona, p.cargo AS cargo_publico, p.ambito, p.desde, p.hasta,
               b.hoja, e.denominacion AS empresa, b.cargo AS cargo_empresa, b.tipo AS acto,
               b.fecha_borme,
               CASE WHEN b.fecha_borme < p.desde THEN 'antes'
                    WHEN b.fecha_borme <= p.hasta THEN 'durante'
                    ELSE 'despues' END AS momento,
               h.n_hojas, h.n_hojas > {MAX_HOJAS_NOMBRE} AS nombre_repetido,
               count(DISTINCT p.persona) FILTER (WHERE p.ambito = 'alto_cargo')
                 OVER (PARTITION BY b.hoja) >= {MIN_CARGOS_CONSEJO_PUBLICO} AS consejo_publico
        FROM _personas p
        JOIN _borme b USING (clave)
        JOIN hojas h USING (clave)
        LEFT JOIN empresas e ON e.hoja = b.hoja
        -- al menos tres palabras: nombre y dos apellidos
        WHERE len(string_split(p.clave, ' ')) >= 3"""
    )

    # Empresas de esas coincidencias que contratan o reciben ayudas de la Generalitat.
    empresas.registrar_udf(con)
    fuentes = []
    if _tabla(con, "regcon"):
        fuentes.append(
            """SELECT 'contrato' AS tipo, adjudicatario_nombre AS nombre,
                      adjudicatario_nif AS nif, fecha_adjudicacion::DATE AS fecha,
                      importe_atribuible AS importe, organo AS organo, objeto
               FROM regcon_por_proveedor WHERE adjudicatario_nombre IS NOT NULL"""
        )
    if _tabla(con, "subvenciones_gva"):
        fuentes.append(
            """SELECT 'subvencion', beneficiario_nombre, beneficiario_nif, fecha_concesion,
                      importe, conselleria, convocatoria
               FROM subvenciones_gva
               WHERE NOT coalesce(persona_fisica, FALSE) AND beneficiario_nombre IS NOT NULL"""
        )
    if not fuentes:
        return
    con.execute(
        f"""CREATE OR REPLACE TEMP TABLE _gasto AS
            SELECT * FROM ({" UNION ALL ".join(fuentes)})"""
    )
    con.execute(
        """CREATE OR REPLACE TEMP TABLE _claves AS
           SELECT nombre, clave_empresa(nombre) AS clave
           FROM (SELECT DISTINCT nombre FROM _gasto)"""
    )
    con.execute(
        f"""CREATE OR REPLACE TABLE conflictos_contratos AS
        WITH emp AS (
            SELECT c.persona, c.cargo_publico, c.ambito, c.desde, c.hasta, c.hoja,
                   c.empresa, c.nombre_repetido, x.clave,
                   string_agg(DISTINCT c.momento, ', ') AS momento_borme,
                   min(c.fecha_borme) AS primera_fecha_borme
            FROM coincidencias_borme c JOIN cruce_empresas x ON x.hoja = c.hoja
            WHERE NOT c.consejo_publico
              -- empresas municipales, provinciales o de la Generalitat
              AND NOT regexp_matches(coalesce(c.empresa, ''), '{PUBLICO}')
            GROUP BY ALL)
        SELECT emp.persona, emp.cargo_publico, emp.ambito, emp.desde, emp.hasta, emp.empresa,
               emp.nombre_repetido, emp.momento_borme, emp.primera_fecha_borme,
               g.tipo, g.nif, g.fecha, g.importe, g.organo, g.objeto,
               CASE WHEN g.fecha BETWEEN emp.desde AND emp.hasta THEN 'durante'
                    ELSE 'tras_cese' END AS momento
        FROM emp
        JOIN _claves k ON k.clave = emp.clave
        JOIN _gasto g ON g.nombre = k.nombre
        WHERE g.fecha BETWEEN emp.desde
                          AND emp.hasta + INTERVAL {ANIOS_PUERTA_GIRATORIA} YEAR"""
    )
    if _tabla(con, "declaraciones_participaciones"):
        con.execute(
            f"""CREATE OR REPLACE TABLE conflictos_declaraciones AS
            WITH d AS (
                SELECT persona, cargo, fecha_declaracion, 'participacion' AS relacion,
                       sociedad AS entidad, nif
                FROM declaraciones_participaciones
                UNION ALL
                SELECT persona, cargo, fecha_declaracion, 'actividad_privada', entidad, NULL
                FROM declaraciones_actividades WHERE categoria = 'actividad_privada'),
            dk AS (SELECT *, clave_empresa(entidad) AS clave FROM d
                   WHERE entidad IS NOT NULL AND NOT regexp_matches(entidad, '{PUBLICO}')),
            m AS (
                -- por NIF si se declaró; si no, por denominación normalizada
                SELECT dk.*, g.* FROM dk JOIN _gasto g ON g.nif = dk.nif
                WHERE dk.nif IS NOT NULL
                UNION ALL
                SELECT dk.*, g.* FROM dk
                JOIN _claves k ON k.clave = dk.clave
                JOIN _gasto g ON g.nombre = k.nombre
                WHERE dk.nif IS NULL AND dk.clave IS NOT NULL)
            SELECT persona, cargo, relacion, entidad, tipo, nombre, nif_1 AS nif_gasto,
                   fecha, importe, organo, objeto
            FROM m WHERE fecha >= DATE '2019-01-01'"""
        )


def main() -> None:
    with connect() as con:
        build(con)
        for t in ("coincidencias_borme", "conflictos_contratos", "conflictos_declaraciones"):
            if _tabla(con, t):
                print(t, con.execute(f"SELECT count(*) FROM {t}").fetchall()[0][0])


if __name__ == "__main__":
    main()
