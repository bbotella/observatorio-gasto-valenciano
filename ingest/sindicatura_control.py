"""Sindicatura de Comptes: informes anuales sobre el control interno de las entidades locales.

Fuente: https://www.sindicom.gva.es/va/informes (listado paginado, ``?page=N``).
Cada ejercicio hay un "Informe de fiscalització de l'exercici del control intern en les
entitats locals" (desde 2019; antes, "Informe de fiscalització sobre els acords i
resolucions contraris a advertiments ..."). Los PDF están firmados y tienen texto; se leen
con ``pdftotext`` (poppler: ``brew install poppler``):

* los anexos, con ``-bbox-layout`` (palabras con coordenadas). Cuando la denominación ocupa
  varias líneas, cada informe alinea la celda de forma distinta (arriba, centrada, abajo) y
  ``-layout`` no basta para saber a qué fila pertenece cada trozo; ``_celdas`` lo resuelve
  con la geometría (ver su docstring);
* los cuadros de la muestra, con ``-layout``.

Contenido que se extrae:

* **Annex I** (I.1, I.2 en los informes bienales): una fila por entidad que rindió la
  información a la Plataforma de Rendición de Cuentas, con tipo, denominación, provincia,
  fecha de registro, si fue en plazo y tres indicadores Sí/No: ACO (acuerdos contrarios a
  reparos u objeciones), OFP (omisión de fiscalización previa) y AI (anomalías de ingresos).
  **Ojo**: en los informes 2017-2018 y 2019-2020 las columnas son de *certificación
  negativa* (Sí = no hay hechos que comunicar), es decir, el sentido está invertido; aquí
  se normaliza siempre a "Sí = la entidad comunicó hechos".
* **Annex II** (informes 2023 y 2024): entidades que no rindieron algún ejercicio del
  quinquenio (``NR``). Genera filas con ``rinde = False``.
* **Cuadros de la muestra** ("... de les entitats de la mostra"): número e importe de
  ACO/OFP/AI de las ~10-15 entidades analizadas en detalle. Es el único sitio con cifras por
  entidad; para el resto el anexo solo da el indicador Sí/No (``n_*``/``importe_*`` nulos).
* **Agregados del cuerpo** (cuadros por tipo de entidad): se usan para validar el parseo
  (``REFERENCIA``, transcritos del informe y comprobados contra el texto).

Salidas en ``data/raw/sindicatura/``: los PDF, ``control_intern.csv`` (una fila por entidad
y ejercicio) y ``control_intern_validacion.csv`` (parseado vs. total del anexo vs. cuerpo).

Además, ``mapear_ine`` asigna el código INE a los ayuntamientos reproduciendo la lógica de
``municipio_claves`` de ``warehouse/build.py`` (nombres INE bilingües + DIR3) a partir de
``ingest.hacienda_eell.entidades_cv`` y del inventario CONPREL en ``data/raw/hacienda_eell``.

Uso:
    uv run python -m ingest.sindicatura_control
"""

from __future__ import annotations

import csv
import glob
import re
import shutil
import subprocess
import sys
import unicodedata
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from ingest import http

BASE = "https://www.sindicom.gva.es"
LISTADO_URL = f"{BASE}/va/informes"
OUT_DIR = http.RAW_DIR / "sindicatura"
CSV_PATH = OUT_DIR / "control_intern.csv"
AGREGADOS_PATH = OUT_DIR / "control_intern_validacion.csv"

# Informes anuales conocidos (ruta bajo /public/Attachment/). ``descubrir_informes`` los
# busca de nuevo en el listado para detectar ejercicios posteriores.
INFORMES: dict[str, str] = {
    "2017-2018": "2020/3/definitiu_informe-2018_advertiments_2017-2018_2_signed.pdf",
    "2019-2020": "2022/3/Informe_fiscalitzacio_exercici_control_intern_entitats_locals_"
    "Exercicis_2019-2020_VAL_signat.pdf",
    "2021": "2023/1/Informe_fiscalitzacio_control_intern_EELL_2021_val_signat.pdf",
    "2022": "2024/2/Informe_fiscalitzacio_control_intern_EELL_2022_val_signat.pdf",
    "2023": "2025/2/informe_fiscalitzacio_exercici_control_intern_entitats_locals_2023_val_"
    "signat.pdf",
    "2024": "2026/2/informe_fiscalitzacio_exercici_control_intern_eell_2024_val_signat.pdf",
}

COLUMNAS = [
    "ejercicio",
    "entidad_nombre",
    "provincia",
    "tipo_entidad",
    "n_aco",
    "importe_aco",
    "n_ofp",
    "importe_ofp",
    "n_ai",
    "importe_ai",
    "rinde",
    "fuente_url",
    "pagina",
    # extras
    "aco",
    "ofp",
    "ai",
    "en_plazo",
    "fecha_registro",
    "en_muestra",
    "informe",
    "codigo_ine",
]

PROVINCIAS = {"Alacant": "03", "Castelló": "12", "València": "46"}

# Tipo de entidad (rótulo del informe, singular/plural) -> tipo normalizado
TIPOS = {
    "àrea metropolitana": "area_metropolitana",
    "àrees metropolitanes": "area_metropolitana",
    "ajuntament": "ayuntamiento",
    "ajuntaments": "ayuntamiento",
    "ajuntamentos": "ayuntamiento",  # errata del informe 2017-2018
    "municipi": "ayuntamiento",
    "diputació": "diputacion",
    "diputació provincial": "diputacion",
    "diputacions provincials": "diputacion",
    "província": "diputacion",
    "entitat local menor": "entidad_menor",
    "entitats locals menors": "entidad_menor",
    "mancomunitat": "mancomunidad",
    "mancomunitats": "mancomunidad",
    "consorci": "consorcio",
    # trozos del rótulo cuando la celda del tipo ocupa dos líneas ("Entitat local / menor")
    "entitat local": "entidad_menor",
}
_TIPO_RE = "|".join(
    sorted((re.escape(t) for t in TIPOS if not t.endswith(("s", "os"))), key=len, reverse=True)
)
_PROV_RE = "Alacant|Castelló|València"
_SINO = r"(?:Sí|Si|No)"

