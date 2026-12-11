"""Listados trimestrales de autorizaciones de compatibilidad (GVA Oberta, descarga manual).

Los empleados públicos de la Generalitat necesitan autorización para ejercer una segunda
actividad (pública o privada). GVA Oberta publica cada trimestre, en ficheros distintos y
con formatos distintos, los listados de autorizaciones de tres ámbitos:

- **general**: Dirección General de Función Pública (informe de Oracle Reports «LIST122»):
  RTF (frames con posición absoluta) y ODT (texto a ancho fijo). Con ``Òrgan y Centre``,
  resolución, tipo de actividad y ``Càrrec - Empresa y Duració``.
- **justicia**: personal de la Administración de Justicia: PDF (2022) y DOCX (2023-2025,
  una tabla). Con juzgado o centro, tipo y actividad compatibilizada; desde 2025 algún
  listado trae el DNI, que **no se guarda**.
- **sanidad**: personal sanitario: XLS (una hoja por bloque, o bloques apilados en
  «Taula»), con autorizaciones y ceses, actividad privada y pública.

Cada parser trabaja sobre datos ya leídos (texto, filas, frames), sin tocar disco, para
poder probarlo con ficheros pequeños. ``main`` recorre
``data/raw/manual/gvaoberta/compatibilidades/`` y escribe
``data/raw/gvaoberta_proc/compatibilidades.parquet``.

**Privacidad:** los listados incluyen el nombre de la persona (columna ``persona``). Es un
dato personal: el parquet se queda en local y no debe publicarse ni copiarse a ``site/``.

Uso:  uv run python -m ingest.compatibilidades
"""

from __future__ import annotations

import re
import shutil
import subprocess
import unicodedata
import xml.etree.ElementTree as ET
import zipfile
from collections.abc import Iterable
from datetime import date, datetime
from pathlib import Path

import polars as pl

from ingest.http import RAW_DIR

ORIGEN = RAW_DIR / "manual" / "gvaoberta" / "compatibilidades"
SALIDA = RAW_DIR / "gvaoberta_proc" / "compatibilidades.parquet"

COLUMNAS = [
    "anio",
    "trimestre",
    "ambito",
    "organismo",
    "centro",
    "puesto",
    "actividad",
    "cargo_actividad",
    "entidad",
    "entidad_inferida",
    "entidad_es_propia",
    "tipo_actividad",
    "duracion",
    "fecha_resolucion",
    "sentido",
    "persona",
    "fichero",
    "pagina",
    "fila",
]


# --- utilidades de texto ---------------------------------------------------------------


def _limpia(s: str | None) -> str | None:
    """Colapsa espacios; devuelve None si queda vacío."""
    if s is None:
        return None
    s = re.sub(r"\s+", " ", str(s).replace("\xa0", " ")).strip()
    return s or None


