"""ICV. Mantener el plano UTM 30N y las fronteras compartidas en un SVG ligero."""

from __future__ import annotations

import re

import polars as pl
import shapely

from analysis.portal.comun import marco, unico


def geometria(municipios):
    geometrias = shapely.from_wkt(municipios["WKT"].to_numpy())
    # Hay una autointersección en el límite de una de las geometrías de origen.
    geometrias = shapely.make_valid(geometrias, method="structure", keep_collapsed=False)
    if not shapely.coverage_is_valid(geometrias):
        raise ValueError("Revisar el solapamiento de municipios en ICV")
    xmin, ymin, xmax, ymax = shapely.total_bounds(geometrias)
    formas = shapely.coverage_simplify(geometrias, tolerance=80)
    if not shapely.is_valid(formas).all() or shapely.is_empty(formas).any():
        raise ValueError("La simplificación del mapa ha perdido áreas")

    def punto(x, y):
        return round((x - xmin) / 25) + 10, round((ymax - y) / 25) + 10

    def trazado(geom):
        if geom.geom_type == "Polygon":
            for anillo in (geom.exterior, *geom.interiors):
                yield (
                    "M"
                    + " ".join("{},{}".format(*punto(x, y)) for x, y in anillo.coords[:-1])
                    + "Z"
                )
        elif hasattr(geom, "geoms"):
            for hija in geom.geoms:
                yield from trazado(hija)

    filas = []
    for (ine, comarca), forma in zip(
        municipios.select("cod_ine_mun", "comarca").iter_rows(), formas, strict=True
    ):
        centro = forma.representative_point()
        dibujo = "".join(trazado(forma))
        if not dibujo:
            raise ValueError("Municipio sin polígono " + ine)
        filas.append((ine, comarca, dibujo, *punto(centro.x, centro.y)))
    w, h = punto(xmax, ymin)
    return marco(filas, "ine", "comarca", "d", "x", "y").with_columns(
        ancho=pl.lit(w + 10), alto=pl.lit(h + 10)
    )


def banderas(df, prefijo, campo):
    filas = []
    for col in df.columns:
        if m := re.fullmatch(prefijo + r"_(\d{4})", col):
            for ine, v in df.select("cod_ine_mun", col).iter_rows():
                if v not in ("S", "N", None):
                    raise ValueError("Valor desconocido en ICV")
                filas.append((ine, int(m[1]), None if v is None else v == "S"))
    return unico(marco(filas, "ine", "anio", campo), "ine", "anio")


def icv(rutas, municipios):
    riesgo, beneficiarios = [
        pl.read_csv(p, infer_schema=False)
        for p in sorted(rutas, key=lambda p: "beneficiarios" in p.name)
    ]
    for df in (riesgo, beneficiarios):
        if set(unico(df, "cod_ine_mun")["cod_ine_mun"]) != municipios.keys():
            raise ValueError("El mapa no coincide con los municipios del portal")
    r = banderas(riesgo, "riesgo_despoblament", "riesgo")
    b = banderas(beneficiarios, "fondo_coop_mun", "beneficiario")
    return {
        "municipios_mapa": geometria(riesgo),
        "municipios_riesgo": r.join(b, on=["ine", "anio"], how="full", coalesce=True),
    }
