"""Legislación: API de datos abiertos del BOE (legislación consolidada).

Base: ``https://www.boe.es/datosabiertos/api/legislacion-consolidada``

* ``/id/{id}/metadatos``     metadatos (JSON o XML) — exige cabecera ``Accept``
  (``application/json`` o ``application/xml``); sin ella responde 400.
* ``/id/{id}/texto``         texto completo, **sólo XML** (con ``Accept: application/json``
  devuelve 400 "No soportado ningún mime type"). Estructura::

      <response><data><texto>
        <bloque id="a118" tipo="precepto" titulo="Artículo 118">
          <version id_norma="BOE-A-2017-12902" fecha_publicacion=".." fecha_vigencia="20180309">
            <p class="articulo">Artículo 118. Expediente de contratación en contratos menores.</p>
            <p class="parrafo">1. ...</p>
            <blockquote><p class="nota_pie">Se modifica ... Ref. BOE-A-...</p></blockquote>
          </version>
          <version id_norma="BOE-A-2020-1651" ...> ... </version>   <- redacción posterior
        </bloque>
        <bloque tipo="encabezado"> (TÍTULO / CAPÍTULO / Sección)
      </texto></data></response>

  Cada bloque conserva todas sus redacciones; la vigente es la última versión con
  ``fecha_vigencia`` <= fecha de referencia.
* ``/id/{id}/texto/indice`` y ``/id/{id}/texto/bloque/{id_bloque}`` (no usados).
* Búsqueda: ``?query=`` con JSON tipo
  ``{"query":{"query_string":{"query":"titulo:... and departamento@codigo:8162"}}}``.

Normas que no están en la colección consolidada (p. ej. leyes valencianas de
acompañamiento) se trocean desde el texto original del diario:
``https://www.boe.es/diario_boe/xml.php?id={id}`` (sin cabecera especial).

Uso:
    uv run python -m legal.boe BOE-A-2017-12902          # una norma
    uv run python -m legal.boe --todas                   # todas las de config/normas.yaml
"""

from __future__ import annotations

import datetime as dt
import json
import re
import sys
from pathlib import Path

import httpx
import yaml
from lxml import etree

from ingest import http

API = "https://www.boe.es/datosabiertos/api/legislacion-consolidada"
DIARIO_XML = "https://www.boe.es/diario_boe/xml.php"
ACCEPT_JSON = {"Accept": "application/json"}
ACCEPT_XML = {"Accept": "application/xml"}
NORMAS_YAML = http.ROOT / "config" / "normas.yaml"
OUT_DIR = http.RAW_DIR / "legal"

# Nivel jerárquico de los encabezados según la clase del primer párrafo.
_NIVELES = {"libro_num": 0, "titulo_num": 1, "capitulo_num": 2, "seccion": 3, "subseccion": 4}
_ESPACIOS = re.compile(r"\s+")


class NormaNoEncontrada(LookupError):
    pass


# --------------------------------------------------------------------------- #
# Descarga
# --------------------------------------------------------------------------- #
def _iso(d: str | None) -> str | None:
    """'20261204T080354Z' / '20171109' -> '2026-12-04' / '2017-11-09'."""
    if not d:
        return None
    return f"{d[0:4]}-{d[4:6]}-{d[6:8]}"


def metadatos(id_norma: str) -> dict:
    """Metadatos de la colección consolidada. Lanza NormaNoEncontrada si no está."""
    try:
        body = http.get(f"{API}/id/{id_norma}/metadatos", headers=ACCEPT_JSON)
    except httpx.HTTPStatusError as e:
        if e.response.status_code == 404:
            raise NormaNoEncontrada(id_norma) from e
        raise
    if body.lstrip().startswith(b"<"):  # errores vienen en XML aunque pidamos JSON
        raise NormaNoEncontrada(id_norma)
    d = json.loads(body)
    if str(d.get("status", {}).get("code")) != "200" or not d.get("data"):
        raise NormaNoEncontrada(id_norma)
    return d["data"][0]


