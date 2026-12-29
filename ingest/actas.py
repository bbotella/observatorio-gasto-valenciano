"""Volver a cotejar las cifras municipales con los doce originales locales.

Para el BOE escaneado se exige la huella de la versión revisada visualmente.
Los PDF y sus textos con nombres propios quedan fuera del repositorio.
"""

from __future__ import annotations

import hashlib
import json
import re
import subprocess
from collections import defaultdict

from ingest import electoral
from ingest.http import RAW_DIR, ROOT

CARPETA = RAW_DIR / "manual/electoral"
SEMILLAS = ROOT / "data/semillas/electoral"
CAMPOS = ("censo", "votantes", "blancos", "validos", "nulos")


def padron(ruta):
    cifras = {}
    for serie in json.loads(ruta.read_bytes()):
        meta = {m["T3_Variable"]: m for m in serie["MetaData"]}
        ine = meta.get("Municipios", {}).get("Codigo") or ""
        if len(ine) != 5 or meta.get("Sexo", {}).get("Nombre") != "Total":
            continue
        for d in serie["Data"]:
            if d["Valor"] is not None:
                cifras[d["Anyo"] + 1, ine] = int(d["Valor"])
    return cifras


def mesas(ruta):
    m, _ = electoral.leer_resultados(ruta)
    cifras = defaultdict(lambda: [0] * len(CAMPOS))
    for ine, *valores in m.select("cod_ine", *CAMPOS).iter_rows():
        cifras[ine] = [a + b for a, b in zip(cifras[ine], valores, strict=True)]
    return dict(cifras)


def texto(ruta):
    salida = subprocess.run(
        ["pdftotext", "-layout", str(ruta), "-"], check=True, capture_output=True
    )
    return salida.stdout.decode().split("\f")


def leer(paginas, r):
    # La cabecera de un municipio y sus totales están en la misma página. Una
    # tabla de candidaturas puede continuar hasta la siguiente cabecera.
    pagina = r["pagina"]
    titulo = r"Municipio:\s*" + r"\s+".join(map(re.escape, r["municipio"].split())) + r"\s*\n"
    cabecera = re.search(titulo, paginas[pagina - 1])
    if not cabecera:
        raise ValueError(f"No se localiza el municipio en la página {pagina}")
    trozo = "\n".join(paginas[pagina - 1 : pagina + 1])[cabecera.end() :].split("Provincia:")[0]
    numeros = re.search(r"Nulos *\n([^\n]+)", trozo)
    if not numeros:
        raise ValueError("Falta el total de la votación")
    total = [int(s.replace(".", "")) for s in re.findall(r"[\d.]+", numeros[1])]
    puestos = [
        int(s) for s in re.findall(r" {2,}[\d.]+ {3,}(\d{1,2}) *$", trozo[numeros.end() :], re.M)
    ]
    return total, puestos


def verificar(edicion, carpeta=CARPETA):
    censo, votos, paginas = {}, {}, {}
    for clave, doc in edicion["documentos"].items():
        ruta = carpeta / doc["archivo"]
        if hashlib.sha256(ruta.read_bytes()).hexdigest() != doc["sha256"]:
            raise ValueError(f"No coincide la versión de {clave}")
        if clave.startswith("gva-"):
            votos[int(clave.split("-")[-1])] = mesas(ruta)
        elif clave.startswith("ine-"):
            censo.update(padron(ruta))
        elif doc.get("lectura") != "visual":
            paginas[clave] = texto(ruta)
    impresas = 0
    for r in edicion["filas"]:
        a, i = r["anio"], r["ine"]
        if censo[a, i] != r["poblacion"] or votos[a][i] != r["gva"]:
            raise ValueError(f"No coincide el padrón o el escrutinio de GVA en {i}, {a}")
        if r["acta"] in paginas:
            if leer(paginas[r["acta"]], r) != (r["boe"], r["concejales"]):
                raise ValueError(f"Revisar el escrutinio del BOE en {i}, {a}")
            impresas += 1
        if "pagina_anulada" in r:
            pagina = paginas[f"{a}-{i[:2]}"][r["pagina_anulada"] - 1]
            if r["municipio"] not in pagina or "anulado el acto de votación" not in pagina:
                raise ValueError("Comprobar la anulación de la votación")
    return impresas, len(edicion["filas"]) - impresas


if __name__ == "__main__":
    for archivo in sorted(SEMILLAS.glob("*.json")):
        directas, visuales = verificar(json.loads(archivo.read_bytes()))
        print(archivo.stem, directas, "por texto y", visuales, "por huella de revisión visual")