# Cifras agregadas del cuerpo de cada informe (cuadros "por tipo de entidad" y texto),
# importes en euros. ``rinden`` = entidades que remitieron la información.
REFERENCIA: dict[int, dict[str, int]] = {
    2017: dict(rinden=495, ent_aco=171, n_aco=6509, importe_aco=330_092_847, ent_ofp=47,
               n_ofp=1024, importe_ofp=60_984_707, ent_ai=30, n_ai=79, importe_ai=6_178_452),
    2018: dict(rinden=460, ent_aco=184, n_aco=11115, importe_aco=262_261_047, ent_ofp=60,
               n_ofp=1132, importe_ofp=70_383_333, ent_ai=33, n_ai=114, importe_ai=11_680_234),
    2019: dict(rinden=545, ent_aco=194, n_aco=7825, importe_aco=289_786_000, ent_ofp=67,
               n_ofp=1480, importe_ofp=77_633_000, ent_ai=37, n_ai=186, importe_ai=1_820_000),
    2020: dict(rinden=461, ent_aco=161, n_aco=6301, importe_aco=243_398_000, ent_ofp=75,
               n_ofp=2386, importe_ofp=145_721_000, ent_ai=23, n_ai=103, importe_ai=3_277_000),
    2021: dict(rinden=533, ent_aco=187, n_aco=6470, importe_aco=299_595_000, ent_ofp=103,
               n_ofp=2924, importe_ofp=177_844_000, ent_ai=29, n_ai=248, importe_ai=3_146_000),
    2022: dict(rinden=511, ent_aco=198, n_aco=6939, importe_aco=382_226_000, ent_ofp=107,
               n_ofp=3214, importe_ofp=234_687_000, ent_ai=22, n_ai=215, importe_ai=6_592_000),
    2023: dict(rinden=519, ent_aco=203, n_aco=6809, importe_aco=271_611_000, ent_ofp=114,
               n_ofp=3179, importe_ofp=205_193_000, ent_ai=30, n_ai=185, importe_ai=8_038_000),
    2024: dict(rinden=501, ent_aco=224, n_aco=7738, importe_aco=303_162_000, ent_ofp=138,
               n_ofp=3273, importe_ofp=187_633_000, ent_ai=28, n_ai=127, importe_ai=5_684_000),
}  # fmt: skip


# ---------------------------------------------------------------------------
# Descarga
# ---------------------------------------------------------------------------

_TITULO_RE = re.compile(
    r'href="(/public/Attachment/[^"]+\.pdf)"\s+title="([^"]*(?:control intern en les entitats '
    r"locals|contraris a advertiments)[^\"]*)\"",
    re.I,
)


def descubrir_informes(max_paginas: int = 30) -> dict[str, str]:
    """Busca en el listado de informes los anuales de control interno de las EELL.

    Devuelve ``{periodo: ruta}`` combinando los conocidos (``INFORMES``) con los nuevos.
    """
    import html

    encontrados = dict(INFORMES)
    for p in range(max_paginas):
        try:
            txt = http.get(LISTADO_URL, {"page": p}, cache=False).decode("utf-8", "replace")
        except Exception as e:  # noqa: BLE001 - el listado es solo una ayuda
            print(f"  listado página {p}: {e}", file=sys.stderr)
            break
        if "/public/Attachment/" not in txt:
            break
        for ruta, titulo in _TITULO_RE.findall(txt):
            titulo = html.unescape(titulo)
            if "Ajuntament" in titulo or "Diputació" in titulo:
                continue
            m = re.search(r"Exercicis?\s+(?:de\s+)?(\d{4}(?:\s*-\s*\d{4})?)\s*$", titulo.strip())
            if m and int(m.group(1)[:4]) >= 2017:
                periodo = re.sub(r"\s", "", m.group(1))
                encontrados.setdefault(periodo, ruta.removeprefix("/public/Attachment/"))
    return dict(sorted(encontrados.items()))


def url_informe(ruta: str) -> str:
    return f"{BASE}/public/Attachment/{ruta}"


def descargar(ruta: str) -> Path:
    return http.download(url_informe(ruta), OUT_DIR / Path(ruta).name)


def texto_paginas(pdf: Path) -> list[str]:
    """Texto de cada página con ``pdftotext -layout`` (separadas por salto de página)."""
    exe = shutil.which("pdftotext")
    if not exe:
        raise RuntimeError("Falta pdftotext (poppler): brew install poppler")
    out = subprocess.run(
        [exe, "-q", "-layout", str(pdf), "-"], check=True, capture_output=True, text=True
    ).stdout
    return out.split("\f")


# ---------------------------------------------------------------------------
# Utilidades de parseo
# ---------------------------------------------------------------------------


def _num(s: str) -> int:
    """'1.234.567' -> 1234567; '-' -> 0."""
    s = s.strip()
    if s in {"-", "–", ""}:
        return 0
    return int(s.replace(".", ""))


def _tipo(s: str) -> str | None:
    return TIPOS.get(re.sub(r"\s+", " ", s.strip()).lower())


def _limpia_nombre(s: str) -> str:
    s = re.sub(r"\s+", " ", s.replace("’", "'").replace("´", "'")).strip()
    return s


@dataclass
class Fila:
    ejercicio: int
    entidad_nombre: str
    provincia: str
    tipo_entidad: str
    rinde: bool
    pagina: int
    informe: str
    aco: bool | None = None
    ofp: bool | None = None
    ai: bool | None = None
    en_plazo: bool | None = None
    fecha_registro: str | None = None


# Una fila del anexo. El tipo puede faltar en la línea de datos (el rótulo está centrado en
# otra línea) y el nombre puede ir vacío o partido; ambos se completan con ``_celdas``.
_FILA_RE = re.compile(
    rf"^\s*(?:(?P<tipo>{_TIPO_RE})\s{{2,}})?(?P<nombre>.*?\S)??\s+(?P<prov>{_PROV_RE})\s+"
    rf"(?P<fecha>\S+)\s+(?P<flags>{_SINO}(?:\s+{_SINO}){{3}})\s*$",
    re.I,
)
_NR_RE = re.compile(
    rf"^\s*(?:(?P<tipo>{_TIPO_RE})\s{{2,}})?(?P<nombre>.*?\S)??\s+(?P<prov>{_PROV_RE})\s+"
    r"(?P<cols>(?:(?:NR|-)\s+)+)(?P<total>\d+)\s*$",
    re.I,
)
_TOTAL_RE = re.compile(r"^\s*Total\s+(?P<que>[^\d]+?)\s{2,}(?P<nums>[\d.\s]+)$", re.I)
_CAB_ANEXO_RE = re.compile(r"^\s*ANNEX I(?:\.(\d))?\s*$|^\s*Annex I\.(\d)\s*$")
_EJ_RE = re.compile(r"informació (?:de l.exercici|dels?) (\d{4})")
_ANCHO_CAR = 4.0  # puntos por carácter al reconstruir las líneas


@dataclass
class _Palabra:
    x0: float
    x1: float
    y0: float
    y1: float
    texto: str
    bloque: int
    ini: int = 0  # posición en el texto del renglón
    fin: int = 0


