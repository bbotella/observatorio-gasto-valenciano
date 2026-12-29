"""Agenda, viajes y obsequios de GVA Oberta. Lee exportaciones guardadas a mano.

El manifiesto local edicion.json indica fecha de consulta, legislatura, URL,
tema, fichero y recuento esperado de cada documento. Solo salen agregados.
"""

from __future__ import annotations

import csv
import datetime as dt
import hashlib
import json
import re
from collections import Counter
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

from analysis.portal.comun import tabla, texto
from ingest.http import ROOT

BRUTOS = ROOT / "data/raw/manual/gvaoberta/adac"
DESTINO = ROOT / "data/semillas/adac.json"
TIPOS = {
    "Transporte": "transporte",
    "Alojamiento": "alojamiento",
    "Manutención": "manutencion",
    "Otros": "otros",
}
CAMPOS = {
    "viajes": "fecha inicio,fecha fin,pais,provincia,municipio,objeto,cargo,"
    "titular,conselleria/entidad,viaje",
    "obsequios": "fecha,conselleria/entidad,cargo,titular,obsequio,recibido/entregado,entidad,acto",
    "agenda": "fecha inicio,fecha fin,conselleria/entidad,cargo,titular,acto,ubicacion,"
    "actividades,viajes,obsequios",
}


def centimos(valor):
    d = Decimal(str(valor).replace(",", "."))
    return int((d * 100).quantize(Decimal(1), rounding=ROUND_HALF_UP))


def organismo(valor):
    valor = texto(valor)
    if valor == "N/A":
        return None
    if not re.fullmatch(
        r"(?:CONSELLERIA|PRESIDENCIA|VICEPRESIDENCIA|Conselleria|Secretaría|Dirección|President|"
        r"Presidencia|Vicepresidencia) [A-Za-zÀ-ÿ ,·'’\-]+",
        valor,
    ):
        raise ValueError("Revisar el catálogo institucional en ADAC")
    return valor


def lineas(p: Path, tema: str):
    if p.suffix == ".csv":
        with p.open(encoding="utf-8-sig", newline="") as stream:
            lector = csv.reader(stream, strict=True)
            esperado = CAMPOS[tema].split(",")
            columna = esperado.index("conselleria/entidad")
            if next(lector) != esperado:
                raise ValueError("Han cambiado las columnas de la exportación de ADAC")
            for f in lector:
                if len(f) != len(esperado):
                    raise ValueError("Fila CSV desplazada")
                yield f, organismo(f[columna])
        return
    if tema == "agenda":
        from python_calamine import CalamineWorkbook

        with CalamineWorkbook.from_path(str(p)) as libro:
            hoja = libro.get_sheet_by_name("Exportar Hoja de Trabajo")
            filas = iter(hoja.iter_rows())
            cabecera = next(f for f in filas if any(f))
            campos = next(filas)
            if (
                "AGENDA" not in cabecera[0]
                or "FECHA INICIO" not in campos[0]
                or len(campos) != 16
                or campos[9] != "DESCRIPCIÓN"
            ):
                raise ValueError("Ha cambiado la hoja de agenda")
            for f in filas:
                # El histórico trae el cargo, sin una columna de departamento.
                yield f, None
        return
    viajes = tema == "viajes"
    if p.suffix not in (".xlsx", ".ods"):
        raise ValueError("Formato de ADAC desconocido")
    hojas = {
        (".ods", True): "Viatges",
        (".xlsx", True): "Viajes_CAS",
        (".ods", False): "Obsequios_CAS",
        (".xlsx", False): "Obsequios_CAS",
    }
    filas = tabla(p, hojas[p.suffix, viajes])
    indice, titulo = {
        (".ods", True): (8, "COSTE TOTAL"),
        (".xlsx", True): (11, "COSTE FINAL"),
        (".ods", False): (5, "DEPARTAMENTO"),
        (".xlsx", False): (6, "RECIBIDO POR EL CARGO / DONADO POR EL CARGO"),
    }[p.suffix, viajes]
    if not texto(filas[2][indice]).endswith(titulo):
        raise ValueError("Ha cambiado la hoja de ADAC")
    for f in filas[4 if viajes and p.suffix == ".xlsx" else 3 :]:
        if not any(f) or (str(f[0]).startswith(("Font:", "Fuente:")) and not any(f[1:])):
            continue
        yield f, None


