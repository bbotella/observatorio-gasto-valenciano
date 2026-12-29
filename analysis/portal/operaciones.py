"""Índices públicos por entidad y referencia. Mantener separadas las cuatro fuentes.

Una adjudicación con varios adjudicatarios se enlaza a todos, pero solo se atribuye
importe cuando el reparto por NIF es explícito y la suma cuadra con el expediente.
"""

from __future__ import annotations

import polars as pl

from analysis import reparto
from analysis.export_site import _pj, _sin_personas
from analysis.portal import feder
from analysis.portal.identidad import PATRON_PJ
from pipeline.periodos import PRIMER_ANIO

PARTES = 16
FUENTES = ["PLACSP", "REGCON", "BDNS", "GVA"]


def _referencia(expr):
    # La mayoría son códigos breves. Evitar textos libres y referencias que incluyan DNI.
    return rf"""CASE WHEN length(trim({expr})) BETWEEN 2 AND 64
       AND regexp_matches({expr}, '[0-9]')
       AND NOT regexp_matches(upper({expr}), '([0-9]{{8}}[A-Z]|[XYZ][0-9]{{7}}[A-Z]|@|\*{{3}})')
       THEN upper(trim({expr})) END"""


def _enlace(expr):
    return rf"""nullif(regexp_extract({expr},
         '^https?://contrataciondelestado\.es(?::443)?/wps/poc\?uri=deeplink:detalle_licitacion&idEvl=([A-Za-z0-9+%/_=-]+)',1),'')"""


def preparar(con):
    """Solo tablas temporales. Trabajar también sobre una conexión de solo lectura."""
    reparto.adjudicaciones(con)
    con.execute(f"""
        CREATE OR REPLACE TEMP TABLE _portal_placsp AS
        SELECT 'PLACSP' AS fuente, a.nif, c.fecha_ref AS fecha,
               {_referencia("c.expediente")} AS referencia,
               regexp_extract(c.id, '([0-9]+)$',1) AS identificador, {_enlace("c.link")} AS enlace,
               {_sin_personas("c.organo_nombre")} AS organo, c.administracion AS adm,
               c.ambito, a.importe,
               c.procedimiento AS clase, c.tipo_contrato AS categoria,
               c.feed='menores' AS menor, c.cpv_division AS cpv,
               coalesce(u.fondos_ue,false) AS europeo, coalesce(u.prtr,false) AS prtr,
               c.tramitacion_code='3' AS emergencia, c.n_ofertas_max AS ofertas,
               c.presupuesto_sin_iva AS presupuesto,
               (c.fecha_ref >= DATE '2024-10-29' AND regexp_matches(
                  upper(strip_accents(coalesce(c.objeto,''))), '\\bDANA\\b|\\bD\\.A\\.N\\.A\\b'))
                   AS dana
        FROM contratos c JOIN _reparto a ON c.id=a.contrato_id
        LEFT JOIN financiacion_ue u ON u.contrato_id=c.id
        WHERE {_pj("a.nif")} AND c.estado_code IN ('ADJ','RES')
              AND c.fecha_ref BETWEEN DATE '{PRIMER_ANIO}-01-01' AND current_date;

        CREATE OR REPLACE TEMP TABLE _portal_regcon AS
        SELECT 'REGCON' AS fuente, r.adjudicatario_nif AS nif, c.fecha_ref AS fecha,
               {_referencia("r.expediente")} AS referencia,
               r.registro_id AS identificador, {_enlace("c.url_placsp")} AS enlace,
               {_sin_personas("c.organo_nombre")} AS organo, 'GVA' AS adm,
               c.ambito, r.importe_atribuible AS importe, c.procedimiento AS clase,
               c.tipo_contrato AS categoria, c.feed='menores' AS menor,
               left(r.codigo_cpv::VARCHAR,2) AS cpv, coalesce(c.fondos_europeos,false) AS europeo,
               NULL::BOOLEAN AS prtr, c.tramitacion_code='3' AS emergencia,
               c.n_ofertas_max AS ofertas, c.presupuesto_sin_iva AS presupuesto, c.dana,
               r.reparto, r.filas AS filas_proveedor, r.filas_registro
        FROM contratos_regcon c JOIN regcon_por_proveedor r ON r.registro_id=c.id
        WHERE {_pj("r.adjudicatario_nif")}
              AND c.fecha_ref BETWEEN DATE '{PRIMER_ANIO}-01-01' AND current_date;

        CREATE OR REPLACE TEMP TABLE _portal_bdns AS
        SELECT 'BDNS' AS fuente, s.beneficiario_nif AS nif, s.fecha_concesion AS fecha,
               s.num_convocatoria AS referencia, s.cod_concesion AS identificador,
               {_sin_personas("concat_ws(' · ',s.nivel2,s.nivel3)")} AS organo,
               s.administracion AS adm, s.importe, s.tipo_convocatoria AS clase,
               s.finalidad AS categoria, c.mrr AS prtr, s.dana, c.presupuesto_total AS presupuesto
        FROM subvenciones s LEFT JOIN convocatorias c USING(num_convocatoria)
        WHERE NOT s.persona_fisica AND {_pj("s.beneficiario_nif")}
              AND NOT coalesce(s.pago_contrato,false)
              AND s.fecha_concesion BETWEEN DATE '{PRIMER_ANIO}-01-01' AND current_date;

        CREATE OR REPLACE TEMP TABLE _portal_gva AS
        SELECT 'GVA' AS fuente, s.beneficiario_nif AS nif, s.fecha_concesion AS fecha,
               nullif(trim(s.cod_bdns),'') AS referencia,
               {_referencia("s.cod_convocatoria")} AS identificador,
               {_sin_personas("coalesce(s.conselleria,s.concedente)")} AS organo,
               'GVA' AS adm, s.importe, s.tipo_concesion AS clase, s.finalidad AS categoria,
               s.pagado, s.reintegros, s.devoluciones,
               s.financiacion_ue>0 AS europeo, s.partido_politico,
               {_sin_personas("s.programa")} AS programa, {_sin_personas("s.linea")} AS linea,
               s.fichero_mes,
               (s.fecha_concesion >= DATE '2024-10-29' AND regexp_matches(
                   upper(strip_accents(coalesce(s.convocatoria,''))), '\\bDANA\\b|CODANA'))
                   AS dana
        FROM subvenciones_gva s WHERE {_pj("s.beneficiario_nif")}
              AND s.fecha_concesion BETWEEN DATE '{PRIMER_ANIO}-01-01' AND current_date;

        CREATE OR REPLACE TEMP TABLE _portal_regimenes (
            codigo VARCHAR PRIMARY KEY, etiqueta VARCHAR
        );
        CREATE OR REPLACE TEMP VIEW _portal_hechos AS
          SELECT * FROM _portal_placsp UNION ALL BY NAME SELECT * FROM _portal_regcon
          UNION ALL BY NAME SELECT * FROM _portal_bdns UNION ALL BY NAME SELECT * FROM _portal_gva
    """)


