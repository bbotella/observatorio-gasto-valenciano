"""Indicadores de riesgo sobre contratos (PLACSP).

Genera la tabla ``alertas_contratos`` (una fila por contrato e indicador) y
``alertas_organos`` (indicadores agregados por órgano de contratación).

Los indicadores señalan patrones a revisar; no prueban ninguna irregularidad. Cada
alerta lleva el valor observado, el umbral aplicado y la norma de referencia
(``config/umbrales_legales.yaml``).
"""

from __future__ import annotations

from pathlib import Path

import duckdb
import yaml

ROOT = Path(__file__).resolve().parents[2]
U = yaml.safe_load((ROOT / "config" / "umbrales_legales.yaml").read_text())
P = yaml.safe_load((ROOT / "config" / "periodos.yaml").read_text())

LCSP = U["contrato_menor"]["norma"]
MENOR_OBRAS = U["contrato_menor"]["valor_estimado_max"]["obras"]
MENOR_OTROS = U["contrato_menor"]["valor_estimado_max"]["servicios"]
CERCA_UMBRAL = 0.90  # importes en el 10 % inmediatamente inferior al umbral
MOD_LIMITE = U["modificaciones"]["limite_total_pct"]
# Licitaciones «al alza» (el presupuesto es un canon o precio mínimo): ver la revisión manual
# en docs/analisis/revision_sobre_presupuesto.md.
TIPOS_AL_ALZA = (
    "Patrimonial", "Concesión de Servicios", "Gestión de Servicios Públicos",
    "Administrativo especial",
)  # fmt: skip
RE_AL_ALZA_SQL = (
    r"\b(canon|enajenaci|alienaci|subasta|subhasta|venta de|chatarra|aprovechamiento|"
    r"aprofitament|(?:explotaci[oó]n?|gesti[oó]n)\b(?:\W+\w+){0,6}?\W+(?:bar|barras?|"
    r"cafeter[ií]a|quiosco|kiosco|kiosko|m[aáà]quinas|cantina|restaurante|chiringuito|"
    r"feria|puntos de venta)\b|barras? de bar|barras? (?:en|durante)|"
    r"autorizaci[oó]n(?:es)? (?:demanial|de uso|administrativa|para la ocupaci)|"
    r"concesi[oó]n (?:demanial|administrativa)|uso (?:com[uú]n )?especial|uso privativo|"
    r"dominio p[uú]blico|licencia de uso|publicidad (?:exterior|en)|"
    r"descontaminaci[oó]n|veh[ií]culos abandonados)"
)

