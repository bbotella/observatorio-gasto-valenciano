"""Comparación línea base (2019 – jun. 2023) vs. periodo de estudio (desde jul. 2023).

Tablas generadas:

- ``cambios_organos``: por órgano de contratación y métrica (tasa de oferta única,
  de negociado sin publicidad, de emergencia, cuota del importe en menores y del mayor
  adjudicatario), valor en cada periodo, diferencia, p-valor de una prueba de dos
  proporciones y q-valor (Benjamini-Hochberg sobre todas las pruebas).
- ``proveedores_emergentes``: adjudicatarios cuya cuota del importe de un órgano pasa de
  marginal (< 5 %) o nula en la línea base a relevante (>= 20 %) en el estudio.
- ``serie_mensual``: tasas mensuales por ámbito para ver rupturas de tendencia.

Advertencias: el cambio de gobierno autonómico coincide con el de los gobiernos
municipales (elecciones de mayo de 2023) y el periodo de estudio incluye la DANA de
octubre de 2024 (emergencias y ayudas masivas). Un cambio significativo no implica
irregularidad; orienta la revisión.
"""

from __future__ import annotations

import math

import duckdb

from analysis import reparto

MIN_N = 10  # contratos por órgano y periodo para comparar proporciones
CUOTA_MARGINAL = 0.05
CUOTA_RELEVANTE = 0.20
MIN_IMPORTE_ORGANO = 100_000  # € por periodo para el análisis de proveedores

# métrica -> (numerador, denominador) como expresiones sobre ``contratos``
METRICAS = {
    "oferta_unica": (
        "procedimiento IN ('Abierto','Abierto simplificado','Restringido') AND n_ofertas_max = 1",
        "procedimiento IN ('Abierto','Abierto simplificado','Restringido') "
        "AND n_ofertas_max IS NOT NULL",
    ),
    "negociado_sin_publicidad": ("procedimiento = 'Negociado sin publicidad'", "TRUE"),
    "emergencia": ("tramitacion_code = '3'", "TRUE"),
    "menores": ("feed = 'menores'", "TRUE"),
}


def _p_dos_proporciones(x1: int, n1: int, x2: int, n2: int) -> float | None:
    """p-valor bilateral de la prueba z de dos proporciones (aprox. normal)."""
    if min(n1, n2) == 0:
        return None
    p = (x1 + x2) / (n1 + n2)
    se = math.sqrt(p * (1 - p) * (1 / n1 + 1 / n2))
    if se == 0:
        return 1.0
    z = (x2 / n2 - x1 / n1) / se
    return math.erfc(abs(z) / math.sqrt(2))


def benjamini_hochberg(pvals: list[float | None]) -> list[float | None]:
    """q-valores de Benjamini-Hochberg (los None se conservan)."""
    idx = sorted((p, i) for i, p in enumerate(pvals) if p is not None)
    m = len(idx)
    q: list[float | None] = [None] * len(pvals)
    prev = 1.0
    for rank in range(m, 0, -1):
        p, i = idx[rank - 1]
        prev = min(prev, p * m / rank)
        q[i] = prev
    return q