def indice(con, nombres):
    columnas = ", ".join(
        f"count(*) FILTER(WHERE fuente='{f}') AS n_{f.lower()}, "
        f"round(sum(importe) FILTER(WHERE fuente='{f}'),2) AS eur_{f.lower()}"
        for f in FUENTES
    )
    df = con.sql(f"""SELECT nif, min(year(fecha))::INT AS desde, max(year(fecha))::INT AS hasta,
                    {columnas}, round(sum(pagado),2) AS pagado_gva,
                    count(*) FILTER(WHERE importe IS NULL) AS sin_importe
                    FROM _portal_hechos GROUP BY nif""").pl()
    mejores = nombres.sort(["veces", "nombre"], descending=[True, False]).unique(
        "nif", keep="first"
    )
    return df.join(mejores.select("nif", "nombre"), on="nif", how="left").with_columns(
        pl.col("nombre").fill_null(pl.col("nif"))
    )


def ficha(con, parte):
    """Fracción estable por los siete dígitos del NIF. Carga una sola al abrir una ficha."""
    return con.sql(f"""
        WITH base AS (
            SELECT * FROM _portal_hechos
            WHERE TRY_CAST(substr(nif,2,7) AS INTEGER) % {PARTES} = {int(parte)}
        ), cruces AS (
            SELECT nif, fuente, enlace, count(*) AS n
            FROM base WHERE enlace IS NOT NULL GROUP BY ALL
        ), ayudas AS (
            SELECT nif, fuente, referencia, count(*) AS n, sum(importe) AS total
            FROM base WHERE fuente IN ('GVA','BDNS') AND referencia IS NOT NULL GROUP BY ALL
        )
        SELECT h.* REPLACE (fecha::VARCHAR AS fecha),
               z.n AS mismo_enlace, a.n AS misma_convocatoria,
               round(a.total, 2) AS importe_otra_fuente, g.etiqueta AS regimen
        FROM base h
        LEFT JOIN cruces z ON z.nif=h.nif AND h.enlace=z.enlace AND h.fuente<>z.fuente
        LEFT JOIN ayudas a ON a.nif=h.nif AND a.referencia=h.referencia
                AND h.fuente<>a.fuente AND h.fuente IN ('BDNS','GVA')
        LEFT JOIN _portal_regimenes g ON h.fuente='BDNS' AND h.identificador=g.codigo
        ORDER BY nif, fecha DESC, fuente, identificador, referencia, importe
    """).pl()


