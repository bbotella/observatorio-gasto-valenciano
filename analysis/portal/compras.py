"""El idEvl enlaza los índices de compra centralizada con PLACSP y REGCON.

El índice describe la fase de publicación. Un acuerdo marco no se suma
a los contratos basados en él.
"""

from __future__ import annotations

import re
from urllib.parse import quote, unquote, urlsplit

import polars as pl
from lxml import html

from analysis.portal.comun import marco, texto, unico
from analysis.portal.operaciones import _enlace
from ingest.publicos import recibo


def sanitarias(paths):
    filas = []
    for p in paths:
        estado = "En ejecución" if p.stem == "san-compras" else "Licitación publicada"
        lectura = recibo(p)["fecha"]
        pagina = html.fromstring(p.read_bytes(), parser=html.HTMLParser(encoding="UTF-8"))
        anuncios = pagina.xpath("//a[contains(@href,'idEvl=')]")
        if not anuncios:
            raise ValueError("No hay anuncios en el índice de Sanidad")
        for a in anuncios:
            url = urlsplit(a.get("href"))
            # Algunos enlaces históricos siguen apuntando a HTTP. Solo se conserva
            # el identificador, y el portal genera siempre enlaces HTTPS.
            if url.hostname != "contrataciondelestado.es" or url.scheme not in ("https", "http"):
                raise ValueError("Enlace de contratación fuera de la plataforma oficial")
            token = unquote(url.query.split("idEvl=")[1].split("&")[0])
            desc = texto(a.text_content())
            ref = re.match(r"^(\d+/\d{4})", desc)
            if not ref or not re.fullmatch(r"[a-zA-Z0-9/+]{22}==", token):
                raise ValueError("Ha cambiado el código de las compras centralizadas")
            filas.append((estado, quote(token, safe=""), ref[1], desc, lectura, lectura, True))
    return unico(
        marco(filas, "fase", "enlace", "referencia", "descripcion", "primera", "ultima", "actual"),
        "fase",
        "enlace",
    )


def historico(nueva, previa):
    claves = ["fase", "enlace"]
    # Una desaparición del índice no prueba que el expediente se haya cancelado.
    primera = previa.select(*claves, "primera")
    retiradas = previa.join(nueva, on=claves, how="anti").with_columns(
        pl.lit(False).alias("actual")
    )
    actuales = (
        nueva.join(primera, on=claves, how="left")
        .with_columns(pl.coalesce("primera_right", "primera").alias("primera"))
        .drop("primera_right")
    )
    return unico(pl.concat([actuales, retiradas]), *claves)


def contraste(con, datos):
    tokens = datos.select("enlace").unique()
    con.register("_portal_sanidad", tokens)
    try:
        cruces = con.sql(f"""
           WITH catalogo AS (
              SELECT enlace, url_decode(enlace) AS id FROM _portal_sanidad
           ), licitaciones AS (
              SELECT url_decode({_enlace("link")}) AS id, estado, n_ofertas_max,
                     importe_adjudicacion_sin_iva AS importe, presupuesto_sin_iva AS presupuesto
              FROM contratos
              WHERE administracion='GVA'
           ), estatal AS (
              SELECT id, count(*) AS placsp, CASE WHEN count(*)=1 THEN max(estado) END AS estado,
                 CASE WHEN count(*)=1 THEN max(n_ofertas_max) END AS ofertas,
                 CASE WHEN count(*)=1 THEN max(presupuesto) END AS presupuesto,
                 CASE WHEN count(*)=1 THEN max(importe) END AS importe
              FROM licitaciones WHERE id IN (SELECT id FROM catalogo) GROUP BY 1
           ), region AS (
              SELECT url_decode({_enlace("url_placsp")}) AS id, count(*) AS regcon
              FROM regcon GROUP BY 1
           )
           SELECT c.enlace,coalesce(placsp,0) AS placsp, estado, ofertas, presupuesto,importe,
                  coalesce(regcon,0) AS regcon
           FROM catalogo c LEFT JOIN estatal USING(id) LEFT JOIN region USING(id)
        """).pl()
    finally:
        con.unregister("_portal_sanidad")
    return unico(cruces, "enlace")
