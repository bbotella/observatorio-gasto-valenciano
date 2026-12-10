"""Legislación valenciana: Diari Oficial de la Generalitat Valenciana (DOGV).

El portal https://dogv.gva.es es una SPA (Angular, dentro de Liferay) que consume una API
REST JSON **pública y sin autenticación** en ``https://dogv.gva.es/dogv-portal``
(descubierta en ``/dogv-portal-frontend/main.*.js``; no está documentada). Endpoints
usados (todos aceptan ``lang=es_es`` o ``lang=va_va``):

* ``GET /disposicion/{id}``                  metadatos + ``texto`` (HTML) de la disposición.
  Si ``consolidacion`` es true, ``texto`` es la **versión consolidada vigente**
  ("Versión vigente: dd.mm.aaaa"), con notas de modificación en tablas.
* ``GET /disposicion/{id}/fechasVigencia``   versiones consolidadas
  ``[{id, fechaInicioVigencia, fechaFinVigencia, inicial}]`` (dd/mm/aaaa).
* ``GET /disposicion/{id}/textoVigencia?idConsolidacion=N``  ``{"texto": html}`` de una versión.
* ``GET /disposicion/{id}/analisisJuridico`` normas que modifica / que la modifican.
* ``GET /disposicion/{id}/permalink``        ruta ELI (``es-vc/dl/2024/11/12/11/dof/spa/html``).
* ``GET /disposicion/id?date=AAAA-MM-DD&type=dl&number=11&jurisdiction=es-vc``  ELI -> id.
* ``GET /dogv/obtenerIdDogv/{AAAA}-{NNNNN}`` signatura (código de inserción) -> id.
* ``POST /dogv/search?page=&size=&sort=``    búsqueda (cuerpo ``BusquedaDTO``, fechas
  ``dd-mm-aaaa``; ``tiposDocumentosId`` de ``GET /busquedaAvanzada/tiposDocumentos``).
* ``GET /export/disposicion/xml/{id}``       metadatos ELI en JSON (no incluye el texto).

Identificadores: el número interno (``id``, p. ej. 405922) sólo vale para la API; el
estable y público es la **signatura** o código de inserción ``AAAA/NNNNN`` (p. ej.
``2024/11884``), que da la URL oficial ``https://dogv.gva.es/es/resultat-dogv?signatura=2024/11884``
y el nombre del PDF. En el corpus se usa ``DOGV-AAAA-NNNNN``. ``robots.txt`` prohíbe
``/datos/`` (los PDF), así que se trabaja siempre con el HTML de la API.

Uso:
    uv run python -m legal.dogv DOGV-2024-11884          # una disposición (signatura, URL o ELI)
    uv run python -m legal.dogv --todas                  # sección dogv: de config/normas.yaml
    uv run python -m legal.dogv --buscar 2024-01-01 2024-12-31 decreto-ley [texto]
"""

from __future__ import annotations

import datetime as dt
import json
import re
import sys
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

import httpx
import yaml
from lxml import html as lhtml

from ingest import http
from legal.boe import _DISP_RANGO, _DISP_RE, _ESPACIOS, _ordinal, guardar

API = "https://dogv.gva.es/dogv-portal"
WEB = "https://dogv.gva.es"
LANG = "es_es"
NORMAS_YAML = http.ROOT / "config" / "normas.yaml"
OUT_DIR = http.RAW_DIR / "legal"

# GET /busquedaAvanzada/tiposDocumentos (2026-12-10)
TIPOS = {
    "acuerdo": 1,
    "circular": 6,
    "correccion": 12,
    "decreto": 13,
    "decreto-legislativo": 14,
    "decreto-ley": 15,
    "instruccion": 21,
    "ley": 23,
    "orden": 29,
    "resolucion": 36,
}
# Tipo ELI (``/eli/es-vc/{tipo}/...``) -> tipo de búsqueda.
ELI_TIPOS = {"l": "ley", "dl": "decreto-ley", "d": "decreto", "dlg": "decreto-legislativo"}


class DisposicionNoEncontrada(LookupError):
    pass


# --------------------------------------------------------------------------- #
# Identificadores
# --------------------------------------------------------------------------- #
_SIG_RE = re.compile(r"^(?:DOGV-)?(\d{4})[/-](\d{1,6})$", re.I)
_PDF_RE = re.compile(r"/(\d{4})_(\d{1,6})(?:_[a-z]{2})?\.pdf$")


