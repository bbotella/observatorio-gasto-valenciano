"""Publicidad provincial. Detalle por soporte y contraste con el resumen de cada edición."""

from __future__ import annotations

import re
from collections import defaultdict
from decimal import Decimal

from analysis.portal.comun import clave, marco, tabla, texto, unico
from analysis.publicidad_institucional import cabecera
from ingest.publicos import recibo

SOPORTES = {
    "ON LINE": ("ON LINE", "MEDIOS DIGITALES", "DIGITALES", "MEDIOS ON LINE"),
    "RADIO": ("RADIO", "RADIOS"),
    "TELEVISIÓN": ("TELEVISIÓN",),
    "REDES SOCIALES": ("REDES SOCIALES",),
    "PRENSA": ("PRENSA", "PRENSA ESCRITA"),
    "EXTERIOR": ("EXTERIOR", "PUBLICIDAD EXTERIOR"),
    "REVISTAS": ("REVISTAS",),
    "CREATIVIDADES": ("CREATIVIDADES",),
    "CARTELERÍA AUTOBUSES": ("CARTELERÍA AUTOBUSES", "COLOCACION EXTERIOR AUTOBUSES"),
    "LONAS": ("LONAS, ROLLERS, BANDEROLAS", "LONAS, BANDEROLAS", "LONAS/ROLLERS"),
    "VALLAS": ("COLOCACION EXTERIOR VALLAS", "COLOCAION EXTERIOR VALLAS"),
}
EQUIVALENTES = {clave(s): k for k, valores in SOPORTES.items() for s in valores}


def _soporte(s):
    k = clave(s.split("(")[0]).removeprefix("PRODUCCION")
    if k not in EQUIVALENTES:
        raise ValueError(f"Soporte no clasificado en publicidad: {s}")
    return EQUIVALENTES[k]


def _periodo(t):
    for fila in t[:6]:
        if m := re.search(r"DICIEMBRE (20\d\d) A NOVIEMBRE (20\d\d)", texto(fila[0]).upper()):
            return f"{m[1]}–{m[2]}"
    raise ValueError("Periodo de campañas no reconocido")


def desglosar(t, periodo, url):
    area = campana = soporte = None
    suma, control = Decimal(0), None
    for i, fila in enumerate(t, 1):
        a, c, s, medio, coste = fila[:5]
        if clave(a) == "TOTALGENERAL":
            control = Decimal(str(coste))
            break
        if a and not str(a).startswith("Total"):
            area = texto(a)
            campana = soporte = None
        if c and not str(c).startswith("Total"):
            campana, soporte = texto(c), None
        if s and not str(s).startswith("Total"):
            soporte = texto(s)
        if not medio or not isinstance(coste, (float, int)):
            continue
        if not all((area, campana, soporte)):
            raise ValueError("Inserción sin encabezado")
        cantidad = Decimal(str(coste))
        suma += cantidad
        medio = texto(medio)
        titulo, grupo, _ = cabecera(medio)
        yield (periodo, area, campana, _soporte(soporte), medio, titulo, grupo, coste, i, url)
    if control is None or round(suma, 2) != round(control, 2):
        raise ValueError(f"El total de {periodo} no coincide con sus inserciones")


def resumen(t):
    cab = next(r for r in t if clave(r[0]) == "CAMPANA")
    total = next(r for r in t if clave(r[0]) in ("TOTAL", "TOTALES", "TOTALGENERAL"))
    nota = next((str(r[0]) for r in t if "comisión" in str(r[0]).lower() and "%" in r[0]), "")
    pct = re.search(r"(\d+(?:[,.]\d+)?)\s*%\s*de comisión", nota, re.I)
    con_comision = {_soporte(s.lstrip("-")) for s in nota.splitlines() if s.strip().startswith("-")}
    if nota and not (pct and con_comision):
        raise ValueError("Ha cambiado la nota sobre la comisión de publicidad")
    resultado = {}
    for etiqueta, valor in zip(cab[2:-1], total[2:-1], strict=True):
        soporte = _soporte(etiqueta)
        porcentaje = None
        if pct:
            porcentaje = float(pct[1].replace(",", ".")) if soporte in con_comision else 0
        resultado[soporte] = (float(valor or 0), porcentaje)
    return resultado


def campanas(paths):
    detalle, fichas, datos = [], {}, []
    totales = defaultdict(lambda: Decimal(0))
    for p in paths:
        t = tabla(p)
        periodo = _periodo(t)
        url = recibo(p)["url"]
        if any("MEDIO" in f for f in t[:6]):
            for fila in desglosar(t, periodo, url):
                detalle.append(fila)
                totales[periodo, fila[3]] += Decimal(str(fila[7]))
        else:
            for soporte, (importe, pct) in resumen(t).items():
                fichas[periodo, soporte] = (importe, pct, url)
    for k in sorted(fichas.keys() | totales.keys()):
        bruto, pct, url = fichas.get(k, (None, None, None))
        neto = bruto / (1 + pct / 100) if pct is not None else None
        suma = float(totales.get(k, 0))
        diferencia = round(suma - neto, 2) if neto is not None else None
        datos.append((*k, suma, bruto, pct, neto, diferencia, url))
    return {
        "campanas_alicante": unico(
            marco(
                detalle,
                "periodo",
                "area",
                "campana",
                "soporte",
                "medio",
                "cabecera",
                "grupo",
                "coste",
                "fila",
                "url",
            ),
            "periodo",
            "fila",
        ),
        "campanas_contraste": marco(
            datos,
            "periodo",
            "soporte",
            "detalle",
            "resumen",
            "comision",
            "ajustado",
            "diferencia",
            "url",
        ),
    }
