"""Inversiones provinciales y reconstrucción. Cada magnitud conserva su perímetro."""

from __future__ import annotations

import datetime as dt
import json
import re
from decimal import Decimal

import pdfplumber
from lxml import html

from analysis.portal.comun import clave, marco, texto, unico
from analysis.portal.finanzas import TOPONIMOS
from ingest.publicos import recibo
from ingest.sindicatura_control import claves_desde_nombres, mapear_ine, texto_paginas

VARIANTES = TOPONIMOS | {
    "BENASAL": "Benassal",
    "VILAREAL": "Vila-real",
    "VISTABELLADELMAESTRAZGO": "Vistabella del Maestrat",
}


def _local(nombre, provincia, claves):
    return mapear_ine(VARIANTES.get(clave(nombre), nombre), provincia, "ayuntamiento", claves)


def _decimal(s):
    return Decimal(re.sub(r"[€\s.]", "", s or "0").replace(",", "."))


def obras_dana(path, municipios):
    claves = claves_desde_nombres(list(municipios.items()))
    doc = html.fromstring(path.read_bytes(), parser=html.HTMLParser(encoding="UTF-8"))
    filas = []
    for tr in doc.xpath("//tr"):
        celdas = [texto(td.text_content()) for td in tr.xpath("./td")]
        if len(celdas) < 3 or not celdas[0].startswith("Valencia/"):
            continue
        if not celdas[1].startswith("Ayuntamiento de "):
            continue
        nombre = celdas[1].removeprefix("Ayuntamiento de ").strip(".")
        ine = _local(nombre, "46", claves)
        if not ine:
            raise ValueError(f"Obra DANA sin municipio: {nombre}")
        filas.append((ine, float(_decimal(celdas[2]))))
    if len(filas) != 74 or round(sum(v for _, v in filas), 2) != 1666479244.82:
        raise ValueError("No coincide el anexo original de la Orden TMD/101/2025")
    return unico(marco(filas, "ine", "concesion"), "ine")


def pla_obert(path, municipios):
    claves = claves_desde_nombres(list(municipios.items()))
    filas = []
    for r in json.loads(path.read_bytes())["data"]:
        exp = r["Núm. expediente"]
        if not exp:
            continue  # cabeceras sin actuación individual
        nombre = r["Razón social interesado"]
        ine = _local(nombre, "46", claves)
        tipo = (
            "Ayuntamiento"
            if ine
            else "Mancomunidad"
            if nombre.startswith("MANCOM")
            else "Entidad local menor"
        )
        filas.append(
            (
                ine,
                municipios.get(ine, nombre),
                tipo,
                exp,
                texto(r["Objeto valenciano"]),
                float(r["Importe a contabilizar"]),
                float(r["Importe adjudicado"]),
                float(r["Porcentaje de financiación"]),
                r["Tipo desestimación justificación"] or None,
            )
        )
    return unico(
        marco(
            filas,
            "ine",
            "entidad",
            "tipo",
            "expediente",
            "proyecto",
            "contabilizar",
            "adjudicado",
            "financiacion",
            "desestimacion",
        ),
        "expediente",
    )


def impulsa(paths, municipios):
    claves = claves_desde_nombres(list(municipios.items()))
    filas = []
    dinero = r"[\d.]+,\d\d"
    for path in paths:
        periodo = path.stem.removeprefix("impulsa-")
        paginas = texto_paginas(path)
        leer = False
        subtotal = Decimal(0)
        verificado = False
        for num, pagina in enumerate(paginas, 1):
            if f"TOTAL {periodo}" in pagina:
                leer = True
            if not leer:
                continue
            anterior = ""
            for linea in pagina.splitlines():
                if linea.startswith("TOTAL AYUNTAMIENTOS"):
                    total = _decimal(re.search(dinero, linea)[0])
                    if total != subtotal:
                        raise ValueError("No cuadra el total de Impulsa " + periodo)
                    verificado = True
                    break
                m = re.fullmatch(rf"(.*?)({dinero})(?:\s+{dinero})*", linea.strip())
                if m:
                    nombre = m[1].strip() or anterior.strip("/")
                    ine = _local(nombre, "12", claves)
                    if not ine:
                        raise ValueError(f"Revisar el municipio de Impulsa: {nombre}")
                    euros = _decimal(m[2])
                    subtotal += euros
                    filas.append((ine, periodo, float(euros), num, recibo(path)["url"]))
                anterior = linea.strip()
            if verificado:
                break
        if not verificado:
            raise ValueError("Falta el subtotal municipal de Impulsa")
    return unico(marco(filas, "ine", "periodo", "maximo", "pagina", "url"), "periodo", "ine")


def _tablas(path, paginas):
    with pdfplumber.open(path, pages=paginas) as pdf:
        for p in pdf.pages:
            for t in p.extract_tables():
                if len(t[0]) >= 7:
                    yield p.page_number, t


def _ficha(path):
    pags = texto_paginas(path)
    periodo = re.search(r"20\d\d-20\d\d", pags[0])[0]
    fecha = dt.datetime.strptime(re.search(r"\d\d?/\d\d?/\d{4}", pags[0])[0], "%d/%m/%Y")
    return periodo, fecha.date().isoformat(), pags, recibo(path)["url"], path


def _municipio_obra(nombre, claves):
    nombre = texto(nombre)
    ine = _local(nombre, "03", claves)
    if not ine and "ELM" not in clave(nombre):
        raise ValueError(f"Obra sin correspondencia: {nombre}")
    return nombre, ine