@dataclass
class _Renglon:
    pagina: int
    y: float
    palabras: list[_Palabra]
    texto: str


def paginas_bbox(pdf: Path) -> list[_Renglon]:
    """Renglones del PDF reconstruidos como ``pdftotext -layout`` pero con coordenadas
    (``-bbox-layout``): las palabras de una misma celda van separadas por un espacio y las
    de celdas distintas por dos o más."""
    exe = shutil.which("pdftotext")
    if not exe:
        raise RuntimeError("Falta pdftotext (poppler): brew install poppler")
    xml = subprocess.run(
        [exe, "-q", "-bbox-layout", str(pdf), "-"], check=True, capture_output=True
    ).stdout
    return renglones_xml(xml)


def renglones_xml(xml: bytes, primera_pagina: int = 1) -> list[_Renglon]:
    """Renglones a partir de la salida XHTML de ``pdftotext -bbox-layout``."""
    from lxml import etree

    raiz = etree.fromstring(xml, etree.XMLParser(recover=True, huge_tree=True))

    def hijos(e, nombre):
        return [c for c in e if isinstance(c.tag, str) and etree.QName(c).localname == nombre]

    def f(e, a):
        return float(e.get(a))

    renglones: list[_Renglon] = []
    bid = 0
    paginas = [
        e for e in raiz.iter() if isinstance(e.tag, str) and etree.QName(e).localname == "page"
    ]
    for npag, pag in enumerate(paginas, start=primera_pagina):
        palabras: list[_Palabra] = []
        for flujo in hijos(pag, "flow"):
            for b in hijos(flujo, "block"):
                bid += 1
                for ln in hijos(b, "line"):
                    palabras += [
                        _Palabra(
                            f(w, "xMin"),
                            f(w, "xMax"),
                            f(w, "yMin"),
                            f(w, "yMax"),
                            w.text or "",
                            bid,
                        )
                        for w in hijos(ln, "word")
                    ]
        # agrupa palabras en renglones por la coordenada vertical
        palabras.sort(key=lambda p: (p.y0, p.x0))
        grupos: list[list[_Palabra]] = []
        for p in palabras:
            if grupos and abs(grupos[-1][0].y0 - p.y0) < 2.5:
                grupos[-1].append(p)
            else:
                grupos.append([p])
        for g in grupos:
            g.sort(key=lambda p: p.x0)
            txt = ""
            prev: _Palabra | None = None
            for p in g:
                if prev is not None and prev.bloque == p.bloque and p.x0 - prev.x1 < 6:
                    col = len(txt) + 1  # misma celda: un espacio
                else:
                    sep = 0 if prev is None else 2
                    col = max(round(p.x0 / _ANCHO_CAR), len(txt) + sep)
                txt = txt.ljust(col)
                p.ini, p.fin = len(txt), len(txt) + len(p.texto)
                txt += p.texto
                prev = p
            renglones.append(_Renglon(npag, sum(p.y0 + p.y1 for p in g) / (2 * len(g)), g, txt))
    return renglones


def _secciones(renglones: list[_Renglon], inicio: re.Pattern, fin: re.Pattern):
    """Genera (cabecera, [renglones]) por cada sección que empieza en ``inicio``."""
    actual: list[_Renglon] | None = None
    cab = ""
    for i, r in enumerate(renglones):
        if inicio.match(r.texto):
            if actual is not None:
                yield cab, actual
            cab = " ".join(x.texto.strip() for x in renglones[i : i + 6])
            actual = []
            continue
        if actual is None:
            continue
        actual.append(r)
        if fin.match(r.texto):
            yield cab, actual
            actual = None
    if actual is not None:
        yield cab, actual


def _palabras_en(r: _Renglon, ini: int, fin: int) -> list[_Palabra]:
    return [p for p in r.palabras if p.ini >= ini and p.fin <= fin]


_INICIO_TIPO = {
    "àrea",
    "ajuntament",
    "diputació",
    "entitat",
    "mancomunitat",
    "consorci",
    "municipi",
}
_CONT_TIPO = {"metropolitana", "provincial", "local", "menor"}
_PESO_HUECO = 2.0  # preferencia por cortar entre entidades donde el hueco vertical es mayor


@dataclass
class _Ent:
    renglon: _Renglon
    m: re.Match
    lineas: list[tuple[float, list[_Palabra]]]  # (y, palabras de la columna de nombre)
    tipo_txt: list[tuple[float, str]]
    tipo_ys: list[float]

    @property
    def ancla(self) -> float:
        """Centro vertical de la celda: el rótulo del tipo (centrado) o la línea de datos."""
        return sum(self.tipo_ys) / len(self.tipo_ys) if self.tipo_ys else self.renglon.y

    def coste(self, extra: list[tuple[float, list]] = ()) -> float:
        """Descentrado de la celda respecto a su rótulo + penalización si el nombre resultante
        empieza o acaba como un trozo ("de Xúquer", "Serveis Socials de la")."""
        lineas = sorted([*self.lineas, *extra], key=lambda t: t[0])
        ys = [self.renglon.y, *self.tipo_ys, *(y for y, _ in lineas)]
        c = abs(self.ancla - (min(ys) + max(ys)) / 2)
        palabras = [p.texto for _, ps in lineas for p in sorted(ps, key=lambda p: p.x0)]
        if palabras:
            c += 10 * _empieza_trozo(palabras[0]) + 10 * _acaba_trozo(palabras[-1])
        return c


_TROZO_INICIO = {"de", "del", "d", "i", "y", "per", "a", "dels", "-"}
_TROZO_FIN = {"de", "del", "i", "y", "per", "a", "la", "les", "el", "els", "dels", "-"}


def _empieza_trozo(w: str) -> bool:
    w = w.replace("’", "'").lower()
    return w.split("'")[0] in _TROZO_INICIO if "'" in w else w in _TROZO_INICIO or w[:1] == "("


def _acaba_trozo(w: str) -> bool:
    w = w.replace("’", "'").lower()
    return w in _TROZO_FIN or w.endswith(("'", "-", ","))


def _moda(xs: list[float]) -> float | None:
    return Counter(round(x) for x in xs).most_common(1)[0][0] if xs else None


