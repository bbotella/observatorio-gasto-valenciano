"""Indicadores de riesgo presupuestario de las entidades locales (Hacienda / CONPREL).

Compara cada ayuntamiento con sus pares (mismo tramo de población y año) y marca
valores en el percentil 95 o superior. No hay un umbral legal de "gasto excesivo":
son anomalías estadísticas que orientan la revisión.

Tablas generadas:
- ``metricas_presupuesto``: una fila por entidad y año (gasto por capítulos,
  per cápita, crecimiento interanual, modificaciones de crédito, ejecución).
- ``alertas_presupuesto``: entidad × año × indicador, con valor y umbral (p95 de pares).
"""

from __future__ import annotations

import duckdb

TRLRHL = "BOE-A-2004-4214"  # Texto refundido de la Ley Reguladora de las Haciendas Locales
PERCENTIL = 0.95
BASE_MINIMA = 50_000  # € del año anterior para calcular crecimientos (evita denominadores mínimos)

# (código, descripción, artículo, peso, columna de métrica)
INDICADORES = [
    (
        "crecimiento_atipico_cap2",
        "Crecimiento interanual del gasto en bienes corrientes y servicios (cap. 2) en el 5 % "
        "superior de municipios comparables",
        "Artículo 172",
        0.4,
        "crec_cap2",
    ),
    (
        "crecimiento_atipico_cap4",
        "Crecimiento interanual de transferencias corrientes (cap. 4) en el 5 % superior",
        "Artículo 172",
        0.3,
        "crec_cap4",
    ),
    (
        "crecimiento_atipico_cap6",
        "Crecimiento interanual de inversiones reales (cap. 6) en el 5 % superior",
        "Artículo 172",
        0.3,
        "crec_cap6",
    ),
    (
        "modificaciones_credito_elevadas",
        "Créditos definitivos muy superiores a los iniciales (modificaciones de crédito en el "
        "5 % superior)",
        "Artículo 177",
        0.4,
        "pct_modificacion",
    ),
    (
        "gasto_cap2_per_capita_extremo",
        "Gasto en bienes corrientes y servicios por habitante en el 5 % superior",
        "Artículo 172",
        0.2,
        "cap2_pc",
    ),
]

_METRICAS_SQL = f"""
CREATE OR REPLACE TABLE metricas_presupuesto AS
WITH cap AS (
    SELECT entidad_codigo, any_value(entidad_nombre) AS entidad_nombre,
           any_value(provincia) AS provincia, any_value(codigo_ine) AS codigo_ine,
           max(poblacion) AS poblacion_fuente, anio,
           sum(importe) FILTER (WHERE fase = 'reconocido') AS gasto_reconocido,
           sum(importe) FILTER (WHERE fase = 'definitivo') AS credito_definitivo,
           sum(importe) FILTER (WHERE fase = 'inicial') AS credito_inicial,
           sum(importe) FILTER (WHERE fase = 'reconocido' AND codigo = '2') AS cap2,
           sum(importe) FILTER (WHERE fase = 'reconocido' AND codigo = '4') AS cap4,
           sum(importe) FILTER (WHERE fase = 'reconocido' AND codigo = '6') AS cap6,
           sum(importe) FILTER (WHERE fase = 'reconocido' AND codigo = '7') AS cap7
    FROM presupuestos_eell
    WHERE tipo = 'gasto' AND clasificacion = 'economica' AND nivel = 1
    GROUP BY entidad_codigo, anio),
pob AS (
    SELECT c.*, coalesce(nullif(c.poblacion_fuente, 0), e.poblacion) AS poblacion,
           CASE substr(c.entidad_codigo, 6, 2)
             WHEN 'AA' THEN 'ayuntamiento' WHEN 'DD' THEN 'diputacion'
             WHEN 'MM' THEN 'mancomunidad' WHEN 'AE' THEN 'entidad_menor'
             WHEN 'TT' THEN 'area_metropolitana' END AS tipo_entidad
           , d.codigo_ine IS NOT NULL AS afectado_dana
    FROM cap c LEFT JOIN entidades e ON e.codigo_ine = c.codigo_ine
    LEFT JOIN municipios_dana d ON d.codigo_ine = c.codigo_ine),
lagged AS (
    SELECT *,
           lag(cap2) OVER w AS cap2_ant, lag(cap4) OVER w AS cap4_ant,
           lag(cap6) OVER w AS cap6_ant, lag(anio) OVER w AS anio_ant
    FROM pob WINDOW w AS (PARTITION BY entidad_codigo ORDER BY anio))
SELECT *,
    CASE WHEN anio <= 2022 THEN 'linea_base' WHEN anio = 2023 THEN 'transicion'
         ELSE 'estudio' END AS periodo,
    CASE WHEN poblacion IS NULL THEN NULL
         WHEN poblacion < 1000 THEN 'a <1.000'
         WHEN poblacion <= 5000 THEN 'b 1.000-5.000'
         WHEN poblacion <= 20000 THEN 'c 5.001-20.000'
         WHEN poblacion <= 50000 THEN 'd 20.001-50.000'
         ELSE 'e >50.000' END AS tramo,
    cap2 / nullif(poblacion, 0) AS cap2_pc,
    CASE WHEN anio_ant = anio - 1 AND cap2_ant >= {BASE_MINIMA} THEN cap2 / cap2_ant - 1 END
      AS crec_cap2,
    CASE WHEN anio_ant = anio - 1 AND cap4_ant >= {BASE_MINIMA} THEN cap4 / cap4_ant - 1 END
      AS crec_cap4,
    CASE WHEN anio_ant = anio - 1 AND cap6_ant >= {BASE_MINIMA} THEN cap6 / cap6_ant - 1 END
      AS crec_cap6,
    credito_definitivo / nullif(credito_inicial, 0) - 1 AS pct_modificacion,
    gasto_reconocido / nullif(credito_definitivo, 0) AS tasa_ejecucion
FROM lagged;
"""


