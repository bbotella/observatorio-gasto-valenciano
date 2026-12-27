"""Festivos autonómicos y nacionales para estimar días hábiles.

Se usa la columna valenciana de las resoluciones anuales del BOE. Para ejercicios
pendientes de publicación se estiman los festivos habituales y la Pascua. No se
incluyen los festivos locales.
"""

from __future__ import annotations

import datetime as dt
from pathlib import Path

import yaml

from ingest.calendario_laboral import RUTA, main

PRIMER_ANIO = 2018
FIJOS = {
    (1, 1): "Año Nuevo", (1, 6): "Epifanía", (3, 19): "San José", (5, 1): "Fiesta del Trabajo",
    (6, 24): "San Juan", (8, 15): "Asunción", (10, 9): "Día de la Comunitat Valenciana",
    (10, 12): "Fiesta Nacional", (11, 1): "Todos los Santos", (12, 6): "Día de la Constitución",
    (12, 8): "Inmaculada Concepción", (12, 25): "Navidad",
}  # fmt: skip


def pascua(anio: int) -> dt.date:
    """Domingo de Pascua (algoritmo de Meeus/Jones/Butcher)."""
    a, b, c = anio % 19, anio // 100, anio % 100
    d, e = b // 4, b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    l_ = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l_) // 451
    mes = (h + l_ - 7 * m + 114) // 31
    dia = (h + l_ - 7 * m + 114) % 31 + 1
    return dt.date(anio, mes, dia)


def generar(anios: range | None = None) -> dict[int, list[dict[str, str]]]:
    out = {}
    for y in range(PRIMER_ANIO, dt.date.today().year + 2) if anios is None else anios:
        p = pascua(y)
        dias = {dt.date(y, m, d): n for (m, d), n in FIJOS.items()}
        dias[p - dt.timedelta(days=2)] = "Viernes Santo"
        dias[p + dt.timedelta(days=1)] = "Lunes de Pascua"
        out[y] = [{"fecha": f.isoformat(), "nombre": n} for f, n in sorted(dias.items())]
    return out


def fechas(ruta: Path = RUTA, *, hasta: int | None = None) -> list[dt.date]:
    # Se respetan los años completos del fichero, incluidas posibles correcciones manuales.
    fin = hasta if hasta is not None else dt.date.today().year + 1
    datos = generar(range(PRIMER_ANIO, fin + 1))
    datos.update(
        {
            int(a): v
            for a, v in yaml.safe_load(ruta.read_text())["festivos"].items()
            if int(a) <= fin
        }
    )
    return sorted(dt.date.fromisoformat(str(x["fecha"])) for v in datos.values() for x in v)


if __name__ == "__main__":
    main()
