"""Copia verificable para entornos que no pueden acceder a la Sindicatura.

Ejecutar tras las dos extracciones. Al publicar la muestra se omiten los campos de texto
libre sobre el expediente, sus contratistas y las incidencias. Se conservan las páginas
y referencias de cada informe para poder repetir la comprobación en la fuente.
"""

from __future__ import annotations

import csv
import datetime as dt
import hashlib
import json
import re
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlparse

from ingest.http import RAW_DIR
from ingest.publicos import escribir_json

DATOS = RAW_DIR / "sindicatura"
DESTINO = RAW_DIR.parent / "semillas" / "sindicatura"
CONTROL = "control_intern.csv"
CONTRATOS = "incidencias_contratacion.jsonl"
META = "verificacion.json"
ORGANOS = DESTINO / "organos.csv"
SECCIONES = DESTINO / "secciones.csv"
PERSONAL = re.compile(r"(?i)\b(?:[xyz][0-9]{7}|[0-9]{8})[a-z]\b|[\w.+-]+@[\w.-]+\.[\w.-]+")
CAMPOS = (
    "informe",
    "titulo_informe",
    "tipo_informe",
    "entidad",
    "ejercicio",
    "url",
    "num",
    "expediente",
    "pagina_codigo",
    "pagina_tabla",
    "pagina",
    "paginas_incidencia",
    "via",
    "n_parrafos",
    "tipo_incidencia",
    "en_muestra",
    "con_incidencia",
    "sin_incidencias_explicito",
)


def _lineas(path):
    with path.open(encoding="utf-8") as f:
        return [json.loads(x) for x in f if x.strip()]


def _lectura(path):
    with path.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def _pdf(path, url):
    if (urlparse(url).hostname or "").lower() not in ("www.sindicom.gva.es", "sindicom.gva.es"):
        raise ValueError("Dominio inesperado en un informe")
    with path.open("rb") as f:
        if f.read(5) != b"%PDF-":
            raise ValueError("Formato de informe incorrecto")
        f.seek(0)
        huella = hashlib.file_digest(f, "sha256").hexdigest()
    return {
        "archivo": path.name,
        "url": url,
        "sha256": huella,
        "fecha": dt.date.fromtimestamp(path.stat().st_mtime).isoformat(),
    }


def _cobertura(nueva, anterior):
    if not nueva:
        raise ValueError("La fiscalización no ha recuperado datos")
    antes = Counter(v["informe"] for v in anterior)
    ahora = Counter(v["informe"] for v in nueva)
    if any(ahora[k] < n * 0.95 for k, n in antes.items()):
        raise ValueError("Falta parte de un informe publicado anteriormente")


def _unidades(pdfs):
    """Usar solo denominaciones de organismo revisadas, nunca el texto libre del PDF."""
    with ORGANOS.open(encoding="utf-8") as f:
        autorizadas = {r["fiscalizado"] for r in csv.DictReader(f, delimiter=";")}
    with SECCIONES.open(encoding="utf-8") as f:
        secciones = {
            (r["sha256"], int(r["pagina"])): r["fiscalizado"]
            for r in csv.DictReader(f, delimiter=";")
        }
    ids = {p["url"]: p["sha256"] for p in pdfs}

    def unidad(v):
        entidad = v["entidad"]
        if v["tipo_informe"] in ("contratacion_dana", "contratacion_general"):
            entidad = (
                entidad + " / " + v["organo"]
                if v.get("organo")
                else secciones.get((ids[v["url"]], v.get("pagina_tabla")))
            )
        return entidad if entidad in autorizadas else None

    return unidad


def versionar(datos=DATOS, destino=DESTINO):
    """Comprobar el lote entero antes de publicar cualquiera de los tres archivos."""
    c = datos / "contratacion"
    filas = _lineas(c / "incidencias.jsonl")
    control = _lectura(datos / CONTROL)
    _cobertura(filas, _lineas(destino / CONTRATOS) if (destino / CONTRATOS).exists() else [])
    _cobertura(control, _lectura(destino / CONTROL) if (destino / CONTROL).exists() else [])
    controles = {v["fuente_url"] for v in control}
    pdfs = [_pdf(datos / Path(url).name, url) for url in sorted(controles)]
    revisados = _lineas(c / "informes.jsonl")
    pdfs.extend(_pdf(c / s["fichero"], s["url"]) for s in revisados)
    if not {v["url"] for v in filas} <= {p["url"] for p in pdfs}:
        raise ValueError("Hay contratos sin documento de origen")
    ejercicios = [v["ejercicio"] for v in filas if v.get("ejercicio")]
    meta = {
        "id": "sindicatura",
        "nombre": "Fiscalización de cuentas y contratos",
        "organismo": "Sindicatura de Comptes",
        "url": "https://www.sindicom.gva.es/va/informes",
        "verificado": dt.date.today().isoformat(),
        "desde": min(ejercicios),
        "hasta": max(ejercicios),
        "filas": len(filas),
        "informes": len(revisados),
        "informes_con_muestra": len(set(v["informe"] for v in filas)),
        "control_interno": len(control),
        "documentos": sorted(pdfs, key=lambda p: p["archivo"]),
        "huella": hashlib.sha256("".join(sorted(p["sha256"] for p in pdfs)).encode()).hexdigest(),
    }
    destino.mkdir(exist_ok=True, parents=True)
    unidad = _unidades(pdfs)
    with TemporaryDirectory(dir=destino) as tmp:
        base = Path(tmp)
        with (base / CONTRATOS).open("w", encoding="utf-8") as f:
            for v in filas:
                fila = {k: v.get(k) for k in CAMPOS}
                fila["fiscalizado"] = unidad(v)
                if PERSONAL.search(fila.get("expediente") or ""):
                    fila["expediente"] = None
                texto = json.dumps(fila, ensure_ascii=False)
                if PERSONAL.search(texto):
                    raise ValueError("Identificador de persona en metadatos de fiscalización")
                f.write(texto + "\n")
        (base / CONTROL).write_text((datos / CONTROL).read_text(encoding="utf-8"), encoding="utf-8")
        escribir_json(base / META, meta)
        for nombre in (CONTRATOS, CONTROL, META):
            (base / nombre).replace(destino / nombre)
    return meta


if __name__ == "__main__":
    m = versionar()
    print(f"{m['filas']} contratos · {m['control_interno']} registros de control interno")