def _celdas(
    seccion: list[_Renglon], fila_re: re.Pattern
) -> list[tuple[_Renglon, re.Match, str, str | None]]:
    """Filas de una tabla de anexo con su nombre y tipo completos.

    Cuando la denominación ocupa varias líneas, la línea de datos (provincia, fecha, Sí/No)
    puede quedar arriba, en medio o abajo de la celda según el informe, y el rótulo del
    tipo puede ir en otra línea. Se trabaja con coordenadas (``-bbox-layout``):

    * líneas fijas: la de datos y las del rótulo del tipo (agrupado si ocupa dos líneas);
    * líneas libres (solo texto en la columna de denominación) entre dos entidades: se
      elige el corte que deja cada celda mejor centrada en su rótulo de tipo y que coincide
      con el mayor hueco vertical (programación dinámica sobre los cortes).
    """
    datos = [(r, m) for r in seccion if (m := fila_re.match(r.texto))]
    if not datos:
        return []
    x_nom = _moda([ps[0].x0 for r, m in datos if m.group("nombre")
                   and (ps := _palabras_en(r, *m.span("nombre")))])  # fmt: skip
    x_prov = _moda([_palabras_en(r, *m.span("prov"))[0].x0 for r, m in datos])
    if x_nom is None:
        x_nom = x_prov - 100

    # clasifica los renglones: datos / fragmento (tipo y/o nombre) / frontera
    tramos: list[list] = [[]]
    pagina = None
    for r in seccion:
        if pagina is not None and r.pagina != pagina:
            tramos.append(["pagina"])  # salto de página: frontera "blanda"
        pagina = r.pagina
        m = fila_re.match(r.texto)
        if m:
            tramos[-1].append(("dato", r, m))
            continue
        tip = [p for p in r.palabras if p.x1 < x_nom - 2]
        nom = [p for p in r.palabras if p.x0 >= x_nom - 8 and p.x1 < x_prov - 1]
        resto = [p for p in r.palabras if p not in tip and p not in nom]
        tip_txt = " ".join(p.texto for p in tip).lower()
        es_tipo = bool(tip) and all(w in _INICIO_TIPO | _CONT_TIPO for w in tip_txt.split())
        if (
            resto
            or (tip and not es_tipo)
            or re.match(r"^\s*(Total|\d+\s*$)", r.texto)
            or not (tip or nom)
        ):
            tramos.append([])  # frontera dura (total, cabecera, pie de página...)
            continue
        tramos[-1].append(("frag", r, tip_txt if tip else "", nom))

    ents: list[_Ent] = []
    for tramo in tramos:
        items = [it for it in tramo if it != "pagina"]
        # tras un salto de página, las primeras líneas pueden ser la cola de la última
        # entidad de la página anterior
        blando = bool(items) and bool(ents) and items[0][1].pagina != ents[-1].renglon.pagina
        locales = [_Ent(it[1], it[2], [], [], []) for it in items if it[0] == "dato"]
        if not locales:
            continue
        # palabras del nombre y del tipo en la propia línea de datos (por columnas)
        for e in locales:
            fin_nombre = _palabras_en(e.renglon, *e.m.span("prov"))[0].x0
            ps = [p for p in e.renglon.palabras if x_nom - 8 <= p.x0 and p.x1 < fin_nombre]
            if ps:
                e.lineas.append((e.renglon.y, ps))
            tps = [p.texto for p in e.renglon.palabras if p.x1 < x_nom - 2]
            if tps and not e.m.group("tipo"):
                e.tipo_txt.append((e.renglon.y, " ".join(tps).lower()))
        # rótulos de tipo en líneas aparte (agrupando "Entitat local" + "menor")
        rotulos: list[tuple[list[float], list[str], list]] = []
        for it in items:
            if it[0] == "frag" and it[2]:
                inicia = it[2].split()[0] in _INICIO_TIPO
                if inicia or not rotulos:
                    rotulos.append(([], [], []))
                rotulos[-1][0].append(it[1].y)
                rotulos[-1][1].append(it[2])
                rotulos[-1][2].append(it)
        fijas: set[int] = set()
        for ys, txt, its in rotulos:
            y = sum(ys) / len(ys)
            e = min(locales, key=lambda e: abs(e.renglon.y - y))
            e.tipo_ys += ys
            e.tipo_txt += list(zip(ys, txt, strict=True))
            for it in its:
                fijas.add(id(it))
                if it[3]:
                    e.lineas.append((it[1].y, it[3]))
        libres = [
            (it[1].y, it[3]) for it in items if it[0] == "frag" and id(it) not in fijas and it[3]
        ]
        locales.sort(key=lambda e: e.ancla)

        def rango(e: _Ent):
            ys = [e.renglon.y, *e.tipo_ys, *(y for y, _ in e.lineas)]
            return min(ys), max(ys)

        # libres dentro del rango fijo de una entidad
        huecos: list[list] = [[] for _ in range(len(locales) + 1)]
        for y, ps in libres:
            dentro = next((e for e in locales if rango(e)[0] < y < rango(e)[1]), None)
            if dentro is not None:
                dentro.lineas.append((y, ps))
                continue
            j = sum(1 for e in locales if rango(e)[1] < y)
            huecos[j].append((y, ps))
        # cabecera del tramo: tras un salto de página puede ser la cola de la última
        # entidad de la página anterior (si no encaja centrada con la siguiente)
        cab = sorted(huecos[0])
        if cab:
            e0 = locales[0]
            primera = sorted(cab[0][1], key=lambda p: p.x0)[0].texto
            if blando and (_empieza_trozo(primera) or primera[:1].islower()):
                # al final del nombre de la entidad anterior (y mayor que cualquier línea)
                ents[-1].lineas += [(y + 10_000, ps) for y, ps in cab]
            else:
                e0.lineas += cab
        locales[-1].lineas += huecos[-1]
        # programación dinámica sobre los huecos intermedios
        n = len(locales)
        gs = [sorted(h) for h in huecos[1:n]]  # gs[j]: entre locales[j] y locales[j+1]
        mejor: dict[int, tuple[float, list[int]]] = {0: (0.0, [])}  # k_{j-1} -> coste, cortes
        for j in range(n):
            nuevo: dict[int, tuple[float, list[int]]] = {}
            opciones = range(len(gs[j]) + 1) if j < n - 1 else [0]
            for kprev, (c, cortes) in mejor.items():
                arriba = gs[j - 1][kprev:] if j > 0 else []
                for k in opciones:
                    abajo = gs[j][:k] if j < n - 1 else []
                    coste = c + locales[j].coste(arriba + abajo)
                    if j < n - 1:
                        y_fin = max([rango(locales[j])[1]] + [y for y, _ in abajo])
                        sig = gs[j][k:]
                        y_ini = sig[0][0] if sig else rango(locales[j + 1])[0]
                        coste -= _PESO_HUECO * (y_ini - y_fin)
                    if k not in nuevo or coste < nuevo[k][0]:
                        nuevo[k] = (coste, cortes + [k])
            mejor = nuevo
        cortes = min(mejor.values())[1]
        for j in range(n - 1):
            k = cortes[j]
            locales[j].lineas += gs[j][:k]
            locales[j + 1].lineas += gs[j][k:]
        ents += sorted(locales, key=lambda e: (e.renglon.pagina, e.renglon.y))

    out = []
    for e in ents:
        nombre = " ".join(
            " ".join(p.texto for p in sorted(ps, key=lambda p: p.x0))
            for _, ps in sorted(e.lineas, key=lambda t: t[0])
        )
        if e.m.group("tipo"):
            tipo = _tipo(e.m.group("tipo"))
        else:
            tipo = _tipo(" ".join(t for _, t in sorted(e.tipo_txt)))
        out.append((e.renglon, e.m, _limpia_nombre(nombre), tipo))
    return out