def texto_consolidado_xml(id_norma: str) -> bytes:
    return http.get(f"{API}/id/{id_norma}/texto", headers=ACCEPT_XML)


def texto_diario_xml(id_norma: str) -> bytes:
    return http.get(DIARIO_XML, {"id": id_norma})


# --------------------------------------------------------------------------- #
# Parsing
# --------------------------------------------------------------------------- #
def _txt(el) -> str:
    return _ESPACIOS.sub(" ", "".join(el.itertext())).strip()


def _version_vigente(bloque, fecha_ref: str):
    versiones = bloque.findall("version")
    if not versiones:
        return None
    vig = [v for v in versiones if (v.get("fecha_vigencia") or "0") <= fecha_ref]
    return (vig or versiones)[-1]


def _contenido(version) -> tuple[str, str | None, list[str]]:
    """Devuelve (texto, rubrica, notas). Las notas de modificación (blockquote)
    se separan del texto. Las tablas se aplanan por filas."""
    partes: list[str] = []
    rubrica = None
    notas: list[str] = []
    for el in version:
        if el.tag == "blockquote":
            notas += [_txt(p) for p in el.iter("p")]
        elif el.tag == "p":
            t = _txt(el)
            if el.get("class") == "articulo" and rubrica is None:
                rubrica = t
            if t:
                partes.append(t)
        elif el.tag == "table":
            for tr in el.iter("tr"):
                fila = " | ".join(_txt(td) for td in tr if td.tag in ("td", "th"))
                if fila.strip(" |"):
                    partes.append(fila)
        else:
            t = _txt(el)
            if t:
                partes.append(t)
    return "\n".join(partes), rubrica, notas


def parse_consolidado(
    xml: bytes,
    id_norma: str,
    titulo_norma: str | None = None,
    fecha_actualizacion: str | None = None,
    *,
    fecha_referencia: dt.date | None = None,
) -> list[dict]:
    """Trocea el XML de ``/texto`` en preceptos (artículos, disposiciones, anexos)
    usando la redacción vigente a ``fecha_referencia`` (hoy por defecto)."""
    fref = (fecha_referencia or dt.date.today()).strftime("%Y%m%d")
    root = etree.fromstring(xml)
    code = root.findtext("status/code")
    if code is not None and code != "200":
        raise NormaNoEncontrada(f"{id_norma}: {root.findtext('status/text')}")
    ruta: dict[int, str] = {}
    out: list[dict] = []
    for b in root.iter("bloque"):
        tipo = b.get("tipo")
        v = _version_vigente(b, fref)
        if v is None:
            continue
        if tipo == "encabezado":
            ps = v.findall("p")
            nivel = _NIVELES.get(ps[0].get("class") if ps else "", 3)
            ruta = {k: s for k, s in ruta.items() if k < nivel}
            ruta[nivel] = " ".join(_txt(p) for p in ps) or b.get("titulo", "")
            continue
        if tipo != "precepto":
            continue
        texto, rubrica, notas = _contenido(v)
        out.append(
            {
                "id_norma": id_norma,
                "titulo_norma": titulo_norma,
                "fecha_actualizacion": fecha_actualizacion,
                "articulo": b.get("titulo"),
                "rubrica": rubrica,
                "texto": texto,
                "bloque_id": b.get("id"),
                "ruta": " > ".join(ruta[k] for k in sorted(ruta)),
                "fecha_vigencia_redaccion": _iso(v.get("fecha_vigencia")),
                "norma_redaccion": v.get("id_norma"),
                "notas": notas,
                "fuente": "consolidada",
            }
        )
    return out