def signatura_de(ident: str) -> str | None:
    """'DOGV-2024-11884' / '2024/11884' / URL con ?signatura= o PDF -> '2024/11884'."""
    s = ident.strip()
    if s.startswith("http"):
        u = urlparse(s)
        q = parse_qs(u.query)
        for k in ("signatura", "sig"):
            if q.get(k):
                s = unquote(q[k][0])
                break
        else:
            m = _PDF_RE.search(u.path)
            return f"{m.group(1)}/{int(m.group(2))}" if m else None
    m = _SIG_RE.match(s)
    return f"{m.group(1)}/{int(m.group(2))}" if m else None


def id_norma_de(signatura: str) -> str:
    return "DOGV-" + signatura.replace("/", "-")


def url_oficial(signatura: str, lang: str = "es") -> str:
    return f"{WEB}/{lang}/resultat-dogv?signatura={signatura}"


def _api(path: str, params: dict | None = None, *, cache: bool = True):
    try:
        body = http.get(f"{API}{path}", {"lang": LANG, **(params or {})}, cache=cache)
    except httpx.HTTPStatusError as e:
        if e.response.status_code in (400, 403, 404, 435, 440):
            raise DisposicionNoEncontrada(f"{path}: {e.response.text[:200]}") from e
        raise
    return json.loads(body) if body.strip() else None


def resolver(ident: str | int) -> int:
    """Devuelve el id interno de la API a partir de id interno, signatura, URL o ELI."""
    if isinstance(ident, int) or str(ident).isdigit():
        return int(ident)
    s = str(ident).strip()
    if "/eli/" in s:
        p = s.split("/eli/")[1].split("/")  # es-vc/dl/2024/11/12/11/...
        jur, tipo, a, m, d, num = p[:6]
        r = _api(
            "/disposicion/id",
            {"date": f"{a}-{m}-{d}", "type": tipo, "number": unquote(num), "jurisdiction": jur},
        )
        if not r:
            raise DisposicionNoEncontrada(s)
        return int(r)
    sig = signatura_de(s)
    if not sig:
        raise ValueError(f"identificador DOGV no reconocido: {ident!r}")
    r = _api(f"/dogv/obtenerIdDogv/{sig.replace('/', '-')}")
    if not r:
        raise DisposicionNoEncontrada(sig)
    return int(r)


# --------------------------------------------------------------------------- #
# Descarga
# --------------------------------------------------------------------------- #
def disposicion(id_interno: int) -> dict:
    d = _api(f"/disposicion/{id_interno}")
    if not d or not d.get("id"):
        raise DisposicionNoEncontrada(str(id_interno))
    return d


def versiones(id_interno: int) -> list[dict]:
    """Versiones consolidadas (de la más reciente a la inicial)."""
    return _api(f"/disposicion/{id_interno}/fechasVigencia") or []


def texto_version(id_interno: int, id_consolidacion: int) -> str:
    return _api(f"/disposicion/{id_interno}/textoVigencia", {"idConsolidacion": id_consolidacion})[
        "texto"
    ]


def permalink_eli(id_interno: int) -> str | None:
    try:
        body = http.get(f"{API}/disposicion/{id_interno}/permalink", {"lang": LANG})
    except httpx.HTTPStatusError:
        return None
    p = body.decode().strip()
    return f"{WEB}/es/eli/{p}" if p else None


def _fecha(s: str | None) -> dt.date | None:
    """'01/06/2025' | '2025-06-01' | '01-06-2025' -> date."""
    if not s:
        return None
    s = s.strip()[:10]
    for fmt in ("%d/%m/%Y", "%Y-%m-%d", "%d-%m-%Y", "%d.%m.%Y"):
        try:
            return dt.datetime.strptime(s, fmt).date()
        except ValueError:
            pass
    return None


def _version_vigente(vers: list[dict], fref: dt.date) -> dict | None:
    for v in vers:
        ini = _fecha(v.get("fechaInicioVigencia"))
        fin = _fecha(v.get("fechaFinVigencia"))
        if ini and ini <= fref and (fin is None or fref <= fin):
            return v
    return None