# ---------------------------------------------------------------------------
# Annex I: entidades que rindieron
# ---------------------------------------------------------------------------


def parse_annex_i(renglones: list[_Renglon], informe: str) -> tuple[list[Fila], dict[int, dict]]:
    """Filas del Annex I (o I.1 / I.2) y la fila 'Total general' de cada ejercicio."""
    filas: list[Fila] = []
    totales: dict[int, dict] = {}
    fin = re.compile(r"^\s*Total general\b")
    for cab, seccion in _secciones(renglones, _CAB_ANEXO_RE, fin):
        m = _EJ_RE.search(cab)
        if not m:
            continue
        ejercicio = int(m.group(1))
        invertido = any("Certificació negativa" in r.texto for r in seccion[:40])
        for r, mm, nombre, tipo in _celdas(seccion, _FILA_RE):
            en_plazo, aco, ofp, ai = [f.lower().startswith("s") for f in mm.group("flags").split()]
            if invertido:
                aco, ofp, ai = not aco, not ofp, not ai
            filas.append(
                Fila(
                    ejercicio=ejercicio,
                    entidad_nombre=nombre,
                    provincia=mm.group("prov"),
                    tipo_entidad=tipo or "desconocido",
                    rinde=True,
                    pagina=r.pagina,
                    informe=informe,
                    aco=aco,
                    ofp=ofp,
                    ai=ai,
                    en_plazo=en_plazo,
                    fecha_registro=mm.group("fecha"),
                )
            )
        t = _TOTAL_RE.match(seccion[-1].texto) if seccion else None
        if t:
            n, plazo, a, o, i_ = [_num(x) for x in t.group("nums").split()][:5]
            if invertido:
                a, o, i_ = n - a, n - o, n - i_
            totales[ejercicio] = dict(rinden=n, en_plazo=plazo, aco=a, ofp=o, ai=i_)
    return filas, totales


# ---------------------------------------------------------------------------
# Annex II: entidades que no rindieron (informes 2023 y posteriores)
# ---------------------------------------------------------------------------


def parse_annex_ii(renglones: list[_Renglon], informe: str) -> list[Fila]:
    """Filas ``rinde=False`` (una por entidad y ejercicio marcado ``NR``)."""
    filas: list[Fila] = []
    inicio = re.compile(r"^\s*ANNEX II\s*$")
    fin = re.compile(r"^\s*Total general\b|^\s*ANNEX III\s*$")
    for cab, seccion in _secciones(renglones, inicio, fin):
        if "no han retut" not in cab:
            continue
        cabs = [r.texto for r in seccion if "Total_NR" in r.texto]
        if not cabs:
            continue
        anios = [int(x) for x in re.findall(r"\b(20\d\d)\b", cabs[0])]
        for r, mm, nombre, tipo in _celdas(seccion, _NR_RE):
            cols = mm.group("cols").split()
            if len(cols) != len(anios):
                raise ValueError(f"Annex II {informe} p.{r.pagina}: columnas: {r.texto!r}")
            for anio, c in zip(anios, cols, strict=True):
                if c.upper() == "NR":
                    filas.append(
                        Fila(
                            ejercicio=anio,
                            entidad_nombre=nombre,
                            provincia=mm.group("prov"),
                            tipo_entidad=tipo or "desconocido",
                            rinde=False,
                            pagina=r.pagina,
                            informe=informe,
                        )
                    )
    return filas


# ---------------------------------------------------------------------------
# Cuadros de la muestra: número e importe por entidad
# ---------------------------------------------------------------------------

_MUESTRA_RE = re.compile(
    r"Quadre \d+\.\s+(?P<que>Acords contraris a objeccions|Expedients (?:amb|d.)\s*omissió de "
    r"fiscalització prèvia|Anomalies en ingressos) de les entitats de la\s+mostra\.?\s*"
    r"(?P<resto>.{0,40})",
    re.S,
)


def _es_cabecera(linea: str) -> bool:
    return bool(
        re.search(
            r"Tipus|Denominació|Entitat|Exercici|Nre\.|Import|Informe de|ACO|OFP|AI\b|"
            r"^\s*\d+\s*$|Quadre|euros",
            linea,
        )
    )


_QUE = {"Acords": "aco", "Expedients": "ofp", "Anomalies": "ai"}
_TIPO_MUESTRA_RE = re.compile(
    r"^\s*(Municipi|Província|Mancomunitat|Àrea metropolitana|Entitat local menor)\s{2,}"
)