def agrupar(p: Path, tema: str):
    """Una línea de la hoja de gastos no identifica por sí sola un viaje."""
    viajes = tema == "viajes"
    if tema not in CAMPOS:
        raise ValueError("Tema de ADAC desconocido")
    unidad = "Líneas de gasto" if viajes and p.suffix == ".xlsx" else "Registros"
    grupos = {}
    vistos = set()
    for f, entidad in lineas(p, tema):
        dia = (
            f[0]
            if isinstance(f[0], dt.date)
            else dt.datetime.strptime(f[0].split()[0], "%d/%m/%Y").date()
        )
        k = dia.year, entidad
        if k not in grupos:
            grupos[k] = {"desde": dia.isoformat(), "hasta": dia.isoformat(), "valores": Counter()}
        g = grupos[k]
        g["desde"] = min(g["desde"], dia.isoformat())
        g["hasta"] = max(g["hasta"], dia.isoformat())
        c = g["valores"]
        c["registros"] += 1
        c["repetidas"] += int(tuple(f) in vistos)
        vistos.add(tuple(f))
        if tema == "agenda":
            # La agenda cuenta declaraciones por fecha de inicio. Dos titulares
            # pueden declarar un mismo acto. No se estiman duración ni costes.
            if p.suffix == ".csv":
                for campo, marca in zip(("actividades", "viajes", "obsequios"), f[7:], strict=True):
                    if marca not in ("S", "N"):
                        raise ValueError("Marca de agenda desconocida")
                    c["marca_" + campo] += int(marca == "S")
            continue
        if not viajes:
            if p.suffix != ".ods":
                direccion = f[5 if p.suffix == ".csv" else 6]
                if direccion not in ("Recibido", "Donado", "R", "D"):
                    raise ValueError("Sentido de obsequio desconocido")
                c["recibidos"] += int(direccion in ("Recibido", "R"))
                c["entregados"] += int(direccion in ("Donado", "D"))
            continue
        if p.suffix == ".csv":
            # «viaje» es una marca S/N. La descarga carece de campos económicos.
            if f[-1] not in ("S", "N"):
                raise ValueError("Marca de viaje desconocida")
        elif p.suffix == ".ods":
            desglose = [centimos(v) for v in f[5:8]]
            importe = centimos(f[8])
            for tipo, monto in zip(
                ("alojamiento", "manutencion", "transporte"), desglose, strict=True
            ):
                c[tipo] += monto
            c["discordantes"] += int(sum(desglose) != importe)
            c["con_coste"] += 1
            c["coste"] += importe
        elif f[11] != "" or f[12] != "":
            importe = centimos(f[11])
            c[TIPOS[f[12]]] += importe
            c["con_coste"] += 1
            c["coste"] += importe
    for (anio, entidad), g in grupos.items():
        valores = g.pop("valores")
        yield {"anio": anio, "entidad": entidad, "unidad": unidad, **g, **valores}


def preparar(base=BRUTOS):
    d = json.loads((base / "edicion.json").read_bytes())
    for registro in d["archivos"]:
        ruta = base / registro.pop("archivo")
        datos = list(agrupar(ruta, registro["tema"]))
        if sum(v["registros"] for v in datos) != registro["registros"]:
            raise ValueError("La exportación de ADAC no cuadra con su índice")
        registro.update(sha256=hashlib.sha256(ruta.read_bytes()).hexdigest(), datos=datos)
    return d


if __name__ == "__main__":
    DESTINO.write_text(json.dumps(preparar(), indent=2, ensure_ascii=False) + "\n")