# --------------------------------------------------------------------------- #
# Búsqueda
# --------------------------------------------------------------------------- #
def buscar(
    desde: dt.date | str,
    hasta: dt.date | str,
    tipos: tuple[str, ...] | list[str] = ("decreto-ley",),
    texto: str = "",
    *,
    solo_titulo: bool = True,
    tam_pagina: int = 50,
) -> list[dict]:
    """Disposiciones publicadas en el DOGV entre ``desde`` y ``hasta`` (fecha de
    publicación) de los ``tipos`` dados (claves de ``TIPOS``), opcionalmente filtradas
    por ``texto`` (en el título si ``solo_titulo``). No usa caché."""
    ini, fin = (_fecha(str(x)) if not isinstance(x, dt.date) else x for x in (desde, hasta))
    cuerpo = {
        "texto": texto,
        "soloTitulo": solo_titulo,
        "tiposDocumentosId": [TIPOS[t] for t in tipos] or None,
        "fechaInicioPublicacion": ini.strftime("%d-%m-%Y"),
        "fechaFinPublicacion": fin.strftime("%d-%m-%Y"),
        "isPortalLegislativo": False,
    }
    out: list[dict] = []
    pagina = 0
    while True:
        r = http.client().post(
            f"{API}/dogv/search",
            params={"lang": LANG, "page": pagina, "size": tam_pagina, "sort": ""},
            json=cuerpo,
        )
        r.raise_for_status()
        d = r.json()
        out += [normalizar_resultado(x) for x in d.get("content", [])]
        pagina += 1
        if pagina >= (d.get("totalPages") or 0):
            return out


def normalizar_resultado(x: dict) -> dict:
    sig = x.get("codigoInsercion")
    return {
        "id_norma": id_norma_de(sig) if sig else None,
        "signatura": sig,
        "id_interno": x.get("id"),
        "titulo": (x.get("titulo") or "").strip(),
        "fecha_publicacion": _iso(x.get("fechaPublicacion")),
        "fecha_disposicion": _iso(x.get("fechaDisposicion")),
        "fecha_vigor": _iso(x.get("fechaVigor")),
        "numero_dogv": x.get("numeroDogv"),
        "organismo": x.get("organismo"),
        "estado": (x.get("estado") or {}).get("descripcion"),
        "consolidada": bool(x.get("consolidacion")),
        "url": url_oficial(sig) if sig else None,
    }


def _iso(s: str | None) -> str | None:
    f = _fecha(s)
    return f.isoformat() if f else None


# --------------------------------------------------------------------------- #
# Parsing del HTML
# --------------------------------------------------------------------------- #
_COMILLAS = ("«", "“", '"', "'", "‘")
_ART_RE = re.compile(r"^Artículo\s+(\d+)(?:\s+(bis|ter|quater))?\s*(?:[.:\-–]|\s|$)")
_UNICO_RE = re.compile(r"^Artículo\s+único\b")
_ESTRUCT_RE = re.compile(r"^(LIBRO|TÍTULO|CAPÍTULO|Capítulo|SECCIÓN|Sección|Subsección)\b")
_NIVEL = {
    "LIBRO": 0,
    "TÍTULO": 1,
    "CAPÍTULO": 2,
    "Capítulo": 2,
    "SECCIÓN": 3,
    "Sección": 3,
    "Subsección": 4,
}
_GRUPO_RE = re.compile(
    r"^DISPOSICI(?:ÓN|ONES)\s+(ADICIONAL|TRANSITORIA|DEROGATORIA|FINAL)(?:ES)?\b", re.I
)
_CORTA_RE = re.compile(r"^([A-Za-zÁÉÍÓÚáéíóú]+(?:\s+[a-záéíóú]+)?)(?:\.\s*(.*))?$")
_ANEXO_RE = re.compile(r"^(ANEXO|ANNEX)\b")
_FIRMA_RE = re.compile(
    r"^(València|Valencia|Alicante|Alacant|Castelló(?: de la Plana)?|Elx|Elche)?,?\s*"
    r"\d{1,2} de [a-záéíóúç]+ de \d{4}\.?$",
    re.I,
)
_VIGENTE_RE = re.compile(r"Versión vigente:\s*(\d{2}\.\d{2}\.\d{4})")


def _txt(el) -> str:
    return _ESPACIOS.sub(" ", "".join(el.itertext())).strip()


