"""Actividad de las personas jurídicas de INVENS, por rol, fuente y año.

No se atribuye a la matriz el gasto de un ente dependiente ni se usan los
inventarios actuales para reinterpretar la relación histórica de INVENS.
"""

from __future__ import annotations

import polars as pl

from analysis.portal.comun import DATA, unico
from analysis.portal.operaciones import PARTES
from ingest.bdgel import SEMILLA

CLAVE = ["anio", "nif"]


def actividad(inventario, perfiles, compras, operaciones):
    censo = unico(inventario.select(CLAVE).drop_nulls(), *CLAVE)
    licita = (
        compras.with_columns(pl.col("anio").cast(pl.Int64))
        .join(perfiles.select("plataforma", "nif"), on="plataforma", validate="m:1")
        .join(censo, on=CLAVE, how="semi")
        .group_by(CLAVE)
        .agg(
            pl.col("plataforma").n_unique().alias("perfiles"),
            pl.sum("expedientes", "por_dir3", "con_importe"),
            pl.when(pl.col("importe").is_not_null().any())
            .then(pl.sum("importe").round(2))
            .alias("importe"),
        )
        .with_columns(pl.lit("Comprador").alias("papel"), pl.lit("PLACSP").alias("fuente"))
    )
    recibe = (
        operaciones.select(
            "nif",
            pl.col("fecha").str.head(4).cast(pl.Int64).alias("anio"),
            "fuente",
            "importe",
            "pagado",
        )
        .join(censo.lazy(), on=CLAVE, how="semi")
        .group_by(*CLAVE, "fuente")
        .agg(
            pl.len().alias("expedientes"),
            pl.col("importe").count().alias("con_importe"),
            *(
                pl.when(pl.col(k).is_not_null().any()).then(pl.col(k).sum().round(2)).alias(k)
                for k in ("importe", "pagado")
            ),
        )
        .with_columns(
            pl.when(pl.col("fuente").is_in(["GVA", "BDNS"]))
            .then(pl.lit("Beneficiario"))
            .otherwise(pl.lit("Adjudicatario"))
            .alias("papel")
        )
        .collect()
    )
    llave = [*CLAVE, "papel", "fuente"]
    return unico(pl.concat([licita, recibe], how="diagonal_relaxed").sort(llave), *llave)


def preparar(base):
    def ruta(nombre):
        archivo = base / (nombre + ".parquet")
        return archivo if archivo.exists() else DATA / archivo.name

    invens = pl.read_parquet(ruta("invens"))
    bdgel = (
        unico(pl.read_parquet(SEMILLA), "nif")
        .join(invens.select("nif"), on="nif", how="semi")
        .sort("nif")
    )
    return {
        "bdgel_invens": bdgel,
        "actividad_entes": actividad(
            invens,
            pl.read_parquet(ruta("compradores")),
            pl.read_parquet(ruta("compradores_actividad")),
            pl.scan_parquet([ruta(f"ficha_{i:02d}") for i in range(PARTES)]),
        ),
    }