def parse_muestra(paginas: list[str], anios: list[int]) -> dict[tuple[int, str, str], dict]:
    """``{(ejercicio, tipo, clave_nombre): {'n_aco': .., 'importe_aco': ..}}``.

    Solo para informes con columnas por ejercicio (2019 en adelante). En el informe
    2017-2018 las cifras de la muestra suman los dos ejercicios y no se usan.
    """
    res: dict[tuple[int, str, str], dict] = {}
    for pag in paginas:
        for m in _MUESTRA_RE.finditer(pag):
            if re.match(r"\s*,?\s*per\s", m.group("resto")):
                continue  # desgloses por modalidad / tipo de ingreso
            que = _QUE[m.group("que").split()[0]]
            filas: list[dict] = []
            pendiente = ""
            total: list[int] = []
            for ln in pag[m.end() :].split("\n"):
                if re.match(r"^\s*(Total|TOTAL)\b", ln):
                    sin_pct = re.sub(r"\d+,\d+\s*%", " ", ln)
                    total = [
                        _num(x) for x in re.findall(r"(?<!\S)[\d.]+(?!\S)|(?<!\S)-(?!\S)", sin_pct)
                    ]
                    break
                if "Quadre" in ln:
                    break
                tipo = "ayuntamiento"
                mt = _TIPO_MUESTRA_RE.match(ln)
                cuerpo_ln = ln[mt.end() :] if mt else ln
                if mt:
                    tipo = _tipo(mt.group(1)) or "ayuntamiento"
                # quita porcentajes y separa el nombre de las cifras
                sin_pct = re.sub(r"\d+,\d+\s*%", " ", cuerpo_ln)
                mm = re.match(r"^\s*(?P<nombre>.*?[^\d\s.-])?\s{2,}(?P<nums>[\d.\s-]+)$", sin_pct)
                if mm and re.search(r"\d", mm.group("nums")):
                    nombre = _limpia_nombre(f"{pendiente} {mm.group('nombre') or ''}")
                    nombre = re.sub(r"^(Ajuntament|Aj\.) (de |d'|del )?", "", nombre)
                    filas.append({"nombre": nombre, "tipo": tipo,
                                  "nums": [_num(x) for x in mm.group("nums").split()]})  # fmt: skip
                    pendiente = ""
                    continue
                t = ln.strip()
                if not t or re.search(r"\d", t) or _tipo(t) or _es_cabecera(ln) or len(t) > 40:
                    continue
                if filas and not pendiente and _acaba_trozo(filas[-1]["nombre"].split()[-1]):
                    filas[-1]["nombre"] = _limpia_nombre(f"{filas[-1]['nombre']} {t}")
                else:
                    pendiente = f"{pendiente} {t}".strip()
            if len(total) >= 2 * len(anios):
                for k, anio in enumerate(anios):
                    res[(anio, "__total__", que)] = {"n": total[2 * k], "importe": total[2 * k + 1]}
            for f in filas:
                nums = f["nums"]
                if len(nums) < 2 * len(anios) or not f["nombre"]:
                    continue
                for k, anio in enumerate(anios):
                    clave = (anio, f["tipo"], clave_nombre(f["nombre"]))
                    res.setdefault(clave, {"nombre": f["nombre"]}).update(
                        {f"n_{que}": nums[2 * k], f"importe_{que}": nums[2 * k + 1]}
                    )
    return res


# ---------------------------------------------------------------------------
# Normalización de nombres y código INE
# ---------------------------------------------------------------------------


def clave_nombre(s: str) -> str:
    """Clave de un nombre de municipio: sin tildes, mayúsculas, apóstrofo recto y artículo
    pospuesto al principio ("Vila Joiosa, la" / "Vilavella (la)" -> "LA VILA JOIOSA").
    Equivale a la macro ``nombre_clave`` de ``warehouse/build.py`` (más el caso "(la)")."""
    s = s.replace("’", "'").replace("´", "'").replace("`", "'")
    s = "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn")
    u = re.sub(r"\s+", " ", s.upper()).strip()
    m = re.search(r"(?:,\s*|\s*\()(EL|LA|LOS|LAS|L'|ELS|LES)\)?$", u)
    if m:
        art = m.group(1)
        base = u[: m.start()].strip()
        u = art + ("" if art.endswith("'") else " ") + base
    u = re.sub(r"\s*'\s*", "'", u)
    return u


def _sin_articulo(k: str) -> str:
    return re.sub(r"^(EL|LA|LOS|LAS|ELS|LES) |^L'", "", k)


def _variantes(nombre: str) -> set[str]:
    nombre = re.sub(r"^(Ayuntamiento|Ajuntament) (de |d'|d’|del )?", "", nombre, flags=re.I)
    out = set()
    for parte in nombre.split("/"):
        k = clave_nombre(parte)
        if k:
            out |= {k, _sin_articulo(k)}
    return out


def municipio_claves() -> dict[tuple[str, str], str]:
    """``{(provincia, clave): codigo_ine}`` con todas las variantes de cada municipio:
    nombres INE (bilingües separados por '/'), DIR3 ("Ayuntamiento de X") y los del
    inventario CONPREL (``nombreppal``) extraídos en ``data/raw/hacienda_eell``."""
    import polars as pl

    from ingest.hacienda_eell import entidades_cv

    pares: list[tuple[str, str]] = []  # (codigo_ine, nombre)
    ent = entidades_cv()
    for r in ent.select("codigo_ine", "nombre", "nombre_dir3").iter_rows():
        pares.append((r[0], r[1]))
        if r[2]:
            pares.append((r[0], r[2]))
    for f in sorted(
        glob.glob(str(http.RAW_DIR / "hacienda_eell" / "*_cv" / "tb_inventario.parquet"))
    ):
        inv = pl.read_parquet(f).filter(pl.col("codbdgel").str.slice(5, 2) == "AA")
        for cod, nom in inv.select("codbdgel", "nombreppal").unique().iter_rows():
            pares.append((cod[:5], nom))
    return claves_desde_nombres(pares)


def claves_desde_nombres(pares: list[tuple[str, str]]) -> dict[tuple[str, str], str]:
    """``[(codigo_ine, nombre)]`` -> ``{(provincia, clave): codigo_ine}`` sin claves ambiguas."""
    claves: dict[tuple[str, str], set[str]] = {}
    for cod, nom in pares:
        for k in _variantes(nom):
            claves.setdefault((cod[:2], k), set()).add(cod)
    return {k: next(iter(v)) for k, v in claves.items() if len(v) == 1}


