"""Actos de la Presidencia de la Generalitat. Sin inferir partidos o mayorías."""

import polars as pl

from ingest import presidencia


def decretos(rutas):
    actos, corte = presidencia.leer(rutas)
    iniciales = {r["signatura"] for r in presidencia.historico()}
    if not iniciales or not iniciales.issubset({r["signatura"] for r in actos}):
        raise ValueError("Serie histórica de Presidencia incompleta")
    primera = min(r["fecha_efecto"] for r in actos)
    return pl.DataFrame(
        [
            {
                "movimiento": r["tipo"].capitalize(),
                "decreto": r["numero_decreto"],
                "firma": r["fecha_decreto"],
                "publicacion": r["fecha_efecto"],
                "primera": primera,
                "ultima": corte.isoformat(),
                "signatura": r["signatura"],
                "url": r["url"],
            }
            for r in actos
        ]
    ).sort("publicacion", "firma", "movimiento", descending=[True, True, False])
