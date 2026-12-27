"""Cruces reproducibles por entidad jurídica, sin acumular fuentes solapadas."""

from __future__ import annotations

import polars as pl

from analysis.export_site import _sin_personas, _tablas
from analysis.portal.identidad import PATRON_PJ, clave_empresa, directorio_univoco


def europeas(con):
    """El valor declarado de UE se repite por concesión. Solo leer si es inequívoco."""
    return con.sql(f"""
        WITH b AS (
            SELECT trim(cod_bdns) AS codigo, year(fecha_concesion) AS anio, conselleria,
                   financiacion_ue, importe
            FROM subvenciones_gva
            WHERE financiacion_ue > 0 AND regexp_full_match(trim(cod_bdns), '[0-9]+')
        )
        SELECT codigo, min(anio) AS anio, max(anio) AS hasta,
               count(*) AS concesiones, round(sum(importe), 2) AS concedido,
               {_sin_personas("min(conselleria)")} AS conselleria,
               count(DISTINCT financiacion_ue) AS versiones,
               CASE WHEN count(DISTINCT financiacion_ue)=1 THEN min(financiacion_ue)
                   END AS financiacion
        FROM b GROUP BY codigo ORDER BY codigo
    """).pl()


def concentracion(con):
    """Dependencia de un órgano en los importes observados por fuente y año."""
    return con.sql("""
        WITH importes AS (
            SELECT nif, fuente, year(fecha) AS anio, organo, adm,
                   round(sum(importe),2) AS euros, count(*) AS operaciones
            FROM _portal_hechos WHERE importe>0 AND nullif(trim(organo), '') IS NOT NULL
            GROUP BY ALL
        ), cuotas AS (
            SELECT *, euros/sum(euros) OVER(PARTITION BY nif, fuente, anio) AS cuota
            FROM importes
        )
        SELECT nif, fuente, anio, count(*) AS organos, sum(operaciones)::BIGINT AS operaciones,
               round(sum(euros),2) AS euros, round(max(cuota)*100,2) AS peso,
               round(10000*sum(cuota^2)) AS hhi,
               first(organo ORDER BY euros DESC, organo, adm) AS principal,
               first(adm ORDER BY euros DESC, organo, adm) AS adm,
               max(euros) AS importe_principal
        FROM cuotas GROUP BY 1,2,3 HAVING sum(operaciones)>=5
    """).pl()


def organismos(con):
    return con.sql("""
        WITH receptores AS (
            SELECT organo, adm, fuente, year(fecha) AS anio, nif,
                   sum(importe) AS euros, count(*) AS operaciones,
                   count(*) FILTER(WHERE importe IS NULL) AS sin_importe,
                   count(*) FILTER(WHERE menor) AS menores,
                   count(*) FILTER(WHERE emergencia) AS emergencias
            FROM _portal_hechos WHERE nullif(trim(organo),'') IS NOT NULL GROUP BY ALL
        )
        SELECT organo, adm, fuente, anio, count(*) AS receptores,
               sum(operaciones)::BIGINT AS operaciones, round(sum(euros),2) AS euros,
               sum(sin_importe)::BIGINT AS sin_importe, sum(menores)::BIGINT AS menores,
               sum(emergencias)::BIGINT AS emergencias,
               arg_max(nif,euros ORDER BY nif) AS nif, round(max(euros),2) AS primero
        FROM receptores GROUP BY 1,2,3,4
    """).pl()


def altas_mercantiles(con, nombres):
    """Restringir el cruce al nombre vigente, una misma hoja y un único NIF por clave."""
    if "empresas" not in _tablas(con):
        return pl.DataFrame(schema={"nif": pl.String, "alta": pl.String})
    candidatas = (
        con.sql("""
          SELECT hoja, denominacion, fecha_constitucion::VARCHAR AS alta
          FROM empresas WHERE denominacion IS NOT NULL
    """)
        .pl()
        .with_columns(clave_empresa("denominacion"))
    )
    return (
        candidatas.filter(
            ~pl.col("clave").is_duplicated() & (pl.col("clave").str.len_chars() >= 10)
        )
        .join(directorio_univoco(nombres), on="clave")
        .filter(~pl.col("nif").is_duplicated() & pl.col("alta").is_not_null())
        .select("nif", "alta")
    )


