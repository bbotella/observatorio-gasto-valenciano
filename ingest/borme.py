"""Empresas: BORME (Boletín Oficial del Registro Mercantil) vía datos abiertos del BOE.

* Sumario diario: ``https://www.boe.es/datosabiertos/api/borme/sumario/AAAAMMDD``
  (cabecera ``Accept: application/json`` o ``application/xml``). Días sin boletín
  (sábados, domingos, festivos) -> 404 con cuerpo XML ``<code>404</code>``.
* Sección A ("Actos inscritos"): un documento por provincia y día
  (``BORME-A-AAAA-NNN-PP``, PP = código INE de provincia: 03 Alicante,
  12 Castellón, 46 Valencia), con PDF, HTML y **XML** con el texto estructurado::

      https://www.boe.es/diario_borme/xml.php?id=BORME-A-2024-196-03

      <texto>
        <p class="articulo">431209 - SATELITE VEHICLE SL.</p>
        <p class="parrafo">Ceses/Dimisiones. Adm. Unico: VICENTE GOMEZ LAURA CARMEN.
           Nombramientos. Adm. Unico: VERDU LIDON RAUL.  Datos registrales. S 8 ,
           H A 185749, I/A 4 ( 3.10.24).</p>

  No hace falta extraer texto del PDF: el XML está disponible al menos desde 2019.

Limitación clave: el BORME **no publica NIF/CIF** de las sociedades ni DNI de las
personas. La identificación es por denominación social (que cambia: ver acto
"Cambio de denominación social") y por *hoja registral* (``H V 85280``: letra del
registro provincial + número), que es estable dentro del registro mercantil
provincial. Para casar con BDNS/contratación (que sí traen NIF) hay que hacerlo por
denominación normalizada (+ provincia), con el riesgo de homónimos.

Uso:
    uv run python -m ingest.borme 2024-10-10 [2024-10-31]
"""

from __future__ import annotations

import datetime as dt
import json
import re
import sys
from collections.abc import Iterator

import httpx
from lxml import etree

from ingest import http

SUMARIO_URL = "https://www.boe.es/datosabiertos/api/borme/sumario/{fecha}"
ACTO_XML_URL = "https://www.boe.es/diario_borme/xml.php"
PROVINCIAS_CV = {"03": "ALICANTE/ALACANT", "12": "CASTELLÓN/CASTELLÓ", "46": "VALENCIA/VALÈNCIA"}
OUT_DIR = http.RAW_DIR / "borme"

# Tipos de acto inscrito (rótulos tal como aparecen en el BORME). El orden importa
# poco: se busca el más largo primero.
ACTOS = [
    "Constitución",
    "Nombramientos",
    "Ceses/Dimisiones",
    "Revocaciones",
    "Reelecciones",
    "Cancelaciones de oficio de nombramientos",
    "Declaración de unipersonalidad",
    "Pérdida del carácter de unipersonalidad",
    "Sociedad unipersonal",
    "Cambio de identidad del socio único",
    "Cambio de domicilio social",
    "Cambio de objeto social",
    "Ampliación del objeto social",
    "Cambio de denominación social",
    "Ampliación de capital",
    "Reducción de capital",
    "Modificaciones estatutarias",
    "Disolución",
    "Extinción",
    "Fusión por absorción",
    "Fusión por unión",
    "Escisión parcial",
    "Escisión total",
    "Segregación",
    "Cesión global de activo y pasivo",
    "Transformación de sociedad",
    "Situación concursal",
    "Reapertura hoja registral",
    "Cierre provisional hoja registral por baja en el índice de Entidades Jurídicas",
    "Cierre provisional hoja registral por revocación del NIF",
    "Cierre provisional de la hoja registral por revocación del NIF",
    "Cierre provisional órgano administración",
    "Reactivación de la sociedad",
    "Primera inscripción",
    "Empresario Individual",
    "Emisión de obligaciones",
    "Apertura de sucursal",
    "Cierre de sucursal",
    "Desembolso de dividendos pasivos",
    "Adaptación Ley 2/95",
    "Adaptación Ley 44/2015",
    "Modificación de poderes",
    "Otros conceptos",
    "Fe de erratas",
    "Articulo 378.5 del Reglamento del Registro Mercantil",
    "Depósito de libros",
    "Crédito incobrable",
    "Anotación preventiva",
    "Datos registrales",
]
_ACTOS_RE = re.compile(
    r"(?:(?<=^)|(?<=\.\s)|(?<=\.\s\s))("
    + "|".join(re.escape(a) for a in sorted(ACTOS, key=len, reverse=True))
    + r")(?=[.:])"
)
ACTOS_CARGOS = {
    "Nombramientos",
    "Ceses/Dimisiones",
    "Revocaciones",
    "Reelecciones",
    "Cancelaciones de oficio de nombramientos",
}
# "Adm. Unico: PEREZ GARCIA JUAN;LOPEZ SL. Apoderado: ..."
_CARGO_RE = re.compile(r"(?:^|(?<=\.)\s+)([A-Z][A-Za-zÁÉÍÓÚáéíóúñÑ.\s]{1,30}?):\s")
_EMPRESA_RE = re.compile(r"^(?P<num>\d+)\s+-\s+(?P<nombre>.+?)\.?$")
_DATOS_REG_RE = re.compile(r"Datos registrales\.\s*(?P<datos>.*)$")
_HOJA_RE = re.compile(r"\bH\s+([A-Z]{1,2})\s*(\d+)")
_FECHA_INSC_RE = re.compile(r"\(\s*(\d{1,2})\.(\d{1,2})\.(\d{2})\)")


