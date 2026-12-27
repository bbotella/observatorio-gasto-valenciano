"""Obras del acuerdo de 5 de noviembre. La diputación recibe la subvención."""

from __future__ import annotations

import re
from collections import defaultdict
from decimal import Decimal

import polars as pl
from lxml import html

from analysis.portal.comun import texto, unico
from analysis.portal.planes import _decimal, _local
from ingest import dana_estado as age
from ingest.sindicatura_control import texto_paginas

PROVINCIAS = {"Alicante": "03", "Castellón": "12", "Valencia": "46"}
OBSERVACIONES = {
    1: "Se descontaron gastos no financiables",
    2: "Se corrigió el presupuesto",
    3: "Se modificó el presupuesto durante la subsanación",
    4: "Se aplicó el límite de financiación",
}
MOTIVOS = {
    1: "Actuación o gasto no subvencionable",
    2: "Proyecto descartado en la comprobación",
    3: "Solicitud duplicada",
    4: "Cuantía fuera del límite",
    5: "Fecha o episodio fuera del ámbito",
    6: "Falta documentación",
    7: "Actividad fuera de las competencias cubiertas",
    8: "Desistimiento",
    9: "No es titular del bien",
    10: "Gestión indirecta sin obligación acreditada de asumir la obra",
}


def _documento(rutas, n):
    return html.fromstring(
        rutas[f"dana-boe-{age.OTRAS[n]}.html"].read_bytes(),
        parser=html.HTMLParser(encoding="UTF-8"),
    )


def fecha_orden(rutas):
    doc = _documento(rutas, "871626")
    valores = set(doc.xpath('//meta[contains(@property,"#date_document")]/@content'))
    if len(valores) != 1 or "TES/1302/2025" not in doc.xpath("//title")[0].text_content():
        raise ValueError("Fecha de la orden de ocupación ambigua")
    return valores.pop()


def _sin_espacios(s):
    return re.sub(r"\s", "", s).casefold()


def _paginas(pdf):
    paginas = defaultdict(list)
    for i, t in enumerate(texto_paginas(pdf), 1):
        for linea in t.splitlines():
            if m := re.match(r"^\s*(\d+)\s+(?:Ayuntamiento|Diputación)", linea):
                paginas[m[1]].append((i, _sin_espacios(linea)))
    return paginas


def _filas(tabla):
    activa = False
    provincia = None
    for tr in tabla.xpath(".//tr"):
        r = [texto(c.text_content()) for c in tr.xpath("./td|./th")]
        if r == ["Comunitat Valenciana"]:
            activa = True
        elif activa and len(r) == 1:
            if not r[0].startswith("Diputación Provincial de "):
                break
            provincia = PROVINCIAS[r[0].removeprefix("Diputación Provincial de ")]
        elif activa and provincia and r and r[0].isdigit():
            yield provincia, r


def desglosar(rutas, claves, nombres):
    correccion = _documento(rutas, "correccion")
    texto_corregido = " ".join(t.text_content() for t in correccion.xpath("//table"))
    if "Granada" not in texto_corregido or any(p in texto_corregido for p in PROVINCIAS):
        raise ValueError("Revisar el ámbito de la corrección de la asignación provincial")
    asignados, desestimados, inadmitidos = _documento(rutas, "816415").xpath("//table")
    if any(p in inadmitidos.text_content() for p in PROVINCIAS):
        raise ValueError("Aparecen solicitudes valencianas en el anexo III")
    paginas = _paginas(rutas["dana-boe-2025-21715.pdf"])
    sumas = defaultdict(Decimal)
    presupuestos = defaultdict(Decimal)
    filas = []
    for tabla, asignado in ((asignados, True), (desestimados, False)):
        for prov, r in _filas(tabla):
            num, entidad = r[:2]
            if len(r) != (5 if asignado else 3):
                raise ValueError("Columnas desconocidas en el proyecto")
            [(pagina, linea)] = paginas[num]
            if _sin_espacios("".join(r)) != linea:
                raise ValueError("Distinto proyecto en el HTML y en el PDF del BOE")
            adm = "DIP" + prov
            ejecuta = adm
            if entidad != "Diputación Provincial de Castellón." or adm != "DIP12":
                ejecuta = _local(entidad.removeprefix("Ayuntamiento de ").rstrip("."), prov, claves)
                if not ejecuta:
                    raise ValueError("Entidad ejecutora no identificada")
            if asignado:
                presupuesto, aporte = _decimal(r[2]), _decimal(r[3])
                if not 0 < aporte * 2 <= presupuesto:
                    raise ValueError("El importe asignado supera el límite del proyecto")
                sumas[adm] += aporte
                presupuestos[adm] += presupuesto
            codigos = re.findall(r"\d+", r[-1])
            etiquetas = OBSERVACIONES if asignado else MOTIVOS
            filas.append(
                {
                    "bdns": "816415",
                    "proyecto": int(num),
                    "adm": adm,
                    "diputacion": nombres[adm],
                    "entidad": nombres[ejecuta],
                    "ine": ejecuta if ejecuta != adm else None,
                    "estado": "Financiado" if asignado else "Desestimado",
                    "presupuesto": float(presupuesto) if asignado else None,
                    "asignado": float(aporte) if asignado else None,
                    "codigos": r[-1] or None,
                    "observacion": ". ".join(etiquetas[int(c)] for c in codigos) or None,
                    "pagina": pagina,
                    "url": age.PROYECTOS,
                }
            )
    if sumas != {
        "DIP12": Decimal("2653344.18"),
        "DIP46": Decimal("3003576.99"),
    } or presupuestos != {"DIP12": Decimal("5418323.17"), "DIP46": Decimal("6379657.08")}:
        raise ValueError("No cuadran los importes provinciales")
    proyectos = unico(pl.DataFrame(filas, infer_schema_length=None), "proyecto")
    if proyectos.height != 91 or proyectos["asignado"].count() != 76:
        raise ValueError("Han cambiado los anexos provinciales")
    return proyectos, sumas
