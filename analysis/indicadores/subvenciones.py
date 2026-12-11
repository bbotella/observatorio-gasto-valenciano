"""Indicadores de riesgo sobre subvenciones (BDNS).

Genera ``alertas_subvenciones`` (concesión × indicador), ``riesgo_subvenciones``
(puntuación por concesión) y ``alertas_concedentes`` (métricas por órgano concedente
y periodo). Requiere las tablas ``subvenciones`` e ``indicadores_def`` (esta la crea
``analysis.indicadores.contratos``; aquí se añaden filas).

Base legal: el régimen ordinario es la concurrencia competitiva (Ley 38/2003, art. 22.1);
la concesión directa es excepcional (art. 22.2; RD 887/2006, art. 67; en la Generalitat,
Ley 1/2015, art. 168).
"""

from __future__ import annotations

from pathlib import Path

import duckdb
import yaml

ROOT = Path(__file__).resolve().parents[2]
P = yaml.safe_load((ROOT / "config" / "periodos.yaml").read_text())

LGS = "BOE-A-2003-20977"
RLGS = "BOE-A-2006-13371"

RECURRENTE_MIN = 3  # concesiones directas del mismo órgano al mismo beneficiario
PUBLICACION_TARDIA_DIAS = 180

INDICADORES: list[tuple[str, str, str, str, float, str]] = [
    (
        "directa_no_nominativa",
        "Concesión directa no identificada como nominativa (posible excepcional, art. 22.2.c)",
        LGS,
        "Artículo 22",
        0.5,
        """SELECT id, importe, NULL FROM subvenciones
           WHERE concesion_directa AND NOT coalesce(nominativa, false)
             AND NOT coalesce(programa_masivo, false)""",
    ),
    (
        "beneficiario_recurrente_directa",
        f"Beneficiario con al menos {RECURRENTE_MIN} concesiones directas del mismo órgano "
        "en el periodo",
        RLGS,
        "Artículo 67",
        0.6,
        f"""SELECT id, n, {RECURRENTE_MIN} FROM (
              SELECT id, count(*) OVER (PARTITION BY nivel3, beneficiario_nif, periodo) AS n
              FROM (SELECT *, CASE WHEN fecha_concesion >= DATE '{{estudio}}' THEN 'estudio'
                                   ELSE 'linea_base' END AS periodo FROM subvenciones)
              WHERE concesion_directa AND beneficiario_nif IS NOT NULL
                AND NOT persona_fisica AND NOT coalesce(programa_masivo, false))
            WHERE n >= {RECURRENTE_MIN}""",
    ),
    (
        "publicacion_tardia",
        f"Comunicada a la BDNS más de {PUBLICACION_TARDIA_DIAS} días después de concederse",
        LGS,
        "Artículo 20",
        0.2,
        f"""SELECT id, fecha_alta - fecha_concesion, {PUBLICACION_TARDIA_DIAS}
            FROM subvenciones
            WHERE fecha_alta - fecha_concesion > {PUBLICACION_TARDIA_DIAS}
              AND NOT coalesce(programa_masivo, false)""",
    ),
    (
        "beneficiario_tambien_contratista",
        "Beneficiario de concesión directa que también es adjudicatario de contratos de la "
        "misma administración",
        LGS,
        "Artículo 22",
        0.4,
        # Misma administración: mismo municipio, misma diputación o la Generalitat.
        # Semi-join sobre pares (NIF, administración) distintos: un JOIN directo multiplica
        # filas (miles de contratos × miles de concesiones del mismo NIF).
        """WITH contratistas AS (
               SELECT DISTINCT a.adjudicatario_nif AS nif, c.administracion
               FROM adjudicaciones a JOIN contratos c ON c.id = a.contrato_id
               WHERE a.adjudicatario_nif IS NOT NULL)
           SELECT s.id, NULL, NULL
           FROM subvenciones s
           SEMI JOIN contratistas k
             ON k.nif = s.beneficiario_nif AND k.administracion = s.administracion
           WHERE s.concesion_directa AND NOT s.persona_fisica
             AND NOT coalesce(s.programa_masivo, false)""",
    ),
]