# Cada indicador: (código, descripción, norma, artículo, peso, SQL que devuelve
# contrato_id, valor, umbral). Los pesos reflejan la fuerza de la señal en la
# literatura (single bidding y fraccionamiento son los más robustos).
INDICADORES: list[tuple[str, str, str, str, float, str]] = [
    (
        "oferta_unica",
        "Procedimiento competitivo adjudicado con una sola oferta",
        LCSP,
        "Artículo 156",
        1.0,
        """SELECT id, n_ofertas_max, 1 FROM contratos
           WHERE feed = 'licitaciones' AND n_ofertas_max = 1
             AND procedimiento IN ('Abierto', 'Abierto simplificado', 'Restringido')""",
    ),
    (
        "adjudicacion_sobre_presupuesto",
        "Adjudicado por encima del presupuesto base de licitación (depurado de IVA, lotes, "
        "licitaciones al alza y emergencias)",
        LCSP,
        "Artículo 100",
        0.8,
        # Las ofertas que superan el presupuesto deben rechazarse (RGLCAP art. 84). Reglas
        # de la revisión manual de 100 casos (docs/analisis/revision_sobre_presupuesto.md):
        # ~95 % eran artefactos de datos o licitaciones al alza.
        f"""SELECT id, importe_adjudicacion_sin_iva / presupuesto_sin_iva, 1 FROM contratos
           WHERE feed = 'licitaciones' AND presupuesto_sin_iva > 0
             AND coalesce(n_lotes, 0) <= 1
             AND importe_adjudicacion_sin_iva > presupuesto_sin_iva * 1.01
             -- ×9,5 o más: casi siempre un cero de más en la fuente
             AND importe_adjudicacion_sin_iva < presupuesto_sin_iva * 9.5
             AND NOT (importe_adjudicacion_sin_iva / presupuesto_sin_iva BETWEEN 1.205 AND 1.215)
             AND NOT (importe_adjudicacion_sin_iva / presupuesto_sin_iva BETWEEN 1.095 AND 1.105)
             AND NOT coalesce(valor_estimado > 0
                      AND importe_adjudicacion_sin_iva <= valor_estimado * 1.01, FALSE)
             -- R1/R2: varios resultados y ninguno por encima del presupuesto
             AND NOT coalesce(coalesce(n_resultados, 1) > 1
                      AND max_importe_resultado_sin_iva <= presupuesto_sin_iva * 1.01, FALSE)
             -- R3: licitaciones al alza (el presupuesto es un canon o precio mínimo)
             AND coalesce(tipo_contrato, '') NOT IN ({", ".join(f"'{t}'" for t in TIPOS_AL_ALZA)})
             AND NOT regexp_matches(coalesce(objeto, ''), '{RE_AL_ALZA_SQL}', 'i')
             -- R4: emergencias
             AND tramitacion_code IS DISTINCT FROM '3'
             -- R5: IVA mal registrado
             AND NOT coalesce(presupuesto_con_iva > 0 AND (
                      importe_adjudicacion_sin_iva <= presupuesto_con_iva / 1.21 * 1.005
                      OR abs(importe_adjudicacion_sin_iva / presupuesto_con_iva - 1) < 0.001
                      OR coalesce(importe_adjudicacion_con_iva <= presupuesto_con_iva * 1.005,
                                  FALSE)), FALSE)
             -- R6: la oferta más alta registrada cabe en el presupuesto
             AND NOT coalesce(oferta_maxima > 0 AND oferta_maxima <= presupuesto_sin_iva * 1.01,
                              FALSE)
             -- R7: dentro del valor estimado con IVA
             AND NOT coalesce(valor_estimado > presupuesto_sin_iva * 1.01
                      AND importe_adjudicacion_sin_iva <= valor_estimado * 1.21 * 1.005, FALSE)""",
    ),
    (
        "oferta_sin_baja",
        "Licitación con varias ofertas adjudicada exactamente al presupuesto (sin rebaja)",
        LCSP,
        "Artículo 132",
        0.3,
        # Con competencia real lo esperable es alguna rebaja. Que la oferta ganadora iguale
        # el presupuesto habiendo varias es una señal clásica de colusión (OCDE, 2009),
        # aunque también ocurre con precios fijados por la Administración.
        """SELECT id, n_ofertas_max, 2 FROM contratos
           WHERE feed = 'licitaciones' AND n_ofertas_max >= 2
             AND procedimiento IN ('Abierto', 'Abierto simplificado', 'Restringido')
             AND presupuesto_sin_iva > 0 AND coalesce(n_lotes, 0) <= 1
             AND abs(importe_adjudicacion_sin_iva / presupuesto_sin_iva - 1) < 0.001""",
    ),
    (
        "negociado_sin_publicidad",
        "Adjudicación por procedimiento negociado sin publicidad",
        LCSP,
        "Artículo 168",
        0.7,
        """SELECT id, NULL, NULL FROM contratos
           WHERE procedimiento = 'Negociado sin publicidad'""",
    ),
    (
        "emergencia",
        "Tramitación de emergencia (sin expediente ni licitación)",
        LCSP,
        "Artículo 120",
        0.5,
        "SELECT id, NULL, NULL FROM contratos WHERE tramitacion_code = '3'",
    ),
    (
        "plazo_corto",
        "Plazo de presentación de ofertas inferior al mínimo legal",
        LCSP,
        "Artículo 159",
        0.8,
        # Conservador: abierto < 15 días naturales; simplificado ordinario < 15 (obras 20);
        # simplificado sumario (obras < 80k, resto < 60k) < 10 días naturales
        # (la ley exige 10 hábiles, ≈ 14 naturales).
        """SELECT * FROM (
           SELECT id, fecha_fin_ofertas - fecha_publicacion AS dias,
                  CASE
                    WHEN procedimiento = 'Abierto' THEN 15
                    WHEN coalesce(valor_estimado, presupuesto_sin_iva)
                         < CASE WHEN tipo_contrato = 'Obras' THEN 80000 ELSE 60000 END THEN 10
                    WHEN tipo_contrato = 'Obras' THEN 20 ELSE 15
                  END AS minimo
           FROM contratos
           WHERE procedimiento IN ('Abierto', 'Abierto simplificado')
             AND tramitacion_code IS DISTINCT FROM '2'  -- la urgencia permite reducir plazos
             AND fecha_fin_ofertas IS NOT NULL AND fecha_publicacion IS NOT NULL
             AND fecha_fin_ofertas >= fecha_publicacion)
           WHERE dias < minimo""",
    ),
    (
        "menor_cerca_umbral",
        "Contrato menor con importe en el 10 % inmediatamente inferior al umbral legal",
        LCSP,
        "Artículo 118",
        0.4,
        f"""SELECT id, importe, umbral FROM (
              SELECT id, coalesce(importe_adjudicacion_sin_iva, presupuesto_sin_iva) AS importe,
                     CASE WHEN tipo_contrato = 'Obras' THEN {MENOR_OBRAS} ELSE {MENOR_OTROS} END
                       AS umbral
              FROM contratos WHERE feed = 'menores'
                AND tipo_contrato IN ('Obras', 'Servicios', 'Suministros'))
            WHERE importe >= {CERCA_UMBRAL} * umbral AND importe < umbral""",
    ),
    (
        "menor_supera_umbral",
        "Contrato menor por importe igual o superior al umbral legal",
        LCSP,
        "Artículo 118",
        0.6,
        f"""SELECT id, importe, umbral FROM (
              SELECT id, coalesce(importe_adjudicacion_sin_iva, presupuesto_sin_iva) AS importe,
                     CASE WHEN tipo_contrato = 'Obras' THEN {MENOR_OBRAS} ELSE {MENOR_OTROS} END
                       AS umbral
              FROM contratos WHERE feed = 'menores'
                AND tipo_contrato IN ('Obras', 'Servicios', 'Suministros'))
            WHERE importe >= umbral""",
    ),
    (
        "fraccionamiento",
        "Menores del mismo órgano al mismo adjudicatario y tipo que en 12 meses superan el umbral",
        LCSP,
        "Artículo 99",
        1.0,
        f"""WITH m AS (
              SELECT c.id, c.organo_id, a.adjudicatario_nif AS nif, c.tipo_contrato, c.fecha_ref,
                     coalesce(c.importe_adjudicacion_sin_iva, c.presupuesto_sin_iva) AS importe,
                     CASE WHEN c.tipo_contrato = 'Obras' THEN {MENOR_OBRAS}
                          ELSE {MENOR_OTROS} END AS umbral
              FROM contratos c JOIN adjudicaciones a ON a.contrato_id = c.id
              WHERE c.feed = 'menores' AND a.adjudicatario_nif IS NOT NULL
                AND c.tipo_contrato IN ('Obras', 'Servicios', 'Suministros'))
            SELECT id, acumulado, umbral FROM (
              SELECT id, umbral,
                     sum(importe) OVER w AS acumulado, count(*) OVER w AS n
              FROM m
              WINDOW w AS (PARTITION BY organo_id, nif, tipo_contrato ORDER BY fecha_ref
                           RANGE BETWEEN INTERVAL 365 DAYS PRECEDING AND CURRENT ROW))
            WHERE n >= 2 AND acumulado >= umbral""",
    ),
    (
        "modificacion_excesiva",
        f"Modificaciones que suman más del {MOD_LIMITE} % del precio inicial",
        LCSP,
        "Artículo 205",
        0.8,
        f"""SELECT contrato_id, pct, {MOD_LIMITE} FROM (
              SELECT contrato_id,
                     100 * sum(importe_modificacion_sin_iva)
                       / nullif(max(importe_final_sin_iva) - sum(importe_modificacion_sin_iva), 0)
                       AS pct
              FROM modificaciones GROUP BY contrato_id)
            WHERE pct > {MOD_LIMITE}""",
    ),
]