def otras_referencias(tablas):
    referencias = []
    for k, etiqueta in (("emp", "Encargo"), ("cpm", "Consulta previa")):
        t = tablas[k]
        referencias.append(
            t.select(
                "referencia",
                pl.lit(etiqueta).alias("fuente"),
                "organo",
                pl.col("publicado").alias("fecha"),
                (pl.col("euros") if k == "emp" else pl.lit(None)).alias("importe"),
                pl.col("link").alias("enlace"),
                "clase",
                (pl.col("nif") if k == "emp" else pl.lit(None)).alias("nif"),
            )
        )
    for k, etiqueta in (("ayudasestado", "Ayuda de Estado"), ("minimis", "De minimis")):
        t = tablas[k]
        referencias.append(
            t.select(
                pl.col("codigo").alias("referencia"),
                pl.lit(etiqueta).alias("fuente"),
                pl.col("convocante").alias("organo"),
                "fecha",
                pl.col("equivalente").alias("importe"),
                pl.lit(None).alias("enlace"),
                pl.col("bdns").alias("clase"),
                "nif",
            )
        )
    for k, etiqueta in (("cohesion", "FEDER"), ("fse_mas", "FSE+")):
        referencias.append(
            tablas[k]
            .filter(pl.col("codigo").is_not_null())
            .select(
                pl.col("codigo").alias("referencia"),
                pl.lit(etiqueta).alias("fuente"),
                (pl.col("organismo") if k == "fse_mas" else pl.lit("Programa regional")).alias(
                    "organo"
                ),
                pl.col("inicio").alias("fecha"),
                pl.col("coste").alias("importe"),
                pl.lit(None).alias("enlace"),
                (pl.col("objetivo") if k == "fse_mas" else pl.col("cci")).alias("clase"),
                pl.lit(None).alias("nif"),
            )
        )
    referencias.append(
        tablas["cordis"].select(
            pl.col("proyecto").alias("referencia"),
            pl.lit("CORDIS").alias("fuente"),
            pl.col("acronimo").alias("organo"),
            pl.col("firma").alias("fecha"),
            pl.col("neta").alias("importe"),
            pl.lit(None).alias("enlace"),
            pl.col("programa").alias("clase"),
            "nif",
        )
    )
    if "feder_operaciones" in tablas:
        referencias.append(feder.referencias(tablas["feder_operaciones"]))
    return pl.concat(referencias, how="vertical_relaxed")


def preparar_expedientes(con, tablas=None):
    """Referencias completas, incluso expedientes sin adjudicatario publicable."""
    otros = ""
    if tablas is not None:
        con.register("_portal_otros", otras_referencias(tablas))
        otros = f"""
            UNION ALL
            SELECT CASE WHEN fuente='FEDER' AND regexp_full_match(referencia,'20F[A-Z0-9_-]+')
                        THEN referencia ELSE {_referencia("referencia")} END,
                   fuente,organo,fecha::DATE,importe,enlace,clase,nif
            FROM _portal_otros
        """
    con.execute(f"""
        CREATE OR REPLACE TEMP TABLE _portal_refs AS WITH refs AS (
            SELECT {_referencia("c.expediente")} AS referencia, 'PLACSP' AS fuente,
                   {_sin_personas("c.organo_nombre")} AS organo,
                   c.fecha_ref AS fecha, c.importe_adjudicacion_sin_iva AS importe,
                   {_enlace("c.link")} AS enlace, c.estado AS clase,
                   CASE WHEN a.n=1 AND {_pj("a.nif")} THEN a.nif END AS nif
            FROM contratos c LEFT JOIN (
                SELECT contrato_id, count(*) AS n, min(adjudicatario_nif) AS nif
                FROM adjudicaciones GROUP BY contrato_id
            ) a ON a.contrato_id=c.id
            WHERE c.fecha_ref BETWEEN DATE '{PRIMER_ANIO}-01-01' AND current_date
            UNION ALL
            SELECT {_referencia("r.expediente")}, 'REGCON',
                   {_sin_personas("r.organo")}, c.fecha_ref,
                   r.imp_adjud_sin_iva, {_enlace("r.url_placsp")}, r.registro_id,
                   CASE WHEN {_pj("r.adjudicatario_nif")} THEN r.adjudicatario_nif END
            FROM regcon r JOIN contratos_regcon c ON c.id=r.registro_id
            WHERE c.fecha_ref BETWEEN DATE '{PRIMER_ANIO}-01-01' AND current_date
            UNION ALL
            SELECT c.num_convocatoria, 'BDNS', concat_ws(' · ', c.nivel2, c.nivel3),
                   c.fecha_recepcion::DATE, c.presupuesto_total, NULL, 'Convocatoria', NULL
            FROM convocatorias c
            UNION ALL
            SELECT identificador, 'BDNS', organo, fecha, importe, NULL, referencia, nif
            FROM _portal_bdns
            {otros}
        )
        SELECT * REPLACE (fecha::VARCHAR AS fecha),
               try_cast(right(regexp_replace(referencia,'[^0-9]','','g'),6) AS INTEGER)
               % {PARTES} AS parte FROM refs WHERE referencia IS NOT NULL
    """)
    if tablas is not None:
        con.unregister("_portal_otros")


def expedientes(con, parte):
    return con.sql(f"""
        SELECT * EXCLUDE(parte) FROM _portal_refs WHERE parte = {int(parte)}
        ORDER BY referencia, fecha DESC, fuente, nif, organo, importe, enlace
    """).pl()


def verificar_personas(df):
    if "nif" in df.columns and df["nif"].drop_nulls().len():
        ids = df["nif"].drop_nulls()
        if (
            not ids.str.contains(PATRON_PJ).all()
            or ids.str.contains("^[A-Z](00000000|99999999)$").any()
        ):
            raise ValueError("Identificador de persona física o sin validar")
