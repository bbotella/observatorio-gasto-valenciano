"""Series municipales. Un saldo de cierre no se agrega a los trimestres del ejercicio."""

from __future__ import annotations

import re
from collections import defaultdict
from pathlib import Path

import polars as pl

from analysis.cobertura_fuentes import _columna, _ine
from analysis.conciliacion_fondo import PROV
from analysis.portal.comun import cabecera, clave, marco, ratio, tabla, texto, tramo, unico
from ingest.sindicatura_control import claves_desde_nombres, mapear_ine

TOPONIMOS = {
    "ALFARP": "Alfarb",
    "BENISANO": "Benissanó",
    "BENISUERA": "Benissuera",
    "FACHECA": "Fageca",
    "VILLANUEVADECASTELLON": "Castelló",
    "HERBES": "Herbers",
    "ALGIMIADEALFARA": "Algímia d'Alfara",
    "ALCOCERDEPLANES": "Alcosser",
    "BENLLOCH": "Benlloc",
    "MASALAVES": "Massalavés",
    "ROTGLAYCORBERA": "Rotglà i Corberà",
    "PUIG": "Puig de Santa Maria, el",
    "ALQUERIADELACOMTESSAL": "Alqueria de la Comtessa, l'",
}
PROVINCIAS = PROV | {"Valencia": "46", "Alicante": "03", "Castellón": "12"}
DIPUTACIONES = {"03", "12", "46"}


def importe(v):
    if v in ("", None, "Saldo negativo"):
        return None
    if isinstance(v, str) and not re.fullmatch(r"-?\d+(?:[,.]\d+)?", v.strip()):
        raise ValueError("Celda de importe no reconocida")
    return round(float(str(v).replace(",", ".")), 2)


def deuda(paths, municipios, poblacion):
    filas = []
    for path in paths:
        cab, datos = cabecera(tabla(path, "Datos"), "Ejercicio")
        i = _columna(cab, "Deuda viva")
        if "miles de euros" not in cab[i].lower():
            raise ValueError("Verificar la unidad de la deuda")
        for r in datos:
            if r[1] == "17" and (ine := r[3] + r[5]) in municipios:
                filas.append((ine, int(r[0]), round(r[i] * 1000, 2) if r[i] != "" else None))
    df = unico(marco(filas, "ine", "anio", "euros"), "ine", "anio")
    return (
        df.join(poblacion, on=["ine", "anio"], how="left")
        .with_columns(ratio("euros", "poblacion").alias("por_habitante"), tramo())
        .drop("obligaciones")
    )


def deuda_provincial(paths):
    filas = []
    for path in paths:
        cab, datos = cabecera(tabla(path, "Datos"), "Ejercicio")
        i = _columna(cab, "Deuda viva")
        if "miles de" not in cab[i].lower():
            raise ValueError("Verificar la unidad de la deuda de las diputaciones")
        for r in datos:
            if r[1] == "17" and r[3] in DIPUTACIONES:
                filas.append(
                    ("DIP" + r[3], int(r[0]), round(r[i] * 1000, 2) if r[i] != "" else None)
                )
    df = unico(marco(filas, "adm", "anio", "euros"), "adm", "anio")
    if df.height != len(paths) * len(DIPUTACIONES):
        raise ValueError("Falta una diputación o un ejercicio")
    return df


def saldos(path, municipios, provincial):
    codigo = "D" if provincial else "A"
    cab, datos = cabecera(
        tabla(path, f"T_{codigo}{codigo}_final_publicar"), "Codigo de la entidad local"
    )
    filas = []
    for i, campo in enumerate(cab):
        if "Trimestre" not in campo and "Liquidación" not in campo:
            continue
        anio = int(campo[-4:])
        trimestre = 0 if "Liquidación" in campo else int(campo[0])
        for r in datos:
            if r[2:4] != [codigo, codigo]:
                continue
            if provincial:
                if r[0] not in DIPUTACIONES or r[1] != "000":
                    continue
                ine = "DIP" + r[0]
            elif (ine := r[0] + r[1]) not in municipios:
                continue
            euros = importe(r[i])
            estado = "cifra" if euros is not None else ("negativo" if r[i] else "sin dato")
            filas.append((ine, anio, trimestre, euros, estado))
    entidad = "adm" if provincial else "ine"
    df = marco(filas, entidad, "anio", "trimestre", "euros", "estado")
    return unico(df, entidad, "anio", "trimestre")


def saldo(path, municipios, poblacion):
    return (
        saldos(path, municipios, False)
        .join(poblacion, on=["ine", "anio"], how="left")
        .with_columns(
            pl.when(pl.col("trimestre") == 0)
            .then(ratio("euros", "obligaciones", 100))
            .alias("pct_obligaciones"),
            tramo(),
        )
        .drop("obligaciones", "poblacion")
    )


