"""Cobertura de presupuestos y cuentas por municipio, ejercicio y perímetro.

CONPREL consolidado sigue alimentando las comparaciones de la web. Para contrastar
una cuenta de ayuntamiento usamos solo el ente principal del Access de Hacienda.
Ni los subtotales ni los pagos de ejercicios cerrados entran en la comparación.
"""

from __future__ import annotations

from collections import defaultdict

import polars as pl

from analysis.portal.comun import DATA, unico
from analysis.portal.documentos_locales import documentos
from ingest.hacienda_eell import RAW, TIPOS
from pipeline.periodos import PRIMER_ANIO

CLAVE = ["anio", "ine"]
CAPITULO = [*CLAVE, "capitulo"]
LIQ = ["definitivo", "obligaciones", "pagos"]


def individual(inventario, economica, anio, tipo):
    if tipo not in TIPOS:
        raise ValueError("Tipo de edición de CONPREL desconocido")
    if "nsec" in inventario.columns:
        inventario = inventario.sort(pl.col("nsec").cast(pl.Int32)).unique("idente", keep="last")
    inventario = inventario.filter(
        (pl.col("id") == pl.col("idente")) & pl.col("codbdgel").str.contains(r"^\d{5}AA000$")
    ).select("id", pl.col("codbdgel").str.head(5).alias("ine"))
    columnas = (
        {"importe": "inicial"}
        if tipo == "Presupuestos"
        else dict(zip(["imported", "importer", "importel"], LIQ, strict=True))
    )
    df = (
        economica.filter(
            (pl.col("id") == pl.col("idente"))
            & (pl.col("tipreig") == "G")
            & pl.col("cdcta").str.contains("^[1-9]$")
        )
        .join(inventario, on="id", validate="m:1")
        .select(
            pl.lit(anio, dtype=pl.Int64).alias("anio"),
            "ine",
            pl.col("cdcta").alias("capitulo"),
            *(
                pl.col(c)
                .cast(pl.String)
                .str.replace(",", ".")
                .cast(pl.Decimal(20, 2))
                .cast(pl.Float64)
                .alias(k)
                for c, k in columnas.items()
            ),
        )
    )
    return unico(df, *CAPITULO)


def capitulos_individuales(consolidado, ruta=RAW):
    """Solo las ediciones de la misma serie que está publicada."""
    series = []
    for tipo, campo in (("Presupuestos", "inicial"), ("Liquidaciones", "reconocido")):
        versiones = []
        completa = consolidado.filter(pl.col(campo).is_not_null())
        for anio in sorted(completa["anio"].unique()):
            carpeta = ruta / f"{tipo}{anio}_cv"
            tabla = individual(
                pl.read_parquet(carpeta / "tb_inventario.parquet"),
                pl.read_parquet(carpeta / "tb_economica.parquet"),
                anio,
                tipo,
            )
            # La serie individual puede llegar sin consolidado y viceversa.
            # Por ejemplo, Riola en 2024 tiene registros solo en tb_economica.
            versiones.append(tabla)
        series.append(pl.concat(versiones))
    return (
        series[0]
        .join(series[1], on=CAPITULO, how="full", coalesce=True, validate="1:1")
        .sort(CAPITULO)
    )


def _actas(tabla, campos):
    valores = defaultdict(dict)
    for fila in tabla.iter_rows(named=True):
        if fila["ine"] and any(fila[k] is not None for k in campos):
            valores[fila["anio"], fila["ine"]][fila["capitulo"]] = tuple(
                round(fila[k] * 100) if fila[k] is not None else None for k in campos
            )
    return valores


def comparar(primero, segundo, campos):
    """La omisión de un capítulo entero admite cero solo al cotejar dos estados
    existentes. Una celda vacía dentro de un capítulo no equivale a cero.
    """
    if not primero or not segundo:
        return None
    if any(None in fila for tabla in (primero, segundo) for fila in tabla.values()):
        return "Incompleto"
    ceros = (0,) * len(campos)
    dif = [
        c
        for c in sorted(primero.keys() | segundo.keys())
        if primero.get(c, ceros) != segundo.get(c, ceros)
    ]
    return "Difieren capítulos " + ", ".join(dif) if dif else "Coincide"


def _total(campo):
    col = pl.col(campo)
    return pl.when(col.is_not_null().any()).then(col.sum().round(2)).alias(campo)


def _indice(df):
    return {(r["anio"], r["ine"]): r for r in unico(df, *CLAVE).iter_rows(named=True)}


