"""Financiación pública de partidos y grupos políticos en la Comunitat Valenciana.

Tres bloques (ver ``docs/fuentes/financiacion_publica_partidos.md``):

**A. Subvenciones electorales de las elecciones a Les Corts (DOGV).** Para cada
elección (2015, 2019 y 2023) la Conselleria de Hacienda publica una orden con las
cuantías del art. 41 de la Ley 1/1987, Electoral Valenciana (euros por escaño y por voto),
el límite de gastos por habitante y por circunscripción y la fecha desde la que se pueden
pedir los anticipos. En 2019 una resolución de Hacienda amplió la línea S1643 y publicó
los anticipos por partido. Se leen con la API JSON del DOGV (``legal.dogv``); los PDF de
``/datos/`` están vetados por su robots.txt. Las concesiones y liquidaciones a cada
partido no se publican en el DOGV: están en la BDNS (tabla ``subvenciones``), igual que
la «Subvención gastos funcionamiento partidos políticos» anual de la Subsecretaría de
Justicia e Interior, que tampoco tiene orden ni resolución en el DOGV.

**B. Subvenciones a los grupos parlamentarios de Les Corts.** La disposición adicional
segunda de las bases de ejecución del presupuesto de Les Corts fija cada año la
subvención de cada grupo: una parte fija y otra variable por diputado (y, hasta 2024, por
contratación de personal). Se publica en el *Butlletí Oficial de Les Corts Valencianes*
(BOCV), que se descarga con la API de ``cortsvalencianes.es`` ya usada en
``ingest.declaraciones_bienes``. El portal de transparencia de Les Corts publica además
las cuentas de cada grupo (inventario de documentos, sin extraer cifras: muchos son
escaneados).

**C. Dotaciones a los grupos políticos locales (art. 73.3 LRBRL).**

- **Ayuntamiento de València** (46250): informes anuales de la Intervención General sobre
  la justificación de las dotaciones, con el importe asignado y el justificado por grupo
  (y su NIF) y, desde 2019, la tabla de componente fijo y variable por concejal.
- **Diputación de Alicante** (DIP03): hojas de cálculo anuales de su portal de
  transparencia (``abierta.diputacionalicante.es``) con lo presupuestado, solicitado,
  renunciado, reintegrado y abonado por grupo.
- **Ayuntamiento de Alicante** (03014): acuerdo de la Junta de Gobierno con el reparto
  por grupo (fijo por grupo y variable por concejal) y bases de ejecución.
- **Diputación de Valencia** (DIP46): solo publica el crédito total de la aplicación
  91201 «Funcionament dels grups polítics» en el presupuesto de gastos.

Solo se guardan entidades (grupos, partidos, administraciones): ningún dato de personas.

Uso:
    uv run python -m ingest.financiacion_publica_partidos            # todo
    uv run python -m ingest.financiacion_publica_partidos dogv corts locales
    uv run python -m ingest.financiacion_publica_partidos --sin-red  # reprocesa data/raw
"""

from __future__ import annotations

import datetime as dt
import html as htmlmod
import json
import re
import shutil
import subprocess
import sys
import time
import unicodedata
from pathlib import Path
from urllib.parse import unquote, urljoin

import polars as pl

from ingest import http

RAW = http.RAW_DIR / "financiacion_publica_partidos"
SEMILLAS = http.RAW_DIR.parent / "semillas" / "financiacion_publica_partidos"
PDFTOTEXT = shutil.which("pdftotext") or "/opt/homebrew/bin/pdftotext"
PAUSA = 1.1  # s entre peticiones (robots.txt sin Crawl-delay)
PAUSA_ALICANTE = 10.0  # www.alicante.es declara Crawl-delay: 10

# --------------------------------------------------------------------------- #
# Utilidades
# --------------------------------------------------------------------------- #
_NUM = r"\d{1,3}(?:[.,]\d{3})*[.,]\d{2}|\d+[.,]\d{2}"


def euros(s: str | None) -> float | None:
    """'1.234.567,89' -> 1234567.89. Tolera erratas del DOGV/BOCV: '155.762.46'
    (punto decimal) y '1,056,24' (coma de miles): el último separador es el decimal."""
    if s is None:
        return None
    s = str(s).strip().replace("€", "").replace(" ", "").rstrip(".")
    m = re.fullmatch(r"(\d[\d.,]*?)([.,])(\d{2})", s)
    if not m:
        try:
            return float(s.replace(".", "").replace(",", "."))
        except ValueError:
            return None
    return float(re.sub(r"[.,]", "", m.group(1)) + "." + m.group(3))


def _sin_acentos(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c))