def build(con: duckdb.DuckDBPyConnection) -> None:
    estudio = P["estudio"]["inicio"]
    con.execute(
        """CREATE TABLE IF NOT EXISTS indicadores_def (
             indicador VARCHAR PRIMARY KEY, descripcion VARCHAR, norma VARCHAR,
             articulo VARCHAR, peso DOUBLE)"""
    )
    con.execute(
        """CREATE OR REPLACE TABLE alertas_subvenciones (
             subvencion_id BIGINT, indicador VARCHAR, valor DOUBLE, umbral DOUBLE)"""
    )
    tiene_contratos = bool(
        con.execute(
            "SELECT count(*) FROM duckdb_tables() WHERE table_name = 'adjudicaciones'"
        ).fetchone()[0]
    )
    indicadores = list(INDICADORES)
    if con.execute(
        "SELECT count(*) FROM duckdb_tables() WHERE table_name = 'cruce_empresas'"
    ).fetchone()[0]:
        from analysis.indicadores import empresas

        empresas.registrar_udf(con)
        indicadores.append(
            (
                "empresa_reciente_subvencion",
                "Beneficiario constituido menos de un año antes de la concesión "
                "(cruce con el BORME por denominación: coincidencia a revisar)",
                LGS,
                "Artículo 13",
                0.4,
                empresas.sql_subvenciones(),
            )
        )
    if con.execute(
        "SELECT count(*) FROM duckdb_tables() WHERE table_name = 'cruce_sociales'"
    ).fetchone()[0]:
        from analysis.indicadores import empresas

        empresas.registrar_udf(con)
        indicadores.append(
            (
                "entidad_reciente_subvencion",
                "Fundación o asociación inscrita en el registro autonómico menos de un año "
                "antes de la concesión (asociaciones: cruce por denominación, a revisar)",
                LGS,
                "Artículo 13",
                0.4,
                empresas.sql_sociales_subvenciones(),
            )
        )
    for cod, desc, norma, art, peso, sql in indicadores:
        if cod == "beneficiario_tambien_contratista" and not tiene_contratos:
            continue
        con.execute("DELETE FROM indicadores_def WHERE indicador = ?", [cod])
        con.execute(
            "INSERT INTO indicadores_def VALUES (?, ?, ?, ?, ?)", [cod, desc, norma, art, peso]
        )
        con.execute(
            f"""INSERT INTO alertas_subvenciones
                SELECT t.c0, '{cod}', t.c1::DOUBLE, t.c2::DOUBLE
                FROM ({sql.replace("{estudio}", str(estudio))}) AS t(c0, c1, c2)"""
        )

    con.execute(
        f"""CREATE OR REPLACE TABLE riesgo_subvenciones AS
            SELECT s.id AS subvencion_id, s.nivel1, s.nivel2, s.nivel3, s.ambito, s.codigo_ine,
                   s.beneficiario_nif, s.beneficiario_nombre, s.importe, s.fecha_concesion,
                   s.convocatoria, s.tipo_convocatoria, s.concesion_directa,
                   CASE WHEN s.fecha_concesion >= DATE '{estudio}' THEN 'estudio'
                        ELSE 'linea_base' END AS periodo,
                   coalesce(sum(d.peso), 0) AS puntuacion,
                   list(DISTINCT a.indicador ORDER BY a.indicador)
                     FILTER (WHERE a.indicador IS NOT NULL) AS indicadores
            FROM subvenciones s
            LEFT JOIN (SELECT DISTINCT subvencion_id, indicador FROM alertas_subvenciones) a
                   ON a.subvencion_id = s.id
            LEFT JOIN indicadores_def d USING (indicador)
            GROUP BY ALL"""
    )

    con.execute(
        """CREATE OR REPLACE TABLE alertas_concedentes AS
        WITH imp AS (
            SELECT nivel3, periodo, beneficiario_nif, sum(importe) AS importe
            FROM riesgo_subvenciones
            WHERE beneficiario_nif IS NOT NULL AND importe > 0
            GROUP BY ALL),
        cuotas AS (
            SELECT nivel3, periodo,
                   importe / sum(importe) OVER (PARTITION BY nivel3, periodo) AS cuota
            FROM imp),
        conc AS (
            SELECT nivel3, periodo, count(*) AS n_beneficiarios,
                   sum(cuota * cuota) AS hhi, max(cuota) AS cuota_mayor
            FROM cuotas GROUP BY ALL)
        SELECT r.nivel3, any_value(r.nivel2) AS nivel2, any_value(r.ambito) AS ambito,
               any_value(r.codigo_ine) AS codigo_ine, r.periodo,
               count(*) AS n_concesiones, sum(r.importe) AS importe,
               sum(r.importe) FILTER (WHERE r.concesion_directa) AS importe_directa,
               sum(r.importe) FILTER (WHERE r.concesion_directa)
                 / nullif(sum(r.importe), 0) AS cuota_directa,
               avg(r.puntuacion) AS puntuacion_media,
               count(*) FILTER (WHERE r.puntuacion > 0) AS n_con_alertas,
               c.n_beneficiarios, c.hhi, c.cuota_mayor
        FROM riesgo_subvenciones r
        LEFT JOIN conc c USING (nivel3, periodo)
        GROUP BY r.nivel3, r.periodo, c.n_beneficiarios, c.hhi, c.cuota_mayor"""
    )