def clasificar(con, nombres, tablas):
    """Cada etiqueta se calcula por separado. Una entidad puede tener varias."""
    partes = []

    def agregar(df, etiqueta, via="NIF"):
        alta = pl.col("alta") if "alta" in df.columns else pl.lit(None, dtype=pl.String)
        partes.append(
            df.select(
                "nif",
                pl.lit(etiqueta).alias("sector"),
                pl.lit(via).alias("via"),
                alta.alias("alta"),
            )
        )

    agregar(tablas["deporte_registro"], "Deporte")
    docentes = tablas["docentes_titulares"]
    agregar(docentes.filter(pl.col("concertados") > 0), "Titulares de concertados")
    agregar(docentes.filter(pl.col("concertados") == 0), "Otros titulares docentes")
    agregar(tablas["cooperativas"], "Cooperativas")
    agregar(tablas["laborales"], "Sociedades laborales")
    agregar(tablas["asociaciones_vinculos"], "Asociaciones", "Nombre")
    agregar(tablas["cooperacion"].drop_nulls("nif").unique("nif"), "Cooperación", "Nombre")
    agregar(altas_mercantiles(con, nombres), "Alta mercantil", "Nombre")
    agregar(
        con.sql("SELECT DISTINCT nif FROM _portal_gva WHERE partido_politico").pl(),
        "Partidos en GVA",
    )
    if "partidos_proveedores_contratistas" in tablas:
        # No etiquetar entidades cuando varias comparten el nombre de la publicación.
        proveedores = (
            tablas["partidos_proveedores_contratistas"]
            .filter(pl.col("posibles") == 1)
            .select(pl.col("nifs_adjudicatario").alias("nif"))
            .drop_nulls()
            .unique()
        )
        agregar(proveedores, "Proveedores de campaña", "Coincidencia de nombre")
    if "partidos_instrumentales_comunicacion" in tablas:
        comunicacion = tablas["partidos_instrumentales_comunicacion"].select("nif")
        agregar(
            comunicacion.filter(pl.col("nif").str.contains(PATRON_PJ)).unique(),
            "Comunicación de entes públicos",
        )
    return pl.concat(partes).unique(["sector", "nif"])


def sectores(con, etiquetas):
    """Series anuales por NIF, fuente y etiqueta de registro o de la propia operación."""
    con.register("_portal_etiquetas", etiquetas.to_arrow())
    try:
        return con.sql("""
            WITH grupo AS (
               SELECT h.nif, h.fuente, h.fecha, h.importe, h.pagado, h.emergencia, h.menor,
                      e.sector, e.via, try_cast(e.alta AS DATE) AS alta
               FROM _portal_hechos h JOIN _portal_etiquetas e USING(nif)
               UNION ALL
               SELECT nif, fuente, fecha, importe, pagado, emergencia, menor,
                      unnest(list_filter([
                          CASE WHEN dana THEN 'DANA' END,
                          CASE WHEN europeo THEN 'Fondos UE' END,
                          CASE WHEN prtr THEN 'PRTR o MRR' END,
                          CASE WHEN fuente='GVA' AND partido_politico THEN 'Ayuda a partidos' END
                      ], lambda x: x IS NOT NULL)), 'Operación', NULL
               FROM _portal_hechos WHERE dana OR europeo OR prtr OR partido_politico
            )
            SELECT nif, sector, via, fuente, year(fecha) AS anio,
                   min(alta)::VARCHAR AS alta, min(fecha)::VARCHAR AS primera,
                   count(*) AS operaciones, count(importe) AS con_importe,
                   round(sum(importe), 2) AS euros, round(sum(pagado),2) AS pagado,
                   count(*) FILTER (WHERE fecha<alta) AS anteriores,
                   count(*) FILTER (WHERE fecha-alta BETWEEN 0 AND 365) AS recientes,
                   round(sum(importe) FILTER (WHERE fecha-alta BETWEEN 0 AND 365),2)
                     AS importe_reciente,
                   count(*) FILTER(WHERE emergencia) AS emergencias,
                   count(*) FILTER(WHERE menor) AS menores
            FROM grupo GROUP BY 1,2,3,4,5
        """).pl()
    finally:
        con.unregister("_portal_etiquetas")