def cobertura(municipios, consolidado, principal, invens, cuentas, detalle, docs, capitulos):
    """Una fila por municipio y ejercicio. Las columnas de procedencia deciden
    la cobertura, sin generar totales que mezclen los distintos perímetros.
    """
    inv = _indice(invens.filter(pl.col("tipo") == "Ajuntament"))
    hac = _indice(
        consolidado.rename({"codigo_ine": "ine"})
        .group_by(CLAVE)
        .agg(_total("inicial"), _total("reconocido"))
    )
    ayto = _indice(principal.group_by(CLAVE).agg(*(_total(c) for c in ["inicial", *LIQ])))
    sinc = _indice(cuentas.drop_nulls("ine"))
    presup = _indice(docs.filter(pl.col("fase") == "Presupuesto"))
    cierres = _indice(docs.filter(pl.col("fase") == "Liquidación"))
    h_liq, s_liq = _actas(principal, LIQ), _actas(detalle, LIQ)
    h_ini = _actas(principal, ["inicial"])
    doc_ini = _actas(capitulos.filter(pl.col("fase") == "Presupuesto"), ["inicial"])
    doc_liq = _actas(capitulos.filter(pl.col("fase") == "Liquidación"), LIQ)
    ejercicios = {
        a for mapa in (hac, sinc, presup, cierres, inv) for a, _ in mapa if a >= PRIMER_ANIO
    }
    filas = []
    for anio in sorted(ejercicios):
        for ine, nombre in sorted(municipios.items()):
            k = anio, ine
            h, m, i, s, b, d = (t.get(k, {}) for t in (hac, ayto, inv, sinc, presup, cierres))
            validada = s and not s["control"]
            pre = liq = None
            if h.get("inicial") is not None:
                pre = "Hacienda"
            elif m.get("inicial") is not None:
                pre = "Hacienda individual"
            elif b.get("inicial") is not None:
                pre = b["origen"]
            elif validada or d:
                pre = "Crédito de la liquidación"
            if h.get("reconocido") is not None:
                liq = "Hacienda"
            elif m.get("obligaciones") is not None:
                liq = "Hacienda individual"
            elif validada:
                liq = "Sindicatura"
            elif d:
                liq = d["origen"]
            filas.append(
                {
                    "anio": anio,
                    "ine": ine,
                    "nombre": nombre,
                    "presupuesto": pre,
                    "liquidacion": liq,
                    "consolidado_inicial": h.get("inicial"),
                    "consolidado_obligaciones": h.get("reconocido"),
                    **{"ayto_" + campo: m.get(campo) for campo in ["inicial", *LIQ]},
                    "credito_cierre": s["inicial"] if validada else d.get("inicial"),
                    "obligaciones_cuenta": s["obligaciones"] if validada else d.get("obligaciones"),
                    "aprobado": b.get("inicial"),
                    "control_bop": b.get("control"),
                    "control_cuenta": s.get("control"),
                    "registro": s.get("registro") or d.get("fecha"),
                    "rendicion": i.get("rendicion"),
                    "presentada": i.get("presentada"),
                    "fecha_dudosa": i.get("fecha_dudosa"),
                    "corte": i.get("corte"),
                    "contraste": comparar(h_liq.get(k), s_liq.get(k), LIQ),
                    "contraste_bop": comparar(h_ini.get(k), doc_ini.get(k), ["inicial"]),
                    "contraste_documento": comparar(
                        s_liq.get(k) or h_liq.get(k), doc_liq.get(k), LIQ
                    ),
                }
            )
    return unico(pl.DataFrame(filas, infer_schema_length=None), *CLAVE)


def preparar(base):
    def leer(nombre):
        ruta = base / (nombre + ".parquet")
        return pl.read_parquet(ruta if ruta.exists() else DATA / ruta.name)

    inv = leer("invens")
    aytos = inv.filter(pl.col("tipo") == "Ajuntament").select("ine", "nif").unique()
    mapa = dict(unico(aytos, "ine").iter_rows())
    municipios = dict(leer("eell_entidades").select("codigo_ine", "nombre").iter_rows())
    if mapa.keys() != municipios.keys():
        raise ValueError("Censos municipales incompatibles")
    docs = documentos(mapa)
    cons = leer("eell_capitulos")
    h = capitulos_individuales(cons)
    tabla = cobertura(
        municipios,
        cons,
        h,
        inv,
        leer("liquidaciones_entidad"),
        leer("liquidaciones_capitulos"),
        docs["documentos_municipales"],
        docs["capitulos_municipales"],
    )
    return {"cuentas_municipios": tabla, "hacienda_individual": h, **docs}
