"""Costes efectivos municipales del ente principal, panel de comparación y controles."""

from __future__ import annotations

import openpyxl
import polars as pl
from python_calamine import CalamineError, CalamineWorkbook

from analysis.cobertura_fuentes import _ine
from analysis.portal.comun import cabecera, marco, ratio, texto, tramo, unico
from analysis.portal.finanzas import importe

# Solo denominadores interpretables y específicos de una prestación de CE3a.
UNIDADES = {
    "165": ("Nº puntos de luz", "punto de luz"),
    "1621": ("Producción anual residuos urbanos: toneladas", "tonelada recogida"),
    "161": ("Longitud de la red: metros lineales", "metro de red"),
    "160": ("Nº viviendas con servicio", "vivienda conectada"),
    "4411/440P": ("Nº total de viajeros al año", "viajero"),
}


def _principales(libro, hoja, path):
    try:
        filas = libro.get_sheet_by_name(hoja).to_python(skip_empty_area=False)
    except CalamineError:
        # Los rangos de 2019 no contienen número de fila en el XML de la hoja.
        original = openpyxl.load_workbook(path, read_only=True, data_only=True)
        try:
            filas = list(original[hoja].values)
        finally:
            original.close()
    cab, datos = cabecera(filas, "Código Ente Principal")
    if cab[8:10] != ["Grupo de programa / Programa", "Descripción"]:
        raise ValueError(f"Ha cambiado la estructura de {hoja}")
    return cab, (r for r in datos if r[3] == "Ayuntamiento" and r[2] == r[5])


def costes(path, municipios):
    anio = int(path.stem.split("-")[-1])
    with CalamineWorkbook.from_path(str(path)) as libro:
        unidades = {}
        cab, datos = _principales(libro, "CE3a", path)
        for r in datos:
            if r[8] in UNIDADES and texto(r[10]) == UNIDADES[r[8]][0]:
                unidades[r[2], r[8]] = importe(r[cab.index("Nº unidades")])
        for letra in ("a", "b"):
            cab, datos = _principales(libro, f"CE1{letra} y CE2{letra}", path)
            coste = cab.index("coste_efectivo")
            for r in datos:
                ine = _ine(r[2])
                if ine not in municipios:
                    continue
                codigo = texto(r[8])
                unidad, num = None, None
                if letra == "a" and codigo in UNIDADES:
                    unidad = UNIDADES[codigo][1]
                    num = unidades.get((r[2], codigo))
                yield (anio, ine, codigo, texto(r[9]), texto(r[10]), importe(r[coste]), unidad, num)


def comparar(df, medida="por_habitante", minimo=15):
    """Mediana y distancia robusta dentro del mismo ejercicio, prestación, gestión y tamaño.

    Marca exploratoria unilateral, sin estimar p-valores ni convertirla en una infracción.
    Se excluyen servicios no prestados, unidades sin cifra, ceros y grupos con MAD nula.
    """
    columnas = ["anio", "programa", "servicio", "gestion", "tramo"]
    if medida == "por_unidad":
        columnas.append("unidad")
    validos = df.filter(
        (pl.col(medida) > 0)
        & pl.col("tramo").is_not_null()
        & (pl.col("gestion") != "No se presta el servicio")
    ).with_columns(
        pl.len().over(columnas).alias("muestra"),
        pl.col(medida).median().over(columnas).alias("mediana"),
    )
    validos = validos.with_columns(
        (pl.col(medida) - pl.col("mediana")).abs().median().over(columnas).alias("mad")
    )
    validos = validos.filter(pl.col("muestra") >= minimo).with_columns(
        pl.when(pl.col("mad") > 0)
        .then(((pl.col(medida) - pl.col("mediana")) / (1.4826 * pl.col("mad"))).round(2))
        .alias("distancia"),
        (pl.col(medida) / pl.col("mediana")).round(2).alias("veces"),
    )
    clave = ["anio", "ine", "programa", "servicio"]
    sufijo = "_unidad" if medida == "por_unidad" else ""
    resumen = validos.select(
        *clave,
        pl.col("muestra", "mediana", "distancia", "veces").name.suffix(sufijo),
        ((pl.col("distancia") > 3.5) & (pl.col("veces") >= 2)).alias("destaca" + sufijo),
    )
    return df.join(resumen, on=clave, how="left", validate="1:1")


def servicios(paths, municipios, poblacion):
    df = marco(
        (r for path in paths for r in costes(path, municipios)),
        "anio",
        "ine",
        "programa",
        "servicio",
        "gestion",
        "coste",
        "unidad",
        "unidades",
    )
    df = (
        unico(df, "anio", "ine", "programa", "servicio")
        .join(poblacion, on=["anio", "ine"], how="left")
        .with_columns(
            ratio("coste", "poblacion").alias("por_habitante"),
            ratio("coste", "unidades").alias("por_unidad"),
            tramo(),
        )
        .drop("obligaciones")
    )
    return comparar(comparar(df), "por_unidad")