# Topónimos en valenciano que usa la Sindicatura para municipios cuyo nombre oficial (INE)
# solo está en castellano -> nombre oficial. Revisados a mano.
ALIAS_INE: dict[str, str] = {
    # Alacant
    "Alcosser de Planes": "Alcosser", "Asp": "Aspe", "Benejússer": "Benejúzar",
    "Benijòfer": "Benijófar", "Bigastre": "Bigastro", "Coix": "Cox", "Daia Nova": "Daya Nueva",
    "Daia Vella": "Daya Vieja", "El Fondó dels Frares": "Hondón de los Frailes",
    "Pilar de la Foradada": "Pilar de la Horadada",
    "El Pilar de la Foradada": "Pilar de la Horadada", "L'Alguenya": "Algueña",
    "La Canyada": "Cañada", "Montfort": "Monforte del Cid", "Muro d'Alcoi": "Muro de Alcoy",
    "Oriola": "Orihuela", "Redovà": "Redován", "Rojals": "Rojales", "Saix": "Sax",
    "Salines": "Salinas", "Sanet i els Negrals": "Sanet y Negrals",
    "Sant Fulgenci": "San Fulgencio", "Sant Isidre": "San Isidro",
    "Sant Miquel de Salines": "San Miguel de Salinas",
    "Sant Miquel de les Salines": "San Miguel de Salinas", "Torrevella": "Torrevieja",
    "Xacarella": "Jacarilla",
    # Castelló
    "Aiòder": "Ayódar", "Algímia d'Almonesir": "Algimia de Almonacid", "Almedíxer": "Almedíjar",
    "Aranyel": "Arañuel", "Argeleta": "Argelita", "Assuévar": "Azuébar", "Barraques": "Barracas",
    "Begís": "Bejís", "Castellnou": "Castellnovo", "Cervera del Maestrat": "Cervera del Maestre",
    "Cortes d'Arenós": "Cortes de Arenoso", "El Castell de Vilamalefa": "Castillo de Villamalefa",
    "Espadella": "Espadilla", "Figueres": "Higueras", "La Font de la Reina": "Fuente la Reina",
    "La Mata": "Mata de Morella, la", "La Pobla d'Arenós": "Puebla de Arenoso",
    "La Serra d'en Galceran": "Sierra Engarcerán", "Serra d'en Galceran": "Sierra Engarcerán",
    "La Serra d'en Galzeran": "Sierra Engarcerán", "La Vall d'Almonesir": "Vall de Almonacid",
    "Les Fonts d'Aiòder": "Fuentes de Ayódar", "Lludient": "Ludiente", "Montant": "Montán",
    "Navaixes": "Navajas", "Olocau del Rei": "Olocau del Rey", "Pavies": "Pavías",
    "Pina": "Pina de Montalgrao", "Sacanyet": "Sacañet", "Sant Rafel del Riu": "San Rafael del Río",
    "Santa Magdalena de Polpís": "Santa Magdalena de Pulpis", "Sogorb": "Segorbe",
    "Sorita": "Zorita del Maestrazgo", "Sucaina": "Zucaina", "Torralba": "Torralba del Pinar",
    "Torre-xiva": "Torrechiva", "Vilafermosa": "Villahermosa del Río", "Vilamalur": "Villamalur",
    "Vilanova de Viver": "Villanueva de Viver", "Xèrica": "Jérica", "Xóvar": "Chóvar",
    # València
    "Ademús": "Ademuz", "Aiora": "Ayora", "Alboraig": "Alborache", "Albuixec": "Albuixech",
    "Alpont": "Alpuente", "Benaixeve": "Benagéber", "Bicorb": "Bicorp", "Bolbait": "Bolbaite",
    "Bunyol": "Buñol", "Cases Altes": "Casas Altas", "Cases Baixes": "Casas Bajas",
    "Castellfabib": "Castielfabib", "Caudete de les Fuentes": "Caudete de las Fuentes",
    "Cofrents": "Cofrentes", "Cortes de Pallars": "Cortes de Pallás", "Domenyo": "Domeño",
    "Dosaigües": "Dos Aguas", "El Villar": "Villar del Arzobispo",
    "Figueroles de Domenyo": "Higueruelas", "Iàtova": "Yátova", "La Iessa": "Yesa, La",
    "La Llosa del Bisbe": "Losa del Obispo", "La Pobla de Sant Miquel": "Puebla de San Miguel",
    "Les Alcubles": "Alcublas", "Millars": "Millares",
    "Sant Antoni de Benaixeve": "San Antonio de Benagéber", "Setaigües": "Siete Aguas",
    "Sinarques": "Sinarcas", "Sot de Xera": "Sot de Chera",
    "Teresa de Cofrents": "Teresa de Cofrentes",
    "Titaigües": "Titaguas", "Toixa": "Tuéjar", "Torrebaixa": "Torrebaja", "Torís": "Turís",
    "Vilanova de Castelló": "Castelló", "Villanueva de Castellón": "Castelló",
    "Xalans": "Jalance", "Xarafull": "Jarafuel",
    "Xella": "Chella", "Xelva": "Chelva", "Xera": "Chera", "Xest": "Cheste",
    "Xestalgar": "Gestalgar", "Xiva": "Chiva", "Xulilla": "Chulilla",
}  # fmt: skip
_ALIAS_CLAVE = {clave_nombre(k): clave_nombre(v) for k, v in ALIAS_INE.items()}


def mapear_ine(
    nombre: str, provincia: str, tipo: str, claves: dict[tuple[str, str], str]
) -> str | None:
    """Código INE (5 dígitos) de un ayuntamiento del informe; None si no es municipio o no
    se encuentra. ``provincia`` admite 'Alacant'/'Castelló'/'València' o el código."""
    if tipo != "ayuntamiento":
        return None
    prov = PROVINCIAS.get(provincia, provincia)
    for k in [clave_nombre(nombre), *_variantes(nombre)]:
        for kk in (k, _ALIAS_CLAVE.get(k), _ALIAS_CLAVE.get(_sin_articulo(k))):
            if kk and (prov, kk) in claves:
                return claves[(prov, kk)]
    return None


# ---------------------------------------------------------------------------
# Proceso completo
# ---------------------------------------------------------------------------


def _anios_periodo(periodo: str) -> list[int]:
    a = [int(x) for x in periodo.split("-")]
    return list(range(a[0], a[-1] + 1))


def procesar_informe(periodo: str, ruta: str) -> tuple[list[Fila], dict, list[Fila], dict]:
    pdf = descargar(ruta)
    pags = texto_paginas(pdf)
    renglones = paginas_bbox(pdf)
    filas, totales = parse_annex_i(renglones, periodo)
    nr = parse_annex_ii(renglones, periodo)
    muestra = parse_muestra(pags, _anios_periodo(periodo)) if periodo != "2017-2018" else {}
    return filas, totales, nr, muestra


def validar(filas: list[Fila], totales: dict[int, dict]) -> list[dict]:
    """Compara el Annex I parseado con su fila 'Total general' y con el cuerpo del informe."""
    out = []
    for anio in sorted({f.ejercicio for f in filas if f.rinde}):
        fs = [f for f in filas if f.rinde and f.ejercicio == anio]
        calc = dict(
            rinden=len(fs),
            en_plazo=sum(bool(f.en_plazo) for f in fs),
            aco=sum(bool(f.aco) for f in fs),
            ofp=sum(bool(f.ofp) for f in fs),
            ai=sum(bool(f.ai) for f in fs),
        )
        tot = totales.get(anio, {})
        ref = REFERENCIA.get(anio, {})
        fila = {"ejercicio": anio}
        for k in ("rinden", "en_plazo", "aco", "ofp", "ai"):
            fila[f"{k}_parseado"] = calc[k]
            fila[f"{k}_total_anexo"] = tot.get(k)
            rk = "rinden" if k == "rinden" else f"ent_{k}"
            fila[f"{k}_cuerpo"] = ref.get(rk)
        for k in ("n_aco", "importe_aco", "n_ofp", "importe_ofp", "n_ai", "importe_ai"):
            fila[f"{k}_cuerpo"] = ref.get(k)
        fila["no_rinden_anexo_ii"] = sum(1 for f in filas if not f.rinde and f.ejercicio == anio)
        difs = [
            k
            for k in ("rinden", "en_plazo", "aco", "ofp", "ai")
            if (fila[f"{k}_total_anexo"] is not None and fila[f"{k}_total_anexo"] != calc[k])
            or (fila[f"{k}_cuerpo"] is not None and fila[f"{k}_cuerpo"] != calc[k])
        ]
        fila["discrepancias"] = ",".join(difs)
        out.append(fila)
    return out


