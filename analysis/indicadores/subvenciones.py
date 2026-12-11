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

RECURRENTE_MIN = 3  # concesiones directas del mismo órgano al mismo beneficiario en un año
PUBLICACION_TARDIA_DIAS = 180
# Línea reglada: convocatoria con al menos tantos beneficiarios distintos (decretos de bases
# con decenas o cientos de beneficiarios). La revisión proponía 20 concesiones; se usa la
# variante estricta que propone el mismo documento para no perder repartos entre pocas
# entidades elegidas (docs/analisis/revision_subvenciones.md, advertencia sobre D6 y T8).
LINEA_REGLADA_MIN = 50
CONTRATOS_MIN = 5_000  # € de contratos por debajo de los cuales la relación es anecdótica
CARGA_BLOQUE_MIN = 50  # altas del mismo órgano el mismo día: regularización en bloque

# Filtros comunes (revision_subvenciones.md): personas físicas, beneficiarios públicos,
# instrumentos financieros, líneas regladas, programas masivos y pagos de contratos
# registrados como subvención.
_PRIVADA = """NOT persona_fisica AND NOT coalesce(beneficiario_publico, FALSE)
    AND NOT coalesce(programa_masivo, FALSE) AND NOT coalesce(pago_contrato, FALSE)"""
_SIN_LINEA = f"""NOT coalesce(financiero, FALSE)
    AND coalesce(n_beneficiarios_conv, 0) < {LINEA_REGLADA_MIN}"""

INDICADORES: list[tuple[str, str, str, str, float, str]] = [
    (
        "directa_no_nominativa",
        "Concesión directa a una entidad privada que no es nominativa, prevista en una ley ni "
        "parte de una línea reglada (posible excepcional, art. 22.2.c)",
        LGS,
        "Artículo 22",
        0.5,
        f"""SELECT id, importe, NULL FROM subvenciones
           WHERE concesion_directa AND {_PRIVADA} AND {_SIN_LINEA}
             AND NOT coalesce(nominativa, FALSE) AND NOT coalesce(prevista_en_ley, FALSE)""",
    ),
    (
        "beneficiario_recurrente_directa",
        f"Entidad privada con al menos {RECURRENTE_MIN} concesiones directas del mismo órgano "
        "en un mismo año natural",
        RLGS,
        "Artículo 67",
        0.6,
        # Por año natural: en el periodo de estudio (41 meses) una nominativa anual repetida
        # tres años bastaba para saltar. El órgano es nivel3 o, si falta (universidades y
        # Cámara de Comercio, nivel «OTROS»), nivel2.
        f"""SELECT id, n, {RECURRENTE_MIN} FROM (
              SELECT id, count(*) OVER (PARTITION BY coalesce(nivel3, nivel2), beneficiario_nif,
                                                     year(fecha_concesion)) AS n
              FROM subvenciones
              WHERE concesion_directa AND beneficiario_nif IS NOT NULL AND {_PRIVADA}
                AND {_SIN_LINEA} AND NOT coalesce(prevista_en_ley, FALSE))
            WHERE n >= {RECURRENTE_MIN}""",
    ),
    (
        "publicacion_tardia",
        f"Concesión directa a una entidad privada comunicada a la BDNS más de "
        f"{PUBLICACION_TARDIA_DIAS} días después de concederse",
        LGS,
        "Artículo 20",
        0.2,
        # En concurrencia la resolución se publica en el diario oficial; las nominativas,
        # las previstas en ley, las líneas y las cargas en bloque son regularizaciones.
        f"""SELECT id, fecha_alta - fecha_concesion, {PUBLICACION_TARDIA_DIAS} FROM (
              SELECT *, count(*) OVER (PARTITION BY coalesce(nivel3, nivel2), fecha_alta)
                          AS lote_n,
                        count(DISTINCT date_trunc('month', fecha_concesion))
                          OVER (PARTITION BY coalesce(nivel3, nivel2), fecha_alta) AS lote_meses
              FROM subvenciones)
            WHERE fecha_alta - fecha_concesion > {PUBLICACION_TARDIA_DIAS}
              AND concesion_directa AND {_PRIVADA} AND {_SIN_LINEA}
              AND NOT coalesce(nominativa, FALSE) AND NOT coalesce(prevista_en_ley, FALSE)
              AND NOT (lote_n >= {CARGA_BLOQUE_MIN} AND lote_meses >= 2)""",
    ),
    (
        "beneficiario_tambien_contratista",
        "Entidad privada beneficiaria de concesión directa que también es adjudicataria de "
        f"contratos (≥ {CONTRATOS_MIN:,} €) de la misma administración".replace(",", "."),
        LGS,
        "Artículo 22",
        0.4,
        # Misma administración: mismo municipio, misma diputación o la Generalitat (sin las
        # universidades, que contratan por su cuenta). Semi-join sobre pares (NIF,
        # administración): un JOIN directo multiplica filas.
        f"""WITH contratistas AS (
               SELECT a.adjudicatario_nif AS nif,
                      CASE WHEN c.administracion = 'GVA'
                                AND (coalesce(c.organo_dir3, '') LIKE 'U%'
                                     OR regexp_matches(coalesce(c.organo_nombre, ''),
                                                       '(?i)universi'))
                           THEN 'UNIV' ELSE c.administracion END AS administracion
               FROM adjudicaciones a JOIN contratos c ON c.id = a.contrato_id
               WHERE a.adjudicatario_nif IS NOT NULL
                 -- el propio órgano como adjudicatario: error de registro
                 AND a.adjudicatario_nif IS DISTINCT FROM c.organo_nif
               GROUP BY ALL
               HAVING sum(coalesce(c.importe_adjudicacion_sin_iva, 0)) >= {CONTRATOS_MIN})
           SELECT s.id, NULL, NULL
           FROM subvenciones s
           SEMI JOIN contratistas k
             ON k.nif = s.beneficiario_nif AND k.administracion = s.administracion
           WHERE s.concesion_directa AND {_PRIVADA.replace("persona_fisica", "s.persona_fisica")}
             AND {_SIN_LINEA}""",
    ),
]