def comparativa_gobierno(con, elecciones):
    """Dos intervalos contiguos de 24 meses completos alrededor de las municipales de 2023.

    Excluye junio, mes de constitución. Compara los mismos meses de calendario y restringe
    la comparación a órganos con actividad a ambos lados y alcaldía conocida.
    """
    if not {"partido_2019", "partido_2023"} <= set(elecciones.columns):
        raise ValueError("No figura el par de elecciones del estudio")
    con.register("_portal_alcaldias", elecciones.to_arrow())
    try:
        return con.sql("""
            WITH base AS (
               SELECT g.cod_ine AS ine, g.partido_2019, g.partido_2023, g.familia_2019,
                      g.familia_2023, c.fecha_ref >= DATE '2023-07-01' AS posterior,
                      c.importe_adjudicacion_sin_iva AS importe, c.feed='menores' AS menor,
                      c.n_ofertas_max AS ofertas
               FROM contratos c JOIN _portal_alcaldias g ON g.cod_ine=c.administracion
               WHERE c.estado_code IN ('ADJ','RES')
                 AND c.importe_adjudicacion_sin_iva > 0 AND g.partido_2019 IS NOT NULL
                 AND g.partido_2023 IS NOT NULL AND (
                      c.fecha_ref BETWEEN DATE '2021-06-01' AND DATE '2023-05-31' OR
                      c.fecha_ref BETWEEN DATE '2023-07-01' AND DATE '2025-06-30')
            ), serie AS (
                SELECT ine, partido_2019, partido_2023, familia_2019, familia_2023, posterior,
                       count(*) AS operaciones, round(sum(importe),2) AS euros,
                       count(*) FILTER(WHERE menor) AS menores,
                       round(sum(IF(menor,importe,0)),2) AS euros_menores,
                       count(*) FILTER(WHERE NOT menor AND ofertas>=1) AS con_ofertas,
                       count(*) FILTER(WHERE NOT menor AND ofertas=1) AS una_oferta
                FROM base GROUP BY ALL
            )
            SELECT * FROM serie QUALIFY count(*) OVER(PARTITION BY ine)=2
        """).pl()
    finally:
        con.unregister("_portal_alcaldias")


def ayudas_concedidas(con):
    """También las convocatorias sin personas jurídicas. Sin campos libres de beneficiarios."""
    return con.sql(f"""
        WITH grupo AS (
            SELECT cod_convocatoria AS codigo, nullif(trim(cod_bdns),'') AS bdns,
                   min(fecha_concesion)::VARCHAR AS primera,
                   max(fecha_concesion)::VARCHAR AS ultima,
                   count(DISTINCT concedente) AS organismos,
                   CASE WHEN count(DISTINCT concedente) = 1 THEN min(concedente) END AS organo,
                   CASE WHEN count(DISTINCT finalidad) = 1 THEN min(finalidad) END AS finalidad,
                   count(*) AS concesiones, round(sum(importe),2) AS concedido,
                   round(sum(pagado),2) AS pagado, round(sum(reintegros),2) AS reintegros,
                   round(sum(devoluciones),2) AS devoluciones,
                   count(*) FILTER(WHERE pagado>importe+0.005) AS pago_superior
            FROM subvenciones_gva
            WHERE regexp_full_match(cod_convocatoria, '[0-9]+')
            GROUP BY 1,2
        )
        SELECT * REPLACE ({_sin_personas("organo")} AS organo) FROM grupo
    """).pl()
