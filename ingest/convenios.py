"""Lee listados por importe y detalles guardados desde el Registro de Convenios.

No accede a la red. Cada ejercicio necesita todos los intervalos desde 1 € y
un recuento anual independiente, salvo si el año cabe en una sola página.
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import re
import unicodedata
from collections import defaultdict
from urllib.parse import parse_qs, quote, unquote, urljoin

from lxml import html

from analysis.export_site import _RE_TRATAMIENTO, _RE_TRATAMIENTO_MIN
from analysis.portal.control import PERSONAL
from ingest.encomiendas import BRUTOS, REGISTRO, RESULTADOS, centimos, entrada, texto
from ingest.http import ROOT

ORIGEN = BRUTOS / "convenios_busqueda"
DESTINO = ROOT / "data/semillas/convenios"


def publico(s):
    if not s:
        return None
    s = re.sub(PERSONAL, "[omitido]", s)
    s = re.sub(_RE_TRATAMIENTO, r"\1[persona]", s)
    return re.sub(_RE_TRATAMIENTO_MIN, r"\1[persona]", s, flags=re.I)


def original(path):
    b = path.read_bytes()
    raiz = html.fromstring(b, parser=html.HTMLParser(encoding="UTF-8"))
    (url,) = raiz.xpath('//link[@hreflang="es-ES"]/@href')
    if not url.startswith(REGISTRO + "?") or "#" in url:
        raise ValueError("Origen de convenios no reconocido")
    return raiz, dict(url=url, sha256=hashlib.sha256(b).hexdigest())


def intervalo(url, anio):
    if not url.startswith(REGISTRO + "?"):
        raise ValueError("Origen incorrecto en el registro")
    q = parse_qs(url[len(REGISTRO) + 1 :], keep_blank_values=True, strict_parsing=True)
    if (
        q.get("ejercicioDesde") != [str(anio)]
        or q.get("ejercicioHasta") != [str(anio)]
        or set(q)
        - {"ejercicioDesde", "ejercicioHasta", "tamanyoPagina", "importeDesde", "importeHasta"}
        or any(len(v) != 1 or not v[0].isdigit() for v in q.values())
    ):
        raise ValueError("Se requiere una sola anualidad filtrada únicamente por importe")
    return int(q["importeDesde"][0]), int(q["importeHasta"][0]) if "importeHasta" in q else None


def listado(path, anio, control=False):
    raiz, doc = original(path)
    desde, hasta = intervalo(doc["url"], anio)
    (limites,) = RESULTADOS.findall(texto(raiz))
    primero, ultimo, total = map(int, limites)
    filas = [entrada(e) for e in raiz.xpath('//a[contains(@href,"verDetalle=")]')]
    if (
        primero != 1
        or ultimo != len(filas)
        or ultimo > total
        or (not control and ultimo != total)
        or (control and (desde != 1 or hasta is not None))
        or raiz.xpath('//input[contains(@name,"mostrarEncomiendas") and @checked]')
    ):
        raise ValueError(f"Consulta incompleta de convenios en {path.name}")
    for campo, valor in [("importeDesde", desde), ("importeHasta", hasta)]:
        valores = raiz.xpath(f'//input[contains(@name,"{campo}")]/@value')
        if list(filter(bool, valores)) != ([] if valor is None else [str(valor)]):
            raise ValueError("Los importes del formulario no coinciden con la URL")
    datos = []
    for r in filas:
        if (
            dt.date.fromisoformat(r["fecha"]).year != anio
            or r["centimos"] < desde * 100
            or (hasta is not None and r["centimos"] > hasta * 100)
        ):
            raise ValueError("Resultado fuera del intervalo de la consulta")
        for k in ("organo", "entidad", "titulo"):
            r[k] = publico(r[k])
        datos.append(r)
    return doc | {"resultados": total}, datos


def firmantes(raiz):
    """Solo cifras agregadas por tipo. Un firmante sin cifra deja incompleta su parte."""
    cantidades = defaultdict(list)
    for tr in raiz.xpath("//tr[td]"):
        celdas = [texto(td) for td in tr.xpath("./td")]
        if not celdas or celdas[0] not in ("Entidad GV", "Entidad externa"):
            continue
        if len(celdas) != 4:
            raise ValueError("Ha cambiado la tabla de firmantes")
        campo = "gva" if celdas[0] == "Entidad GV" else "externa"
        cantidades[campo].append(centimos(celdas[1]) if celdas[1] else None)
    return {k: sum(v) for k, v in cantidades.items() if None not in v}


def anexos(raiz, carpeta):
    """Solo documentos contrastados y seleccionados en la carpeta de la ficha."""
    if not carpeta.is_dir():
        return []
    originales = {}
    for href in raiz.xpath("//a[@href]/@href"):
        s = unquote(href)
        if not re.fullmatch(
            r"/auto/(?:WSCONV/\d{4}|WSRCNV/regconvenios)/[^/?#]+\.(?:odt|pdf|docx?)", s, re.I
        ):
            continue
        nombre = unicodedata.normalize("NFC", s.rsplit("/", 1)[1])
        if nombre in originales and originales[nombre] != s:
            raise ValueError("Nombre ambiguo de anexo")
        originales[nombre] = s
    documentos = []
    for p in sorted(carpeta.iterdir()):
        if p.name.startswith("."):
            continue
        nombre = unicodedata.normalize("NFC", p.name)
        if (
            p.is_symlink()
            or not p.is_file()
            or nombre not in originales
            or publico(nombre) != nombre
        ):
            raise ValueError("Anexo sin enlace público válido en la ficha")
        documentos.append(
            dict(
                url=urljoin(REGISTRO, quote(originales[nombre])),
                sha256=hashlib.sha256(p.read_bytes()).hexdigest(),
            )
        )
    return documentos


def detalle(path, fila):
    raiz, doc = original(path)
    if doc["url"] != REGISTRO + "?verDetalle=" + fila["id"]:
        raise ValueError("La ficha no pertenece al convenio")
    if [texto(x) for x in raiz.xpath('//p[@class="convenio-titulo"]')] == ["No encontrado"]:
        # La consulta por importe sí muestra el acuerdo, incluso repetido.
        return doc | {"no_encontrado": True}
    campos = {}
    for e in raiz.xpath("//li[span]"):
        k = texto(e.xpath("./span")[0])
        if k.endswith(":"):
            campos[k[:-1]] = texto(e).removeprefix(k).strip()
    if (
        dt.datetime.strptime(campos["Fecha de la firma"], "%d/%m/%Y").date().isoformat()
        != fila["fecha"]
        or centimos(campos["amount-agreement"].removesuffix("€").strip()) != fila["centimos"]
    ):
        raise ValueError("La fecha o el importe no coincide con la ficha")
    for k, nombre in [("GVA", "gva"), ("Entidad colaboradora", "externa")]:
        if campos.get(k):
            doc[nombre] = centimos(campos[k].removesuffix("€").strip())
    partes = firmantes(raiz)
    for nombre, cantidad in partes.items():
        if nombre in doc and doc[nombre] != cantidad:
            doc["partes_distintas"] = partes
        doc.setdefault(nombre, cantidad)
    if documentos := anexos(raiz, path.with_suffix("")):
        doc["anexos"] = documentos
    if numero := campos.get("Número de registro"):
        doc["numero"] = numero
    if fin := campos.get("Fecha de finalización de vigencia"):
        doc["fin"] = dt.datetime.strptime(fin, "%d/%m/%Y").date().isoformat()
    return doc


def comprobar(d):
    anio = d["anio"]
    consulta = dt.date.fromisoformat(d["consulta"])
    esperado = 1
    n = 0
    for doc in d["tramos"]:
        desde, hasta = intervalo(doc["url"], anio)
        if desde != esperado or (hasta is not None and desde >= hasta) or doc["resultados"] < 1:
            raise ValueError("Intervalo de convenios omitido o solapado")
        esperado = hasta
        n += doc["resultados"]
    if (
        esperado is not None
        or anio > consulta.year
        or intervalo(d["control"]["url"], anio) != (1, None)
        or d["control"]["resultados"] != n
        or sum(r["apariciones"] for r in d["fichas"]) != n
    ):
        raise ValueError("Los intervalos no reproducen el total anual de convenios")
    ids = set()
    for r in d["fichas"]:
        fecha = dt.date.fromisoformat(r["fecha"])
        detalle = r.get("detalle", {})
        if detalle.get("no_encontrado") and set(detalle) != {"no_encontrado", "url", "sha256"}:
            raise ValueError("Se atribuyen datos a una ficha no localizada")
        if "partes_distintas" in detalle:
            partes = detalle["partes_distintas"]
            if (
                not set(partes) <= {"gva", "externa"}
                or not any(k in detalle and detalle[k] != v for k, v in partes.items())
                or not all(isinstance(v, int) for v in partes.values())
            ):
                raise ValueError("No se acredita la discrepancia entre resumen y firmantes")
        for anexo in detalle.get("anexos", []):
            if not re.fullmatch(
                r"https://gvaoberta\.gva\.es/auto/(?:WSCONV/\d{4}|WSRCNV/regconvenios)/[^/?#]+\.(?:odt|pdf|docx?)",
                anexo["url"],
                re.I,
            ) or not re.fullmatch("[0-9a-f]{64}", anexo["sha256"]):
                raise ValueError("Enlace o huella de anexo no reconocido")
        if (
            not re.fullmatch(r"\d+D?", r["id"])
            or r["id"] in ids
            or not r["titulo"]
            or not r["tipo"]
            or fecha.year != anio
            or fecha > consulta
            or r["apariciones"] < 1
            or r["centimos"] < 100
            or ("detalle" in r and detalle["url"] != REGISTRO + "?verDetalle=" + r["id"])
            or any(not isinstance(detalle[c], int) for c in ("gva", "externa") if c in detalle)
        ):
            raise ValueError("Identificador o contenido incorrecto en el registro")
        ids.add(r["id"])


def preparar(anio, consulta, base=ORIGEN):
    tramos, fichas, apariciones = [], {}, defaultdict(int)
    for path in base.glob(f"{anio}-tramo-*.html"):
        doc, datos = listado(path, anio)
        tramos.append(doc)
        for r in datos:
            k = r["id"]
            if fichas.setdefault(k, r) != r:
                raise ValueError("Dos filas distintas para el mismo identificador")
            apariciones[k] += 1
    if not tramos:
        raise ValueError(f"Sin listados de convenios para {anio}")
    tramos.sort(key=lambda t: intervalo(t["url"], anio)[0])
    if len(tramos) > 1:
        control, primeras = listado(base / f"{anio}-control.html", anio, control=True)
        if any(fichas.get(r["id"]) != r for r in primeras):
            raise ValueError("El control anual muestra registros distintos")
    else:
        control = tramos[0]
    for k, r in fichas.items():
        r["apariciones"] = apariciones[k]
        path = base / f"ficha-{k}.html"
        if path.is_file():
            r["detalle"] = detalle(path, r)
    d = dict(
        anio=anio,
        consulta=consulta.isoformat(),
        tramos=tramos,
        control=control,
        fichas=[fichas[k] for k in sorted(fichas)],
    )
    comprobar(d)
    return d


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fecha", type=dt.date.fromisoformat, required=True)
    parser.add_argument("anios", nargs="*", type=int)
    args = parser.parse_args()
    anios = args.anios or sorted({int(p.name[:4]) for p in ORIGEN.glob("????-tramo-*.html")})
    if not anios:
        parser.error(f"Faltan listados en {ORIGEN}")
    DESTINO.mkdir(parents=True, exist_ok=True)
    ediciones = [preparar(a, args.fecha) for a in anios]
    for d in ediciones:
        print(d["anio"], d["control"]["resultados"], "resultados,", len(d["fichas"]), "fichas")
        path = DESTINO / f"{d['anio']}.json"
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(d, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        tmp.replace(path)


if __name__ == "__main__":
    main()