# Marcas que calcula el almacén (warehouse.build); si faltan (tablas de prueba), vacías.
_COLUMNAS_OPCIONALES = {
    "beneficiario_publico": "BOOLEAN", "prevista_en_ley": "BOOLEAN", "pago_contrato": "BOOLEAN",
    "financiero": "BOOLEAN", "n_beneficiarios_conv": "INTEGER", "emprende": "BOOLEAN",
    "programa_masivo": "BOOLEAN", "nivel2": "VARCHAR",
}  # fmt: skip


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
    for col, tipo in _COLUMNAS_OPCIONALES.items():
        con.execute(f"ALTER TABLE subvenciones ADD COLUMN IF NOT EXISTS {col} {tipo}")
    indicadores = list(INDICADORES)
    if con.execute(
        "SELECT count(*) FROM duckdb_tables() WHERE table_name = 'cruce_empresas'"
    ).fetchone()[0]:
        from analysis.indicadores import empresas

        empresas.registrar_udf(con)
        indicadores.append(
            (
                "empresa_reciente_subvencion",
                "Beneficiario constituido menos de un año antes de la concesión (cruce con el "
                "BORME por denominación, con el NIF verificado; sin líneas regladas ni ayudas "
                "a la creación de empresas o al empleo)",
                LGS,
                "Artículo 13",
                0.3,
                empresas.sql_subvenciones(tiene_contratos),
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
                "antes de la concesión y sin rastro anterior del NIF (asociaciones: cruce por "
                "denominación, a revisar)",
                LGS,
                "Artículo 13",
                0.3,
                empresas.sql_sociales_subvenciones(tiene_contratos),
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
            SELECT coalesce(nivel3, nivel2) AS nivel3, periodo, beneficiario_nif,
                   sum(importe) AS importe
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
        SELECT coalesce(r.nivel3, r.nivel2) AS nivel3, any_value(r.nivel2) AS nivel2,
               any_value(r.ambito) AS ambito,
               any_value(r.codigo_ine) AS codigo_ine, r.periodo,
               count(*) AS n_concesiones, sum(r.importe) AS importe,
               sum(r.importe) FILTER (WHERE r.concesion_directa) AS importe_directa,
               sum(r.importe) FILTER (WHERE r.concesion_directa)
                 / nullif(sum(r.importe), 0) AS cuota_directa,
               avg(r.puntuacion) AS puntuacion_media,
               count(*) FILTER (WHERE r.puntuacion > 0) AS n_con_alertas,
               c.n_beneficiarios, c.hhi, c.cuota_mayor
        FROM riesgo_subvenciones r
        LEFT JOIN conc c ON c.nivel3 = coalesce(r.nivel3, r.nivel2) AND c.periodo = r.periodo
        GROUP BY coalesce(r.nivel3, r.nivel2), r.periodo, c.n_beneficiarios, c.hhi, c.cuota_mayor"""
    )
