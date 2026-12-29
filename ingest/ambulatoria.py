"""Cotejo local de la transcripción del anexo de asistencia sanitaria ambulatoria.

El PDF alterna texto con glifos dibujados. La firma de los trazos es propia de
esta maquetación. Ante otro diseño se revisa el mapa antes de aceptar la edición.
Los centros y vínculos con el registro se revisan visualmente por separado.
"""

from __future__ import annotations

import hashlib
import json
import re

import pdfplumber

from ingest.convenios import DESTINO, ORIGEN

EDICIONES = DESTINO / "sanidad"
# Número de puntos de cada glifo en la columna de orden.
ORDEN = {n: str(i) for i, n in enumerate((18, 41, 54, 75, 37, 52, 46, 28, 34, 42))}
# (puntos, segmentos rectilíneos) en la columna de importe, sin separadores.
CANTIDAD = {
    (14, 1): "0",
    (10, 5): "1",
    (23, 4): "2",
    (32, 3): "3",
    (12, 11): "4",
    (24, 7): "5",
    (21, 1): "6",
    (12, 5): "7",
    (18, 0): "8",
    (24, 1): "9",
    (33, 15): "€",
}


def filas(pagina):
    palabras = pagina.extract_words()
    bordes = [x for x in pagina.rects if x["x0"] > 510 and x["height"] >= 10]
    curvas = sorted(
        (x for x in pagina.curves if x["height"] > 6.3 and (x["x0"] < 85 or x["x0"] > 449)),
        key=lambda x: x["x0"],
    )
    for palabra in palabras:
        if not re.fullmatch(r"P[0-9]{7}[A-Z]", palabra["text"]):
            continue
        medio = (palabra["top"] + palabra["bottom"]) / 2
        (borde,) = [x for x in bordes if x["top"] < medio < x["bottom"]]
        arriba, abajo = borde["top"], borde["bottom"]
        linea = [x for x in curvas if arriba < x["top"] and x["bottom"] < abajo]
        izq = "".join(ORDEN[len(x["pts"])] for x in linea if x["x0"] < 85)
        der = "".join(
            CANTIDAD[len(x["pts"]), sum(p[0] == "l" for p in x["path"])]
            for x in linea
            if x["x0"] > 449
        )
        if not re.fullmatch(r"\d+00€", der):
            raise ValueError("No se reconoce la columna de importes del anexo de Sanidad")
        nombre = " ".join(
            p["text"]
            for p in palabras
            if 82 <= p["x0"] < 202 and arriba < (p["top"] + p["bottom"]) / 2 < abajo
        )
        yield {
            "fila": int(izq),
            "pagina": pagina.page_number,
            "nif_pdf": palabra["text"],
            "ayuntamiento": nombre,
            "centimos": int(der[:-1]),
        }


def comprobar(d):
    filas_pdf = d["filas"]
    if (
        d["inicio"] > d["fin"]
        or len(filas_pdf) != d["numero_filas"]
        or not filas_pdf
        or sum(r["centimos"] for r in filas_pdf) != d["total_centimos"]
        or [r["fila"] for r in filas_pdf] != list(range(1, len(filas_pdf) + 1))
        or any(
            not r["centros"]
            or not r["ayuntamiento"]
            or r["centimos"] <= 0
            or not re.fullmatch(r"P\d{7}[A-Z]", r["nif_pdf"])
            for r in filas_pdf
        )
    ):
        raise ValueError("El anexo de Sanidad no supera el control de filas e importes")
    ids = [r["id"] for r in filas_pdf + d["adicionales"] if r.get("id")]
    if len(set(ids)) != len(ids) or d["ficha"] not in ids:
        raise ValueError("Se repite o falta una ficha de Sanidad")


def comprobar_pdf(d, ruta):
    comprobar(d)
    if hashlib.sha256(ruta.read_bytes()).hexdigest() != d["sha256"]:
        raise ValueError("El documento de Sanidad ha cambiado")
    with pdfplumber.open(ruta) as doc:
        paginas = doc.pages[d["filas"][0]["pagina"] - 1 : d["filas"][-1]["pagina"]]
        extraidas = [r for p in paginas for r in filas(p)]
    for leida, revisada in zip(extraidas, d["filas"], strict=True):
        if any(v != revisada[k] for k, v in leida.items()):
            raise ValueError(f"No se reproduce la fila {revisada['fila']} del anexo")


if __name__ == "__main__":
    for archivo in sorted(EDICIONES.glob("*.json")):
        d = json.loads(archivo.read_bytes())
        ruta = ORIGEN / f"ficha-{d['ficha']}" / d["url"].rsplit("/", 1)[1]
        comprobar_pdf(d, ruta)
        print(archivo.stem, d["numero_filas"], "filas verificadas", d["total_centimos"], "céntimos")