def build(
    con: duckdb.DuckDBPyConnection,
    estudio: str = "2023-07-01",
    *,
    tabla: str = "contratos",
    adjudicaciones: str = "adjudicaciones",
    sufijo: str = "",
) -> None:
    """Calcula las tablas de comparación sobre ``tabla`` (PLACSP por defecto; también
    ``contratos_regcon``). Los contratos derivados de acuerdos marco se excluyen: su forma
    de registro cambia con los años y alteraría las tasas."""
    filtro = "procedimiento IS DISTINCT FROM 'Derivado de acuerdo marco'"
    columnas = {r[0] for r in con.execute(f"DESCRIBE {tabla}").fetchall()}
    if "sistema_contratacion_code" in columnas:
        # PLACSP: contratos basados en acuerdos marco o SDA (con el procedimiento del acuerdo)
        filtro += " AND coalesce(sistema_contratacion_code, '') NOT IN ('3', '4')"
    metricas = dict(METRICAS)
    if "dana" in columnas:  # REGCON marca los contratos de la DANA
        metricas["emergencia_sin_dana"] = (
            "tramitacion_code = '3' AND NOT coalesce(dana, FALSE)",
            "TRUE",
        )
    # --- Cambios por órgano -------------------------------------------------------
    partes = []
    for nombre, (num, den) in metricas.items():
        partes.append(
            f"""SELECT organo_id, '{nombre}' AS metrica, periodo,
                       count(*) FILTER (WHERE {num}) AS x,
                       count(*) FILTER (WHERE {den}) AS n
                FROM base GROUP BY organo_id, periodo"""
        )
    con.execute(
        f"""CREATE OR REPLACE TEMP TABLE _conteos AS
            WITH base AS (
                SELECT *, CASE WHEN fecha_ref >= DATE '{estudio}' THEN 'estudio'
                               ELSE 'linea_base' END AS periodo
                FROM {tabla}
                WHERE fecha_ref BETWEEN DATE '2019-01-01' AND current_date AND {filtro})
            {" UNION ALL ".join(partes)}"""
    )
    filas = con.execute(
        """SELECT b.organo_id, b.metrica, b.x, b.n, e.x, e.n
           FROM _conteos b JOIN _conteos e USING (organo_id, metrica)
           WHERE b.periodo = 'linea_base' AND e.periodo = 'estudio'
             AND b.n >= ? AND e.n >= ?""",
        [MIN_N, MIN_N],
    ).fetchall()
    pvals = [_p_dos_proporciones(x1, n1, x2, n2) for _, _, x1, n1, x2, n2 in filas]
    qvals = benjamini_hochberg(pvals)
    con.execute(
        f"""CREATE OR REPLACE TABLE cambios_organos{sufijo} (
             organo_id VARCHAR, metrica VARCHAR, x_base BIGINT, n_base BIGINT,
             x_estudio BIGINT, n_estudio BIGINT, tasa_base DOUBLE, tasa_estudio DOUBLE,
             diferencia DOUBLE, p_valor DOUBLE, q_valor DOUBLE)"""
    )
    if filas:
        con.executemany(
            f"INSERT INTO cambios_organos{sufijo} VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            [
                (o, m, x1, n1, x2, n2, x1 / n1, x2 / n2, x2 / n2 - x1 / n1, p, q)
                for (o, m, x1, n1, x2, n2), p, q in zip(filas, pvals, qvals, strict=True)
            ],
        )
    con.execute(
        f"""CREATE OR REPLACE TABLE cambios_organos{sufijo} AS
           SELECT c.*, o.organo_nombre, o.administracion, o.ambito, o.provincia
           FROM cambios_organos{sufijo} c
           LEFT JOIN (SELECT organo_id, any_value(organo_nombre) AS organo_nombre,
                             any_value(administracion) AS administracion,
                             any_value(ambito) AS ambito, any_value(provincia) AS provincia
                      FROM {tabla} GROUP BY organo_id) o USING (organo_id)"""
    )

    # --- Proveedores emergentes ---------------------------------------------------
    if adjudicaciones == "adjudicaciones":
        reparto.adjudicaciones(con)
        adjudicaciones = """(SELECT contrato_id, nif AS adjudicatario_nif,
                              nombre AS adjudicatario_nombre, importe AS importe_atribuible
                            FROM _reparto)"""
    con.execute(
        f"""CREATE OR REPLACE TABLE proveedores_emergentes{sufijo} AS
        WITH imp AS (
            SELECT c.organo_id,
                   CASE WHEN c.fecha_ref >= DATE '{estudio}' THEN 'estudio'
                        ELSE 'linea_base' END AS periodo,
                   a.adjudicatario_nif AS nif, any_value(a.adjudicatario_nombre) AS nombre,
                   sum(a.importe_atribuible) AS importe,
                   count(*) AS n
            FROM {tabla} c JOIN {adjudicaciones} a ON a.contrato_id = c.id
            WHERE a.adjudicatario_nif IS NOT NULL
              AND c.fecha_ref BETWEEN DATE '2019-01-01' AND current_date AND c.{filtro}
            GROUP BY ALL),
        tot AS (SELECT organo_id, periodo, sum(importe) AS total, sum(n) AS n_total
             FROM imp GROUP BY ALL),
        cuotas AS (
            SELECT i.*, i.importe / nullif(t.total, 0) AS cuota, t.total
            FROM imp i JOIN tot t USING (organo_id, periodo))
        SELECT e.organo_id, e.nif, e.nombre,
               coalesce(b.cuota, 0) AS cuota_base, e.cuota AS cuota_estudio,
               coalesce(b.importe, 0) AS importe_base, e.importe AS importe_estudio,
               coalesce(b.n, 0) AS contratos_base, e.n AS contratos_estudio,
               tb.total AS total_organo_base, e.total AS total_organo_estudio
        FROM cuotas e
        JOIN tot tb ON tb.organo_id = e.organo_id AND tb.periodo = 'linea_base'
        LEFT JOIN cuotas b ON b.organo_id = e.organo_id AND b.nif = e.nif
                          AND b.periodo = 'linea_base'
        WHERE e.periodo = 'estudio'
          AND e.cuota >= {CUOTA_RELEVANTE} AND coalesce(b.cuota, 0) < {CUOTA_MARGINAL}
          AND e.total >= {MIN_IMPORTE_ORGANO} AND tb.total >= {MIN_IMPORTE_ORGANO}
          AND tb.n_total >= {MIN_N}"""
    )
    con.execute(
        f"""CREATE OR REPLACE TABLE proveedores_emergentes{sufijo} AS
           SELECT p.*, o.organo_nombre, o.administracion, o.ambito
           FROM proveedores_emergentes{sufijo} p
           LEFT JOIN (SELECT organo_id, any_value(organo_nombre) AS organo_nombre,
                             any_value(administracion) AS administracion,
                             any_value(ambito) AS ambito
                      FROM {tabla} GROUP BY organo_id) o USING (organo_id)"""
    )

    # --- Serie mensual ------------------------------------------------------------
    num_ou, den_ou = METRICAS["oferta_unica"]
    tasa_sin_dana = (
        "avg((tramitacion_code = '3' AND NOT coalesce(dana, FALSE))::INT)"
        if "dana" in columnas
        else "NULL::DOUBLE"
    )
    con.execute(
        f"""CREATE OR REPLACE TABLE serie_mensual{sufijo} AS
            SELECT date_trunc('month', fecha_ref)::DATE AS mes, ambito,
                   count(*) AS contratos,
                   count(*) FILTER (WHERE {den_ou}) AS n_competitivos,
                   sum(coalesce(importe_adjudicacion_sin_iva, 0)) AS importe,
                   count(*) FILTER (WHERE {num_ou})
                     / nullif(count(*) FILTER (WHERE {den_ou}), 0) AS tasa_oferta_unica,
                   avg((procedimiento = 'Negociado sin publicidad')::INT) AS tasa_nsp,
                   avg((tramitacion_code = '3')::INT) AS tasa_emergencia,
                   {tasa_sin_dana} AS tasa_emergencia_sin_dana,
                   sum(coalesce(importe_adjudicacion_sin_iva, 0)) FILTER (WHERE feed = 'menores')
                     / nullif(sum(coalesce(importe_adjudicacion_sin_iva, 0)), 0)
                     AS cuota_menores
            FROM {tabla}
            WHERE fecha_ref BETWEEN DATE '2019-01-01' AND current_date AND {filtro}
            GROUP BY ALL ORDER BY mes, ambito"""
    )
