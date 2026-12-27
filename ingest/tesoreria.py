"""Series completas de movimientos, caja fija y plazo medio de la Generalitat."""

from __future__ import annotations

import re
import zipfile

from ingest.publicos import GVA, Descargas, recursos_gva
from pipeline.periodos import PRIMER_ANIO


def periodos(recursos, anio):
    """Solo un recurso CSV completo por mes. Fuera el extracto móvil de últimos apuntes."""
    meses = {}
    for url, titulo in recursos.items():
        if not url.lower().endswith(("_csv.zip", ".csv.zip", ".csv")) or "ultim" in url:
            continue
        if not (m := re.search(rf"{anio}[_-](0[1-9]|1[0-2])\b", titulo)):
            continue
        if m[1] in meses:
            raise ValueError(f"Dos recursos de movimientos en {anio}-{m[1]}")
        meses[m[1]] = url
    return meses


def validar_mes(path):
    if path.name.endswith(".zip.part"):
        with zipfile.ZipFile(path) as z:
            csv = [n for n in z.namelist() if n.lower().endswith(".csv")]
            if len(csv) != 1 or z.getinfo(csv[0]).file_size > 600_000_000:
                raise ValueError("Contenido de movimientos inesperado")


def serie(d: Descargas, nombre: str) -> list:
    origen = "tes-mov-cont-nostd" if nombre == "movimientos" else "tes-caja-fija"
    inicio = 2025 if nombre == "movimientos" else PRIMER_ANIO
    resultado = []
    for anio in range(d.hoy.year, inicio - 1, -1):
        p = d.pagina(f"{GVA}{origen}-{anio}", opcional=anio == d.hoy.year)
        if p is None:
            continue
        recursos = recursos_gva(p)
        if nombre == "movimientos":
            meses = periodos(recursos, anio)
            if not meses and anio < d.hoy.year:
                raise ValueError(f"Faltan los meses completos de {anio}")
            for mes, url in sorted(meses.items(), reverse=True):
                edad = (d.hoy.year - anio) * 12 + d.hoy.month - int(mes)
                if edad < 0:
                    continue
                resultado.append(
                    d.archivo(
                        f"movimientos-{anio}-{mes}." + url.split(".")[-1],
                        url,
                        dias=1 if edad < 3 else 120,
                        validar=validar_mes,
                    )
                )
        else:
            urls = [u for u in recursos if u.endswith(".csv")]
            if not recursos and anio == d.hoy.year:
                # A veces se da de alta el conjunto antes que su primera distribución.
                continue
            if len(urls) != 1:
                raise ValueError(f"Caja fija {anio} sin recurso anual único")
            resultado.append(
                d.archivo(f"caja-{anio}.csv", urls[0], dias=1 if anio >= d.hoy.year - 1 else 120)
            )
    return resultado
