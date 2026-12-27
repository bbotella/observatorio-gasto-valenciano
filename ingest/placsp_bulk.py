"""Descarga masiva y reanudable de PLACSP con extracción de la Comunitat Valenciana.

Por cada (tipo, año, mes):
  1. descarga el ZIP mensual a data/raw/placsp/ (si no está ya);
  2. extrae los entries de la CV a data/raw/placsp/cv/{tipo}/{AAAAMM}.jsonl.gz.
El fichero .jsonl.gz actúa de marca de hecho: relanzar el script continúa donde quedó.

Uso:  uv run python -m ingest.placsp_bulk [--desde 2019-01] [--hasta 2026-12] [--workers 3]
"""

from __future__ import annotations

import argparse
import datetime as dt
import gzip
import json
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from ingest import placsp
from pipeline.periodos import PRIMER_ANIO

CV_DIR = placsp.DEST_DIR / "cv"
TIPOS = ("licitaciones", "menores")  # "agregadas" no contiene órganos de la CV


def destino(tipo: str, year: int, month: int) -> Path:
    return CV_DIR / tipo / f"{year}{month:02d}.jsonl.gz"


def procesar(tipo: str, year: int, month: int, *, borrar_zip=False, renovar=False) -> str:
    out = destino(tipo, year, month)
    if out.exists() and not renovar:
        return f"ya hecho {tipo} {year}-{month:02d}"
    t0 = time.time()
    zpath = placsp.download_zip(tipo, year, month, overwrite=renovar)
    t1 = time.time()
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix(".part")
    n = 0
    try:
        with gzip.open(tmp, "wt", encoding="utf-8") as f:
            for e in placsp.iter_cv(zpath):
                e["_fichero"] = zpath.name
                f.write(json.dumps(e, ensure_ascii=False, default=str) + "\n")
                n += 1
        if not n:
            raise ValueError(f"No se han encontrado contratos en {zpath.name}")
        if out.exists():
            with gzip.open(out, "rb") as anterior:
                if n < 0.9 * sum(1 for _ in anterior):
                    raise ValueError(f"Pérdida de entradas en {zpath.name}")
        tmp.replace(out)
    finally:
        tmp.unlink(missing_ok=True)
    mb = zpath.stat().st_size / 1e6
    if borrar_zip:
        zpath.unlink(missing_ok=True)
    return (
        f"OK {tipo} {year}-{month:02d}: {n} entries CV "
        f"(descarga {t1 - t0:.0f}s {mb:.0f}MB, parseo {time.time() - t1:.0f}s)"
    )


def meses(desde: str, hasta: str):
    y, m = map(int, desde.split("-"))
    ye, me = map(int, hasta.split("-"))
    while (y, m) <= (ye, me):
        yield y, m
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)


def main() -> None:
    hoy = dt.date.today()
    ap = argparse.ArgumentParser()
    ap.add_argument("--desde", default=f"{PRIMER_ANIO}-01")
    ap.add_argument("--hasta", default=f"{hoy.year}-{hoy.month:02d}")
    ap.add_argument("--workers", type=int, default=3)
    ap.add_argument("--tipos", nargs="+", default=list(TIPOS))
    ap.add_argument("--borrar-zip", action="store_true")
    a = ap.parse_args()

    # Más recientes primero: el periodo de estudio está disponible antes.
    tareas = [(t, y, m) for y, m in reversed(list(meses(a.desde, a.hasta))) for t in a.tipos]
    # Volver a consultar los dos meses abiertos solo si caen dentro de la tarea.
    anterior = hoy.replace(day=1) - dt.timedelta(days=1)
    fallos = []
    with ThreadPoolExecutor(a.workers) as ex:
        futs = {
            ex.submit(
                procesar,
                *t,
                borrar_zip=a.borrar_zip,
                renovar=t[1:] >= (anterior.year, anterior.month),
            ): t
            for t in tareas
        }
        for fut in as_completed(futs):
            t = futs[fut]
            try:
                print(fut.result(), flush=True)
            except Exception as e:  # noqa: BLE001 - se informa y se sigue
                print(f"FALLO {t}: {type(e).__name__}: {e}", flush=True)
                fallos.append(t)
    if fallos:
        raise SystemExit(f"Quedan {len(fallos)} extractos de PLACSP por actualizar")


if __name__ == "__main__":
    main()
