"""Aportaciones del BOP de Valencia. Las órdenes y las correcciones no duplican el reparto."""

from __future__ import annotations

import json
import re
import subprocess
from collections import defaultdict
from decimal import Decimal

import pdfplumber
import polars as pl

from analysis.portal.comun import clave, texto, unico
from analysis.portal.planes import _local
from ingest import bop_valencia as bop
from ingest.hacienda_eell import dir3_eell
from ingest.publicos import recibo
from ingest.sindicatura_control import claves_desde_nombres, texto_paginas

MENORES = {
    "MARENYDEBARRAQUETES": ("L04460003", "Mareny de Barraquetes"),
    "PERELLO": ("L04460004", "Perelló, el"),
    "BARRACADAIGUESVIVES": ("L04460005", "Barraca d'Aigües Vives, la"),
}
IMPORTE = r"\d{1,3}(?:\.\d{3})+(?:,\d\d)?"


def paginas(pdf):
    bruto = texto_paginas(pdf)
    if "CSV: BOPV-" in bruto[0]:
        return list(enumerate(bruto, 1))
    # Antes de la sede electrónica se maquetaban dos columnas independientes.
    with pdfplumber.open(pdf) as archivo:
        w, h = int(archivo.pages[0].width / 2), round(archivo.pages[0].height)
    columnas = []
    for x in (0, w):
        txt = subprocess.check_output(
            [
                "pdftotext",
                "-layout",
                "-r",
                "72",
                "-x",
                str(x),
                "-W",
                str(w),
                "-y",
                "0",
                "-H",
                str(h),
                str(pdf),
                "-",
            ]
        )
        columnas.append(txt.decode().split("\f"))
    return [(pagina, t) for pagina, par in enumerate(zip(*columnas, strict=True), 1) for t in par]


def identificar(nombre, identificador, mun, claves, por_nif):
    if re.search(r"\((Alzira|Sueca)\)\s*\*", nombre, re.I):
        prefijo = clave(nombre.split("(")[0])
        [(dir3, entidad)] = [v for k, v in MENORES.items() if prefijo.startswith(k)]
        return dir3, None, entidad
    if identificador and identificador in por_nif:
        dir3 = por_nif[identificador]
        if dir3.startswith("L04"):
            [(codigo, entidad)] = [v for v in MENORES.values() if v[0] == dir3]
            return codigo, None, entidad
        if not dir3.startswith("L0146") or dir3[3:8] not in mun:
            raise ValueError("Identificación provincial desconocida")
        ine = dir3[3:8]
        # El primer formato a veces corta el resto del topónimo en la siguiente línea.
        limpio = re.sub(r"^(?:AYUNTAMIENTO|AJUNTAMENT|AYUNTAMIENT) DE ", "", nombre)
        alternativo = _local(limpio, "46", claves)
        if alternativo and alternativo != ine:
            raise ValueError("El identificador contradice el nombre del ayuntamiento")
        return dir3, ine, mun[ine]
    if ine := _local(nombre, "46", claves):
        return None, ine, mun[ine]
    return None


def centimos(s):
    return int(100 * Decimal(s.replace(".", "").replace(",", ".")))


# Incidencias comprobadas en sus originales. Si el BOP sustituye el PDF, revisar la excepción.
ALBORAIA = "9c9e41f5b8a134fcab35239705bf60f6b16f22878dff8f263a290a2d406777e2"
DESPOBLAMIENTO = "1e314bb1c8612cbebd86782a6382201952309e2c48a307223bcd68d487194a3d"


def anexo(pags, mun, claves, por_nif, numero, huella):
    filas, totales = [], []
    for pagina, contenido in pags:
        for original in contenido.splitlines():
            ln = re.sub(r"(?<=\d) +(?=,\d{2})", "", original)
            ln = re.sub(r"(?i)total…+", "TOTAL ", ln)
            m = re.fullmatch(rf"\s*(.*?)\s+({IMPORTE}|\d{{4}}\.\d\d)\s*€?\s*", ln)
            if not m:
                continue
            nom, valor = m[1].strip(), m[2]
            if clave(nom) == "TOTAL" or not nom:
                totales.append(centimos(valor))
                continue
            nf = re.findall(r"\bP[\dO]{7}[A-Z]\b", nom)
            if len(nf) > 1:
                raise ValueError("Más de una entidad en la misma celda")
            titular = texto(re.sub(r"\bP[\dO]{7}[A-Z]\b", "", nom))
            if not titular or re.search(r"\d|^TOTAL ", titular, re.I):
                continue
            registro = identificar(titular, nf[0] if nf else None, mun, claves, por_nif)
            if not registro:
                continue  # Parte expositiva. El total y el número de entes se validan debajo.
            _, ine, nombre = registro
            if re.fullmatch(IMPORTE, valor):
                euros = centimos(valor)
            elif (numero, ine, valor) == ("2025/03941", "46013", "4609.68"):
                euros = (
                    None  # El punto no distingue miles ni separa tres cifras. Mostrar la grafía.
                )
            else:
                raise ValueError("Cifra distinta del formato del anexo")
            filas.append(
                {
                    "ine": ine,
                    "entidad": nombre,
                    "pagina": pagina,
                    "literal": valor,
                    "enlace": "NIF público" if nf and por_nif.get(nf[0]) else "Nombre y provincia",
                    "centimos": euros,
                }
            )
    if not filas or not totales:
        raise ValueError("Anexo sin filas o sin total")
    total = totales[-1]
    suma = sum(r["centimos"] or 0 for r in filas)
    falta = [r for r in filas if r["centimos"] is None]
    if falta:
        if len(falta) != 1 or total - suma != 46096800 or huella != ALBORAIA:
            raise ValueError("Se modificó el reparto con un importe de lectura ambigua")
    elif huella == DESPOBLAMIENTO:
        if len(filas) != 65 or total - suma != 300:
            raise ValueError("Revisar el anexo de despoblamiento de 2022")
    elif abs(total - suma) > max(
        1, round(len(filas) * (50 if any("," not in r["literal"] for r in filas) else 0.5))
    ):
        raise ValueError("El anexo no cuadra ni con el margen de redondeo por fila")
    return filas, total