def _es_nota(tabla) -> bool:
    return tabla.find(".//blockquote") is not None or any(
        "FFFFF0" in (td.get("style") or "").upper() for td in tabla.iter("td")
    )


def _bloques(html: str) -> list[dict]:
    """Aplana el HTML del DOGV en párrafos ``{texto, centro, izq, cabeza, resto, nota}``.

    ``cabeza`` es el texto en cursiva (o negrita) con el que empieza el párrafo: el DOGV
    marca así las rúbricas de los preceptos propios (``<i>Artículo 5. ...</i>``,
    ``<i>Segunda. Contratación de emergencia</i>``), no las del texto citado."""
    if not re.search(r"<(div|p|table)\b", html, re.I):
        # Algunas disposiciones (sin consolidar) vienen en texto plano, una línea por párrafo.
        return [
            {
                "texto": t,
                "centro": False,
                "izq": False,
                "plano": True,
                "cabeza": None,
                "nota": False,
            }
            for t in (_ESPACIOS.sub(" ", x).strip() for x in html.splitlines())
            if t
        ]
    root = lhtml.fragment_fromstring(html, create_parent="div")
    out: list[dict] = []

    def add(el, centro: bool, izq: bool):
        t = _txt(el)
        if not t:
            return
        cabeza = _cabeza(el)
        resto = t
        if cabeza:
            resto = t[len(cabeza) :].strip() if t.startswith(cabeza) else t
        out.append(
            {
                "texto": t,
                "centro": centro,
                "izq": izq,
                "cabeza": cabeza,
                "resto": resto,
                "nota": False,
            }
        )

    def walk(el):
        for c in el:
            if not isinstance(c.tag, str):
                continue
            if c.tag == "table":
                if _es_nota(c):
                    t = _txt(c)
                    if t:
                        out.append({"texto": t, "nota": True, "centro": False, "izq": False})
                    continue
                for tr in c.iter("tr"):
                    fila = " | ".join(_txt(td) for td in tr if td.tag in ("td", "th"))
                    if fila.strip(" |"):
                        out.append(
                            {
                                "texto": fila,
                                "nota": False,
                                "centro": False,
                                "izq": False,
                                "cabeza": None,
                            }
                        )
                continue
            if c.find(".//div") is not None or c.find(".//table") is not None:
                walk(c)
                continue
            if c.tag in ("div", "p", "blockquote", "li", "h1", "h2", "h3", "h4"):
                al = (c.get("align") or "").lower()
                add(c, al == "center", al == "left")

    walk(root)
    return out


_ENFASIS = ("i", "em", "b", "strong")


def _segmentos(el, enfasis: bool = False):
    """(texto, en_cursiva_o_negrita) en orden de lectura, atravesando <a>, <span>..."""
    if el.text:
        yield el.text, enfasis
    for c in el:
        if isinstance(c.tag, str):
            yield from _segmentos(c, enfasis or c.tag in _ENFASIS)
        if c.tail:
            yield c.tail, enfasis


def _cabeza(el) -> str | None:
    """Texto enfatizado con el que empieza el párrafo (admite rúbricas partidas en
    varios <i> -- "<i>S</i><i>egunda. ...</i>" -- o envueltas en <a name>)."""
    partes: list[str] = []
    hay = False
    for txt, enf in _segmentos(el):
        if enf:
            partes.append(txt)
            hay = hay or bool(txt.strip())
        elif not re.search(r"\w", txt):
            partes.append(txt)
        else:
            break
    cab = _ESPACIOS.sub(" ", "".join(partes)).strip()
    return cab if hay and cab else None


def _ordinal_m(s: str) -> int | None:
    """Ordinales masculinos ('Primero', 'Decimotercero', 'Único') y femeninos."""
    s = s.lower().strip()
    if s.endswith("o"):
        s = s[:-1] + "a"
    return _ordinal(s.replace("primer ", "primera ").replace("tercer ", "tercera "))


