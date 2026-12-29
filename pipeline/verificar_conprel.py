"""Volver a descargar las ediciones nacionales de Hacienda y contrastar el gasto municipal.

Requiere mdbtools o access-parser. Lee las dos tablas de cada Access por separado
del almacén y conserva únicamente los recuentos, referencias y huellas.
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
from pathlib import Path
from tempfile import TemporaryDirectory

import polars as pl

from analysis.portal import conprel, control
from analysis.portal.comun import DATA
from ingest import hacienda_eell as hacienda
from ingest.publicos import escribir_json


def municipal(inventario, economica, tipo):
    """Solo capítulos consolidados de gasto. El portal omite las partidas a cero."""
    aytos = (
        inventario.filter(
            (pl.col("id") == pl.col("idente"))
            & pl.col("codbdgel").str.contains(r"^(03|12|46)\d{3}AA000$")
        )
        .select("id", codigo_ine=pl.col("codbdgel").str.head(5))
        .unique()
    )
    campos = (
        {"importe": "inicial"}
        if tipo == "Presupuestos"
        else {"imported": "definitivo", "importer": "reconocido"}
    )
    return (
        economica.filter((pl.col("tipreig") == "G") & pl.col("cdcta").str.contains(r"^\d$"))
        .join(aytos, on="id", how="inner", validate="m:1")
        .select(
            "codigo_ine",
            capitulo="cdcta",
            **{
                destino: pl.col(origen).str.replace(",", ".", literal=True).cast(pl.Decimal(20, 2))
                for origen, destino in campos.items()
            },
        )
        .with_columns(pl.col(list(campos.values())).replace(0, None))
    )


def contrastar(edicion, nacional, portal, huella):
    tipo, anio = edicion["tipo"], edicion["anio"]
    cifras = conprel.resumen(nacional, tipo)
    if (
        edicion["url"] != hacienda.url_access(anio, tipo)
        or (edicion.get("sha256") and edicion["sha256"] != huella)
        or edicion["municipios"] != cifras["municipios"]
        or cifras != conprel.resumen(portal.filter(pl.col("anio") == anio), tipo)
    ):
        raise ValueError(f"No coincide la edición de {tipo} de {anio}")
    return dict(cifras, url=edicion["url"], avance=edicion["avance"], sha256=huella)


def revisar():
    estado = control.leer(DATA / "estado.json")
    ediciones = next(f["ediciones"] for f in estado["fuentes"] if f["id"] == "eell")
    portal = pl.read_parquet(DATA / "eell_capitulos.parquet")
    publicadas = hacienda.publicaciones()
    desde = min(e["anio"] for e in ediciones)
    previstas = {k: v for k, v in publicadas.items() if k[1] >= desde}
    actuales = {(e["tipo"], e["anio"]): e["avance"] for e in ediciones}
    if previstas != actuales or len(actuales) != len(ediciones):
        raise ValueError("El índice de Hacienda y las ediciones del portal no coinciden")
    verificadas = {}
    for ed in ediciones:
        tipo, anio = ed["tipo"], ed["anio"]
        nombre = f"{tipo}{anio}.zip"
        print(f"== {tipo} {anio}", flush=True)
        with TemporaryDirectory() as carpeta:
            db = hacienda.descargar_conprel(anio, tipo, Path(carpeta))
            nacional = municipal(
                hacienda.leer_tabla_accdb(db, "tb_inventario"),
                hacienda.leer_tabla_accdb(db, "tb_economica_cons"),
                tipo,
            )
            with (Path(carpeta) / nombre).open("rb") as f:
                huella = hashlib.file_digest(f, "sha256").hexdigest()
            verificadas[nombre] = contrastar(ed, nacional, portal, huella)
    return {"fecha": dt.date.today().isoformat(), "ediciones": verificadas}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--registrar", action="store_true", help="Guardar el cotejo completo")
    args = parser.parse_args()
    control_eell = revisar()
    ediciones = control_eell["ediciones"]
    print(len(ediciones), "ediciones,", sum(d["importes"] for d in ediciones.values()), "importes")
    if args.registrar:
        registro = control.leer(control.VERIFICACIONES)
        escribir_json(control.VERIFICACIONES, registro | {"eell": control_eell})


if __name__ == "__main__":
    main()
