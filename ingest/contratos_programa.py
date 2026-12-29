"""Fichas económicas de los contratos programa de servicios sociales.

Entrada manual de Safari en data/raw/manual/gvaoberta/contratos_programa.
Este módulo trabaja sin red. No copia PDFs, firmas o texto libre al portal.
Solo lee las filas de financiación y la identificación de la entidad firmante.
Ejecutar «python -m ingest.contratos_programa --fecha AAAA-MM-DD» tras revisar
los índices provinciales y guardar los documentos a los que enlazan.
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import re
import subprocess
from collections import defaultdict
from pathlib import Path
from urllib.parse import quote, unquote

from lxml import html

from ingest.http import RAW_DIR, ROOT

CARPETA = RAW_DIR / "manual/gvaoberta/contratos_programa"
DESTINO = ROOT / "data/semillas/contratos_programa"
SERVICIOS = "https://serviciossociales.gva.es/auto/planificacion-organizacion/"
BLOQUES = {"A": "T0017", "B": "T0018", "C": "T0019", "D": "T0020"}
MONEDA = re.compile(r"-?(?:\d{1,3}(?:\.\d{3})+|\d+),\d{2}\b")
ENTIDAD = re.compile(r"\b[ABCDEFGHJNPQRSUVW] ?[0-9]{7}[0-9A-J]\b")
CABECERA = re.compile(r"\b(BLOC|BLOQUE)\s+([ABCD])\s+((?:20\d\d\s*)+)")
CODIGOS = re.compile(r"\bT00(?:1[789]|20)\b")

# Las adendas se identifican con el nombre de la entidad y la provincia. Se
# revisan expresamente las grafías distintas entre índice de adendas y contrato.
EQUIVALENTES = {
    "ALICANTE": "ALACANT",
    "ASPE": "ASP",
    "MANC. BAIX MAESTRAT": "MANC.BAIX MAESTRAT",
    "MANC. LA PLANA BAIXA": "MANC. PLANA BAIXA",
    "VALL D´UIXÒ": "LA VALL D´UIXO",
    "ALBORAIA": "ALBORAYA",
}


def dinero(linea):
    return [int(v.replace(".", "").replace(",", "")) for v in MONEDA.findall(linea)]


def huella(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def paginas(path):
    if path.read_bytes()[:4] != b"%PDF":
        raise ValueError(f"{path.name} no es un PDF")
    txt = subprocess.check_output(["pdftotext", "-layout", str(path), "-"], timeout=120).decode()
    return txt.rstrip("\f").split("\f")


def par_documento(totales, anios):
    """El último TOTAL del bloque A incluye los anteriores. Verificarlo por
    separado en cada idioma y exigir que ambos cuadros sean iguales.
    """
    salida = {}
    for (idioma, bloque), celdas in totales.items():
        pagina, importes = celdas[-1]
        if len(importes) != len(anios) * 2:
            raise ValueError(f"Faltan anualidades en el bloque {bloque}")
        if len(celdas) > 1:
            suma = [sum(v) for v in zip(*(r for _, r in celdas[:-1]), strict=True)]
            if suma != importes:
                raise ValueError(f"Subtotales distintos del total del bloque {bloque}")
        r = salida.setdefault(bloque, {"linea": BLOQUES[bloque], "importes": importes})
        if r["importes"] != importes:
            raise ValueError(f"El total del bloque {bloque} difiere entre idiomas")
        r["pagina" if idioma == "BLOC" else "pagina_es"] = pagina
    if not salida or any("pagina" not in v or "pagina_es" not in v for v in salida.values()):
        raise ValueError("Falta uno de los dos cuadros económicos")
    return salida


def celdas(lineas, j, ancho):
    """En las celdas estrechas el PDF imprime algunos céntimos en otra
    línea. Solo reconstruirlos cuando hay exactamente un fragmento por hueco.
    """
    fila = lineas[j].strip().upper().removeprefix("TOTAL").strip()
    if not fila and j:
        fila = lineas[j - 1].strip()
    if len(dinero(fila)) == ancho:
        return dinero(fila)
    partes = fila.split()
    if len(partes) != ancho or j + 1 >= len(lineas):
        return []
    faltan = [i for i, s in enumerate(partes) if not MONEDA.fullmatch(s)]
    resto = lineas[j + 1].split()
    if len(resto) != len(faltan) or not all(v.isdigit() for v in resto):
        return []
    for i, decimales in zip(faltan, resto, strict=True):
        partes[i] += decimales
    if all(MONEDA.fullmatch(v) for v in partes):
        return dinero(" ".join(partes))
    return []


def contrato(pags, anios):
    ids = set(v.replace(" ", "") for v in ENTIDAD.findall(pags[0]))
    if len(ids) != 1:
        raise ValueError("No se identifica un único NIF de la entidad local en la portada")
    exp = re.findall(r"\bCPROG/\d+/\d+/\d+", pags[0])
    if len(exp) != 1:
        raise ValueError("Falta referencia del contrato")
    # El directorio identifica el ciclo, pero hay altas posteriores.
    inicio = int(exp[0].split("/")[1])
    if inicio not in anios:
        raise ValueError("Contrato ajeno al ciclo")
    anios = anios[anios.index(inicio) :]
    bloque = None
    totales = defaultdict(list)
    for i, pg in enumerate(pags, 1):
        lineas = pg.splitlines()
        for j, linea in enumerate(lineas):
            if m := CABECERA.search(linea):
                if [int(v) for v in m[3].split()] != anios:
                    raise ValueError("Anualidades del contrato inesperadas")
                bloque = (m[1], m[2])
            elif bloque and re.match(r"^\s*TOTAL\b", linea, re.I):
                valores = celdas(lineas, j, len(anios) * 2)
                if valores:
                    totales[bloque].append((i, valores))
    bloques = par_documento(totales, anios)
    if {r["linea"] for r in bloques.values()} - set(CODIGOS.findall(" ".join(pags))):
        raise ValueError("El bloque no tiene código de financiación en el contrato")
    sexta = defaultdict(list)
    for i, pg in enumerate(pags, 1):
        for m in re.finditer(r"(?i)anuali(?:tat|dad)\s+(20\d\d)\s*:\s*([\d.]+,\d\d)", pg):
            sexta[int(m[1])].append((i, dinero(m[2])[0]))
    if set(sexta) != set(anios) or any(len(v) != 2 or v[0][1] != v[1][1] for v in sexta.values()):
        raise ValueError("Anualidades de la cláusula sexta sin confirmar")
    sad = [
        (i, dinero(linea))
        for i, pg in enumerate(pags, 1)
        for linea in pg.splitlines()
        if "SAD" in linea and len(dinero(linea)) == 2 * len(anios)
    ]
    servicio = {}
    if len(sad) == 2 and sad[0][1] == sad[1][1]:
        servicio = {"sad": sad[0][1], "pagina_sad": sad[0][0]}
    return {
        "nif": ids.pop(),
        "bloques": bloques,
        "expediente": exp[0],
        "anio": inicio,
        **servicio,
        "clausula": [sexta[a][0][1] for a in anios],
        "pagina_clausula": sexta[inicio][0][0],
    }


def adenda(pags, anios):
    """El cuadro de cambios solo refleja los servicios afectados. La ficha 8
    posterior puede repetir esos importes o incluir otros servicios ya existentes.
    """
    if not anios or anios != list(range(anios[0], anios[-1] + 1)):
        raise ValueError("Se necesita un periodo continuo para la adenda")
    doc = "\n".join(pags)
    referencias = re.compile(r"\bCP[A-Z]{3}/20\d\d/\d+/\d\d\b")
    exps = referencias.findall(pags[0])
    cods = set(CODIGOS.findall(doc))
    if not exps or len(cods) != 1:
        raise ValueError("Revisar el expediente o línea de la adenda")
    codigo = cods.pop()
    bloque = next(k for k, v in BLOQUES.items() if v == codigo)
    exp = exps[0]

    def numero(e):
        _, a, n, p = e.split("/")
        return a, int(n), p

    distintos = any(numero(e) != numero(exp) for e in referencias.findall(doc))
    filas = defaultdict(list)
    n = 2 * (len(anios) + 2)
    for i, pg in enumerate(pags, 1):
        for linea in pg.splitlines():
            c = dinero(linea)
            if len(c) == n:
                filas[i].append(c)
    # Alicante. Dos importes quedan en otra línea en el PDF, en distintos
    # lugares según el idioma. La ficha 8 ofrece el mismo TOTAL de seis celdas.
    if not filas and exp == "CPBAS/2025/188/03":
        for i, pg in enumerate(pags, 1):
            t = [dinero(linea) for linea in pg.splitlines() if linea.strip().startswith("TOTAL")]
            cambios = [dinero(linea) for linea in pg.splitlines() if len(dinero(linea)) >= n - 2]
            if len(t) == 1 and len(cambios) == 1 and len(t[0]) == n - 4:
                filas[i].append(cambios[0][:4] + t[0])

    def cuadra(c):
        return c[0] + c[2] == c[4] and c[1] + c[3] == c[5]

    if len(anios) == 1 and len(filas) > 2:
        # En el último año la ficha 8 puede tener el mismo ancho que el cuadro
        # de cambios. Distinguir páginas completas, sin descartar celdas sueltas.
        filas = {i: f for i, f in filas.items() if all(cuadra(c) for c in f)}
    if len(filas) != 2:
        raise ValueError("Se esperaban dos cuadros de modificación")
    va, es = sorted(filas)
    if filas[va] != filas[es]:
        raise ValueError("Las versiones de la adenda no coinciden")
    if not all(cuadra(f) for f in filas[va]):
        raise ValueError("No cuadra el incremento del servicio")
    return {
        "expediente": exp,
        "referencias_distintas": distintos,
        "bloque": bloque,
        "linea": codigo,
        "pagina": va,
        "pagina_es": es,
        "servicios": len(filas[va]),
        "importes": [sum(v) for v in zip(*filas[va], strict=True)],
    }


def directorio(path):
    arbol = html.fromstring(path.read_text())
    titulo = arbol.xpath("string(//title)")
    prefijo = "Index of /auto/planificacion-organizacion/"
    if not titulo.startswith(prefijo):
        raise ValueError("Índice ajeno al de Servicios Sociales")
    ruta = titulo.removeprefix(prefijo)
    links = arbol.xpath('//td[@class="indexcolname"]/a/@href')
    archivos = [unquote(h) for h in links]
    if (
        not archivos
        or len(set(archivos)) != len(archivos)
        or any(Path(n).name != n or not n.endswith(".pdf") or "\\" in n for n in archivos)
    ):
        raise ValueError("Índice vacío, repetido o sin enlaces PDF locales")
    return ruta, archivos


PROVINCIAS = {"Alicante", "Castellon", "Valencia"}


def indices(base, tipo):
    """También admite la primera entrega de adendas en la carpeta sin año."""
    vistos = defaultdict(set)
    for p in sorted((base / tipo).rglob("indice.html")):
        ruta, nombres = directorio(p)
        provincia = p.parent.name
        carpetas = p.relative_to(base / tipo).parts[:-2]
        if (
            provincia not in PROVINCIAS
            or ruta.split("/")[-1].replace("ó", "o") != provincia
            or ".." in ruta.split("/")
        ):
            raise ValueError("El índice no identifica la misma provincia")
        if tipo == "contratos":
            fechas = re.findall(r"20\d\d", ruta)
            if carpetas or len(fechas) != 2 or fechas[0] > fechas[1]:
                raise ValueError("Índice de contratos programa sin ciclo válido")
            anio = None
        else:
            m = re.search(r"(?:^|/)Adendas[ -](20\d\d)/[^/]+$", ruta, re.I)
            if not m or carpetas not in ((), (m[1],)):
                raise ValueError("El año de la carpeta no coincide con la adenda")
            anio = int(m[1])
        if provincia in vistos[anio]:
            raise ValueError("Dos índices de la misma provincia y anualidad")
        vistos[anio].add(provincia)
        yield p, ruta, nombres, anio
    if (tipo == "contratos" and not vistos) or any(v != PROVINCIAS for v in vistos.values()):
        raise ValueError("Faltan índices provinciales")


def conservar(anterior, actual):
    """No perder adendas guardadas al incorporar un nuevo ejercicio."""
    if anterior["consulta"] > actual["consulta"]:
        raise ValueError("La fecha de consulta es anterior a la edición guardada")
    for tabla in ("indices", "documentos"):
        if not {d["url"] for d in anterior[tabla]} <= {d["url"] for d in actual[tabla]}:
            raise ValueError("La edición omite documentos o índices publicados")


def edicion(base, fecha):
    doc = {"consulta": fecha, "indices": [], "documentos": []}
    ids = {}
    for tipo in ("contratos", "adendas"):
        for p, ruta, nombres, anio in indices(base, tipo):
            prov = p.parent.name
            url = SERVICIOS + quote(ruta) + "/"
            doc["indices"].append({"url": url, "sha256": huella(p), "archivos": len(nombres)})
            if tipo == "contratos":
                a, b = (int(v) for v in re.findall(r"20\d\d", ruta))
                if (a, b) != (doc.setdefault("inicio", a), doc.setdefault("fin", b)):
                    raise ValueError("Los índices no tienen el mismo periodo")
            elif not doc["inicio"] <= anio <= doc["fin"]:
                raise ValueError("El ejercicio de la adenda queda fuera del ciclo")
            for nom in nombres:
                f = p.parent / nom
                pags = paginas(f)
                info = {
                    "url": url + quote(nom),
                    "provincia": prov,
                    "sha256": huella(f),
                    "paginas": len(pags),
                }
                clave = prov, f.stem.strip()
                try:
                    if tipo == "adendas":
                        info.update(adenda(pags, list(range(anio, doc["fin"] + 1))))
                        info.update(
                            tipo="Adenda",
                            anio=anio,
                            nif=ids[prov, EQUIVALENTES.get(clave[1], clave[1])],
                        )
                    elif "EXTINCION" in nom:
                        info.update(
                            tipo="Extinción", nif=ids[prov, clave[1].split("2 EXTINCION")[0]]
                        )
                        renuncia = re.findall(r"Ejercicio\s+(20\d\d):\s+([\d.]+,\d\d)", pags[0])
                        if not renuncia or "Extinguir el Contrato Programa" not in pags[2]:
                            raise ValueError("Revisar el acuerdo de extinción")
                        info.update(
                            pagina=3,
                            renuncia={a: dinero(v)[0] for a, v in renuncia},
                            nota="Renuncia a las anualidades indicadas en la página 1. "
                            "Acuerdo de extinción en la página 3.",
                        )
                    elif "_SUBSANACIÓN" in nom:
                        info.update(
                            tipo="Subsanación", nif=ids[prov, clave[1].split("_SUBSANACIÓN")[0]]
                        )
                        (total,) = [
                            dinero(linea)
                            for linea in pags[1].splitlines()
                            if linea.strip().startswith("TOTAL")
                        ]
                        if not re.search(r"BLOQUE\s+C", pags[1]) or len(total) != 2 * (b - a + 1):
                            raise ValueError("Revisar los importes de la subsanación")
                        info.update(
                            pagina=2,
                            bloque="C",
                            importes=total,
                            nota="Corrige la financiación del centro ocupacional del bloque C. "
                            "Se conserva el contrato original.",
                        )
                    else:
                        info.update(contrato(pags, list(range(a, b + 1))))
                        ids[clave] = info["nif"]
                        info.update(tipo="Contrato")
                except (KeyError, ValueError) as err:
                    raise ValueError(f"Revisar {nom}: {err}") from err
                doc["documentos"].append(info)
    return doc


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fecha", type=dt.date.fromisoformat, required=True)
    args = parser.parse_args()
    doc = edicion(CARPETA, args.fecha.isoformat())
    DESTINO.mkdir(exist_ok=True, parents=True)
    ruta = DESTINO / f"{doc['inicio']}-{doc['fin']}.json"
    if ruta.exists():
        conservar(json.loads(ruta.read_bytes()), doc)
    tmp = ruta.with_suffix(".tmp")
    tmp.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(ruta)


if __name__ == "__main__":
    main()
