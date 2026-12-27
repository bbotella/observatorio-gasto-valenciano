"""Financiación con fondos de la UE de los contratos de PLACSP (``cbc:FundingProgramCode``:
NO-EU, EU, PRTR, FEDER, FSE+, REU…), recuperada de los ZIP mensuales ya descargados.

Los extractos mensuales nuevos llevan la clave ``financiacion_ue``. Para los anteriores se lee
el XML con una expresión regular (más rápido que el parser completo) y se guarda la semilla
``data/semillas/placsp/financiacion_ue.parquet`` (``id``, ``updated``, ``codigos``) solo con
los expedientes que ya están en los extractos de la CV.

Uso:  uv run python -m ingest.placsp_financiacion [--desde 2019-01] [--hasta AAAA-MM]
"""

from __future__ import annotations

import argparse
import datetime as dt
import gzip
import json
import re
import zipfile
from concurrent.futures import ProcessPoolExecutor, as_completed

import pandas as pd

from ingest import placsp
from ingest.http import ROOT

SALIDA = ROOT / "data" / "semillas" / "placsp" / "financiacion_ue.parquet"
PARCIAL = placsp.DEST_DIR / "financiacion"
RE_ENTRY = re.compile(rb"<entry>(.*?)</entry>", re.S)
RE_ID = re.compile(rb"<id>([^<]+)</id>")
RE_UPD = re.compile(rb"<updated>([^<]+)</updated>")
RE_FP = re.compile(rb"<cbc:FundingProgramCode[^>]*>([^<]+)</cbc:FundingProgramCode>")
TIPOS = {"licitaciones": "licitaciones", "menores": "menores"}


def _ids_cv(tipo: str, year: int, month: int) -> set[str]:
    p = placsp.DEST_DIR / "cv" / tipo / f"{year}{month:02d}.jsonl.gz"
    if not p.exists():
        return set()
    with gzip.open(p, "rt", encoding="utf-8") as f:
        return {json.loads(line)["id"] for line in f}


def procesar(tipo: str, year: int, month: int) -> str:
    dest = PARCIAL / f"{tipo}_{year}{month:02d}.parquet"
    if dest.exists():
        return f"ya hecho {tipo} {year}-{month:02d}"
    zpath = placsp.DEST_DIR / placsp.zip_name(tipo, year, month)
    if not zpath.exists():
        return f"sin ZIP {tipo} {year}-{month:02d}"
    ids = _ids_cv(tipo, year, month)
    filas = []
    with zipfile.ZipFile(zpath) as z:
        for nombre in z.namelist():
            datos = z.read(nombre)
            for m in RE_ENTRY.finditer(datos):
                e = m.group(1)
                cods = RE_FP.findall(e)
                if not cods:
                    continue
                i = RE_ID.search(e)
                if not i or i.group(1).decode() not in ids:
                    continue
                u = RE_UPD.search(e)
                filas.append(
                    {
                        "id": i.group(1).decode(),
                        "updated": u.group(1).decode() if u else None,
                        "codigos": sorted({c.decode().strip() for c in cods}),
                    }
                )
    dest.parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(filas, columns=["id", "updated", "codigos"]).to_parquet(dest, index=False)
    return f"OK {tipo} {year}-{month:02d}: {len(filas)}"


def juntar() -> pd.DataFrame:
    partes = [pd.read_parquet(p) for p in sorted(PARCIAL.glob("*.parquet"))]
    df = pd.concat([p for p in partes if len(p)], ignore_index=True)
    df = df.sort_values("updated").drop_duplicates("id", keep="last")
    SALIDA.parent.mkdir(parents=True, exist_ok=True)
    df.to_parquet(SALIDA, index=False, compression="zstd")
    return df


def main() -> None:
    from ingest.placsp_bulk import meses

    ap = argparse.ArgumentParser()
    ap.add_argument("--desde", default="2019-01")
    ultimo = dt.date.today().replace(day=1) - dt.timedelta(days=1)
    ap.add_argument("--hasta", default=f"{ultimo:%Y-%m}")
    ap.add_argument("--workers", type=int, default=3)
    a = ap.parse_args()
    with ProcessPoolExecutor(a.workers) as ex:
        futs = [ex.submit(procesar, t, y, m) for y, m in meses(a.desde, a.hasta) for t in TIPOS]
        for f in as_completed(futs):
            print(f.result(), flush=True)
    df = juntar()
    print(f"{len(df)} expedientes con código de financiación -> {SALIDA}")


if __name__ == "__main__":
    main()