_ART_RE = re.compile(r"^Artículo\s+(\d+)(?:\s+(bis|ter|quater))?\s*(?:\.(?:\s|$)|$)")
_UNICO_RE = re.compile(r"^Artículo\s+único\b")
_DISP_RE = re.compile(
    r"^(Disposición\s+(adicional|transitoria|derogatoria|final)\s+([\wáéíóúÁÉÍÓÚ]+(?:\s+(?:primera|segunda|tercera|cuarta|quinta|sexta|séptima|octava|novena))?))",
    re.I,
)
_DISP_RANGO = {"adicional": 0, "transitoria": 1, "derogatoria": 2, "final": 3}
_UNIDADES = [
    "primera",
    "segunda",
    "tercera",
    "cuarta",
    "quinta",
    "sexta",
    "séptima",
    "octava",
    "novena",
]
_DECENAS = {
    "vigésima": 20,
    "trigésima": 30,
    "cuadragésima": 40,
    "quincuagésima": 50,
    "sexagésima": 60,
}


def _ordinal(s: str) -> int | None:
    """'primera'->1, 'decimotercera'->13, 'vigésima primera'->21, 'única'->1."""
    s = s.lower().strip()
    if s == "única":
        return 1
    if s in _UNIDADES:
        return _UNIDADES.index(s) + 1
    if s in ("décima", "undécima", "duodécima"):
        return {"décima": 10, "undécima": 11, "duodécima": 12}[s]
    if s.startswith("decimo") and s[6:].replace("é", "e") in [
        u.replace("é", "e") for u in _UNIDADES
    ]:
        return 10 + [u.replace("é", "e") for u in _UNIDADES].index(s[6:].replace("é", "e")) + 1
    partes = s.split()
    if partes and partes[0] in _DECENAS:
        extra = _UNIDADES.index(partes[1]) + 1 if len(partes) > 1 and partes[1] in _UNIDADES else 0
        return _DECENAS[partes[0]] + extra
    return None


_ANEXO_RE = re.compile(r"^(ANEXO|Anexo)\b")


