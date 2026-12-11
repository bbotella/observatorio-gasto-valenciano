"""Festivos de la Comunitat Valenciana para contar días hábiles (2018–2027).

La tabla está en ``config/festivos_cv.yaml`` y se regenera con
``uv run python -m analysis.indicadores.festivos``. No se ha podido contrastar año por año con
los calendarios laborales oficiales (decretos anuales del Consell en el DOGV y resolución de la
Dirección General de Trabajo en el BOE), así que es una aproximación:

- festivos nacionales fijos: 1/1, 6/1, 1/5, 15/8, 12/10, 1/11, 6/12, 8/12 y 25/12;
- Viernes Santo y Lunes de Pascua (Pascua por el algoritmo gregoriano anónimo);
- festivos autonómicos habituales: 19/3 (San José), 24/6 (San Juan) y 9/10 (Día de la
  Comunitat Valenciana). El 19/3 y el 24/6 no han sido festivos todos los años (el Consell
  elige cada año entre ellos y otros); se incluyen siempre;
- **no** están los traslados (festivo en domingo que pasa al lunes) ni los festivos locales.

Contar como inhábil un día que no lo fue acorta el plazo en un día: el error favorece la
alerta, pero solo afecta al procedimiento sumario y a días concretos.
"""

from __future__ import annotations

import datetime as dt
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
RUTA = ROOT / "config" / "festivos_cv.yaml"
ANIOS = range(2018, 2028)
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


def generar(anios: range = ANIOS) -> dict[int, list[dict[str, str]]]:
    out = {}
    for y in anios:
        p = pascua(y)
        dias = {dt.date(y, m, d): n for (m, d), n in FIJOS.items()}
        dias[p - dt.timedelta(days=2)] = "Viernes Santo"
        dias[p + dt.timedelta(days=1)] = "Lunes de Pascua"
        out[y] = [{"fecha": f.isoformat(), "nombre": n} for f, n in sorted(dias.items())]
    return out


def fechas(ruta: Path = RUTA) -> list[dt.date]:
    datos = yaml.safe_load(ruta.read_text())["festivos"]
    return sorted(dt.date.fromisoformat(str(x["fecha"])) for v in datos.values() for x in v)


def main() -> None:
    cabecera = "".join(f"# {linea}\n" if linea else "#\n" for linea in __doc__.strip().splitlines())
    RUTA.write_text(
        cabecera + yaml.safe_dump({"festivos": generar()}, allow_unicode=True, sort_keys=False)
    )


if __name__ == "__main__":
    main()
