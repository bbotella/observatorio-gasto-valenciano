"""Referencias estructuradas de REGCON en apuntes de caja fija.

La descripción solo se lee en memoria. No se exportan descripciones, facturas
ni nombres de terceros. La referencia y el NIF publicados proceden de REGCON.
"""

from __future__ import annotations

import re

import polars as pl

from analysis.portal.comun import clave, unico
from analysis.portal.identidad import PATRON_PJ

# Se excluyen expedientes numéricos, trozos de un identificador más largo,
# varias menciones en el mismo apunte y códigos seguidos de un lote.
PATRON = re.compile(
    r"(?<![\w./-])(?:CNM[EY]\d{2}/[0-9A-Z]{4}/\d+|CMENOR/\d{4}/[0-9A-Z]+/\d+"
    r"|CM ?\d+/(?:\d{2}/[A-Z]{3}|\d{4}(?:/\d+)?))(?![\w/-]|\.[\w])"
)

# Equivalencias revisadas entre los nombres de sección y de órgano contratante.
# Un código de sección puede cambiar de titular a lo largo de los años.
SECCIONES = {
    "SERVICIO VALENCIANO EMPLEO Y FORMACIÓN": "LABORA SERVICIO VALENCIANO DE EMPLEO Y FORMACIÓN",
    "LABORA-SERVEI VALENCIÀ D'OCUPACIÒ I FORM": "LABORA SERVICIO VALENCIANO DE EMPLEO Y FORMACIÓN",
    "POL.TERRITORIAL,OBRAS PÚBLICAS Y MOVIL.": (
        "CONSELLERIA DE POLÍTICA TERRITORIAL, OBRAS PÚBLICAS Y MOVILIDAD"
    ),
    "JUSTICIA INTERIOR Y ADMON.PÚBLICA": (
        "CONSELLERIA DE JUSTICIA, INTERIOR Y ADMINISTRACIÓN PÚBLICA"
    ),
}
ALIAS = {clave(k): clave(v) for k, v in SECCIONES.items()}


def referencia(texto):
    referencias = PATRON.findall(texto.upper())
    if len(referencias) == 1:
        return referencias[0].replace(" ", "")
    return None


def contratos(con):
    return con.sql("""
        SELECT anio AS ejercicio_regcon, registro_id, expediente, organo AS contratante,
               adjudicatario_nif AS nif, adjudicatario_nombre AS proveedor,
               fecha_adjudicacion::VARCHAR AS adjudicacion, imp_total_adjud AS con_iva,
               numero_de_lotes, filas_registro, clase_de_contrato
        FROM regcon WHERE fuente='eco-gvo-contratos'
          AND upper(trim(expediente)) LIKE 'C%'
    """).pl()


def seleccion(registros):
    completos = registros.with_columns(
        pl.col("expediente").str.to_uppercase().str.replace_all(r"\s+", "").alias("ref")
    )
    return completos.filter(
        (pl.len().over("ref") == 1)
        & (pl.col("filas_registro") == 1)
        & (pl.col("numero_de_lotes") == 0)
        & pl.col("clase_de_contrato").str.starts_with("Menor")
        & pl.col("nif").str.contains(PATRON_PJ)
        & pl.col("adjudicacion").is_not_null()
        & (pl.col("con_iva") > 0)
    ).drop("filas_registro", "numero_de_lotes", "clase_de_contrato")


def _misma_administracion(r):
    s = clave(r["organo"])
    c = clave(r["contratante"])
    return bool(s and c and c in (s, "CONSELLERIADE" + s, ALIAS.get(s)))


def vinculos(bruto, datos, registros, url):
    if bruto.height != datos.height:
        raise ValueError("No se puede identificar la fila del CSV de caja fija")
    candidatos = (
        datos.with_row_index("fila_csv", offset=2)
        .with_columns(bruto["desc_factura"])
        .filter(
            pl.col("nif").is_not_null()
            & ~pl.col("endoso")
            & pl.col("factura").is_not_null()
            & (pl.col("centimos") > 0)
            & pl.col("capitulo").is_in(["2", "6"])
            & pl.col("desc_factura").str.contains("(?i)C(?:NM|M)")
        )
        .with_columns(
            pl.col("desc_factura").map_elements(referencia, return_dtype=pl.String).alias("ref")
        )
        .drop_nulls("ref")
        .join(registros, on=["ref", "nif"], validate="m:1")
        .filter(
            (
                pl.col("tercero").str.to_uppercase()
                == pl.col("proveedor").str.strip_chars().str.to_uppercase()
            )
            & (pl.col("registro").cast(pl.String) >= pl.col("adjudicacion"))
            & pl.struct("organo", "contratante").map_elements(
                _misma_administracion, return_dtype=pl.Boolean
            )
        )
    )
    return candidatos.select(
        "anio",
        "mes",
        "fila_csv",
        "seccion",
        "centro",
        "economica",
        "capitulo",
        "registro_id",
        "ejercicio_regcon",
        "expediente",
        "contratante",
        "nif",
        "adjudicacion",
        "con_iva",
        pl.col("registro").cast(pl.String),
        pl.lit(url).alias("url"),
        "centimos",
    )


def verificar(filas):
    # REGCON publica en esta serie importes redondeados a una décima de euro.
    # Admitir hasta 5 céntimos de redondeo, sin sustituir el valor del CSV.
    df = pl.concat(filas).with_columns(pl.sum("centimos").over("registro_id").alias("total"))
    return unico(
        df.filter(pl.col("total") <= (pl.col("con_iva") * 100).round() + 5)
        .with_columns(
            (pl.col("centimos") / 100).alias("importe"),
            ((pl.col("con_iva") * 100).round() - pl.col("total")).abs().le(5).alias("cerca_total"),
        )
        .drop("centimos", "total")
        .sort("anio", "fila_csv"),
        "anio",
        "fila_csv",
    )
