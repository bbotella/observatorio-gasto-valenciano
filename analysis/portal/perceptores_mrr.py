"""Perceptores finales del MRR en España. Listas nacionales acumuladas, sin sumar cortes."""

from __future__ import annotations

import datetime as dt
import re
from decimal import ROUND_HALF_UP, Decimal

import polars as pl
from python_calamine import CalamineWorkbook

from analysis.portal.identidad import PATRON_PJ
from ingest.publicos import recibo
from ingest.sindicatura_control import texto_paginas

# Figuran con identificadores internacionales, que no se cotejan con NIF.
INSTITUCIONES = {
    "BANCO EUROPEO DE INVERSIONES",
    "FONDO EUROPEO DE INVERSIONES",
    "THE EUROPEAN HIGH PERFORMANCE COMPUTING JOINT UNDERTAKING",
}


def texto(v):
    return " ".join(str(v or "").split())


def clave(v):
    return re.sub("[^A-Z0-9]", "", texto(v).upper())


def centimos(v):
    if not isinstance(v, (int, float)) or not 0 <= v < float("inf"):
        raise ValueError("Cuantía MRR ausente o inválida")
    return int((Decimal(str(v)) * 100).quantize(1, rounding=ROUND_HALF_UP))


def leer(hojas, periodo, url):
    """Reconstruir las celdas combinadas y contrastar el desglose con los totales."""
    bloques = []
    posiciones = []
    for hoja, contenido in hojas.items():
        for i, fila in enumerate(contenido[:8]):
            c = [texto(x).upper() for x in fila]
            if "NIF" in c and ("COMPONENTE" in c or "MEDIDA" in c):
                bloques.append((hoja, contenido, i, c.index("NIF")))
            if c[:2] == ["POSICIÓN", "FINAL RECIPIENT"]:
                posiciones.append(contenido[i + 1 :])
    if len(bloques) != 1 or len(posiciones) > 1:
        raise ValueError("Desglose MRR ausente o ambiguo")
    hoja, filas, inicio, col = bloques[0]
    cabecera = filas[inicio][col : col + 5]
    if len(cabecera) != 5 or texto(cabecera[2]).upper() not in ("COMPONENTE", "MEDIDA"):
        raise ValueError("Columnas MRR no reconocidas")
    sin_iva = "SIN IVA" in texto(cabecera[-1]).upper() or any(
        "SIN IVA" in texto(x).upper() for f in hojas.values() for x in f[0]
    )
    detalle, entidades, totales = [], {}, {}
    claves = set()
    cierre = None
    actual = None
    for numero, fila in enumerate(filas[inicio + 1 :], inicio + 2):
        entrada = fila[col : col + 5]
        if all(not texto(x) for x in entrada) and all(x != 0 for x in entrada):
            continue
        if len(entrada) != 5 or cierre is not None:
            raise ValueError("Contenido inesperado tras el cierre de la tabla MRR")
        identificador, nombre, cod, descripcion, euros = entrada
        codigo = texto(cod).upper()
        importe = centimos(euros)
        if not codigo and clave(identificador) in ("", "TOTAL", "TOTALGENERAL"):
            if texto(nombre) or texto(descripcion):
                raise ValueError("Fila MRR sin componente")
            cierre = importe
            continue
        if not re.fullmatch(r"C\d{2}(?:\.[IR]\d{2})?", codigo) or not texto(descripcion):
            raise ValueError("Componente o medida MRR no reconocido")
        if texto(identificador):
            actual = clave(identificador)
            if not actual or not texto(nombre) or actual in entidades:
                raise ValueError("Identificador de perceptor duplicado o incompleto")
            nif = actual if re.fullmatch(PATRON_PJ, actual) else None
            if nif and nif[1:] in {"00000000", "99999999"}:
                nif = None
            publicable = bool(nif) or texto(nombre).upper() in INSTITUCIONES
            entidades[actual] = {
                "periodo": periodo,
                "puesto": len(entidades) + 1,
                "nif": nif,
                "nombre": texto(nombre) if publicable else "Identidad no publicada",
                "fila": numero,
                "hoja": hoja,
                "url": url,
                "sin_iva": sin_iva,
                "ranking_explicito": bool(posiciones),
            }
            totales[actual] = 0
        elif actual is None or texto(nombre):
            raise ValueError("Componente sin perceptor inequívoco")
        if (actual, codigo) in claves:
            raise ValueError("Componente o medida duplicado")
        claves.add((actual, codigo))
        totales[actual] += importe
        detalle.append(
            {
                "periodo": periodo,
                "puesto": entidades[actual]["puesto"],
                "componente": codigo[:3],
                "codigo": codigo,
                "detalle": texto(descripcion),
                "fila": numero,
                "importe": importe / 100,
            }
        )
    if len(entidades) != 100 or any(n <= 0 for n in totales.values()):
        raise ValueError("Se esperaban los 100 perceptores MRR con cuantía positiva")
    if list(totales.values()) != sorted(totales.values(), reverse=True):
        raise ValueError("Los perceptores MRR no están en orden de importe")
    if cierre is not None and cierre != sum(totales.values()):
        raise ValueError("El desglose MRR no cuadra con el cierre del fichero")
    if posiciones:
        if len(posiciones[0]) != len(entidades):
            raise ValueError("No hay 100 posiciones MRR")
        for (k, entidad), fila in zip(entidades.items(), posiciones[0], strict=True):
            if (
                fila[0] != entidad["puesto"]
                or clave(fila[1]) != k
                or centimos(fila[3]) != totales[k]
            ):
                raise ValueError("El desglose MRR no cuadra con la clasificación por perceptor")
    return [v | {"importe": totales[k] / 100} for k, v in entidades.items()], detalle