# --------------------------------------------------------------------------- #
# Sumario
# --------------------------------------------------------------------------- #
def _lista(x) -> list:
    return x if isinstance(x, list) else ([x] if x else [])


def sumario(fecha: dt.date | str) -> dict | None:
    """Sumario JSON del BORME de un día, o None si ese día no hubo boletín."""
    if isinstance(fecha, str):
        fecha = dt.date.fromisoformat(fecha)
    url = SUMARIO_URL.format(fecha=fecha.strftime("%Y%m%d"))
    try:
        body = http.get(url, headers={"Accept": "application/json"})
    except httpx.HTTPStatusError as e:
        if e.response.status_code == 404:
            return None
        raise
    if body.lstrip().startswith(b"<"):
        # Algunos días sin boletín llegan con HTTP 200 y estado XML 404.
        # Una página de error HTML no acredita que el diario no se publicara.
        if re.search(rb"<code>\s*404\s*</code>", body) and b"<response>" in body:
            return None
        raise ValueError("El sumario del BORME no devolvió el JSON ni un día sin boletín")
    data = json.loads(body)
    if data["data"]["sumario"]["metadatos"]["fecha_publicacion"] != fecha.strftime("%Y%m%d"):
        raise ValueError("El BORME ha devuelto otro día")
    return data


def parse_sumario(data: dict, provincias: dict[str, str] | None = PROVINCIAS_CV) -> list[dict]:
    """Documentos de la sección A (actos inscritos) del sumario, filtrando por
    código de provincia (sufijo del identificador). ``provincias=None`` -> todas."""
    out = []
    s = data["data"]["sumario"]
    fecha = s["metadatos"]["fecha_publicacion"]
    for diario in _lista(s.get("diario")):
        for sec in _lista(diario.get("seccion")):
            if sec.get("codigo") != "A":
                continue
            for it in _lista(sec.get("item")):
                ident = it["identificador"]
                prov = ident.rsplit("-", 1)[-1]
                if provincias is not None and prov not in provincias:
                    continue
                out.append(
                    {
                        "fecha": f"{fecha[:4]}-{fecha[4:6]}-{fecha[6:]}",
                        "identificador": ident,
                        "provincia_cod": prov,
                        "provincia": it.get("titulo"),
                        "url_pdf": (it.get("url_pdf") or {}).get("texto"),
                        "url_xml": it.get("url_xml"),
                        "url_html": it.get("url_html"),
                    }
                )
    return out


def documentos_dia(
    fecha: dt.date | str, provincias: dict[str, str] | None = PROVINCIAS_CV
) -> list[dict]:
    data = sumario(fecha)
    return parse_sumario(data, provincias) if data else []


# --------------------------------------------------------------------------- #
# Actos
# --------------------------------------------------------------------------- #
def _fecha_insc(s: str) -> str | None:
    m = _FECHA_INSC_RE.search(s)
    if not m:
        return None
    d, mth, y = map(int, m.groups())
    try:
        return dt.date(2000 + y, mth, d).isoformat()
    except ValueError:
        return None


def parse_cargos(texto: str) -> list[dict]:
    """'Adm. Unico: A B C. Apoderado: X SL;Y Z.' -> [{cargo, nombre}, ...]."""
    out = []
    marcas = list(_CARGO_RE.finditer(texto))
    for i, m in enumerate(marcas):
        fin = marcas[i + 1].start() if i + 1 < len(marcas) else len(texto)
        nombres = texto[m.end() : fin].strip().rstrip(".").strip()
        for n in nombres.split(";"):
            n = n.strip().rstrip(".")
            if n:
                out.append({"cargo": m.group(1).strip(), "nombre": n})
    return out


def parse_actos_texto(texto: str) -> list[dict]:
    """Divide el párrafo de una inscripción en actos [{tipo, texto, cargos?}]."""
    cortes = [(m.start(), m.group(1)) for m in _ACTOS_RE.finditer(texto)]
    actos = []
    for i, (ini, tipo) in enumerate(cortes):
        fin = cortes[i + 1][0] if i + 1 < len(cortes) else len(texto)
        cuerpo = texto[ini + len(tipo) : fin].lstrip(".: ").strip()
        a = {"tipo": tipo, "texto": cuerpo}
        if tipo in ACTOS_CARGOS:
            a["cargos"] = parse_cargos(cuerpo)
        actos.append(a)
    return actos


def _campo(cuerpo: str, etiqueta: str) -> str | None:
    m = re.search(rf"{etiqueta}:\s*(.+?)\.(?:\s+[A-Z][\w ]+:|\s*$)", cuerpo)
    return m.group(1).strip() if m else None