def _existe(con: duckdb.DuckDBPyConnection, tabla: str) -> bool:
    q = "SELECT count(*) FROM duckdb_tables() WHERE table_name = ?"
    return bool(con.execute(q, [tabla]).fetchone()[0])


def build(con: duckdb.DuckDBPyConnection) -> None:
    estudio = P["estudio"]["inicio"]
    con.execute(
        """CREATE OR REPLACE TABLE indicadores_def (
             indicador VARCHAR PRIMARY KEY, descripcion VARCHAR, norma VARCHAR,
             articulo VARCHAR, peso DOUBLE)"""
    )
    con.execute(
        """CREATE OR REPLACE TABLE alertas_contratos (
             contrato_id VARCHAR, indicador VARCHAR, valor DOUBLE, umbral DOUBLE)"""
    )
    indicadores = list(INDICADORES)
    if _existe(con, "cruce_empresas"):
        from analysis.indicadores import empresas

        empresas.registrar_udf(con)
        indicadores.append(
            (
                "empresa_reciente",
                "Adjudicatario constituido menos de un año antes de la adjudicación "
                "(cruce con el BORME por denominación: coincidencia a revisar)",
                LCSP,
                "Artículo 65",
                0.6,
                empresas.sql_contratos(),
            )
        )
    for cod, desc, norma, art, peso, sql in indicadores:
        con.execute(
            "INSERT INTO indicadores_def VALUES (?, ?, ?, ?, ?)", [cod, desc, norma, art, peso]
        )
        con.execute(
            f"""INSERT INTO alertas_contratos
                SELECT t.c0, '{cod}', t.c1::DOUBLE, t.c2::DOUBLE
                FROM ({sql}) AS t(c0, c1, c2)"""
        )

    # Puntuación por contrato: suma de pesos de sus indicadores (distintos).
    con.execute(
        f"""CREATE OR REPLACE TABLE riesgo_contratos AS
            SELECT c.id AS contrato_id, c.feed, c.organo_id, c.organo_nombre, c.ambito,
                   c.provincia, c.codigo_ine, c.objeto, c.tipo_contrato, c.procedimiento,
                   c.importe_adjudicacion_sin_iva, c.fecha_ref, c.link,
                   CASE WHEN c.fecha_ref >= DATE '{estudio}' THEN 'estudio' ELSE 'linea_base'
                   END AS periodo,
                   coalesce(sum(d.peso), 0) AS puntuacion,
                   list(DISTINCT a.indicador ORDER BY a.indicador)
                     FILTER (WHERE a.indicador IS NOT NULL) AS indicadores
            FROM contratos c
            LEFT JOIN (SELECT DISTINCT contrato_id, indicador FROM alertas_contratos) a
                   ON a.contrato_id = c.id
            LEFT JOIN indicadores_def d USING (indicador)
            WHERE c.fecha_ref BETWEEN DATE '2000-01-01' AND current_date + 366
            GROUP BY ALL"""
    )

    # Indicadores por órgano y periodo.
    con.execute(
        """CREATE OR REPLACE TABLE alertas_organos AS
        WITH lic AS (
            SELECT r.organo_id, r.periodo,
                   count(*) FILTER (WHERE c.procedimiento IN
                       ('Abierto', 'Abierto simplificado', 'Restringido')
                       AND c.n_ofertas_max IS NOT NULL) AS n_competitivos,
                   count(*) FILTER (WHERE c.procedimiento IN
                       ('Abierto', 'Abierto simplificado', 'Restringido')
                       AND c.n_ofertas_max = 1) AS n_oferta_unica
            FROM riesgo_contratos r JOIN contratos c ON c.id = r.contrato_id
            GROUP BY ALL),
        imp AS (
            SELECT r.organo_id, r.periodo, a.adjudicatario_nif AS nif,
                   sum(coalesce(r.importe_adjudicacion_sin_iva, 0)) AS importe
            FROM riesgo_contratos r JOIN adjudicaciones a ON a.contrato_id = r.contrato_id
            WHERE a.adjudicatario_nif IS NOT NULL
            GROUP BY ALL),
        cuotas AS (
            SELECT organo_id, periodo,
                   importe / nullif(sum(importe) OVER (PARTITION BY organo_id, periodo), 0)
                     AS cuota
            FROM imp),
        conc AS (
            SELECT organo_id, periodo, count(*) AS n_adjudicatarios,
                   sum(cuota * cuota) AS hhi,  -- índice Herfindahl-Hirschman (0-1)
                   max(cuota) AS cuota_mayor
            FROM cuotas GROUP BY organo_id, periodo),
        base AS (
            SELECT organo_id, any_value(organo_nombre) AS organo_nombre,
                   any_value(ambito) AS ambito, any_value(provincia) AS provincia,
                   any_value(codigo_ine) AS codigo_ine, periodo,
                   count(*) AS n_contratos,
                   count(*) FILTER (WHERE feed = 'menores') AS n_menores,
                   sum(coalesce(importe_adjudicacion_sin_iva, 0)) AS importe,
                   sum(coalesce(importe_adjudicacion_sin_iva, 0)) FILTER (WHERE feed = 'menores')
                     AS importe_menores,
                   avg(puntuacion) AS puntuacion_media,
                   count(*) FILTER (WHERE puntuacion > 0) AS n_con_alertas
            FROM riesgo_contratos GROUP BY organo_id, periodo)
        SELECT b.*, l.n_competitivos, l.n_oferta_unica,
               l.n_oferta_unica / nullif(l.n_competitivos, 0) AS tasa_oferta_unica,
               b.importe_menores / nullif(b.importe, 0) AS cuota_menores,
               c.n_adjudicatarios, c.hhi, c.cuota_mayor
        FROM base b
        LEFT JOIN lic l USING (organo_id, periodo)
        LEFT JOIN conc c USING (organo_id, periodo)"""
    )