def _sin_acentos(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn")


def parse_fecha(valor) -> date | None:
    """Fecha de resolución: ``dd-mm-aaaa``, ``dd/mm/aaaa``, serial de Excel o datetime.

    Corrige erratas como ``16/06/22022`` (año de 5 cifras) y años de 2 cifras.
    """
    if valor is None or valor == "":
        return None
    if isinstance(valor, datetime):
        return valor.date()
    if isinstance(valor, date):
        return valor
    if isinstance(valor, int | float):
        if valor < 20000:
            return None
        return datetime.fromordinal(datetime(1899, 12, 30).toordinal() + int(valor)).date()
    m = re.search(r"(\d{1,2})[/-](\d{1,2})[/-](\d{2,5})", str(valor))
    if not m:
        return None
    d, mes, a = m.groups()
    if len(a) == 5:
        a = a[1:]
    elif len(a) == 2:
        a = "20" + a
    try:
        return date(int(a), int(mes), int(d))
    except ValueError:
        return None


def tipo_actividad(s: str | None) -> str | None:
    """``publica`` | ``privada`` a partir de «PÚBLIC», «PRIVADA», etc."""
    if not s:
        return None
    t = _sin_acentos(s).upper()
    if t.startswith("PRIV"):
        return "privada"
    if t.startswith("PUBLI"):
        return "publica"
    return None


_DURACION = re.compile(
    r"^(CURS|CURSO|PRIMER|SEGON|SEGUNDO|1ER|1R|2N|2º|3ER|4T|SEMESTRE|QUADRIMESTRE|"
    r"CUATRIMESTRE|DES\b|DESDE|FINS|HASTA|DURANTE|INDEFINID|TEMPORAL|MIENTRAS|\d)",
    re.I,
)


def separa_actividad(texto: str | None) -> tuple[str | None, str | None]:
    """«CARGO - ENTIDAD» -> (cargo, entidad) en el campo ``Càrrec - Empresa``."""
    texto = _limpia(texto)
    if not texto:
        return None, None
    m = re.match(r"^(.*?)\s+-\s+(.+)$", texto)
    if m:
        return _limpia(m.group(1)), _limpia(m.group(2))
    return texto, None


_FIN_SOCIEDAD = re.compile(
    r"((?:[\wÀ-ÿ&'.]+\s+){0,2}[\wÀ-ÿ&'.]+\s*,?\s*(?<![\wÀ-ÿ])"
    r"(?:S\.?\s?L\.?\s?[UP]?\.?|S\.?\s?A\.?\s?U?\.?|S\.?\s?C\.?\s?P?\.?|C\.?\s?B\.?|SLU|SLP))\s*$",
    re.I,
)
_MARCA_ENTIDAD = re.compile(
    r"\b(UNIVERSIDAD|UNIVERSITAT|CL[IÍ]NICA|HOSPITAL|CENTRO|RESIDENCIA|FUNDACI[OÓ]N|"
    r"ASOCIACI[OÓ]N|MUTUA|GRUPO|AUTOESCUELA|ACADEMIA|COLEGIO|INSTITUTO|CLUB|"
    r"LABORATORIO|FARMACIA|AYUNTAMIENTO)\b.*$",
    re.I,
)
_SIGLAS_UNIV = re.compile(r"\b(UMH|UJI|UPV|UV|UA|UCV|CEU|UNED|UCH|UEV|UCAM|UOC|UPCT)\b.*$")


def inferir_entidad(texto: str | None) -> str | None:
    """Entidad en un texto libre sin separador (justicia y sanidad). Es heurístico: busca
    una sociedad (S.L., S.A.…), una palabra marcadora (clínica, hospital, universidad…) o
    las siglas de una universidad, y devuelve el texto desde ahí."""
    texto = _limpia(texto)
    if not texto:
        return None
    for rx in (_FIN_SOCIEDAD, _MARCA_ENTIDAD, _SIGLAS_UNIV):
        m = rx.search(texto)
        if m:
            return _limpia(m.group(1) if rx is _FIN_SOCIEDAD else m.group(0))
    return None


def _es_propia(entidad: str | None, persona: str | None) -> bool | None:
    """True si la «entidad» es en realidad la propia persona (actividad por cuenta propia):
    comparte al menos dos palabras con su nombre."""
    if not entidad or not persona:
        return None
    ta = {t for t in re.findall(r"[A-Z]{3,}", _sin_acentos(entidad).upper())}
    tp = {t for t in re.findall(r"[A-Z]{3,}", _sin_acentos(persona).upper())}
    return len(ta & tp) >= 2


def _registro(
    *,
    ambito: str,
    persona: str | None,
    organismo: str | None = None,
    centro: str | None = None,
    puesto: str | None = None,
    actividad: str | None = None,
    entidad: str | None = None,
    tipo: str | None = None,
    duracion: str | None = None,
    fecha=None,
    sentido: str = "concedida",
    pagina: int | None = None,
    fila: int | None = None,
    separar: bool = False,
) -> dict:
    """Registro homogéneo. ``separar``: el texto de actividad es «CARGO - ENTIDAD»; si no,
    se intenta inferir la entidad (``entidad_inferida``)."""
    actividad = _limpia(actividad)
    cargo = actividad
    inferida = False
    if entidad is None and actividad:
        if separar:
            cargo, entidad = separa_actividad(actividad)
        else:
            entidad = inferir_entidad(actividad)
            inferida = entidad is not None
    persona = _limpia(persona)
    return {
        "ambito": ambito,
        "organismo": _limpia(organismo),
        "centro": _limpia(centro),
        "puesto": _limpia(puesto),
        "actividad": actividad,
        "cargo_actividad": cargo,
        "entidad": _limpia(entidad),
        "entidad_inferida": inferida,
        "entidad_es_propia": _es_propia(entidad, persona),
        "tipo_actividad": tipo,
        "duracion": _limpia(duracion),
        "fecha_resolucion": fecha,
        "sentido": sentido,
        "persona": persona,
        "pagina": pagina,
        "fila": fila,
    }


def _persona(apellidos: str | None, nombre: str | None) -> str | None:
    ap, no = _limpia(apellidos), _limpia(nombre)
    if ap and no:
        return f"{ap}, {no}"
    return ap or no


# --- RTF de Función Pública (frames con posición absoluta) -------------------------------

_SIMBOLOS_RTF = {"rquote": "’", "lquote": "‘", "endash": "–", "emdash": "—", "bullet": "•"}
_TOKEN_RTF = re.compile(
    r"\\'([0-9a-fA-F]{2})|\\u(-?\d+)\??|\\([a-zA-Z]+)(-?\d+)? ?|\\([\\{}~_-])|([{}])|([^\\{}]+)"
)
_GRUPOS_IGNORADOS = {
    "fonttbl",
    "colortbl",
    "stylesheet",
    "info",
    "pgdsctbl",
    "listtable",
    "listoverridetable",
    "rsidtbl",
    "generator",
    "shp",
    "shpinst",
    "shprslt",
    "latentstyles",
    "themedata",
    "datastore",
    "xmlnstbl",
    "mmathPr",
}


def frames_rtf(texto: str) -> list[dict]:
    """Párrafos con posición absoluta (``\\posx``/``\\posy``) de un RTF de Oracle Reports.

    Devuelve ``{page, x, y, lines}``; ``page`` sube con cada ``\\sect``. Los saltos de línea
    crudos del RTF no cuentan (solo ``\\par`` y ``\\line``).
    """
    texto = texto.replace("\r", "").replace("\n", "")
    out: list[dict] = []
    cur: dict | None = None
    page = depth = 0
    skip: int | None = None
    for m in _TOKEN_RTF.finditer(texto):
        hx, uni, cw, num, sym, br, txt = m.groups()
        if br == "{":
            depth += 1
            continue
        if br == "}":
            depth -= 1
            if skip is not None and depth < skip:
                skip = None
            continue
        if skip is not None:
            continue
        if cw:
            if cw in _GRUPOS_IGNORADOS:
                skip = depth
            elif cw == "pard":
                cur = {"page": page, "x": None, "y": None, "lines": [""]}
                out.append(cur)
            elif cw == "posx" and cur is not None:
                cur["x"] = int(num)
            elif cw == "posy" and cur is not None:
                cur["y"] = int(num)
            elif cw == "sect":
                page += 1
            elif cw in ("par", "line") and cur is not None:
                cur["lines"].append("")
            elif cw in _SIMBOLOS_RTF and cur is not None:
                cur["lines"][-1] += _SIMBOLOS_RTF[cw]
            continue
        if sym is not None or br:
            continue
        if hx:
            s = bytes.fromhex(hx).decode("cp1252", errors="replace")
        elif uni:
            s = chr(int(uni) % 65536)
        else:
            s = txt
        if s and cur is not None:
            cur["lines"][-1] += s
    return [f for f in out if f["x"] is not None and f["y"] is not None]


# Columnas del informe por la x de cada frame (twips); el motor de Oracle Reports reajusta
# algo la x de las columnas de texto largo, así que se clasifican por tramos.
_COLS_RTF = [
    (1900, "apellidos"),
    (3000, "nombre"),
    (8000, "organo"),
    (9500, "resolucion"),
    (10400, "tipo"),
    (10**9, "cargo"),
]
_Y_DATOS = 1900  # por encima: cabecera del informe y títulos de columna
_X_CABECERA = {360, 7110, 12870, 13050, 13950, 14580, 14850}


def _col_rtf(x: int) -> str:
    return next(nombre for tope, nombre in _COLS_RTF if x < tope)


_BASURA = re.compile(r"^\**[0-9a-f]{40,}\**$")  # restos binarios de ediciones a mano
_ANCLA_FECHA = re.compile(r"^\s*(\d{1,2}[/-]\d{1,2}[/-]\d{2,5})\s*(PRIV\w*|P[ÚU]BLI\w*)?\s*$", re.I)
_ORGANO = re.compile(
    r"^(CONS(ELLERIA|\.)|VICE|PRESID|GENERALITAT|LABORA|AG[EÈ]NCIA|SERVEI|INSTITUT VALENCI|"
    r"SECRETARIA|CORTS|SINDIC|CONSELL|AUTORITAT|IVAJ|ENTITAT)",
    re.I,
)


def _texto_frame(f: dict) -> str | None:
    return _limpia(" ".join(s for s in f["lines"] if s.strip() and not _BASURA.match(s.strip())))


def _frame_fusionado(f: dict) -> dict[str, list[str]] | None:
    """Frame suelto con apellidos, nombre y órgano en texto monoespaciado (pegado a mano en
    alguna edición del RTF)."""
    lineas = [ln for ln in f["lines"] if ln.strip()]
    if not lineas or not re.search(r"\S {3,}\S", lineas[0]):
        return None
    trozos = re.split(r"\s{2,}", lineas[0].strip(), maxsplit=2)
    if len(trozos) < 3:
        return None
    return {
        "apellidos": [trozos[0]],
        "nombre": [trozos[1]],
        "organo": [" ".join([trozos[2], *[x.strip() for x in lineas[1:]]])],
    }


def filas_rtf(texto: str) -> list[dict]:
    """Registros de un listado general en RTF.

    Cada registro se ancla en su frame de fecha de resolución (existe siempre, aunque en
    ediciones manuales falte el nombre); el resto de frames van a la última ancla situada
    como mucho 150 twips por debajo de ellos (la y de una misma fila no es idéntica en las
    páginas editadas a mano).
    """
    paginas: dict[int, list[dict]] = {}
    for f in frames_rtf(texto):
        if f["y"] >= _Y_DATOS and f["x"] not in _X_CABECERA and _texto_frame(f):
            paginas.setdefault(f["page"], []).append(f)
    registros: list[dict] = []
    for pag in sorted(paginas):
        fs = paginas[pag]
        anclas = sorted((f["y"], f) for f in fs if _ANCLA_FECHA.match(_texto_frame(f) or ""))
        if not anclas:
            continue
        ys = [y for y, _ in anclas]
        filas: list[dict[str, list[tuple[int, str]]]] = [{} for _ in anclas]
        tipos: list[str | None] = [None] * len(anclas)
        for k, (_, f) in enumerate(anclas):
            m = _ANCLA_FECHA.match(_texto_frame(f))
            filas[k]["resolucion"] = [(f["y"], m.group(1))]
            tipos[k] = m.group(2)
        ids = {id(f) for _, f in anclas}
        for f in fs:
            if id(f) in ids:
                continue
            k = max((i for i, y in enumerate(ys) if y <= f["y"] + 150), default=0)
            fus = _frame_fusionado(f) if _col_rtf(f["x"]) == "apellidos" else None
            if fus:
                for col, vals in fus.items():
                    filas[k].setdefault(col, []).extend((f["y"], v) for v in vals)
            else:
                filas[k].setdefault(_col_rtf(f["x"]), []).append((f["y"], _texto_frame(f)))
        for n, celdas_y in enumerate(filas, 1):
            celdas = {c: [t for _, t in sorted(v, key=lambda z: z[0])] for c, v in celdas_y.items()}
            org = celdas.get("organo", [])
            principal = next((o for o in org if _ORGANO.match(o)), org[0] if org else None)
            resto = [o for o in org if o is not principal]
            car = celdas.get("cargo", [])
            dur = [c for c in car if _DURACION.match(c)]
            act = [c for c in car if not _DURACION.match(c)]
            tipo = tipo_actividad(" ".join(celdas.get("tipo", [])) or tipos[n - 1])
            registros.append(
                _registro(
                    ambito="general",
                    persona=_persona(
                        " ".join(celdas.get("apellidos", [])), " ".join(celdas.get("nombre", []))
                    ),
                    organismo=principal,
                    centro=" ".join(resto) or None,
                    actividad=" ".join(act) or None,
                    duracion=" ".join(dur) or None,
                    tipo=tipo,
                    fecha=parse_fecha(celdas["resolucion"][0]),
                    pagina=pag + 1,
                    fila=n,
                    separar=True,
                )
            )
    return registros


# --- ODT / texto a ancho fijo de Función Pública ---------------------------------------

_NS_TEXTO = "{urn:oasis:names:tc:opendocument:xmlns:text:1.0}"


def lineas_odt(ruta: Path) -> list[str]:
    """Líneas de un ODT (los listados son texto monoespaciado con saltos de línea y
    ``text:s`` para los espacios)."""
    raiz = ET.fromstring(zipfile.ZipFile(ruta).read("content.xml"))
    salida: list[str] = []

    def recorre(e: ET.Element, buf: list[str]) -> None:
        if e.text:
            buf.append(e.text)
        for c in e:
            if c.tag == _NS_TEXTO + "s":
                buf.append(" " * int(c.get(_NS_TEXTO + "c", "1")))
            elif c.tag == _NS_TEXTO + "tab":
                buf.append("\t")
            elif c.tag == _NS_TEXTO + "line-break":
                buf.append("\n")
            else:
                recorre(c, buf)
            if c.tail:
                buf.append(c.tail)

    for p in raiz.iter():
        if p.tag in (_NS_TEXTO + "p", _NS_TEXTO + "h"):
            buf: list[str] = []
            recorre(p, buf)
            salida.append("".join(buf))
    return "\n".join(salida).split("\n")


_CONTINUA = re.compile(r"(,|\b(I|DE|DEL|DELS|D'|LA|EL|Y|ET|PER|A)|[-/])\s*$", re.I)
_RESTO_ORGANO = re.compile(
    r"^(I\b|P[ÚU]BLIQUES|P[ÚU]BLICA|ADMINISTRACI|FORMACI|UNIVERSITATS|OCUPACI|ESPORT|MOBILITAT|"
    r"TERRITORI|DIGITAL|SOCIETAT|HABITATGE|INFRAESTRUCTURES|ECON[ÒO]MIC|IGUALTAT)",
    re.I,
)


def _une_organo(lineas: list[str]) -> tuple[str | None, str | None]:
    """Órgano y centro en la columna de órgano de un bloque de ancho fijo. El órgano ocupa
    la primera línea y, si esta parece cortada (acaba en coma o preposición, o la siguiente
    empieza como el final de un nombre de conselleria), la siguiente; el resto es el centro."""
    ls = [_limpia(x) for x in lineas if _limpia(x)]
    if not ls:
        return None, None
    n = 1
    if len(ls) > 1 and (_CONTINUA.search(ls[0]) or _RESTO_ORGANO.match(ls[1])):
        n = 2
    return " ".join(ls[:n]), (" ".join(ls[n:]) or None)


def filas_ancho_fijo(lineas: Iterable[str]) -> list[dict]:
    """Registros de un listado general en texto a ancho fijo (ODT o PDF).

    Los bloques van separados por líneas en blanco; las columnas se sacan de la línea de
    guiones (``----- ----- ...``) bajo la cabecera.
    """
    lineas = [ln.rstrip("\n") for ln in lineas]
    tramos: list[tuple[int, int | None]] = []
    bloques: list[tuple[int, list[str]]] = []
    pagina = 1
    actual: list[str] = []
    for ln in lineas:
        m = re.search(r"P[àa]gina:\s*(\d+)\s*/", ln)
        if m:
            pagina = int(m.group(1))
        if re.search(r"P[àa]gina:|RECONEIXEMENTS|^1726-|^Cognoms\s", ln):
            if actual:
                bloques.append((pagina, actual))
            actual = []
            continue
        if re.match(r"^-{3,}( +-{3,}){3,}\s*$", ln):
            tramos = [(g.start(), g.end()) for g in re.finditer(r"-+", ln)]
            if actual:
                bloques.append((pagina, actual))
            actual = []
            continue
        if not tramos:
            continue
        if ln.strip():
            actual.append(ln)
        elif actual:
            bloques.append((pagina, actual))
            actual = []
    if actual:
        bloques.append((pagina, actual))
    if not tramos:
        return []
    ini = [t[0] for t in tramos]

    def celda(ln: str, k: int) -> str:
        a = ini[k]
        b = ini[k + 1] if k + 1 < len(ini) else len(ln)
        return ln[a:b].strip() if len(ln) > a else ""

    registros: list[dict] = []
    for n, (pag, bl) in enumerate(bloques, 1):
        if not any(parse_fecha(celda(ln, 3)) for ln in bl):
            continue  # pies de página u otro texto
        ap = [celda(ln, 0) for ln in bl]
        no = [celda(ln, 1) for ln in bl]
        org = [celda(ln, 2) for ln in bl]
        res = next(celda(ln, 3) for ln in bl if parse_fecha(celda(ln, 3)))
        tipo = next((celda(ln, 4) for ln in bl if celda(ln, 4)), "")
        cargo, dur = [], []
        for ln in bl:
            t = celda(ln, 5)
            if not t:
                continue
            (dur if dur or _DURACION.match(t) else cargo).append(t)
        organismo, centro = _une_organo(org)
        registros.append(
            _registro(
                ambito="general",
                persona=_persona(" ".join(ap), " ".join(no)),
                organismo=organismo,
                centro=centro,
                actividad=" ".join(cargo),
                duracion=" ".join(dur) or None,
                tipo=tipo_actividad(tipo),
                fecha=parse_fecha(res),
                pagina=pag,
                fila=n,
                separar=True,
            )
        )
    return registros


# --- Justicia: PDF de 2022 (texto con layout) y DOCX (2023 en adelante) -------------------


def filas_justicia_texto(lineas: Iterable[str]) -> list[dict]:
    """Listado de Justicia en texto con layout (PDF de 2022). Cada registro es un bloque
    separado por líneas en blanco; las columnas se toman de las posiciones de los siete
    campos de su primera línea (apellidos, nombre, departamento, centro directivo, tipo,
    actividad y fecha), separados por dos o más espacios."""
    bloques: list[list[str]] = []
    actual: list[str] = []
    for ln in lineas:
        if ln.strip() and not re.search(
            r"APELLIDOS|DIRECTIVO|COMPATIBILIZADA|COMPATIBILIDADES|ADMINISTRACI[OÓ]N|^\s*JUSTICIA",
            ln,
            re.I,
        ):
            actual.append(ln)
        elif actual:
            bloques.append(actual)
            actual = []
    if actual:
        bloques.append(actual)
    registros = []
    for n, bl in enumerate(bloques, 1):
        campos = list(re.finditer(r"\S+(?: \S+)*", bl[0]))
        if len(campos) != 7 or parse_fecha(campos[6].group()) is None:
            continue
        ini = [c.start() for c in campos] + [10**4]

        def col(k: int, bl=bl, ini=ini) -> str:
            return " ".join(ln[max(ini[k] - 1, 0) : ini[k + 1] - 1].strip() for ln in bl)

        registros.append(
            _registro(
                ambito="justicia",
                persona=_persona(col(0), col(1)),
                organismo=col(3),
                centro=col(2),
                actividad=col(5),
                tipo=tipo_actividad(col(4)),
                fecha=parse_fecha(campos[6].group()),
                pagina=1,
                fila=n,
            )
        )
    return registros


_NS_W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


def tablas_docx(ruta: Path) -> list[list[list[str]]]:
    """Tablas de un DOCX como filas de celdas de texto."""
    raiz = ET.fromstring(zipfile.ZipFile(ruta).read("word/document.xml"))
    tablas = []
    for tbl in raiz.iter(_NS_W + "tbl"):
        filas = []
        for tr in tbl.findall(_NS_W + "tr"):
            fila = []
            for tc in tr.findall(_NS_W + "tc"):
                parrafos = ["".join(t.text or "" for t in p.iter(_NS_W + "t")) for p in tc]
                fila.append(_limpia(" ".join(parrafos)) or "")
            filas.append(fila)
        tablas.append(filas)
    return tablas


def filas_justicia_tabla(filas: list[list[str]]) -> list[dict]:
    """Listado de Justicia en tabla (DOCX). Se localiza la cabecera por «APELLIDOS» y se
    mapea por nombre de columna; el DNI, si existe, se descarta."""
    registros: list[dict] = []
    idx: dict[str, int] | None = None
    for n, fila in enumerate(filas, 1):
        norm = [_sin_acentos(c).upper() for c in fila]
        if "APELLIDOS" in norm:
            idx = {}
            for i, c in enumerate(norm):
                for clave, patron in (
                    ("ap", "APELLIDOS"),
                    ("no", "NOMBRE"),
                    ("dep", "DEPARTAMENTO"),
                    ("cen", "CENTRO"),
                    ("tip", "TIPO"),
                    ("act", "ACTIVIDAD"),
                    ("res", "RESOLUCION"),
                ):
                    if c.startswith(patron) and clave not in idx:
                        idx[clave] = i
            continue
        if idx is None or len(fila) <= max(idx.values()):
            continue
        fecha = parse_fecha(fila[idx["res"]])
        if not fila[idx["ap"]].strip() or (fecha is None and not fila[idx["act"]].strip()):
            continue  # fila vacía o «No se concedió ninguna compatibilidad»
        registros.append(
            _registro(
                ambito="justicia",
                persona=_persona(fila[idx["ap"]], fila[idx["no"]]),
                organismo=fila[idx["cen"]],
                centro=fila[idx["dep"]],
                actividad=fila[idx["act"]],
                tipo=tipo_actividad(fila[idx["tip"]]),
                fecha=fecha,
                pagina=1,
                fila=n,
            )
        )
    return registros


# --- Sanidad: XLS ----------------------------------------------------------------------

_CAB_SANIDAD = {
    "SECCI": "seccion",
    "DEPARTAMENT": "depto",
    "CENTRE": "centro",
    "COGNOMS": "ap",
    "NOM": "no",
    "SEXE": "sexo",
    "TIPUS": "puesto",
    "LLOC": "actividad",
    "DATA": "fecha",
}


def filas_sanidad(hojas: list[tuple[str, list[list]]]) -> list[dict]:
    """Registros de un XLS de Sanidad. ``hojas`` = ``[(nombre_hoja, filas)]`` con las
    celdas ya convertidas (fechas en serial de Excel o texto).

    Cada bloque empieza con un título («AUTORITZAT» o «HA CESSAT») y una fila que dice
    «ACTIVIDAD PRIVADA/PÚBLICA»; en 2025 cada bloque es una hoja. La hoja ``Hoja1`` es un
    resto de maquetación sin cabecera y se ignora."""
    registros: list[dict] = []
    for hoja, filas in hojas:
        if hoja.strip().lower().startswith("hoja"):
            continue
        sentido = "cese" if "CESS" in _sin_acentos(hoja).upper() else "concedida"
        tipo = tipo_actividad(hoja.replace("CESSATS", "").strip())
        idx: dict[str, int] = {}
        for n, fila in enumerate(filas, 1):
            txt = [_sin_acentos(str(c)).upper().strip() for c in fila]
            conjunto = " ".join(txt)
            if "PERSONAL EMPLEAT" in conjunto:
                sentido = "cese" if "CESSAT" in conjunto else "concedida"
                continue
            if re.search(r"ACTIVI(DAD|TAT)\s+PRIV", conjunto):
                tipo = "privada"
                continue
            if re.search(r"ACTIVI(DAD|TAT)\s+PUBL", conjunto):
                tipo = "publica"
                continue
            if any(c.startswith("COGNOMS") for c in txt):
                idx = {}
                for i, c in enumerate(txt):
                    for pref, clave in _CAB_SANIDAD.items():
                        if c.startswith(pref) and clave not in idx:
                            idx[clave] = i
                            break
                continue
            if not idx or "ap" not in idx:
                continue

            def g(k: str, fila=fila, idx=idx) -> str | None:
                i = idx.get(k)
                return _limpia(fila[i]) if i is not None and i < len(fila) else None

            if not g("ap") or not g("actividad"):
                continue
            fecha = parse_fecha(fila[idx["fecha"]]) if "fecha" in idx else None
            registros.append(
                _registro(
                    ambito="sanidad",
                    persona=_persona(g("ap"), g("no")),
                    organismo=g("seccion"),
                    centro=" / ".join(x for x in (g("depto"), g("centro")) if x) or None,
                    puesto=g("puesto"),
                    actividad=g("actividad"),
                    tipo=tipo,
                    fecha=fecha,
                    sentido=sentido,
                    pagina=None,
                    fila=n,
                )
            )
            registros[-1]["_hoja"] = hoja
    return registros


def hojas_xls(ruta: Path) -> list[tuple[str, list[list]]]:
    import xlrd

    libro = xlrd.open_workbook(ruta)
    hojas = []
    for h in libro.sheets():
        filas = []
        for r in range(h.nrows):
            fila = []
            for c in range(h.ncols):
                celda = h.cell(r, c)
                valor = celda.value
                if celda.ctype == xlrd.XL_CELL_DATE:
                    valor = xlrd.xldate.xldate_as_datetime(valor, libro.datemode)
                fila.append(valor)
            filas.append(fila)
        hojas.append((h.name, filas))
    return hojas


# --- orquestación ------------------------------------------------------------------------


def _pdf_a_lineas(ruta: Path) -> list[str]:
    if shutil.which("pdftotext") is None:  # pragma: no cover
        raise RuntimeError("Falta pdftotext (poppler) para leer los PDF")
    out = subprocess.run(
        ["pdftotext", "-layout", str(ruta), "-"], capture_output=True, text=True, check=True
    )
    return out.stdout.splitlines()


def lee_fichero(ruta: Path) -> list[dict]:
    """Registros de un fichero; ``[]`` si no es un listado de compatibilidades."""
    ext = ruta.suffix.lower()
    if ext == ".rtf":
        return filas_rtf(ruta.read_text(encoding="latin-1"))
    if ext == ".odt":
        return filas_ancho_fijo(lineas_odt(ruta))
    if ext == ".docx":
        regs: list[dict] = []
        for t in tablas_docx(ruta):
            regs += filas_justicia_tabla(t)
        return regs
    if ext == ".xls":
        return filas_sanidad(hojas_xls(ruta))
    if ext == ".pdf":
        return filas_justicia_texto(_pdf_a_lineas(ruta))
    return []


def trimestre_de_fichero(ruta: Path) -> int | None:
    """Trimestre de un listado general sin prefijo ``T<n>_`` en el nombre, a partir de su
    cabecera («DES DE L'1/01/2022 FINS AL 31/03/2022»)."""
    if ruta.suffix.lower() != ".odt":
        return None
    for ln in lineas_odt(ruta)[:15]:
        m = re.search(r"FINS AL\s+\d{1,2}/(\d{2})/\d{4}", ln)
        if m:
            return (int(m.group(1)) - 1) // 3 + 1
    return None


def construye(origen: Path = ORIGEN) -> pl.DataFrame:
    filas: list[dict] = []
    for ruta in sorted(origen.glob("*/*")):
        m = re.match(r"T(\d)_", ruta.name)
        trimestre = int(m.group(1)) if m else trimestre_de_fichero(ruta)
        if trimestre is None or not ruta.is_file():
            # p. ej. 2017/12223.pdf: es la ley de presupuestos de 2018, no un listado
            print(f"  omitido: {ruta.relative_to(origen)}")
            continue
        regs = lee_fichero(ruta)
        for r in regs:
            r.pop("_hoja", None)
            r.update(
                anio=int(ruta.parent.name),
                trimestre=trimestre,
                fichero=str(ruta.relative_to(origen)),
            )
        print(f"  {ruta.relative_to(origen)}: {len(regs)} filas")
        filas += regs
    df = pl.DataFrame(
        filas,
        schema_overrides={"fecha_resolucion": pl.Date, "pagina": pl.Int64, "fila": pl.Int64},
        infer_schema_length=None,
    )
    return df.select(COLUMNAS).sort(["anio", "trimestre", "ambito", "fichero", "pagina", "fila"])


def main() -> None:
    df = construye()
    SALIDA.parent.mkdir(parents=True, exist_ok=True)
    df.write_parquet(SALIDA)
    print(f"{len(df)} autorizaciones -> {SALIDA}")
    print(df.group_by("anio", "ambito").len().sort("anio", "ambito"))


if __name__ == "__main__":
    main()