def contrastar(paginas, entidades, detalle):
    """Cotejar en orden NIF, componentes, importes y total, incluidas las páginas."""
    identificados = re.findall(r"\b[ABCDEFGHJNPQRSUVW]\d{7}[0-9A-J]\b", "\n".join(paginas))
    if identificados != [e["nif"] for e in entidades if e["nif"]]:
        raise ValueError("El PDF y el Excel MRR no tienen la misma secuencia de NIF")
    codigos = []
    importes = []
    for pagina, texto_pdf in enumerate(paginas, 1):
        for linea in texto_pdf.splitlines():
            if codigo := re.search(r"\bC\d\d(?:\.[IR]\d{2})?\b", linea):
                codigos.append((pagina, codigo[0]))
            if cifra := re.search(r"([\d.]+,\d\d)\s*€?\s*$", linea):
                importes.append((pagina, int(cifra[1].replace(".", "").replace(",", ""))))
    if (
        len(codigos) != len(detalle)
        or len(importes) != len(detalle) + 1
        or importes[-1][1] != sum(centimos(d["importe"]) for d in detalle)
    ):
        raise ValueError("El número de filas o el total del PDF MRR difiere del Excel")
    for d, (pagina, codigo), (otra, euros) in zip(detalle, codigos, importes[:-1], strict=True):
        if pagina != otra or codigo != d["codigo"] or euros != centimos(d["importe"]):
            raise ValueError("Una línea de perceptores MRR no cuadra con el PDF")
        d["pagina"] = pagina


def perceptores(rutas):
    listado, desgloses = [], []
    informes = {p.stem: p for p in rutas if p.suffix == ".pdf"}
    for ruta in sorted(p for p in rutas if p.suffix != ".pdf"):
        periodo = dt.date.fromisoformat(ruta.stem.removeprefix("mrr-100-")).isoformat()
        with CalamineWorkbook.from_path(str(ruta)) as libro:
            hojas = {
                nombre: libro.get_sheet_by_name(nombre).to_python(skip_empty_area=False)
                for nombre in libro.sheet_names
            }
        perceptores, detalle = leer(hojas, periodo, recibo(ruta)["url"])
        pdf = informes.pop(ruta.stem, None)
        if pdf:
            contrastar(texto_paginas(pdf), perceptores, detalle)
        elif not all(p["ranking_explicito"] for p in perceptores):
            raise ValueError("Desglose MRR sin PDF ni clasificación de contraste")
        for p in perceptores:
            p["pdf"] = recibo(pdf)["url"] if pdf else None
        for d in detalle:
            d.setdefault("pagina", None)
        listado.extend(perceptores)
        desgloses.extend(detalle)
    if informes or not listado:
        raise ValueError("Falta el libro de perceptores MRR")
    tabla = pl.DataFrame(listado, schema_overrides={"nif": pl.String, "pdf": pl.String})
    if tabla.select("periodo", "puesto").is_duplicated().any():
        raise ValueError("Corte MRR repetido")
    return {
        "perceptores_mrr": tabla,
        "perceptores_detalle": pl.DataFrame(desgloses, schema_overrides={"pagina": pl.Int32}),
    }