def parse_documento(xml: bytes) -> tuple[dict, list[dict]]:
    """XML de un documento BORME-A (una provincia/día) -> (metadatos, inscripciones).

    Cada inscripción: num_anuncio, empresa, hoja_registral, fecha_inscripcion,
    actos (lista), y extraídos: constitucion (capital, objeto, domicilio, inicio),
    nombramientos / ceses (cargo, nombre)."""
    root = etree.fromstring(xml)
    meta_el = root.find("metadatos")
    meta = {
        "identificador": meta_el.findtext("identificador"),
        "provincia": meta_el.findtext("titulo"),
        "fecha": meta_el.findtext("fecha_publicacion"),
        "url_pdf": meta_el.findtext("url_pdf"),
    }
    if meta["fecha"]:
        f = meta["fecha"]
        meta["fecha"] = f"{f[:4]}-{f[4:6]}-{f[6:]}"
    out: list[dict] = []
    actual = None
    for p in root.iterfind("texto/p"):
        t = " ".join("".join(p.itertext()).split())
        if p.get("class") == "articulo":
            m = _EMPRESA_RE.match(t)
            actual = {
                "fecha_borme": meta["fecha"],
                "documento": meta["identificador"],
                "provincia": meta["provincia"],
                "num_anuncio": int(m["num"]) if m else None,
                "empresa": (m["nombre"] if m else t).strip(),
                "texto": "",
            }
            out.append(actual)
        elif actual is not None:
            actual["texto"] = (actual["texto"] + " " + t).strip()
    for ins in out:
        txt = ins["texto"]
        dr = _DATOS_REG_RE.search(txt)
        datos = dr.group("datos") if dr else ""
        h = _HOJA_RE.search(datos)
        ins["hoja_registral"] = f"{h.group(1)} {h.group(2)}" if h else None
        ins["datos_registrales"] = datos.strip().rstrip(".") or None
        ins["fecha_inscripcion"] = _fecha_insc(datos)
        actos = [a for a in parse_actos_texto(txt) if a["tipo"] != "Datos registrales"]
        ins["actos"] = actos
        ins["tipos_acto"] = sorted({a["tipo"] for a in actos})
        for a in actos:
            if a["tipo"] == "Constitución":
                c = a["texto"]
                ins["constitucion"] = {
                    "comienzo_operaciones": _campo(c, "Comienzo de operaciones"),
                    "objeto_social": _campo(c, "Objeto social"),
                    "domicilio": _campo(c, "Domicilio"),
                    "capital": _campo(c, "Capital"),
                }
        ins["nombramientos"] = [
            c
            for a in actos
            if a["tipo"] in ("Nombramientos", "Reelecciones")
            for c in a.get("cargos", [])
        ]
        ins["ceses"] = [
            c
            for a in actos
            if a["tipo"]
            in ("Ceses/Dimisiones", "Revocaciones", "Cancelaciones de oficio de nombramientos")
            for c in a.get("cargos", [])
        ]
    return meta, out


def documento_xml(identificador: str) -> bytes:
    return http.get(ACTO_XML_URL, {"id": identificador})


def inscripciones_dia(
    fecha: dt.date | str, provincias: dict[str, str] | None = PROVINCIAS_CV
) -> Iterator[dict]:
    for doc in documentos_dia(fecha, provincias):
        _, ins = parse_documento(documento_xml(doc["identificador"]))
        yield from ins


def descargar(desde: dt.date, hasta: dt.date) -> None:
    """Vuelca a data/raw/borme/AAAA/AAAAMMDD.jsonl las inscripciones de la CV."""
    d = hasta
    fallos = []
    while d >= desde:
        dest = OUT_DIR / f"{d:%Y}" / f"{d:%Y%m%d}.jsonl"
        if d.weekday() < 5 and not dest.exists():
            try:
                filas = list(inscripciones_dia(d))
            except Exception as e:  # noqa: BLE001 - se informa y se sigue con el día siguiente
                print(f"{d}: FALLO {type(e).__name__}: {e}", file=sys.stderr, flush=True)
                fallos.append(d)
                if isinstance(e, httpx.TransportError) and len(fallos) >= 2:
                    break  # Evitar horas de reintentos si el BOE no responde desde el runner.
                filas = []
            if filas:
                dest.parent.mkdir(parents=True, exist_ok=True)
                tmp = dest.with_suffix(".part")
                with tmp.open("w", encoding="utf-8") as f:
                    for r in filas:
                        f.write(json.dumps(r, ensure_ascii=False) + "\n")
                tmp.replace(dest)
                print(f"{d}: {len(filas)} inscripciones", file=sys.stderr, flush=True)
        d -= dt.timedelta(days=1)
    if fallos:
        raise RuntimeError(f"BORME incompleto desde {min(fallos)}")


if __name__ == "__main__":
    a = dt.date.fromisoformat(sys.argv[1])
    b = dt.date.fromisoformat(sys.argv[2]) if len(sys.argv) > 2 else a
    descargar(a, b)