def _plano(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip()


def texto_pdf(pdf: Path) -> str:
    r = subprocess.run([PDFTOTEXT, "-layout", str(pdf), "-"], capture_output=True, check=False)
    return r.stdout.decode("utf-8", "replace")


# Partido a partir del nombre del grupo (clave corta y estable).
_PARTIDOS = [
    (r"\bPOPULAR\b|\bPARTIDO POPULAR\b|^PP\b|\bPP\b", "PP"),
    (r"SOCIALISTA|\bPSOE\b|\bPSPV\b", "PSOE"),
    (r"COMPROM", "Compromís"),
    (r"CIUDADAN|CIUTADANS|\bCS\b|\bCDS\b", "Cs"),
    (r"\bVOX\b", "Vox"),
    (r"PODEM|PODEMOS|UNIDES|UNIDAS", "Podemos"),
    (r"ESQUERRA UNIDA|\bEUPV\b|\bEU\b", "EUPV"),
    (r"VALENCIA EN COMU|VALENCIA EN COMUN", "València en Comú"),
]


def partido_de(grupo: str | None) -> str | None:
    if not grupo:
        return None
    g = _sin_acentos(grupo).upper()
    for pat, p in _PARTIDOS:
        if re.search(pat, g):
            return p
    return None


def _nif(s: str | None) -> str | None:
    if not s:
        return None
    m = re.search(r"\b([A-Z])-?(\d{7,8}[A-Z0-9]?)\b", s)
    return f"{m.group(1)}{m.group(2)}" if m else None


def _pausa(segundos: float = PAUSA) -> None:
    time.sleep(segundos)


def descargar(url: str, dest: Path, *, pausa: float = PAUSA, overwrite: bool = False) -> Path:
    """Descarga ``url`` a ``dest`` (en data/raw) con ``ingest.http`` y una pausa previa."""
    if dest.exists() and dest.stat().st_size > 0 and not overwrite:
        return dest
    _pausa(pausa)
    return http.download(url, dest, overwrite=True)


def pagina(url: str, dest: Path, *, pausa: float = PAUSA) -> str:
    """HTML de una página, guardado en data/raw."""
    if not dest.exists():
        _pausa(pausa)
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(http.get(url, cache=False))
    return dest.read_text(encoding="utf-8", errors="replace")


def enlaces(html: str, base: str) -> list[tuple[str, str]]:
    """(url absoluta, texto) de los <a> de una página."""
    out = []
    for href, txt in re.findall(r'<a[^>]*href="([^"]+)"[^>]*>(.*?)</a>', html, re.S):
        t = _plano(htmlmod.unescape(re.sub(r"<[^>]+>", " ", txt)))
        out.append((urljoin(base, htmlmod.unescape(href)), t))
    return out


def _nombre_fichero(url: str, sufijo: str = "") -> str:
    base = unquote(unquote(url.split("?")[0].rstrip("/")))
    partes = [p for p in base.split("/") if p]
    nombre = partes[-1]
    # Liferay (valencia.es): /documents/<grupo>/<carpeta>/<nombre.pdf>/<uuid>
    if re.fullmatch(r"[0-9a-f-]{36}", nombre) and len(partes) > 1:
        nombre = partes[-2]
    nombre = re.sub(r"[^\w.\-]+", "_", _sin_acentos(nombre))[:120]
    if sufijo and not nombre.lower().endswith(sufijo):
        nombre += sufijo
    return nombre


# --------------------------------------------------------------------------- #
# A. DOGV: subvenciones electorales de Les Corts
# --------------------------------------------------------------------------- #
ELECCIONES = {2015: "2015-05-24", 2019: "2019-04-28", 2023: "2023-05-28"}
# Disposiciones conocidas (se completan con una búsqueda en la API del DOGV).
DOGV_SIGNATURAS = ("2015/3035", "2019/2464", "2019/3520", "2023/3817")
DOGV_BUSQUEDAS = ("gastos electorales", "partidos políticos para gastos electorales")

COLS_ELECTORALES = [
    "eleccion",
    "fecha_eleccion",
    "ambito",
    "partido",
    "beneficiario",
    "concepto",
    "importe",
    "unidad",
    "detalle",
    "tipo_disposicion",
    "signatura",
    "fecha_publicacion",
    "url",
]


def _dogv_html_a_texto(html: str) -> str:
    from lxml import html as lhtml

    doc = lhtml.fromstring(f"<div>{html}</div>")
    for br in doc.iter("br"):
        br.tail = "\n" + (br.tail or "")
    for el in doc.iter("p", "tr", "li", "div", "h1", "h2", "h3"):
        el.tail = "\n" + (el.tail or "")
    for el in doc.iter("td", "th"):
        el.tail = "\t" + (el.tail or "")
    return doc.text_content()


def _eleccion_de(texto: str, fecha_pub: str | None) -> int | None:
    a = int(fecha_pub[:4]) if fecha_pub else None
    if a in ELECCIONES:
        return a
    m = re.search(r"elecciones a (?:les|las) Cort\w* (?:de |del )?(\d{4})", texto, re.I)
    return int(m.group(1)) if m else a


def _fila(
    eleccion,
    ambito,
    concepto,
    importe,
    unidad,
    meta,
    *,
    partido=None,
    beneficiario=None,
    detalle=None,
) -> dict:
    return {
        "eleccion": eleccion,
        "fecha_eleccion": dt.date.fromisoformat(ELECCIONES[eleccion])
        if eleccion in ELECCIONES
        else None,
        "ambito": ambito,
        "partido": partido,
        "beneficiario": beneficiario,
        "concepto": concepto,
        "importe": importe,
        "unidad": unidad,
        "detalle": detalle,
        **meta,
    }


def parse_orden_electoral(texto: str, meta: dict) -> list[dict]:
    """Cuantías de una orden de Hacienda de las elecciones a Les Corts (art. 40-42 de la
    Ley 1/1987): límite de gasto, anticipos y bases de cálculo de la subvención."""
    t = texto.replace("\xa0", " ")
    elec = _eleccion_de(t, meta.get("fecha_publicacion"))
    cv = "Comunitat Valenciana"
    out: list[dict] = []
    m = re.search(rf"multiplicar,?\s*por\s*({_NUM})", t)
    if m:
        out.append(
            _fila(
                elec,
                cv,
                "limite_gasto_por_habitante",
                euros(m.group(1)),
                "€/habitante",
                meta,
                detalle="por circunscripción con candidatura, sobre la población",
            )
        )
    for prov in ("Alicante", "Castellón", "Valencia"):
        m = re.search(rf"{prov}\s*:\s*({_NUM})\s*(?:euros|€)", t)
        if m:
            out.append(
                _fila(elec, prov, "limite_gasto_circunscripcion", euros(m.group(1)), "€", meta)
            )
    m = re.search(r"a partir del d[ií]a (\d{1,2}) de (\w+) de (\d{4})", t)
    if m:
        out.append(
            _fila(
                elec,
                cv,
                "anticipos_disponibles_desde",
                None,
                None,
                meta,
                detalle=f"{m.group(1)} de {m.group(2)} de {m.group(3)}",
            )
        )
    pats = {
        "subvencion_por_escano": rf"a\)\s*({_NUM})\s*euros por esca",
        "subvencion_por_voto_candidatura_con_escano": rf"b\)\s*({_NUM})\s*euros por voto",
        "subvencion_por_voto_3pct": rf"c\)\s*({_NUM})\s*euros por cada voto",
    }
    for concepto, pat in pats.items():
        m = re.search(pat, t)
        if m:
            unidad = "€/escaño" if concepto == "subvencion_por_escano" else "€/voto"
            out.append(_fila(elec, cv, concepto, euros(m.group(1)), unidad, meta))
    m = re.search(r"l[ií]nea de subvenci[oó]n\s*([A-Z]\d{4,7})", t)
    if m:
        out.append(_fila(elec, cv, "linea_presupuestaria", None, None, meta, detalle=m.group(1)))
    return out


def parse_resolucion_anticipos(texto: str, meta: dict) -> list[dict]:
    """Dotación de la línea de subvenciones electorales y anticipos por partido (tablas
    «Beneficiario / Importe inicial / Aumento / Importe modificado»)."""
    t = texto.replace("\xa0", " ")
    elec = _eleccion_de(t, meta.get("fecha_publicacion"))
    cv = "Comunitat Valenciana"
    out: list[dict] = []
    m = re.search(rf"importe total de los anticipos a\s*({_NUM})", t)
    if m:
        out.append(_fila(elec, cv, "anticipos_total", euros(m.group(1)), "€", meta))
    en_tabla = False
    for linea in t.splitlines():
        celdas = [c.strip() for c in re.split(r"\t+|\s{3,}", linea) if c.strip()]
        if not celdas:
            continue
        if celdas[0].lower().startswith("beneficiario"):
            en_tabla = True
            continue
        if not en_tabla:
            m = re.match(r"^S\d{4}$", celdas[0])
            nums = [c for c in celdas[1:] if re.fullmatch(_NUM, c)]
            if m and len(nums) == 3:
                for conc, v in zip(
                    ("dotacion_linea_inicial", "dotacion_linea_aumento", "dotacion_linea"),
                    nums,
                    strict=True,
                ):
                    out.append(_fila(elec, cv, conc, euros(v), "€", meta, detalle=celdas[0]))
            continue
        nums = [c for c in celdas[1:] if re.fullmatch(_NUM, c)]
        if len(nums) != 3:
            if out and not nums:
                en_tabla = False
            continue
        nombre = celdas[0]
        if nombre.lower().startswith("total"):
            en_tabla = False
            continue
        for conc, v in zip(("anticipo_inicial", "anticipo_aumento", "anticipo"), nums, strict=True):
            out.append(
                _fila(
                    elec,
                    cv,
                    conc,
                    euros(v),
                    "€",
                    meta,
                    partido=partido_de(nombre),
                    beneficiario=nombre,
                )
            )
    return out


def parse_disposicion_electoral(disp: dict) -> list[dict]:
    """Filas de una disposición del DOGV (JSON de ``/disposicion/{id}``)."""
    from legal import dogv

    sig = disp.get("codigoInsercion")
    titulo = _plano(disp.get("titulo") or "")
    meta = {
        "tipo_disposicion": titulo.split(" ")[0].upper() if titulo else None,
        "signatura": sig,
        "fecha_publicacion": dogv._iso(disp.get("fechaPublicacion")),
        "url": dogv.url_oficial(sig) if sig else None,
    }
    texto = _dogv_html_a_texto(disp.get("texto") or "")
    if re.search(r"(?i)cantidades actualizadas para el c[aá]lculo de subvenciones", titulo):
        filas = parse_orden_electoral(texto, meta)
    elif re.search(r"(?i)partidos pol[ií]ticos", titulo):
        filas = parse_resolucion_anticipos(texto, meta)
    else:
        filas = []
    for f in filas:
        f["fecha_publicacion"] = (
            dt.date.fromisoformat(f["fecha_publicacion"]) if f["fecha_publicacion"] else None
        )
    return filas


def descargar_dogv(destino: Path = RAW / "dogv") -> list[Path]:
    from legal import dogv

    destino.mkdir(parents=True, exist_ok=True)
    sigs = set(DOGV_SIGNATURAS)
    for q in DOGV_BUSQUEDAS:
        try:
            for r in dogv.buscar("2014-01-01", dt.date.today(), tipos=(), texto=q):
                if r["signatura"] and re.search(
                    r"(?i)gastos electorales|partidos pol[ií]ticos", r["titulo"]
                ):
                    sigs.add(r["signatura"])
        except Exception as e:  # la búsqueda es solo un complemento
            print(f"  DOGV búsqueda {q!r}: {e}", file=sys.stderr)
        _pausa()
    out = []
    for sig in sorted(sigs):
        f = destino / f"{sig.replace('/', '_')}.json"
        if not f.exists():
            _pausa()
            disp = dogv.disposicion(dogv.resolver(sig))
            f.write_text(json.dumps(disp, ensure_ascii=False), encoding="utf-8")
        out.append(f)
    return out


def procesar_dogv(origen: Path = RAW / "dogv") -> pl.DataFrame:
    filas: list[dict] = []
    for f in sorted(origen.glob("*.json")):
        filas += parse_disposicion_electoral(json.loads(f.read_text(encoding="utf-8")))
    return _df(filas, COLS_ELECTORALES)


# --------------------------------------------------------------------------- #
# B. Les Corts: subvenciones a los grupos parlamentarios
# --------------------------------------------------------------------------- #
CORTS = "https://www.cortsvalencianes.es"
# Inventario histórico para reproducir los BOCV originales. La actualización mensual
# busca los ejercicios nuevos en el portal de Les Corts con ingest.dotaciones.
# (búsqueda «presupuesto» en la API del BOCV, 13-12-2026).
BOCV_PRESUPUESTOS = {
    2016: "IX00041000",
    2017: "IX00141000",
    2018: "IX00237000",
    2019: "IX00323000",
    2020: "X00040000",
    2021: "X00122000",
    2022: "X00204000",
    2023: "X00292000",
    2024: "XI00026000",
    2025: "XI00101000",
    2026: "XI00177000",
}
CORTS_GRUPOS_CUENTAS = (
    "popular",
    "socialista",
    "compromis",
    "vox",
    "podemos",
    "ciudadanos",
)
COLS_GRUPOS = [
    "ejercicio",
    "periodo",
    "grupo",
    "partido",
    "nif",
    "diputados",
    "concepto",
    "importe_unitario_mes",
    "importe_mensual",
    "importe_periodo",
    "idioma",
    "fuente",
    "url",
]
COLS_CUENTAS = ["grupo", "partido", "ejercicio", "documento", "url"]

_RE_GRUPO_CAB = re.compile(
    r"^\s*GRUP(?:O)?\s+PARLAMENTARI(?:O)?\s+(.+?)\s{2,}(20\d\d)\s+(20\d\d)\s*$", re.I
)
_RE_IMPORTES = re.compile(rf"({_NUM})\s*€\s+({_NUM})\s*€\s*$")
_RE_DIP = re.compile(rf"\((\d+)\s*dip\.?\s*[X×x]?\s*({_NUM}|\d{{1,3}}(?:\.\d{{3}})+|\d+)\s*€", re.I)


def parse_subvenciones_grupos(texto: str, ejercicio: int | None = None) -> list[dict]:
    """Tablas «SUBVENCIÓN GRUPOS PARLAMENTARIOS» de las bases de ejecución (castellano
    y valenciano). Devuelve una fila por grupo y concepto."""
    lineas = texto.splitlines()
    out: list[dict] = []
    i = 0
    while i < len(lineas):
        m = _RE_GRUPO_CAB.match(lineas[i])
        if not m:
            i += 1
            continue
        nombre = _plano(m.group(1))
        idioma = "es" if re.match(r"(?i)\s*GRUPO\b", lineas[i]) else "va"
        anyo = int(m.group(2))
        grupo = {"nif": None, "periodo": "anual", "filas": []}
        j = i + 1
        pendiente: tuple[str, re.Match | None] | None = None
        while j < len(lineas) and j < i + 25:
            ln = lineas[j]
            if _RE_GRUPO_CAB.match(ln):
                break
            if re.search(r"\bCIF\b", ln):
                grupo["nif"] = _nif(ln)
                mp = re.search(r"(?i)(hasta|fins a)\s+(\d{2}/\d{2}/\d{4})", ln)
                if mp:
                    grupo["periodo"] = f"hasta {mp.group(2)}"
            low = _sin_acentos(ln).lower()
            concepto = None
            if re.search(r"subvencio[n]?\s+fi(ja|xa)", low):
                concepto = "fija"
            elif re.search(r"(nombre de diputats|numero de diputados)", low):
                concepto = "variable_diputados"
            elif re.search(r"contrac?tacio[n]? de personal", low):
                concepto = "variable_personal"
            elif re.search(r"^\s*totale?s?\b", low.strip()) or re.search(
                r"\btotals?\b|\btotales\b", low
            ):
                concepto = "total"
            imp = _RE_IMPORTES.search(ln)
            if concepto and not imp:
                pendiente = (concepto, _RE_DIP.search(ln))
            elif imp and (concepto or pendiente):
                if not concepto and pendiente:
                    concepto, dip = pendiente
                else:
                    dip = _RE_DIP.search(ln)
                grupo["filas"].append((concepto, dip, imp))
                pendiente = None
                if concepto == "total":
                    break
            j += 1
        for concepto, dip, imp in grupo["filas"]:
            out.append(
                {
                    "ejercicio": ejercicio or anyo,
                    "periodo": grupo["periodo"],
                    "grupo": nombre,
                    "partido": partido_de(nombre),
                    "nif": grupo["nif"],
                    "diputados": int(dip.group(1)) if dip else None,
                    "concepto": concepto,
                    "importe_unitario_mes": euros(dip.group(2)) if dip else None,
                    "importe_mensual": euros(imp.group(1)),
                    "importe_periodo": euros(imp.group(2)),
                    "idioma": idioma,
                }
            )
        i = j if j > i else i + 1
    # Completa el número de diputados en todas las filas del grupo.
    dips = {
        (r["ejercicio"], r["periodo"], r["nif"] or r["grupo"]): r["diputados"]
        for r in out
        if r["diputados"]
    }
    for r in out:
        r["diputados"] = r["diputados"] or dips.get(
            (r["ejercicio"], r["periodo"], r["nif"] or r["grupo"])
        )
    return _dedup_idiomas(out)


def _dedup_idiomas(filas: list[dict]) -> list[dict]:
    """Si una tabla aparece en castellano y en valenciano, se queda la castellana."""

    def clave(r):
        return (r["ejercicio"], r["periodo"], r["nif"] or r["partido"] or r["grupo"], r["concepto"])

    es = {clave(r) for r in filas if r["idioma"] == "es"}
    vistos: set = set()
    out = []
    for r in filas:
        k = clave(r)
        if (r["idioma"] == "va" and k in es) or k in vistos:
            continue
        vistos.add(k)
        out.append(r)
    return out


def descargar_corts(destino: Path = RAW / "corts") -> None:
    from ingest import declaraciones_bienes as db

    (destino / "bocv").mkdir(parents=True, exist_ok=True)
    for id_bocv in BOCV_PRESUPUESTOS.values():
        try:
            db.descargar_pdf(id_bocv, destino / "bocv")
        except Exception as e:
            print(f"  BOCV {id_bocv}: {e}", file=sys.stderr)
    for g in CORTS_GRUPOS_CUENTAS:
        url = f"{CORTS}/es/parlament-obert/transparencia/organizacion/gp/gastos/{g}"
        try:
            pagina(url, destino / "cuentas" / f"{g}.html")
        except Exception as e:
            print(f"  Les Corts {g}: {e}", file=sys.stderr)


def parse_cuentas_grupo(html: str, grupo: str) -> list[dict]:
    """Inventario de documentos de cuentas de un grupo en el portal de Les Corts."""
    m = re.search(r'id="main-content".*?<footer', html, re.S)
    cuerpo = m.group(0) if m else html
    out = []
    for url, txt in enlaces(cuerpo, CORTS):
        if "/sites/default/files/" not in url:
            continue
        a = re.search(r"(20\d\d)", txt)
        out.append(
            {
                "grupo": f"GP {grupo.capitalize()}",
                "partido": partido_de(grupo),
                "ejercicio": int(a.group(1)) if a else None,
                "documento": txt,
                "url": url,
            }
        )
    return out


def procesar_corts(origen: Path = RAW / "corts") -> tuple[pl.DataFrame, pl.DataFrame]:
    filas: list[dict] = []
    for ejercicio, id_bocv in BOCV_PRESUPUESTOS.items():
        pdf = origen / "bocv" / f"{id_bocv}.pdf"
        if not pdf.exists():
            continue
        for r in parse_subvenciones_grupos(texto_pdf(pdf)):
            if r["ejercicio"] != ejercicio:
                continue  # tablas de otros ejercicios citadas en el mismo número
            r["fuente"] = f"BOCV {id_bocv}"
            r["url"] = f"{CORTS}/publicaciones-CV/obtenerPdfBO?f_id_bocv={id_bocv}&idioma=es_ES"
            filas.append(r)
    cuentas: list[dict] = []
    for g in CORTS_GRUPOS_CUENTAS:
        f = origen / "cuentas" / f"{g}.html"
        if f.exists():
            cuentas += parse_cuentas_grupo(f.read_text(encoding="utf-8", errors="replace"), g)
    return _df(filas, COLS_GRUPOS), _df(cuentas, COLS_CUENTAS)


# --------------------------------------------------------------------------- #
# C. Dotaciones a grupos políticos locales
# --------------------------------------------------------------------------- #
COLS_LOCALES = [
    "administracion",
    "codigo_ine",
    "nombre_administracion",
    "ejercicio",
    "periodo",
    "grupo",
    "partido",
    "nif",
    "concejales",
    "concepto",
    "importe",
    "criterio_fijo",
    "criterio_variable",
    "criterio_variable_unidad",
    "fuente",
    "url",
]

# --- Ayuntamiento de València ---------------------------------------------- #
VLC = "https://www.valencia.es"
VLC_PAGINAS = {
    "2023-2027": f"{VLC}/es/cas/dotacion-economica-grupos-pol%C3%ADticos",
    "2019-2022": f"{VLC}/es/cas/dotacion-economica-grupos-pol%C3%ADticos/-/content/"
    "pleno-dotaci%C3%B3n-econ%C3%B3mica-grupos-pol%C3%ADticos",
    "2012-2018": f"{VLC}/es/cas/dotacion-economica-grupos-pol%C3%ADticos/-/content/"
    "pleno-dotaci%C3%B3n-econ%C3%B3mica-grupos-pol%C3%ADticos.-hist%C3%B3rico",
}

_RE_LINEA_IMPORTE = re.compile(rf"({_NUM})\s*€?\s*\.?\s*$")
_RE_CIF = re.compile(r"\(?\s*(?:CIF\s*)?\b([VG])-?(\d{8})\b\s*\)?")
_RE_NUMERADO = re.compile(rf"^\s*\d\.\s*(Grup\w*\s[^:]+?):\s*({_NUM})\s*€\s*\.?\s*$")


def _limpia_grupo(s: str) -> str:
    s = re.sub(r"[.…_·]{2,}.*$", "", s)
    s = re.sub(r"^\s*(?:-|–|\d+\s*[.)-])\s*", "", s)
    s = re.sub(r"\(?\s*CIF\s*[VG]-?\d{8}\s*\)?", "", s)
    s = re.sub(r"\(?\s*\b[VG]-?\d{8}\b\s*\)?", "", s)
    s = re.sub(r"\s\d[\d.,€()*+\s]*$", "", s)  # columnas numéricas tras el nombre
    return _plano(s).strip(" .-–:")


def items_cif(texto: str) -> list[dict]:
    """Líneas «Grupo … (CIF V12345678) …… 12.345,67 €» con su posición. Tolera el nombre
    o el CIF partidos en la línea anterior o siguiente, el CIF delante del nombre y las
    listas numeradas sin CIF («1. Grupo Municipal …: 47.840,00 €»)."""
    lineas = texto.splitlines()
    out = []
    usados: set[int] = set()
    for i, ln in enumerate(lineas):
        m_imp = _RE_LINEA_IMPORTE.search(ln)
        if not m_imp or i in usados:
            continue
        if len(re.findall(_NUM, ln)) > 1 and not _RE_CIF.search(ln):
            continue  # «58.461,47 € y 58.143,53 €»: no es una lista simple
        num = _RE_NUMERADO.match(ln)
        cuerpo = ln[: m_imp.start()]
        cif = _RE_CIF.search(cuerpo)
        concejales = None
        if cif:
            antes, despues = cuerpo[: cif.start()], cuerpo[cif.end() :]
            m_conc = re.match(r"^\s*(\d{1,2})\s+\d", despues)
            if m_conc:
                concejales = int(m_conc.group(1))
            nombre = antes if _limpia_grupo(antes) else despues
        else:
            nombre = cuerpo
            for k in (1, 2):  # CIF solo en la línea siguiente («(CIF V98748080)»)
                if i + k < len(lineas):
                    sig = lineas[i + k].strip()
                    c2 = re.fullmatch(r"\(?\s*(?:CIF\s*)?([VG])-?(\d{8})\s*\)?", sig)
                    if c2:
                        cif = c2
                        usados.add(i + k)
                        break
                    if sig:
                        break
        if not cif and not num:
            continue
        nombre = _limpia_grupo(num.group(1) if num and not cif else nombre)
        prev = lineas[i - 1].strip() if i else ""
        if (
            prev
            and not _RE_LINEA_IMPORTE.search(prev)
            and not re.search(r"\s{4,}", prev)
            and re.match(r"^(?:\d+\.\s*)?Grup\w*\s", prev)
            and not re.match(r"(?i)^(?:\d+\.\s*)?grup", nombre)
        ):
            nombre = _limpia_grupo(prev + " " + nombre)
        if not nombre or re.match(r"(?i)total", nombre) or not re.search(r"[A-Za-z]{2}", nombre):
            continue
        out.append(
            {
                "linea": i,
                "grupo": nombre,
                "nif": f"{cif.group(1)}{cif.group(2)}" if cif else None,
                "concejales": concejales,
                "importe": euros(m_imp.group(1)),
            }
        )
    return out


def _bloques(items: list[dict], hueco: int = 8) -> list[list[dict]]:
    bloques: list[list[dict]] = []
    for it in items:
        if bloques and it["linea"] - bloques[-1][-1]["linea"] <= hueco:
            bloques[-1].append(it)
        else:
            bloques.append([it])
    return bloques


def _tipo_bloque(lineas: list[str], primera: int) -> str:
    """Asignado, justificado o reintegro según el texto que precede a la lista."""
    ctx = _sin_acentos(" ".join(lineas[max(0, primera - 12) : primera])).lower()
    if "reintegr" in ctx or "no justificad" in ctx or "devol" in ctx:
        return "reintegro"
    if "justificad" in ctx or "contabilizad" in ctx:
        return "justificado"
    if "saldo" in ctx or "tesoreria" in ctx or "ingresos y gastos" in ctx:
        return "otro"
    return "asignado"


_RE_FILA_CONCEJALES = re.compile(
    rf"^\s*([A-ZÀ-ÚÇ][A-ZÀ-ÚÇa-zà-úç .'\-]*?)\s*(?:\(\s*[VG]\d{{8}}\s*\))?\s+(\d{{1,2}})\s+"
    rf"((?:(?:{_NUM})\s*€?\s+){{1,3}})({_NUM})\s*€?\s*$"
)


def _une_filas_partidas(lineas: list[str]) -> list[str]:
    """Une filas de cuadro partidas en dos líneas: «POPULAR   4.304,03 €» seguida de
    «13   64.122,24 €   68.426,27 €» (València 2024)."""
    out = list(lineas)
    for i in range(len(out) - 1):
        m1 = re.match(rf"^\s*([A-ZÀ-ÚÇ][A-ZÀ-ÚÇ .'\-]+?)\s+({_NUM})\s*€?\s*$", out[i])
        m2 = re.match(rf"^\s*(\d{{1,2}})\s+((?:{_NUM})\s*€?\s+(?:{_NUM})\s*€?)\s*$", out[i + 1])
        if m1 and m2:
            out[i] = f"{m1.group(1)}  {m2.group(1)}  {m1.group(2)}  {m2.group(2)}"
            out[i + 1] = ""
    return out


def tabla_concejales(texto: str) -> list[dict]:
    """Filas «GRUPO  nº concejales  importe(s)  total» del primer cuadro de reparto. El
    componente fijo es la columna con el mismo importe en todos los grupos."""
    filas = []
    lineas = [re.sub(r"\(\*\)|\+", " ", ln) for ln in texto.splitlines()]
    for i, ln in enumerate(_une_filas_partidas(lineas)):
        m = _RE_FILA_CONCEJALES.match(ln)
        if not m:
            continue
        nombre = _plano(m.group(1))
        if re.match(r"(?i)totale?s?:?$", nombre) or not re.search(r"[A-Za-z]{2}", nombre):
            continue
        nums = [euros(x) for x in re.findall(_NUM, m.group(3))] + [euros(m.group(4))]
        filas.append(
            {
                "linea": i,
                "grupo": nombre,
                "nif": _nif(ln),
                "concejales": int(m.group(2)),
                "importes": nums,
            }
        )
    if not filas:
        return []
    bloque = [filas[0]]
    for f in filas[1:]:
        if f["linea"] - bloque[-1]["linea"] <= 4:
            bloque.append(f)
        else:
            break
    fijo = None
    completas = [f for f in bloque if len(f["importes"]) == max(len(x["importes"]) for x in bloque)]
    if len(completas) > 1:
        for c in range(len(completas[0]["importes"]) - 1):
            if len({f["importes"][c] for f in completas}) == 1:
                fijo = completas[0]["importes"][c]
                break
    return [
        {
            "linea": f["linea"],
            "grupo": f["grupo"],
            "nif": f["nif"],
            "concejales": f["concejales"],
            "fijo": fijo,
            "total": f["importes"][-1],
        }
        for f in bloque
    ]


_RE_PERIODO = re.compile(
    r"(?:desde el|del)\s+(\d{1,2}(?:/\d{1,2}| de \w+))\s*(?:\([^)]*\)\s*)?(?:de \d{4}\s*)?"
    r"(?:hasta el|hasta|al)\s+(\d{1,2}(?:/\d{1,2}(?:/\d{4})?| de \w+))",
    re.I,
)


def periodo_informe(texto: str, etiqueta: str = "") -> str:
    """Periodo cubierto por un informe («anual», «17 de junio-31 de diciembre»…), según
    su «Asunto»."""
    cab = _plano(texto[:3000])
    m = re.search(
        r"Asunto:(.*?)(?:INFORME|Informe\.|ANTECEDENTES|De conformidad|En cumpl)", cab, re.S
    )
    zona = m.group(1) if m else cab[:600]
    m = _RE_PERIODO.search(zona)
    if m:
        return f"{m.group(1)}-{m.group(2)}"
    m = re.search(r"(?i)hasta el (\d{1,2} de \w+)", zona)
    if m:
        return f"1 de enero-{m.group(1)}"
    m = re.search(r"(?i)desde el (\d{1,2} de \w+)", zona)
    if m:
        return f"{m.group(1)}-31 de diciembre"
    if re.search(r"(?i)fin(?:al)? (?:del )?mandato|finalizaci[oó]n del mandato", zona):
        return "hasta fin de mandato"
    return "anual"


def criterios_valencia(texto: str) -> tuple[float | None, float | None]:
    """Componente fijo anual y variable mensual por concejal: el último importe de las
    frases que los definen en los antecedentes (el actualizado)."""
    t = _plano(texto)
    corte = re.search(r"CONCLUSIONES|FUNDAMENTOS DE DERECHO\s", t)
    t = t[: corte.start()] if corte else t

    def ultimo(pat: str) -> float | None:
        vals = []
        for m in re.finditer(pat, t, re.I):
            vals += re.findall(rf"({_NUM})\s*€", t[m.start() : m.start() + 320])[:2]
        return euros(vals[-1]) if vals else None

    return ultimo(r"componente fijo anual"), ultimo(r"componente variable mensual")


def _segmentos(texto: str) -> list[str]:
    """Un PDF puede contener varios informes: se separan por su «Asunto:»."""
    posiciones = [m.start() for m in re.finditer(r"(?m)^\s*Asunto:", texto)]
    if len(posiciones) <= 1:
        return [texto]
    posiciones[0] = 0
    return [texto[a:b] for a, b in zip(posiciones, posiciones[1:] + [len(texto)], strict=True)]


def parse_informe_valencia(texto: str, ejercicio: int | None, etiqueta: str = "") -> list[dict]:
    """Importes por grupo de un informe de la Intervención General de València: asignado
    (con concejales y criterio fijo/variable), justificado y reintegrado."""
    out = []
    for seg in _segmentos(texto):
        a = re.search(r"Presupuesto Municipal (?:de |para )?(20\d\d)", seg[:3000])
        ej = int(a.group(1)) if a else ejercicio
        out += _parse_segmento_valencia(seg, ej, etiqueta)
    return out


def _parse_segmento_valencia(texto: str, ejercicio: int | None, etiqueta: str) -> list[dict]:
    lineas = texto.splitlines()
    periodo = periodo_informe(texto, etiqueta)
    fijo, var = criterios_valencia(texto)
    tabla = tabla_concejales(texto)
    porp_tabla = {partido_de(t["grupo"]) or t["grupo"]: t for t in tabla}
    bloques: dict[str, list[dict]] = {}
    for bl in _bloques(items_cif(texto)):
        tipo = _tipo_bloque(lineas, bl[0]["linea"])
        if tipo != "otro":
            bloques.setdefault(tipo, bl)  # el primer bloque de cada tipo
    nifs = {partido_de(it["grupo"]): it["nif"] for bl in bloques.values() for it in bl if it["nif"]}
    base = {"ejercicio": ejercicio, "periodo": periodo}
    out = []
    # Asignado: cuadro de reparto (con concejales) y, para los grupos que falten en él
    # (filas partidas en el PDF), la lista con CIF.
    asignados = {}
    for t in tabla:
        p = partido_de(t["grupo"]) or t["grupo"]
        asignados[p] = {
            "grupo": t["grupo"],
            "nif": t["nif"] or nifs.get(p),
            "concejales": t["concejales"],
            "importe": t["total"],
            "fijo": t["fijo"],
        }
    for it in bloques.get("asignado", []):
        p = partido_de(it["grupo"]) or it["grupo"]
        if p in asignados:
            asignados[p]["nif"] = asignados[p]["nif"] or it["nif"]
            continue
        t = porp_tabla.get(p, {})
        asignados[p] = {
            "grupo": it["grupo"],
            "nif": it["nif"],
            "concejales": it["concejales"] or t.get("concejales"),
            "importe": it["importe"],
            "fijo": None,
        }
    fijo_tabla = next((a["fijo"] for a in asignados.values() if a["fijo"] is not None), None)
    for a in asignados.values():
        out.append(
            {
                **base,
                "grupo": a["grupo"],
                "partido": partido_de(a["grupo"]),
                "nif": a["nif"],
                "concejales": a["concejales"],
                "concepto": "asignado",
                "importe": a["importe"],
                "criterio_fijo": a["fijo"] if a["fijo"] is not None else (fijo_tabla or fijo),
                "criterio_variable": var,
                "criterio_variable_unidad": "€/concejal/mes" if var else None,
            }
        )
    for tipo in ("justificado", "reintegro"):
        for it in bloques.get(tipo, []):
            p = partido_de(it["grupo"])
            out.append(
                {
                    **base,
                    "grupo": it["grupo"],
                    "partido": p,
                    "nif": it["nif"] or nifs.get(p),
                    "concejales": None,
                    "concepto": tipo,
                    "importe": it["importe"],
                    "criterio_fijo": None,
                    "criterio_variable": None,
                    "criterio_variable_unidad": None,
                }
            )
    return out


def _es_informe_vlc(texto_enlace: str) -> bool:
    return bool(re.search(r"(?i)informe de la intervenci", texto_enlace))


def descargar_valencia(destino: Path = RAW / "valencia") -> None:
    destino.mkdir(parents=True, exist_ok=True)
    indice = []
    for clave, url in VLC_PAGINAS.items():
        try:
            html = pagina(url, destino / f"pagina_{clave}.html")
        except Exception as e:
            print(f"  València {clave}: {e}", file=sys.stderr)
            continue
        for u, t in enlaces(html, VLC):
            if "/documents/" not in u or not _es_informe_vlc(t):
                continue
            u = u.split("?t=")[0]
            nombre = _nombre_fichero(u, ".pdf")
            indice.append({"url": u, "etiqueta": t, "fichero": nombre, "pagina": clave})
    vistos = set()
    for d in indice:
        if d["url"] in vistos:
            continue
        vistos.add(d["url"])
        try:
            descargar(d["url"], destino / "informes" / d["fichero"])
        except Exception as e:
            print(f"  València {d['url']}: {e}", file=sys.stderr)
    (destino / "indice.json").write_text(
        json.dumps(indice, ensure_ascii=False, indent=1), encoding="utf-8"
    )


def _ejercicio_vlc(etiqueta: str, fichero: str, texto: str) -> int | None:
    m = re.search(r"(20\d\d)", etiqueta) or re.search(r"(20\d\d)", fichero)
    if m:
        return int(m.group(1))
    m = re.search(r"Presupuesto Municipal (?:de |para )?(20\d\d)", texto)
    return int(m.group(1)) if m else None


def procesar_valencia(origen: Path = RAW / "valencia") -> list[dict]:
    f = origen / "indice.json"
    if not f.exists():
        return []
    filas = []
    vistos: set[str] = set()
    claves: set[tuple] = set()
    indice = json.loads(f.read_text(encoding="utf-8"))
    indice.sort(
        key=lambda d: (
            _ejercicio_vlc(d["etiqueta"], d["fichero"], "") or 0,
            "desde" in d["etiqueta"]
            or "-II" in d["etiqueta"]
            or "17-6" in d["fichero"]
            or "20200615" in d["fichero"],
        )
    )
    for d in indice:
        pdf = origen / "informes" / d["fichero"]
        if d["url"] in vistos or not pdf.exists():
            continue
        vistos.add(d["url"])
        texto = texto_pdf(pdf)
        if not texto.strip():
            print(f"  València: sin capa de texto {pdf.name}", file=sys.stderr)
            continue
        ej = _ejercicio_vlc(d["etiqueta"], d["fichero"], texto)
        for r in parse_informe_valencia(texto, ej, d["etiqueta"]):
            r.update(
                administracion="46250",
                codigo_ine="46250",
                nombre_administracion="Ayuntamiento de València",
                fuente=f"Intervención General: {d['etiqueta']}",
                url=d["url"],
            )
            k = (r["ejercicio"], r["periodo"], r["partido"] or r["grupo"], r["concepto"])
            k2 = (r["partido"] or r["grupo"], r["concepto"], r["importe"])
            if r["concepto"] != "asignado" and k2 in claves:
                continue  # lista de un ejercicio anterior citada en otro informe
            claves.add(k2)
            if k not in claves:  # un informe puede repetirse dentro de otro PDF
                claves.add(k)
                filas.append(r)
    return filas


# --- Diputación de Alicante ------------------------------------------------- #
DIPA = "https://abierta.diputacionalicante.es"
DIPA_PAGINA = f"{DIPA}/informacion-institucional-y-organizativa/grupos-politicos/"

_DIPA_COLUMNAS = {
    "presupuest": "presupuestado",
    "correspondiente": "presupuestado",
    "solicitad": "solicitado",
    "renunciad": "renunciado",
    "reintegr": "reintegrado",
    "abonad": "abonado",
    "dotacion economica": "dotacion_neta",
}
_RE_FECHAS = re.compile(r"(\d{2}/\d{2}/\d{4})\s*hasta\s*(\d{2}/\d{2}/\d{4})")


def parse_xlsx_dipa(filas_hoja: list[list], ejercicio: int | None = None) -> list[dict]:
    """Tablas de una hoja de dotaciones de la Diputación de Alicante. Cada tabla empieza
    con un título «DOTACIÓN ECONÓMICA … AÑO 2017» o «… 01/01/2019 hasta 18/07/2019» y una
    cabecera «Grupo Político | …»."""
    out = []
    periodo, anyo, cols = "anual", ejercicio, None
    for fila in filas_hoja:
        celdas = ["" if c is None else str(c) for c in fila]
        no_vacias = [c for c in celdas if c.strip()]
        if not no_vacias:
            continue
        primera = _sin_acentos(no_vacias[0]).lower()
        if primera.startswith("dotacion economica"):
            m = _RE_FECHAS.search(no_vacias[0])
            if m:
                periodo = f"{m.group(1)}-{m.group(2)}"
                anyo = int(m.group(2)[-4:])
            else:
                periodo = "anual"
                a = re.search(r"(20\d\d)", no_vacias[0])
                anyo = int(a.group(1)) if a else anyo
            cols = None
            continue
        if primera.startswith("grupo politico"):
            cols = {}
            for k, c in enumerate(celdas):
                cn = _sin_acentos(c).lower().replace("\n", " ")
                for clave, concepto in _DIPA_COLUMNAS.items():
                    if clave in cn and concepto not in cols.values():
                        cols[k] = concepto
                        break
            continue
        if cols is None or not primera.startswith("grupo"):
            continue
        idx_grupo = next(k for k, c in enumerate(celdas) if c.strip())
        grupo = _plano(re.sub(r"\(\*+\)", "", celdas[idx_grupo]))
        for k, concepto in cols.items():
            v = fila[k] if k < len(fila) else None
            if isinstance(v, str):
                v = euros(v)
            if v is None:
                continue
            out.append(
                {
                    "ejercicio": anyo,
                    "periodo": periodo,
                    "grupo": grupo,
                    "partido": partido_de(grupo),
                    "concepto": concepto,
                    "importe": round(float(v), 2),
                }
            )
    return out


def descargar_dipa(destino: Path = RAW / "diputacion_alicante") -> None:
    destino.mkdir(parents=True, exist_ok=True)
    try:
        html = pagina(DIPA_PAGINA, destino / "grupos_politicos.html")
    except Exception as e:
        print(f"  Diputación de Alicante: {e}", file=sys.stderr)
        return
    for u, _t in enlaces(html, DIPA):
        if u.lower().endswith(".xlsx") and re.search(r"(?i)dot", u):
            descargar(u, destino / _nombre_fichero(u))


def procesar_dipa(origen: Path = RAW / "diputacion_alicante") -> list[dict]:
    import openpyxl

    filas = []
    for f in sorted(origen.glob("*.xlsx")):
        wb = openpyxl.load_workbook(f, data_only=True, read_only=True)
        a = re.search(r"(20\d\d)", f.name)
        for ws in wb.worksheets:
            for r in parse_xlsx_dipa(
                [list(x) for x in ws.iter_rows(values_only=True)], int(a.group(1)) if a else None
            ):
                r.update(
                    administracion="DIP03",
                    codigo_ine=None,
                    nombre_administracion="Diputación de Alicante",
                    nif=None,
                    concejales=None,
                    criterio_fijo=None,
                    criterio_variable=None,
                    criterio_variable_unidad=None,
                    fuente="Portal de transparencia (Presidencia)",
                    url=f"{DIPA}/wp-content/uploads/{f.name}",
                )
                filas.append(r)
    return filas


# --- Ayuntamiento de Alicante ----------------------------------------------- #
ALC = "https://www.alicante.es/sites/default/files/documentos"
# Inventario histórico. ingest.dotaciones sigue los certificados publicados después.
# Documentos localizados en www.alicante.es (Crawl-delay: 10).
ALC_DOCUMENTOS = {
    "reparto_2026": f"{ALC}/202610/certificado-junta-gobierno-local.pdf",
    "bases_2025": f"{ALC}/202504/05-bases-ejecucion.pdf",
    "bases_2024": f"{ALC}/202403/bases-ejecucion.pdf",
}


def parse_reparto_alicante(texto: str) -> list[dict]:
    """Cuadro «GRUPO MUNICIPAL  Nº CONCEJALES  FIJO  VARIABLE  A DISTRIBUIR»."""
    a = re.search(r"EJERCICIO (20\d\d)", texto, re.I) or re.search(r"Para el año (20\d\d)", texto)
    anyo = int(a.group(1)) if a else None
    fijo_c = re.search(rf"Por Grupo:\s*({_NUM})", texto)
    var_c = re.search(rf"Por Concejal:\s*({_NUM})", texto)
    out = []
    for ln in texto.splitlines():
        m = re.match(
            rf"^\s*([A-ZÀ-ÚÇ][A-ZÀ-ÚÇ .'\-]+?)\s+(\d{{1,2}})\s+({_NUM})\s+({_NUM})\s+({_NUM})\s*$",
            ln,
        )
        if not m or m.group(1).strip().upper().startswith("TOTAL"):
            continue
        grupo = _plano(m.group(1))
        base = {
            "ejercicio": anyo,
            "periodo": "anual",
            "grupo": grupo,
            "partido": partido_de(grupo),
            "nif": None,
            "concejales": int(m.group(2)),
            "criterio_fijo": euros(fijo_c.group(1)) if fijo_c else euros(m.group(3)),
            "criterio_variable": euros(var_c.group(1)) if var_c else None,
            "criterio_variable_unidad": "€/concejal/año" if var_c else None,
        }
        for concepto, v in (
            ("asignado_fijo", m.group(3)),
            ("asignado_variable", m.group(4)),
            ("asignado", m.group(5)),
        ):
            out.append({**base, "concepto": concepto, "importe": euros(v)})
    return out


def parse_bases_alicante(texto: str, ejercicio: int) -> list[dict]:
    """Criterio de la Base 24.ª bis (sin reparto por grupo)."""
    fijo_c = re.search(rf"Por Grupo:\s*({_NUM})", texto)
    var_c = re.search(rf"Por Concejal:\s*({_NUM})", texto)
    linea = re.search(rf"GRUPOS POL[IÍ]TICOS MUNICIPALES[.…\s]*({_NUM})\s*€", texto)
    if not (fijo_c or var_c):
        return []
    return [
        {
            "ejercicio": ejercicio,
            "periodo": "anual",
            "grupo": None,
            "partido": None,
            "nif": None,
            "concejales": None,
            "concepto": "criterio_bases",
            "importe": euros(linea.group(1)) if linea else None,
            "criterio_fijo": euros(fijo_c.group(1)) if fijo_c else None,
            "criterio_variable": euros(var_c.group(1)) if var_c else None,
            "criterio_variable_unidad": "€/concejal/año" if var_c else None,
        }
    ]


def descargar_alicante(destino: Path = RAW / "ayuntamiento_alicante") -> None:
    for clave, url in ALC_DOCUMENTOS.items():
        try:
            descargar(url, destino / f"{clave}.pdf", pausa=PAUSA_ALICANTE)
        except Exception as e:
            print(f"  Alicante {clave}: {e}", file=sys.stderr)


def procesar_alicante(origen: Path = RAW / "ayuntamiento_alicante") -> list[dict]:
    filas = []
    for clave, url in ALC_DOCUMENTOS.items():
        pdf = origen / f"{clave}.pdf"
        if not pdf.exists():
            continue
        texto = texto_pdf(pdf)
        if clave.startswith("reparto"):
            rs = parse_reparto_alicante(texto)
            fuente = "Junta de Gobierno Local: subvención a grupos políticos municipales"
        else:
            rs = parse_bases_alicante(texto, int(clave[-4:]))
            fuente = "Bases de ejecución del presupuesto (base 24.ª bis)"
        for r in rs:
            r.update(
                administracion="03014",
                codigo_ine="03014",
                nombre_administracion="Ayuntamiento de Alicante",
                fuente=fuente,
                url=url,
            )
            filas.append(r)
    return filas


# --- Diputación de Valencia ------------------------------------------------- #
DIVAL = "https://www.dival.es"
DIVAL_PRIMER_EJERCICIO = 2017


_RE_DIVAL_LINEA = re.compile(
    rf"^\s*(4\d{{2}})\.(\d{{2}})\s+(.+?)\s{{2,}}((?:{_NUM})(?:\s+(?:{_NUM}))*)\s*$"
)


def parse_presupuesto_dival(texto: str) -> list[dict]:
    """Créditos iniciales del subprograma 912.01 «Funcionament dels grups polítics»,
    capítulo 4 (transferencias a los grupos). Admite el listado por orgánica (2025:
    «001 91201 48200 …») y el de subprogramas (2020-2024: «SUBPROGRAMA 912.01 … 482.00
    Altres transferències  206.217,53»; con dos columnas, la última es la del ejercicio)."""
    out = []
    for ln in texto.splitlines():
        m = re.match(rf"^\s*\d{{3}}\s+91201\s+(4\d{{4}})\s+(.+?)\s{{2,}}({_NUM})\s*$", ln)
        if m:
            out.append(
                {
                    "economica": m.group(1),
                    "descripcion": _plano(m.group(2)),
                    "importe": euros(m.group(3)),
                }
            )
    if out:
        return out
    dentro = False
    for ln in texto.splitlines():
        if re.match(r"^\s*SUBPROGRAMA\s+912\.01\b", ln):
            dentro = True
            continue
        if dentro and re.match(r"^\s*(TOTAL|SUBPROGRAMA)\b", ln):
            dentro = False
            continue
        m = _RE_DIVAL_LINEA.match(ln) if dentro else None
        if m:
            importes = re.findall(_NUM, m.group(4))
            out.append(
                {
                    "economica": m.group(1) + m.group(2),
                    "descripcion": _plano(m.group(3)),
                    "importe": euros(importes[-1]),
                }
            )
    return out


def descargar_dival(destino: Path = RAW / "diputacion_valencia") -> None:
    destino.mkdir(parents=True, exist_ok=True)
    for a in range(DIVAL_PRIMER_EJERCICIO, dt.date.today().year + 1):
        url = f"{DIVAL}/es/transparencia/presupuesto-{a}"
        try:
            html = pagina(url, destino / f"presupuesto_{a}.html")
        except Exception:
            continue
        for u, t in enlaces(html, DIVAL):
            if re.search(r"(?i)^presupuesto\s+(de\s+)?gastos$", t) and u.lower().endswith(".pdf"):
                try:
                    descargar(u, destino / f"presupuesto_gastos_{a}.pdf")
                except Exception as e:
                    print(f"  Dival {a}: {e}", file=sys.stderr)
                break


def procesar_dival(origen: Path = RAW / "diputacion_valencia") -> list[dict]:
    filas = []
    for pdf in sorted(origen.glob("presupuesto_gastos_*.pdf")):
        a = int(re.search(r"(20\d\d)", pdf.name).group(1))
        html = origen / f"presupuesto_{a}.html"
        url = None
        if html.exists():
            for u, t in enlaces(html.read_text(encoding="utf-8", errors="replace"), DIVAL):
                if re.search(r"(?i)^presupuesto\s+(de\s+)?gastos$", t):
                    url = u
                    break
        for r in parse_presupuesto_dival(texto_pdf(pdf)):
            filas.append(
                {
                    "administracion": "DIP46",
                    "codigo_ine": None,
                    "nombre_administracion": "Diputación de Valencia",
                    "ejercicio": a,
                    "periodo": "anual",
                    "grupo": None,
                    "partido": None,
                    "nif": None,
                    "concejales": None,
                    "concepto": f"credito_inicial_{r['economica']}",
                    "importe": r["importe"],
                    "criterio_fijo": None,
                    "criterio_variable": None,
                    "criterio_variable_unidad": None,
                    "fuente": f"Presupuesto de gastos {a}: 91201 {r['descripcion']}",
                    "url": url,
                }
            )
    return filas


def procesar_locales() -> pl.DataFrame:
    filas = procesar_valencia() + procesar_dipa() + procesar_alicante() + procesar_dival()
    return _df(filas, COLS_LOCALES)


def descargar_locales() -> None:
    descargar_valencia()
    descargar_dipa()
    descargar_alicante()
    descargar_dival()


# --------------------------------------------------------------------------- #
# Salida
# --------------------------------------------------------------------------- #
_ESQUEMA = {
    "eleccion": pl.Int32,
    "ejercicio": pl.Int32,
    "diputados": pl.Int32,
    "concejales": pl.Int32,
    "importe": pl.Float64,
    "importe_mensual": pl.Float64,
    "importe_periodo": pl.Float64,
    "importe_unitario_mes": pl.Float64,
    "criterio_fijo": pl.Float64,
    "criterio_variable": pl.Float64,
    "fecha_eleccion": pl.Date,
    "fecha_publicacion": pl.Date,
}


def _df(filas: list[dict], cols: list[str]) -> pl.DataFrame:
    esquema = {c: _ESQUEMA.get(c, pl.Utf8) for c in cols}
    return pl.DataFrame([{c: f.get(c) for c in cols} for f in filas], schema=esquema, orient="row")


def guardar(df: pl.DataFrame, nombre: str) -> Path:
    SEMILLAS.mkdir(parents=True, exist_ok=True)
    out = SEMILLAS / nombre
    df.write_parquet(out)
    print(f"  {out.relative_to(http.ROOT)}: {df.height} filas")
    return out


def main(argv: list[str]) -> None:
    sin_red = "--sin-red" in argv
    bloques = [a for a in argv if not a.startswith("-")] or ["dogv", "corts", "locales"]
    if "dogv" in bloques:
        if not sin_red:
            descargar_dogv()
        guardar(procesar_dogv(), "subvenciones_electorales.parquet")
    if "corts" in bloques:
        if not sin_red:
            descargar_corts()
        grupos, cuentas = procesar_corts()
        guardar(grupos, "grupos_parlamentarios.parquet")
        guardar(cuentas, "cuentas_grupos_parlamentarios.parquet")
    if "locales" in bloques:
        if not sin_red:
            descargar_locales()
        guardar(procesar_locales(), "dotaciones_grupos_locales.parquet")


if __name__ == "__main__":
    main(sys.argv[1:])