def _inicio(bl: list[dict]) -> int:
    """Índice del primer precepto de la parte dispositiva (salta índice y preámbulo).

    Preferimos la primera rúbrica en cursiva ``Artículo 1``/``Artículo único``; si no hay,
    la primera aparición no citada seguida de texto (no de otra rúbrica, como en el
    ÍNDICE); en su defecto, la primera disposición o apartado en cursiva."""
    cands = [
        i
        for i, b in enumerate(bl)
        if not b["nota"]
        and (
            _ART_RE.match(b["texto"])
            and _ART_RE.match(b["texto"]).group(1) == "1"
            or _UNICO_RE.match(b["texto"])
        )
    ]
    for i in cands:
        if bl[i].get("cabeza"):
            return i
    for i in cands:
        sig = next((b for b in bl[i + 1 :] if not b["nota"]), None)
        if sig and not (_ART_RE.match(sig["texto"]) or _ESTRUCT_RE.match(sig["texto"])):
            return i
    for i, b in enumerate(bl):
        if b.get("cabeza") and (_DISP_RE.match(b["cabeza"]) or _CORTA_RE.match(b["cabeza"])):
            if (
                _CORTA_RE.match(b["cabeza"])
                and _ordinal_m(_CORTA_RE.match(b["cabeza"]).group(1)) is None
            ):
                continue
            return i
    return 0


def _retrocede(bl: list[dict], i0: int) -> int:
    """Incluye los encabezados (TÍTULO I / CAPÍTULO I y sus nombres) que preceden al
    primer precepto, para que éste lleve su ``ruta``."""
    ini = i0
    for k in range(i0 - 1, max(i0 - 7, -1), -1):
        b = bl[k]
        if b["nota"] or len(b["texto"]) > 200 or b["texto"].upper() in ("DECRETO", "DISPONGO"):
            break
        if _ESTRUCT_RE.match(b["texto"]):
            ini = k
    return ini


