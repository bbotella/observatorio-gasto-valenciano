"""Importes de las leyes anuales. Nunca se atribuyen a titulares concretos."""

from decimal import Decimal

import polars as pl

from ingest import altos_cargos

CATEGORIAS = {
    "presidente": "Presidencia",
    "vicepresidente": "Vicepresidencia",
    "conseller": "Conselleria",
    "secretario_autonomico": "Secretaría autonómica",
    "subsecretario": "Subsecretaría",
    "director_general": "Dirección general",
}


def comprobar(df):
    """Se reconstruye la anualidad con extras a partir de los conceptos oficiales."""
    for grupo in df.partition_by("anio"):
        if len(grupo) != len(CATEGORIAS) or set(grupo["categoria"]) != set(CATEGORIAS):
            raise ValueError("Falta una categoría de altos cargos o hay puestos repetidos")
        for r in grupo.iter_rows(named=True):
            extras = r["categoria"] in {"subsecretario", "director_general"}
            if r["derivado"] and not (
                extras and r["anio"] == 2024 and r["signatura"] == "2025/19608"
            ):
                raise ValueError("No hay soporte para derivar este importe")
            doce = Decimal(str(r["retribucion_anual"]))
            anual = doce
            if extras:
                base, destino, especifico = (
                    Decimal(str(r[k]))
                    for k in ("sueldo_base", "complemento_destino", "complemento_especifico")
                )
                if base + destino + especifico != doce:
                    raise ValueError("No coinciden los conceptos de la ley")
                anual += 2 * base / 12
            if (
                r["pagas_extra"] != (2 if extras else 0)
                or doce <= 0
                or round(anual, 2) != Decimal(str(r["retribucion_anual_con_extras"]))
            ):
                raise ValueError("Las pagas extra no corresponden a la tabla de retribuciones")


def leyes(rutas):
    filas = altos_cargos.retribuciones_leyes(rutas)
    df = (
        pl.DataFrame(filas)
        .rename({"ejercicio": "anio"})
        .with_columns(pl.col("categoria").replace_strict(CATEGORIAS).alias("cargo"))
    )
    comprobar(df)
    return df.sort("anio", "categoria")