def build(con: duckdb.DuckDBPyConnection) -> None:
    # Municipios afectados por la DANA de 2024 (warehouse.build_municipios_dana). Desde 2024
    # se excluyen del grupo de pares y sus alertas llevan contexto 'dana': la reconstrucción
    # dispara el gasto y no debe confundirse con una anomalía.
    con.execute("CREATE TABLE IF NOT EXISTS municipios_dana (codigo_ine VARCHAR, nombre VARCHAR)")
    con.execute(_METRICAS_SQL)
    con.execute(
        """CREATE TABLE IF NOT EXISTS indicadores_def (
             indicador VARCHAR PRIMARY KEY, descripcion VARCHAR, norma VARCHAR,
             articulo VARCHAR, peso DOUBLE)"""
    )
    con.execute(
        """CREATE OR REPLACE TABLE alertas_presupuesto (
             entidad_codigo VARCHAR, anio INTEGER, indicador VARCHAR,
             valor DOUBLE, umbral DOUBLE, contexto VARCHAR)"""
    )
    for cod, desc, art, peso, col in INDICADORES:
        con.execute("DELETE FROM indicadores_def WHERE indicador = ?", [cod])
        con.execute(
            "INSERT INTO indicadores_def VALUES (?, ?, ?, ?, ?)", [cod, desc, TRLRHL, art, peso]
        )
        # Pares: ayuntamientos del mismo tramo de población y año.
        con.execute(
            f"""INSERT INTO alertas_presupuesto
                SELECT m.entidad_codigo, m.anio, '{cod}', m.{col}, p.umbral,
                       CASE WHEN m.afectado_dana AND m.anio >= 2024 THEN 'dana' END
                FROM metricas_presupuesto m
                JOIN (SELECT anio, tramo, quantile_cont({col}, {PERCENTIL}) AS umbral,
                             count({col}) AS n
                      FROM metricas_presupuesto
                      WHERE tipo_entidad = 'ayuntamiento' AND {col} IS NOT NULL
                        AND NOT (afectado_dana AND anio >= 2024)
                      GROUP BY anio, tramo) p USING (anio, tramo)
                WHERE m.tipo_entidad = 'ayuntamiento' AND p.n >= 20
                  AND m.{col} >= p.umbral AND m.{col} > 0"""
        )
