"""Cotejar los artículos publicados y el último día del BORME desde otra conexión."""

from __future__ import annotations

import argparse
import datetime as dt
import time
from pathlib import Path
from tempfile import TemporaryDirectory

import duckdb

from analysis.export_site import indice_articulos
from analysis.portal import control
from analysis.portal.comun import DATA
from ingest import borme, http
from ingest.publicos import escribir_json
from legal import boe, dogv


def comprobar_corte(corte, hasta):
    """Solo certifica la fecha del último sumario con Sección A en las tres provincias."""
    dia = dt.date.fromisoformat(corte)
    hasta = max(hasta, dia)
    while dia <= hasta:
        documentos = borme.documentos_dia(dia)
        if bool(documentos) != (dia.isoformat() == corte):
            raise ValueError("El último sumario con actos valencianos difiere del portal")
        dia += dt.timedelta(days=1)
        if dia <= hasta:
            time.sleep(1)
    return {"ultimo": corte, "consultado_hasta": hasta.isoformat()}


def comparar_normas(base, carpeta):
    normas = control.leer(base / "normas.json")
    configuradas = {n["id"] for n in boe.cargar_normas() + dogv.cargar_normas()}
    if not normas or len(normas) != len(configuradas) or {n["id"] for n in normas} != configuradas:
        raise ValueError("La lista publicada y la configuración no coinciden")
    archivos = []
    for n in normas:
        lector = dogv if n["diario"] == "DOGV" else boe
        actuales = lector.articulos(n["id"])
        if not actuales or len(actuales) != n["articulos"]:
            raise ValueError(f"Ha cambiado el número de artículos de {n['id']}")
        archivos.append(str(boe.guardar(n["id"], actuales, carpeta)))
        time.sleep(1)

    with duckdb.connect() as con:
        con.read_json(sorted(archivos), format="newline_delimited", union_by_name=True).create(
            "articulos"
        )
        indice = indice_articulos(con)
    if indice != control.leer(base / "articulos.json"):
        raise ValueError("Ha cambiado el índice de artículos")
    return {
        "normas": len(normas),
        "articulos": len(indice),
        "huella": control.huella_normativa(base),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--registrar", action="store_true", help="Conservar el cotejo si coinciden ambos índices"
    )
    args = parser.parse_args()
    hoy = dt.date.today()
    estado = control.leer(DATA / "estado.json")
    b = next(s for s in estado["fuentes"] if s["id"] == "borme")
    # Una caché vacía y efímera fuerza la consulta al organismo. No se toca el almacén.
    with TemporaryDirectory() as carpeta:
        previo = http.CACHE_DIR
        http.CACHE_DIR = Path(carpeta) / "cache"
        try:
            corte = comprobar_corte(b["hasta"], hoy - dt.timedelta(days=1))
            print("Último sumario con actos en la Comunitat Valenciana", corte, flush=True)
            leyes = comparar_normas(DATA, Path(carpeta) / "normas")
        finally:
            http.CACHE_DIR = previo
    print(f"Índice idéntico · {leyes['articulos']} artículos de {leyes['normas']} normas")
    if args.registrar:
        registro = control.leer(control.VERIFICACIONES)
        registro["articulos"] = {"fecha": hoy.isoformat(), **leyes}
        registro["borme"] = {"fecha": hoy.isoformat(), **corte}
        escribir_json(control.VERIFICACIONES, registro)


if __name__ == "__main__":
    main()
