"""Criterios de adjudicación de las licitaciones de PLACSP de la Comunitat Valenciana.

Los extractos mensuales (``ingest.placsp_bulk``) llevan los criterios desde diciembre de 2026
(clave ``criterios``). Este módulo los recupera para los meses anteriores releyendo los ZIP
mensuales ya descargados y los guarda como semilla, porque la caché de GitHub Actions no
conserva los ZIP: ``data/semillas/placsp/criterios_adjudicacion.parquet`` (una fila por
expediente, versión, lote y criterio).

``tipo``: OBJ (evaluable mediante fórmula) o SUBJ (juicio de valor); PLACSP solo lo informa
en los feeds recientes. En los antiguos solo hay descripción y peso.

Uso:  uv run python -m ingest.placsp_criterios [--desde 2019-01] [--hasta AAAA-MM] [--workers 3]
"""

from __future__ import annotations

import argparse
import datetime as dt
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

import pandas as pd

from ingest import placsp
from ingest.http import ROOT

SALIDA = ROOT / "data" / "semillas" / "placsp" / "criterios_adjudicacion.parquet"
PARCIAL = placsp.DEST_DIR / "criterios"


def filas(zpath: Path) -> list[dict]:
    out = []
    for e in placsp.iter_cv(zpath):
        for c in e.get("criterios") or []:
            out.append({"id": e["id"], "updated": e["updated"], **c})
    return out


def procesar(year: int, month: int) -> str:
    dest = PARCIAL / f"{year}{month:02d}.parquet"
    if dest.exists():
        return f"ya hecho {year}-{month:02d}"
    zpath = placsp.DEST_DIR / placsp.zip_name("licitaciones", year, month)
    if not zpath.exists():
        return f"sin ZIP {year}-{month:02d}"
    df = pd.DataFrame(filas(zpath), columns=["id", "updated", "lote", "tipo", "subtipo",
                                             "descripcion", "peso"])  # fmt: skip
    dest.parent.mkdir(parents=True, exist_ok=True)
    df.to_parquet(dest, index=False)
    return f"OK {year}-{month:02d}: {len(df)} criterios"


def juntar() -> pd.DataFrame:
    """Une los parciales y conserva la versión más reciente de cada expediente."""
    partes = [pd.read_parquet(p) for p in sorted(PARCIAL.glob("*.parquet"))]
    df = pd.concat([p for p in partes if len(p)], ignore_index=True)
    ultima = df.groupby("id")["updated"].transform("max")
    df = df[df["updated"] == ultima].drop_duplicates()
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
        futs = [ex.submit(procesar, y, m) for y, m in meses(a.desde, a.hasta)]
        for f in as_completed(futs):
            print(f.result(), flush=True)
    df = juntar()
    print(f"{len(df)} criterios de {df['id'].nunique()} expedientes -> {SALIDA}")


if __name__ == "__main__":
    main()