def tipo(titulo):
    t = clave(titulo)
    if "DESPOBLA" in t:
        return "Despoblamiento"
    if "TURISTIC" in t:
        return "Turismo"
    if "LINIAESPECIFICA" in t:
        raise ValueError("Línea específica del fondo no reconocida")
    return "General"


def fondo(base, mun):
    claves = claves_desde_nombres(list(mun.items()))
    por_nif = {
        r["nif"]: r["dir3"]
        for r in dir3_eell(base / "dir3-eell.xlsx").to_dicts()
        if r["estado_dir3"] == "V" and r["dir3"].startswith(("L0146", "L0446"))
    }
    registros = json.loads((base / bop.INDICE).read_bytes())
    ediciones, detalle = {}, {}
    for numero, datos in sorted(registros.items(), key=lambda par: par[1]["fecha"]):
        pdf = base / bop.nombre(numero)
        dia, titulo = datos["fecha"], datos["titulo"]
        linea = tipo(titulo)
        t = clave(titulo)
        reemplaza = None
        acto = "Asignación"
        anio = int(dia[:4])
        pags = paginas(pdf)
        if "ADHESIO" in t:
            acto = "Adhesión"
        elif "CORRECCIO" in t:
            (reemplaza,) = re.findall(r"\b20\d\d/\d+\b", titulo)
            acto = "Corrección"
        elif "ORDENANTELPAGAMENT" in t:
            (ejercicio,) = set(
                re.findall(r"ejercicio (20\d\d)", texto(" ".join(v for _, v in pags)), re.I)
            )
            anio = int(ejercicio)
            acto = "Orden de pago"
        filas, total = (
            ([], None)
            if acto == "Adhesión"
            else anexo(pags, mun, claves, por_nif, numero, recibo(pdf)["sha256"])
        )
        cuenta = acto in {"Asignación", "Corrección"}
        if reemplaza:
            if (
                reemplaza not in ediciones
                or not ediciones[reemplaza]["vigente"]
                or ediciones[reemplaza]["linea"] != linea
            ):
                raise ValueError("Corrección provincial sin antecedente único")
            anterior = ediciones[reemplaza]
            anio = anterior["anio"]
            nombres = {r["entidad"] for r in filas}
            if not all(r["entidad"] in nombres for r in detalle[reemplaza]):
                raise ValueError("La corrección no contiene el anexo íntegro")
            anterior.update(vigente=False, sustituida=numero)
        ediciones[numero] = {
            "numero": numero,
            "anio": anio,
            "fecha": dia,
            "titulo": titulo,
            "linea": linea,
            "acto": acto,
            "vigente": cuenta,
            "corrige": reemplaza,
            "sustituida": None,
            "pdf": recibo(pdf)["url"],
            "total": total / 100 if total else None,
            "filas": len(filas),
            "no_legibles": sum(r["centimos"] is None for r in filas),
            "suma": sum(r["centimos"] or 0 for r in filas) / 100 if filas else None,
        }
        detalle[numero] = filas
    return enlazar(ediciones, detalle)


def enlazar(ediciones, detalle):
    """Una orden con los mismos perceptores e importes documenta una fase posterior."""
    firmas = defaultdict(list)
    for num, ficha in ediciones.items():
        if ficha["vigente"]:
            firma = tuple(sorted((r["entidad"], r["centimos"]) for r in detalle[num]))
            firmas[ficha["anio"], ficha["linea"], firma].append(num)
    filas = []
    for num, ficha in ediciones.items():
        firma = tuple(sorted((r["entidad"], r["centimos"]) for r in detalle[num]))
        relacionados = firmas[ficha["anio"], ficha["linea"], firma]
        if len(relacionados) > 1:
            raise ValueError("Anexo duplicado bajo varios anuncios")
        ficha["orden_de"] = (
            relacionados[0] if relacionados and ficha["acto"] == "Orden de pago" else None
        )
        for asignacion in detalle[num]:
            cantidad = asignacion["centimos"]
            filas.append(
                {
                    "anio": ficha["anio"],
                    "linea": ficha["linea"],
                    "numero": num,
                    "vigente": ficha["vigente"],
                    **{k: v for k, v in asignacion.items() if k != "centimos"},
                    "importe": cantidad / 100 if cantidad is not None else None,
                }
            )
    return {
        "bop_fondo": unico(pl.DataFrame(filas, infer_schema_length=None), "numero", "entidad"),
        "bop_anuncios": unico(
            pl.DataFrame(list(ediciones.values()), infer_schema_length=None), "numero"
        ),
    }