def parse_html(
    html: str,
    id_norma: str,
    titulo_norma: str | None = None,
    fecha_actualizacion: str | None = None,
    *,
    fecha_vigencia_redaccion: str | None = None,
    fuente: str = "diario",
) -> list[dict]:
    """Trocea el HTML de una disposición del DOGV en preceptos, con el esquema de
    ``legal.boe`` (``articulo``, ``rubrica``, ``texto``, ``ruta``, ``notas``...).

    Reglas (análogas a ``boe.parse_diario``): se ignora el índice y el preámbulo; se
    ignoran rúbricas citadas (párrafos que empiezan por comillas, típicos de las normas
    modificativas); los artículos propios van en secuencia (1, 2, 3... o "único"); las
    disposiciones siguen el orden adicional -> transitoria -> derogatoria -> final, con
    nombre completo ("Disposición adicional segunda") o abreviado bajo un encabezado de
    grupo ("DISPOSICIONES ADICIONALES" + "<i>Segunda. ...</i>"); las resoluciones con
    apartados "Primero./Segundo." se trocean por apartados; los anexos se aceptan tras
    la firma o tras las disposiciones finales. Las tablas de notas de la versión
    consolidada ("se modifica/deroga por...") van a ``notas``.
    """
    bl = _bloques(html)
    ruta: dict[int, str] = {}
    pend_titulo: int | None = None  # nivel cuyo nombre viene en el párrafo siguiente
    out: list[dict] = []
    actual: dict | None = None
    ultimo_art = 0
    en_disp = en_anexo = en_firma = False
    disp_estado = (-1, 0)
    grupo: str | None = None
    apartado = 0
    ultimo_art_anexo = 0
    contador: dict[str, int] = {}

    def nuevo(etiqueta: str, rubrica: str, texto: str, bloque_id: str) -> dict:
        n = contador.get(bloque_id, 0)
        contador[bloque_id] = n + 1
        return {
            "id_norma": id_norma,
            "titulo_norma": titulo_norma,
            "fecha_actualizacion": fecha_actualizacion,
            "articulo": etiqueta,
            "rubrica": rubrica,
            "texto": texto,
            "bloque_id": bloque_id + (f"-{n + 1}" if n else ""),
            "ruta": " > ".join(ruta[k] for k in sorted(ruta)),
            "fecha_vigencia_redaccion": fecha_vigencia_redaccion,
            "norma_redaccion": id_norma,
            "notas": [],
            "fuente": fuente,
        }

    for b in bl[_retrocede(bl, _inicio(bl)) :]:
        t = b["texto"]
        if b["nota"]:
            if actual is not None:
                actual["notas"].append(t)
            continue
        plano = b.get("plano", False)
        if not b["centro"] and _FIRMA_RE.match(t):
            en_firma = True
            continue
        citado = t.startswith(_COMILLAS)
        cab = b.get("cabeza")
        h = cab or t
        # ---- anexos (tras la firma o tras las disposiciones finales)
        if (
            not citado
            and _ANEXO_RE.match(t)
            and (en_firma or en_anexo or disp_estado[0] == _DISP_RANGO["final"])
            and (b["centro"] or cab or plano or len(t) < 120)
        ):
            en_firma, en_anexo, en_disp = False, True, True
            ruta, pend_titulo = {}, None
            etiqueta = t.split(".")[0].strip()
            actual = nuevo(etiqueta, t, t, "an")
            out.append(actual)
            ultimo_art_anexo = 0
            continue
        if en_firma:
            continue
        # ---- encabezados estructurales
        if not citado and (b["centro"] or cab or plano) and (m := _ESTRUCT_RE.match(t)):
            nivel = _NIVEL[m.group(1)]
            ruta = {k: v for k, v in ruta.items() if k < nivel}
            ruta[nivel] = t
            pend_titulo = nivel
            continue
        es_titulo = b["centro"] or (plano and len(t) < 200 and not _ART_RE.match(t))
        if pend_titulo is not None and es_titulo and not citado:
            ruta[pend_titulo] = f"{ruta[pend_titulo]} {t}"
            pend_titulo = None
            continue
        pend_titulo = None
        if not citado and (b["centro"] or plano) and (m := _GRUPO_RE.match(t)):
            grupo = m.group(1).lower()
            ruta = {}
            continue
        if (
            not citado
            and (b["centro"] or plano)
            and t.upper() in ("DECRETO", "DISPONGO", "RESUELVO", "ACUERDO")
        ):
            continue
        # ---- rúbricas de preceptos
        etiqueta = bid = None
        if not citado:
            m = _ART_RE.match(h)
            if en_anexo:
                if m and int(m.group(1)) == ultimo_art_anexo + 1:
                    ultimo_art_anexo = int(m.group(1))
                    etiqueta = f"Artículo {m.group(1)}"
                    bid = f"an-a{m.group(1)}"
            elif m and not en_disp and int(m.group(1)) == ultimo_art + 1:
                ultimo_art = int(m.group(1))
                etiqueta = f"Artículo {m.group(1)}" + (f" {m.group(2)}" if m.group(2) else "")
                bid = f"a{m.group(1)}" + (m.group(2) or "")
            elif m and m.group(2) and not en_disp and int(m.group(1)) == ultimo_art:
                etiqueta, bid = f"Artículo {m.group(1)} {m.group(2)}", f"a{m.group(1)}{m.group(2)}"
            elif _UNICO_RE.match(h) and not en_disp and ultimo_art == 0:
                etiqueta, bid = "Artículo único", "au"
            elif not en_anexo and (md := _DISP_RE.match(h)):
                tipo = md.group(2).lower()
                rango, n = _DISP_RANGO[tipo], _ordinal(md.group(3))
                if _ok_disp(disp_estado, rango, n):
                    en_disp, disp_estado = True, (rango, n)
                    etiqueta = f"Disposición {tipo} {md.group(3).lower()}"
                    bid = f"d{tipo[0]}{n}"
            elif (
                not en_anexo
                and (cab or (plano and (grupo or ultimo_art == 0)))
                and (mc := _CORTA_RE.match(h))
                and (n := _ordinal_m(mc.group(1)))
            ):
                if grupo:
                    rango = _DISP_RANGO[grupo]
                    if _ok_disp(disp_estado, rango, n):
                        en_disp, disp_estado = True, (rango, n)
                        etiqueta = f"Disposición {grupo} {mc.group(1).lower()}"
                        bid = f"d{grupo[0]}{n}"
                elif (
                    not en_disp
                    and n == apartado + 1
                    and all(a["bloque_id"].startswith("ap") for a in out)
                ):
                    apartado = n
                    etiqueta, bid = f"Apartado {mc.group(1).lower()}", f"ap{n}"
        if etiqueta:
            rubrica = h
            if grupo and etiqueta.startswith("Disposición") and not _DISP_RE.match(h):
                resto_rub = _CORTA_RE.match(h).group(2) or ""
                rubrica = f"{etiqueta[0].upper()}{etiqueta[1:]}. {resto_rub}".rstrip(". ")
            if rubrica != h:  # rúbrica abreviada "Segunda. ..." -> nombre completo
                t = rubrica + (f". {b['resto']}" if b.get("resto") else "")
            actual = nuevo(etiqueta, rubrica, t, bid)
            out.append(actual)
        elif actual is not None:
            actual["texto"] += "\n" + t
    return out


