"""Emparejamiento complementario de etiquetas AVAF por NIF del adjudicatario + órgano + año.

Para los casos con adjudicatario persona jurídica con NIF (lectura completa de las
resoluciones escaneadas de 2022) busca en ``adjudicaciones`` ⨝ ``contratos`` de una copia del
almacén los contratos de ese NIF del mismo órgano (mismo criterio de nombre que
``emparejar_etiquetas_externas``) y con fecha de referencia entre ``VENTANA`` años antes y 2
después de la resolución. Informa por separado de los casos que ya emparejan por expediente.

Uso:
    uv run python analysis/revision_pesos/avaf/emparejar_por_nif.py --almacen RUTA_COPIA.duckdb
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import duckdb

sys.path.insert(0, str(Path(__file__).resolve().parent))
import emparejar_etiquetas_externas as m  # noqa: E402


def nifs(e: dict) -> list[str]:
    """NIF de adjudicatarios/contratistas (no de beneficiarios de subvención)."""
    out = [a["nif"] for a in e.get("adjudicatarios") or []
           if a.get("nif") and a.get("tipo") not in ("subvencion", "subcontrata")]  # fmt: skip
    if e.get("adjudicatario_nif") and not out:
        out.append(e["adjudicatario_nif"])
    return list(dict.fromkeys(x.replace("-", "").upper() for x in out))


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--almacen", required=True)
    ap.add_argument("--semilla", default=str(m.SEMILLA))
    a = ap.parse_args(argv)
    etiquetas = [json.loads(x) for x in Path(a.semilla).read_text().splitlines() if x.strip()]
    con = duckdb.connect(a.almacen, read_only=True)
    por_exp = {r["expediente_avaf"]: r["criterio"] for r in m.emparejar(con, etiquetas)}
    n_nif = 0
    for e in etiquetas:
        ns = nifs(e)
        if not ns:
            continue
        n_nif += 1
        anio = int((e.get("fecha") or "2100")[:4])
        claves = m.claves_organo(e.get("organo"))
        print(f"\n{e['expediente_avaf']} {e['organo']} | NIFs {ns} | por expediente: "
              f"{por_exp.get(e['expediente_avaf'])}")  # fmt: skip
        if not claves:
            continue
        where, params = m._filtro_organo(claves)
        base = f"""SELECT c.expediente, c.organo_nombre, a.adjudicatario_nif, c.fecha_ref,
                          substr(c.objeto, 1, 80)
                   FROM adjudicaciones a JOIN contratos c ON c.id = a.contrato_id
                   WHERE regexp_replace(upper(a.adjudicatario_nif), '[^A-Z0-9]', '', 'g')
                         IN ({",".join("?" * len(ns))})"""  # noqa: S608
        filas = con.execute(
            f"{base} AND ({where.replace('organo_nombre', 'c.organo_nombre')}) "
            "AND year(c.fecha_ref) BETWEEN ? AND ? ORDER BY c.fecha_ref",
            ns + params + [anio - m.VENTANA, anio + 2],
        ).fetchall()
        print(f"  NIF + órgano + año ({anio - m.VENTANA}-{anio + 2}): {len(filas)} contratos")
        for f in filas[:8]:
            print("   ->", " | ".join(str(x).replace("\n", " ") for x in f))
        otros = con.execute(f"{base}", ns).fetchall()
        if not filas:
            print(f"  (el NIF figura en {len(otros)} contratos de PLACSP en cualquier órgano)")
    print(f"\ncasos con NIF de adjudicatario: {n_nif}")


if __name__ == "__main__":
    main()
