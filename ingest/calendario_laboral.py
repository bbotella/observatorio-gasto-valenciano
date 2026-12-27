"""Calendario laboral de la Comunitat Valenciana según las resoluciones anuales del BOE."""

from __future__ import annotations

import datetime as dt
import re
from pathlib import Path

import yaml
from lxml import html

from ingest.http import ROOT, client, get

RUTA = ROOT / "config" / "festivos_cv.yaml"
INDICE = "https://administracion.gob.es/informacion/calendarios/laborales"
BOE = "https://www.boe.es/diario_boe/txt.php?id="
EJERCICIO = re.compile(r"fiestas laborales para el año (\d{4})", re.I)


def resoluciones(pagina: bytes) -> dict[int, str]:
    """El año de la resolución suele ser el anterior al del calendario."""
    resultado = {}
    doc = html.fromstring(pagina, parser=html.HTMLParser(encoding="utf-8"))
    for entrada in doc.xpath("//li[.//a[contains(@href, 'BOE-A-')]]"):
        ejercicio = EJERCICIO.search(" ".join(entrada.text_content().split()))
        if not ejercicio:
            continue
        anio = int(ejercicio[1])
        enlaces = " ".join(entrada.xpath(".//a/@href"))
        ids = set(re.findall(r"BOE-A-\d{4}-\d+", enlaces))
        if len(ids) != 1 or (anio in resultado and resultado[anio] not in ids):
            raise ValueError(f"Resolución ambigua para {anio}")
        resultado[anio] = ids.pop()
    if not resultado:
        raise ValueError("No se encontraron resoluciones de fiestas laborales")
    return resultado


def calendario(pagina: bytes, anio: int, referencia: str) -> list[dict[str, str]]:
    doc = html.fromstring(pagina, parser=html.HTMLParser(encoding="utf-8"))
    titulo = " ".join(doc.xpath("string(//title)").split())
    ejercicio = EJERCICIO.search(titulo)
    if not ejercicio or int(ejercicio[1]) != anio or referencia not in titulo:
        raise ValueError(f"Resolución inesperada para {anio}")
    # La columna cambia de posición. El atributo headers de algunas celdas apunta
    # a otra comunidad (p. ej. 2 de mayo de 2022). Usar el orden de la tabla visible.
    cabeceras = doc.xpath("//th[contains(normalize-space(.), 'Valenciana')]")
    if len(cabeceras) != 1:
        raise ValueError(f"No se identifica la columna valenciana de {referencia}")
    cv = cabeceras[0]
    columnas = cv.getparent().xpath("./th")
    posicion = columnas.index(cv) + 1  # la primera celda del cuerpo es la fecha
    dias = {}
    for fila in cv.xpath("ancestor::table[1]//tr[td]"):
        celdas = fila.xpath("./td")
        fecha = re.fullmatch(r"(?:header|f)(\d{2})(\d{2})", celdas[0].get("id", ""))
        if not fecha:  # separadores de mes
            continue
        if len(celdas) != len(columnas) + 1:
            raise ValueError(f"Fila desalineada en {referencia}")
        marca = "".join(celdas[posicion].text_content().split())
        if not marca:
            continue
        dia = dt.date(anio, int(fecha[2]), int(fecha[1])).isoformat()
        texto = " ".join(celdas[0].text_content().split()).rstrip(".")
        nombre = re.fullmatch(r"(\d+)\s+(.+)", texto)
        if (
            marca not in {"*", "**", "***"}
            or not nombre
            or int(nombre[1]) != int(fecha[1])
            or dia in dias
        ):
            raise ValueError(f"Festivo inesperado en {referencia}: {texto}")
        dias[dia] = nombre[2]
    if len(dias) not in (12, 13):  # algunas resoluciones añaden un festivo recuperable
        raise ValueError(f"Revisar {referencia}: se han leído {len(dias)} festivos")
    return [{"fecha": f, "nombre": dias[f]} for f in sorted(dias)]


def actualizar(indice: bytes, ruta: Path = RUTA) -> None:
    """Guardar todo al final. Una descarga fallida conserva la referencia anterior."""
    datos = yaml.safe_load(ruta.read_text())
    fuentes = datos.setdefault("fuentes", {})
    cambios = False
    for anio, ref in sorted(resoluciones(indice).items()):
        if fuentes.get(anio) == ref and anio in datos["festivos"]:
            continue
        datos["festivos"][anio] = calendario(get(BOE + ref, cache=False), anio, ref)
        fuentes[anio] = ref
        cambios = True
    if cambios:
        tmp = ruta.with_suffix(".yaml.part")
        tmp.write_text(
            f"# Calendarios de la Comunitat Valenciana. Índice: {INDICE}\n"
            f"# Resoluciones en fuentes. Consultar con {BOE}<referencia>.\n"
            + yaml.safe_dump(datos, allow_unicode=True, sort_keys=False)
        )
        tmp.replace(ruta)


def main() -> None:
    # Ventana de visita del portal. Una sola consulta al índice en la carga de las 03:17 UTC.
    if not dt.time(1) <= dt.datetime.now(dt.UTC).time() <= dt.time(6, 45):
        print("Calendarios: fuera del horario del índice, se conserva la tabla local.")
        return
    pagina = client().get(INDICE)
    pagina.raise_for_status()
    actualizar(pagina.content)


if __name__ == "__main__":
    main()