def plazos(paths: list[Path], municipios):
    filas = []
    for path in paths:
        _, a, m = path.stem.split("-")
        for hoja in ("Cesión", "Variables"):
            tabla_pmp = tabla(path, hoja)
            if hoja == "Variables" and any(
                "trimestralmente" in str(v) for f in tabla_pmp[:20] for v in f
            ):
                continue
            cab, datos = cabecera(tabla_pmp, "Código de Entidad")
            columnas = [
                _columna(cab, campo)
                for campo in (
                    "Periodo Medio de Pago",
                    "Ratio de Operaciones Pagadas",
                    "Importe de Pagos Realizados",
                    "Ratio de Operaciones Pendientes",
                    "Importe de Pagos Pendientes",
                )
            ]
            for r in datos:
                if not str(r[3]).startswith("17-"):
                    continue
                prov = r[3][3:5]
                if prov in DIPUTACIONES and r[3] == f"17-{prov}-000-D-D-000":
                    ine = "DIP" + prov
                elif r[4] == "Ayuntamiento" and _ine(r[3]) in municipios:
                    ine = _ine(r[3])
                else:
                    continue
                filas.append(
                    (
                        ine,
                        int(a),
                        int(m),
                        "mensual" if hoja == "Cesión" else "trimestral",
                        *(importe(r[i]) for i in columnas),
                    )
                )
    df = marco(
        filas,
        "ine",
        "anio",
        "mes",
        "frecuencia",
        "dias",
        "ratio_pagadas",
        "pagado",
        "ratio_pendientes",
        "pendiente",
    )
    unico(df, "ine", "anio", "mes")
    dip = pl.col("ine").str.starts_with("DIP")
    return {"pmp": df.filter(~dip), "pmp_provincial": df.filter(dip).rename({"ine": "adm"})}


def alcaldias(paths, municipios):
    claves = claves_desde_nombres(list(municipios.items()))
    importes = defaultdict(list)
    for path in paths:
        _, tipo, anio = path.stem.split("-")
        cab, datos = cabecera(tabla(path), "AYUNTAMIENTO")
        i = cab.index("AYUNTAMIENTO")
        es_cifra = tipo == "alcaldias"
        for r in datos:
            if r[i + 2] != "Comunitat Valenciana":
                continue
            nombre = re.sub(r"\s*\([*0-9]+\)\s*$", "", r[i]).strip()
            nombre = TOPONIMOS.get(clave(nombre), nombre)
            ine = mapear_ine(nombre, PROVINCIAS[r[i + 1]], "ayuntamiento", claves)
            if not ine:
                raise ValueError(f"ISPA sin correspondencia de municipio en {anio}: {nombre}")
            k = (ine, int(anio))
            if es_cifra:
                dedicacion = texto(r[cab.index("RÉGIMEN DEDICACIÓN")])
                total = importe(r[cab.index("TOTAL PERCIBIDO")])
                periodo = r[cab.index("PERÍODO")] if "PERÍODO" in cab else 0
                importes[k].append((dedicacion, total, periodo))
            else:
                importes[k].append(("Sin remitir", None, None))
    filas = []
    for (ine, anio), valores in importes.items():
        # En año electoral hay dos periodos. No se asigna el total a ninguna persona.
        periodos = {p for _, _, p in valores}
        if len(periodos) != len(valores):
            raise ValueError(f"Periodos repetidos de ISPA en {ine} ({anio})")
        cifras = [v for _, v, _ in valores if v is not None]
        dedicacion = " / ".join(dict.fromkeys(d for d, _, _ in valores))
        total = round(sum(cifras), 2) if len(cifras) == len(valores) else None
        filas.append((ine, anio, total, dedicacion, len(cifras)))
    return unico(marco(filas, "ine", "anio", "euros", "dedicacion", "periodos"), "ine", "anio")


def compensaciones(paths, municipios):
    filas = []
    for path in paths:
        anio = int(path.stem.split("-")[-1])
        cab, datos = cabecera(tabla(path, "DANA Valencia"), "Código INE")
        acumulado = _columna(cab, "Acumulado")
        fechas = [re.search(r"(\d\d?/\d\d?/\d{4})", t) for t in cab[:acumulado]]
        for r in datos:
            ine = str(r[1]).split(".")[0]
            if ine not in municipios:
                continue
            suma = 0
            for i, m in enumerate(fechas):
                if m and r[i] != "":
                    dia, mes, a = map(int, m[1].split("/"))
                    valor = importe(r[i])
                    suma += valor
                    if valor:
                        filas.append((ine, anio, f"{a:04}-{mes:02}-{dia:02}", valor))
            if abs(suma - importe(r[acumulado])) > 0.01:
                raise ValueError(f"El acumulado DANA no cuadra para {ine} en {anio}")
    return unico(marco(filas, "ine", "anio", "resolucion", "euros"), "ine", "anio", "resolucion")
