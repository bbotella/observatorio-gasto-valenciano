"""Intervalos de carga. La matriz de Actions se genera sin instalar dependencias."""

import datetime as dt
import json

PRIMER_ANIO = 2019


def ejercicios_cerrados(hoy: dt.date | None = None) -> range:
    return range(PRIMER_ANIO, (hoy or dt.date.today()).year)


def matriz_placsp(hoy: dt.date) -> dict:
    """Un trabajo por año, sin pedir ZIP de meses futuros en el ejercicio abierto."""
    return {
        "include": [
            {"anio": a, "hasta": f"{a}-12" if a < hoy.year else f"{hoy:%Y-%m}"}
            for a in range(PRIMER_ANIO, hoy.year + 1)
        ]
    }


if __name__ == "__main__":
    print(json.dumps(matriz_placsp(dt.date.today())))
