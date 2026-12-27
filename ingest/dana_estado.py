"""Subvenciones estatales a entidades locales por la DANA de octubre de 2024."""

from __future__ import annotations

import json
import re
import unicodedata
from decimal import Decimal
from urllib.parse import urlencode

from ingest.bdns import BASE
from ingest.hacienda_eell import DIR3_EELL
from ingest.publicos import Descargas

# La fecha acota el suceso, no el año de publicación o de concesión.
INDICE = (
    BASE
    + "/convocatorias/busqueda?"
    + urlencode(
        dict(
            vpd="GE",
            page=0,
            pageSize=750,
            descripcion="DANA",
            fechaDesde="28/10/2024",
            tipoAdministracion="C",
        )
    )
)
AGENDA = "Agenda urbana"
# Identificadores de expedientes con ámbito y bases revisados, incluidos títulos truncados.
LINEAS = {
    "813044": "Obras de reconstrucción",
    "816415": "Infraestructuras y red viaria provincial",
    "827889": "Contratación de personas desempleadas",
    "831557": "Accesibilidad universal",
    "834011": "Infancia y juventud",
    "864007": "Empleo y restauración ambiental",
    "871626": "Plan DANA Ocupación",
    "879753": "Reparación del ciclo del agua",
    "945597": "Adaptación al riesgo de inundación",
}
# Las resoluciones y los convenios vinculados son documentos históricos concretos.
DOCUMENTOS = {
    "813044": 1202166,
    "831557": 1256213,
    "945597": 1565508,
    "879753": 1382088,
    "879753-carlet": 1382089,
    "870886": 1359542,
    "876282": 1373762,
    "858204": 1325173,
    "857856": 1324182,
}
BOE = {"827889": "2024-26372", "834011": "2025-2414", "945597": "2026-15458"}

PROYECTOS = "https://www.boe.es/boe/dias/2025/10/28/pdfs/BOE-A-2025-21715.pdf"
OTRAS = {"816415": "2025-21715", "correccion": "2026-225", "871626": "2025-23347"}
DISPOSICIONES = BOE | OTRAS


def adjunto(codigo):
    return f"{BASE}/convocatorias/documentos?idDocumento={DOCUMENTOS[codigo]}"


def disposicion(codigo):
    return f"https://www.boe.es/buscar/doc.php?id=BOE-A-{DISPOSICIONES[codigo]}"


def detalles(codigo):
    return f"{BASE}/convocatorias?vpd=GE&numConv={codigo}"


def registros(codigo):
    return f"{BASE}/concesiones/busqueda?vpd=GE&page=0&pageSize=1000&numeroConvocatoria={codigo}"


def leer(path):
    return json.loads(path.read_bytes(), parse_float=Decimal)


def resultados(path):
    data = leer(path)
    if not data["last"] or data["number"] != 0 or len(data["content"]) != data["totalElements"]:
        raise ValueError("Respuesta estatal de la BDNS incompleta")
    return data["content"]


def linea(r):
    n = r["numeroConvocatoria"]
    if r["nivel1"] != "ESTADO" or not re.fullmatch(r"\d+", n):
        raise ValueError("La consulta no se limita al Estado o contiene un código inválido")
    t = unicodedata.normalize("NFKD", r["descripcion"].upper()).encode("ascii", "ignore").decode()
    if not re.search(r"\bDANA\b", t):
        return None  # p. ej. «ciudadana»
    if n in LINEAS:
        return LINEAS[n]
    # Incorporar también nuevos convenios y líneas locales del mismo episodio.
    if not re.search(
        r"\b(?:28|29) DE OCTUBRE (?:DE(?:L)? )?(?:2024|Y EL 4 DE NOVIEMBRE DE 2024)\b", t
    ):
        return None
    if "CONVENIO ENTRE MIVAU" in t:
        return AGENDA
    if re.search(r"\b(?:AYUNTAMIENTOS?|DIPUTACIONES|ENTIDADES LOCALES|CORPORACIONES LOCALES)\b", t):
        return "Otras ayudas locales"
    return None


def convocatorias(path):
    seleccion = {}
    for r in resultados(path):
        tipo = linea(r)
        if tipo:
            n = r["numeroConvocatoria"]
            if n in seleccion:
                raise ValueError("Convocatoria estatal duplicada")
            seleccion[n] = (tipo, r)
    return seleccion


def descargar(d: Descargas):
    indice = d.archivo("dana-age-indice.json", INDICE, dias=7)
    rutas = [indice, d.archivo("dir3-eell.xlsx", DIR3_EELL, dias=14)]
    rutas.append(d.archivo("dana-boe-2025-21715.pdf", PROYECTOS, dias=90))
    for codigo, identificador in DISPOSICIONES.items():
        rutas.append(d.archivo(f"dana-boe-{identificador}.html", disposicion(codigo), dias=90))
    for k in DOCUMENTOS:
        nombre = "obras" if k == "813044" else "res-" + k
        rutas.append(d.archivo(f"dana-age-{nombre}.pdf", adjunto(k), dias=60))
    rutas.append(d.archivo("dana-age-obras.json", detalles("813044"), dias=30))
    for codigo, (_, r) in convocatorias(indice).items():
        reciente = int(r["fechaRecepcion"][:4]) >= d.hoy.year - 1
        rutas.append(
            d.archivo(f"dana-age-{codigo}.json", registros(codigo), dias=14 if reciente else 42)
        )
    return rutas