def ejecutar(informes: dict[str, str] | None = None) -> tuple[list[dict], list[dict]]:
    informes = informes or descubrir_informes()
    todas: list[Fila] = []
    totales: dict[int, dict] = {}
    muestra: dict = {}
    tot_muestra: dict = {}
    nr_por_informe: dict[str, list[Fila]] = {}
    urls: dict[str, str] = {}
    for periodo, ruta in informes.items():
        print(f"Informe {periodo}: {url_informe(ruta)}")
        urls[periodo] = url_informe(ruta)
        f, t, nr, mu = procesar_informe(periodo, ruta)
        todas += f
        totales.update(t)
        for k, v in mu.items():
            (tot_muestra if k[1] == "__total__" else muestra)[k] = v
        if nr:
            nr_por_informe[periodo] = nr
    # No rendidas: para cada ejercicio se usa el primer informe (cronológico) cuyo Annex II
    # lo cubre (el más próximo a la fecha de rendición del propio ejercicio).
    rinden = {(f.ejercicio, f.tipo_entidad, f.provincia, clave_nombre(f.entidad_nombre))
              for f in todas}  # fmt: skip
    cubiertos: set[int] = set()
    for periodo in sorted(nr_por_informe):
        nuevos = set()
        for f in nr_por_informe[periodo]:
            if f.ejercicio in cubiertos:
                continue
            nuevos.add(f.ejercicio)
            if (f.ejercicio, f.tipo_entidad, f.provincia, clave_nombre(f.entidad_nombre)) in rinden:
                print(f"  aviso: {f.entidad_nombre} ({f.ejercicio}) figura en Annex I y II")
                continue
            todas.append(f)
        cubiertos |= nuevos

    claves = municipio_claves()
    filas_csv = []
    usados = set()
    for f in sorted(
        todas, key=lambda x: (x.ejercicio, not x.rinde, x.tipo_entidad, x.entidad_nombre)
    ):
        k = (f.ejercicio, f.tipo_entidad, clave_nombre(f.entidad_nombre))
        mu = muestra.get(k, {}) if f.rinde else {}
        if mu:
            usados.add(k)
        filas_csv.append(
            {
                "ejercicio": f.ejercicio,
                "entidad_nombre": f.entidad_nombre,
                "provincia": f.provincia,
                "tipo_entidad": f.tipo_entidad,
                # cifras solo para entidades de la muestra; 0 si el cuadro del ejercicio existe
                # y la entidad no aparece en él, nulo si ese ejercicio no tiene cuadro
                **{
                    f"{c}_{q}": mu.get(f"{c}_{q}", 0)
                    if mu and (f.ejercicio, "__total__", q) in tot_muestra
                    else None
                    for q in ("aco", "ofp", "ai")
                    for c in ("n", "importe")
                },
                "rinde": f.rinde,
                "fuente_url": urls[f.informe],
                "pagina": f.pagina,
                "aco": f.aco,
                "ofp": f.ofp,
                "ai": f.ai,
                "en_plazo": f.en_plazo,
                "fecha_registro": f.fecha_registro,
                "en_muestra": bool(mu),
                "informe": f.informe,
                "codigo_ine": mapear_ine(f.entidad_nombre, f.provincia, f.tipo_entidad, claves),
            }
        )
    for k in sorted(set(muestra) - usados):
        if any(v for c, v in muestra[k].items() if c != "nombre"):
            print(f"  aviso: entidad de la muestra sin fila en Annex I: {k}")
    val = validar(todas, totales)
    # cuadros de la muestra: suma por entidad frente a la fila Total de cada cuadro
    for v in val:
        difs = []
        for que in ("aco", "ofp", "ai"):
            t = tot_muestra.get((v["ejercicio"], "__total__", que))
            fs = [f for f in filas_csv if f["ejercicio"] == v["ejercicio"] and f["en_muestra"]]
            n, imp = sum(f[f"n_{que}"] or 0 for f in fs), sum(f[f"importe_{que}"] or 0 for f in fs)
            v[f"muestra_n_{que}"] = f"{n}/{t['n']}" if t else None
            v[f"muestra_importe_{que}"] = f"{imp}/{t['importe']}" if t else None
            if t and (n != t["n"] or abs(imp - t["importe"]) > 5):
                difs.append(f"muestra_{que}")
        if difs:
            v["discrepancias"] = ",".join(filter(None, [v["discrepancias"], *difs]))
    return filas_csv, val


def guardar(filas: list[dict], val: list[dict]) -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    with CSV_PATH.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=COLUMNAS)
        w.writeheader()
        w.writerows(filas)
    if val:
        with AGREGADOS_PATH.open("w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=list(val[0]))
            w.writeheader()
            w.writerows(val)


def resumen(filas: list[dict], val: list[dict]) -> None:
    print("\nEjercicio  rinden  no_rinden  muestra  ayto_con_INE/aytos")
    for anio in sorted({f["ejercicio"] for f in filas}):
        fs = [f for f in filas if f["ejercicio"] == anio]
        ay = [f for f in fs if f["tipo_entidad"] == "ayuntamiento"]
        print(
            f"{anio}       {sum(f['rinde'] for f in fs):5d}  {sum(not f['rinde'] for f in fs):9d}"
            f"  {sum(f['en_muestra'] for f in fs):7d}  "
            f"{sum(bool(f['codigo_ine']) for f in ay)}/{len(ay)}"
        )
    print("\nValidación (parseado / total anexo / cuerpo):")
    for v in val:
        partes = [
            f"{k}={v[f'{k}_parseado']}/{v[f'{k}_total_anexo']}/{v[f'{k}_cuerpo']}"
            for k in ("rinden", "aco", "ofp", "ai")
        ]
        print(
            f"  {v['ejercicio']}: "
            + " ".join(partes)
            + f"  discrepancias: {v['discrepancias'] or '-'}"
        )
    sin = sorted(
        {(f["entidad_nombre"], f["provincia"]) for f in filas
         if f["tipo_entidad"] == "ayuntamiento" and not f["codigo_ine"]}
    )  # fmt: skip
    if sin:
        print(f"\nAyuntamientos sin código INE ({len(sin)}): {sin[:30]}")


def main(argv: list[str] | None = None) -> None:
    filas, val = ejecutar()
    guardar(filas, val)
    resumen(filas, val)
    print(f"\n{len(filas)} filas -> {CSV_PATH}")


if __name__ == "__main__":
    main(sys.argv[1:])