def planifica(paths, municipios):
    claves = claves_desde_nombres(list(municipios.items()))
    documentos = sorted(_ficha(p) for p in paths)
    obras, reajustes = [], []
    bases = set()
    for periodo, fecha, pags, url, path in documentos:
        indices = [i + 1 for i, t in enumerate(pags) if "DENOMINACION INVERSION" in t]
        if not indices:
            continue
        bases.add(periodo)
        total = [Decimal(0)] * 3
        control = None
        for num, t in _tablas(path, indices):
            for r in t:
                if str(r[0]).strip().isdigit():
                    nombre, ine = _municipio_obra(r[1], claves)
                    cifras = [_decimal(x) for x in r[9:12]]
                    if abs(cifras[0] - cifras[1] - cifras[2]) > Decimal("0.01"):
                        raise ValueError(f"Descuadre en obra {r[0]}")
                    total = [a + b for a, b in zip(total, cifras, strict=True)]
                    obras.append(
                        (
                            periodo,
                            ine,
                            municipios.get(ine, nombre),
                            int(r[0]),
                            texto(r[2]),
                            *map(float, cifras),
                            texto(r[13]),
                            fecha,
                            num,
                            url,
                        )
                    )
                elif "OBRAS" in str(r[0]):
                    control = (int(r[0].split()[0]), [_decimal(x) for x in r[9:12]])
        if control != (sum(r[0] == periodo for r in obras), total):
            raise ValueError(f"No cuadra el cuadro financiero de Planifica {periodo}")
    for periodo, fecha, pags, url, path in documentos:
        # Solo reajustes de los planes para los que se ha identificado el anexo completo.
        if periodo not in bases or any("DENOMINACION INVERSION" in t for t in pags):
            continue
        match = re.search(r"anualidades de (\d+) obras", texto(pags[0]))
        if not match:
            continue
        indices = [i + 1 for i, t in enumerate(pags) if "MUNICIPIO" in t]
        n = 0
        for num, t in _tablas(path, indices):
            for r in t:
                if not str(r[0]).strip().isdigit():
                    continue
                nombre, ine = _municipio_obra(r[1], claves)
                n += 1
                for i, col in enumerate(t[0]):
                    if not (anio := re.search(r"DIPU?\s*(20\d\d)", str(col))):
                        continue
                    if r[i] or r[i + 1]:
                        reajustes.append(
                            (
                                periodo,
                                ine,
                                municipios.get(ine, nombre),
                                int(r[0]),
                                fecha,
                                int(anio[1]),
                                float(_decimal(r[i])),
                                float(_decimal(r[i + 1])),
                                num,
                                url,
                            )
                        )
        if n != int(match[1]):
            raise ValueError(f"Faltan obras en el reajuste de {fecha}")
    base = marco(
        obras,
        "periodo",
        "ine",
        "entidad",
        "obra",
        "proyecto",
        "total",
        "diputacion",
        "otros",
        "ejecucion",
        "fecha",
        "pagina",
        "url",
    )
    cambios = marco(
        reajustes,
        "periodo",
        "ine",
        "entidad",
        "obra",
        "fecha",
        "anio",
        "diputacion",
        "otros",
        "pagina",
        "url",
    )
    return {
        "planifica": unico(base, "periodo", "obra"),
        "planifica_reajustes": unico(cambios, "periodo", "obra", "fecha", "anio"),
    }


def infodana(paths, municipios):
    """Corte de la capa municipal. El resumen de la portada deja n7 sin rótulo.

    Se conserva la precisión original en las partidas. Los totales se cotejan
    antes del redondeo, incluyendo el desglose de cada bloque con subpartidas.
    """
    from zoneinfo import ZoneInfo

    datos = {p.stem: json.loads(p.read_bytes()) for p in paths}
    capa = datos["infodana-municipios"]
    if (
        capa.get("exceededTransferLimit")
        or len(capa["features"]) != datos["infodana-total"]["count"]
    ):
        raise ValueError("InfoDANA ha devuelto un corte parcial")
    partidas = ["n" + str(k) for k in range(1, 8)]
    filas = []
    fechas = set()
    for f in capa["features"]:
        r = f["attributes"]
        if abs(sum(r[k] for k in partidas) - r["inversion"]) > 0.005:
            raise ValueError("No cuadra el total por municipio de InfoDANA")
        for bloque in partidas:
            sub = [
                v for k, v in r.items() if k.startswith(bloque) and k != bloque and k[1:].isdigit()
            ]
            if sub and abs(sum(sub) - r[bloque]) > 0.005:
                raise ValueError("No cuadran los desgloses de InfoDANA")
        codigo = str(r["ine_txt"]).zfill(5)
        if codigo == "46000" and "DIPUTACION" in clave(r["municipio"]):
            codigo = "DIP46"
        elif codigo not in municipios:
            if r.get("pro") in (3, 12, 46):
                raise ValueError("Entidad valenciana sin identificar en InfoDANA")
            continue
        corte = dt.datetime.fromtimestamp(r["fecha"] / 1000, ZoneInfo("Europe/Madrid")).date()
        fechas.add(corte)
        filas.append(
            (codigo, corte.isoformat(), float(r["inversion"]), *(float(r[k]) for k in partidas))
        )
    if len(fechas) != 1:
        raise ValueError("InfoDANA mezcla cortes distintos")
    return unico(marco(filas, "adm", "corte", "inversion", *partidas), "adm")