def parse_diario(xml: bytes, id_norma: str | None = None) -> tuple[dict, list[dict]]:
    """Trocea el texto original publicado (``diario_boe/xml.php``) en preceptos.

    Heurística para no confundir los artículos de la norma con los artículos de otras
    leyes que ésta modifica (texto entre comillas angulares, típico de las leyes de
    acompañamiento): se ignora todo párrafo que empieza por «; los artículos propios
    deben ir numerados en secuencia (1, 2, 3... o "Artículo único"); tras la primera
    disposición ya no se aceptan artículos; los encabezados (TÍTULO/CAPÍTULO) entre
    comillas no alteran la ruta.
    """
    root = etree.fromstring(xml)
    meta = root.find("metadatos")
    id_norma = id_norma or meta.findtext("identificador")
    titulo = meta.findtext("titulo")
    fecha = _iso(root.get("fecha_actualizacion")) or _iso(meta.findtext("fecha_publicacion"))
    texto = root.find("texto")
    ruta: dict[int, str] = {}
    ultimo_encabezado: int | None = None
    actual: dict | None = None
    out: list[dict] = []
    ultimo_art = 0
    en_disposiciones = False
    en_anexos = False
    disp_estado = (-1, 0)  # (rango del tipo de disposición, ordinal)
    for el in texto.iter("p", "table") if texto is not None else []:
        if el.tag == "p" and el.getparent().tag in ("td", "th"):
            continue
        t = _txt(el) if el.tag == "p" else " | ".join(_txt(c) for c in el.iter("td"))
        if not t:
            continue
        cls = el.get("class") or ""
        citado = t.startswith(("«", "\u201c", '"'))
        if not citado and cls in _NIVELES:
            nivel = _NIVELES[cls]
            ruta = {k: v for k, v in ruta.items() if k < nivel}
            ruta[nivel] = t
            ultimo_encabezado = nivel
            continue
        if not citado and cls.endswith("_tit") and ultimo_encabezado is not None:
            ruta[ultimo_encabezado] = f"{ruta[ultimo_encabezado]} {t}"
            ultimo_encabezado = None
            continue
        ultimo_encabezado = None
        etiqueta = None
        if not citado and cls in ("articulo", "anexo_num", "anexo"):
            m = _ART_RE.match(t)
            if m and int(m.group(1)) == ultimo_art + 1 and (not en_disposiciones or ultimo_art > 0):
                # Un artículo correlativo tras una "disposición" significa que ésta era citada.
                ultimo_art = int(m.group(1))
                en_disposiciones, disp_estado, en_anexos = False, (-1, 0), False
                etiqueta = f"Artículo {m.group(1)}" + (f" {m.group(2)}" if m.group(2) else "")
            elif m and m.group(2) and int(m.group(1)) == ultimo_art and not en_disposiciones:
                etiqueta = f"Artículo {m.group(1)} {m.group(2)}"
            elif _UNICO_RE.match(t) and not en_disposiciones and ultimo_art == 0:
                etiqueta = "Artículo único"
            elif (m := _DISP_RE.match(t)) and not en_anexos:
                rango, n = _DISP_RANGO[m.group(2).lower()], _ordinal(m.group(3))
                ok = n is not None and (
                    (rango > disp_estado[0] and n == 1)
                    or (rango == disp_estado[0] and n == disp_estado[1] + 1)
                )
                if ok:
                    en_disposiciones, disp_estado = True, (rango, n)
                    etiqueta = m.group(1)
            elif _ANEXO_RE.match(t) and disp_estado[0] == _DISP_RANGO["final"]:
                en_anexos = True
                etiqueta = t.split(".")[0]
        if etiqueta:
            actual = {
                "id_norma": id_norma,
                "titulo_norma": titulo,
                "fecha_actualizacion": fecha,
                "articulo": etiqueta,
                "rubrica": t,
                "texto": t,
                "bloque_id": None,
                "ruta": " > ".join(ruta[k] for k in sorted(ruta)),
                "fecha_vigencia_redaccion": None,
                "norma_redaccion": id_norma,
                "notas": [],
                "fuente": "diario",
            }
            out.append(actual)
        elif actual is not None:
            actual["texto"] += "\n" + t
    return {"id_norma": id_norma, "titulo": titulo, "fecha_actualizacion": fecha}, out


# --------------------------------------------------------------------------- #
# Alto nivel
# --------------------------------------------------------------------------- #
def articulos(id_norma: str, *, fecha_referencia: dt.date | None = None) -> list[dict]:
    """Preceptos vigentes de una norma: consolidada si existe, si no el texto del diario."""
    try:
        meta = metadatos(id_norma)
    except NormaNoEncontrada:
        _, arts = parse_diario(texto_diario_xml(id_norma), id_norma)
        return arts
    return parse_consolidado(
        texto_consolidado_xml(id_norma),
        id_norma,
        meta.get("titulo"),
        _iso(meta.get("fecha_actualizacion")),
        fecha_referencia=fecha_referencia,
    )


def cargar_normas(path: Path = NORMAS_YAML) -> list[dict]:
    return yaml.safe_load(path.read_text(encoding="utf-8"))["normas"]


def guardar(id_norma: str, arts: list[dict], out_dir: Path = OUT_DIR) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    dest = out_dir / f"{id_norma}.jsonl"
    with dest.open("w", encoding="utf-8") as f:
        for a in arts:
            f.write(json.dumps(a, ensure_ascii=False) + "\n")
    return dest


def main(argv: list[str]) -> None:
    ids = [n["id"] for n in cargar_normas()] if argv == ["--todas"] else argv
    if not ids:
        sys.exit("uso: python -m legal.boe {BOE-A-...|--todas}")
    for i in ids:
        arts = articulos(i)
        print(f"{i}: {len(arts)} preceptos -> {guardar(i, arts)}", file=sys.stderr)


if __name__ == "__main__":
    main(sys.argv[1:])