def _ok_disp(estado: tuple[int, int], rango: int, n: int | None) -> bool:
    return n is not None and (
        (rango > estado[0] and n == 1) or (rango == estado[0] and n == estado[1] + 1)
    )


# --------------------------------------------------------------------------- #
# Alto nivel
# --------------------------------------------------------------------------- #
def metadatos(meta: dict) -> dict:
    """Resumen de los metadatos de ``/disposicion/{id}``."""
    sig = meta.get("codigoInsercion")
    return {
        "id_norma": id_norma_de(sig),
        "signatura": sig,
        "id_interno": meta.get("id"),
        "titulo": (meta.get("titulo") or "").strip(),
        "tipo": meta.get("tipoDocumento"),
        "fecha_disposicion": meta.get("fechaDisposicion"),
        "fecha_publicacion": meta.get("fechaPublicacion"),
        "numero_dogv": meta.get("numeroDogv"),
        "organismo": meta.get("organismo"),
        "estado": (meta.get("estado") or {}).get("descripcion"),
        "consolidada": bool(meta.get("consolidacion")),
        "url": url_oficial(sig),
    }


def articulos_de_meta(
    meta: dict,
    *,
    vers: list[dict] | None = None,
    html: str | None = None,
    fecha_referencia: dt.date | None = None,
) -> list[dict]:
    """Trocea una disposición a partir de la respuesta de ``/disposicion/{id}`` (sin red
    si se pasan ``vers`` y, en su caso, ``html``)."""
    md = metadatos(meta)
    texto = html if html is not None else meta.get("texto") or ""
    fvig = None
    if md["consolidada"]:
        m = _VIGENTE_RE.search(texto)
        fvig = _iso(m.group(1)) if m else None
        if vers:
            v = _version_vigente(vers, fecha_referencia or dt.date.today())
            if v:
                fvig = _iso(v["fechaInicioVigencia"].split(":")[-1])
    return parse_html(
        texto,
        md["id_norma"],
        md["titulo"],
        fvig or md["fecha_publicacion"],
        fecha_vigencia_redaccion=fvig,
        fuente="consolidada" if md["consolidada"] else "diario",
    )


def articulos(ident: str | int, *, fecha_referencia: dt.date | None = None) -> list[dict]:
    """Preceptos de una disposición del DOGV. Si está consolidada, la versión vigente a
    ``fecha_referencia`` (hoy por defecto); si no, el texto publicado."""
    idi = resolver(ident)
    meta = disposicion(idi)
    vers = versiones(idi) if meta.get("consolidacion") else []
    html = None
    if vers and fecha_referencia:
        v = _version_vigente(vers, fecha_referencia)
        if v is None:  # anterior a la primera versión: la inicial
            v = next((x for x in vers if x.get("inicial")), vers[-1])
        html = texto_version(idi, v["id"])
    return articulos_de_meta(meta, vers=vers, html=html, fecha_referencia=fecha_referencia)


def cargar_normas(path: Path = NORMAS_YAML) -> list[dict]:
    return yaml.safe_load(path.read_text(encoding="utf-8")).get("dogv", [])


def main(argv: list[str]) -> None:
    if argv[:1] == ["--buscar"]:
        desde, hasta, tipo, *texto = argv[1:]
        for r in buscar(desde, hasta, tuple(tipo.split(",")), " ".join(texto)):
            print(json.dumps(r, ensure_ascii=False))
        return
    ids = [n["id"] for n in cargar_normas()] if argv == ["--todas"] else argv
    if not ids:
        sys.exit("uso: python -m legal.dogv {DOGV-AAAA-NNNNN|URL|--todas|--buscar ...}")
    for i in ids:
        idi = resolver(i)
        meta = disposicion(idi)
        arts = articulos(idi)
        dest = guardar(metadatos(meta)["id_norma"], arts)
        print(f"{i}: {len(arts)} preceptos -> {dest}", file=sys.stderr)


if __name__ == "__main__":
    main(sys.argv[1:])
