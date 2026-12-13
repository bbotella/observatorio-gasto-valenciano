"""Tribunal de Cuentas: informes sobre partidos, fundaciones, elecciones y grupos municipales.

``www.tcu.es`` no responde (ni siquiera su robots.txt), así que se usan las copias oficiales:

* **BOE** (``www.boe.es``, robots.txt permisivo salvo ``/datos/pdfs/`` y verificaciones):
  las resoluciones de la Comisión Mixta para las Relaciones con el Tribunal de Cuentas
  publican el informe íntegro como anexo, en ``/boe/dias/AAAA/MM/DD/pdfs/BOE-A-….pdf``;
* **Congreso** (``www.congreso.es/docu/inf_fiscTC/LegXV/251-N.pdf``, robots.txt sin
  restricciones para estas rutas): los informes aún no publicados en el BOE. El Congreso
  responde 403 a ``curl``, pero sí al cliente ``httpx`` de ``ingest/http.py``.

El catálogo (``INFORMES``) se fijó buscando en el BOE (``buscar/boe.php``, departamento
"Cortes Generales", sección III) y recorriendo los expedientes 251/… de la XV Legislatura en
``congreso.es/es/busqueda-de-iniciativas``. ``descubrir_boe`` repite la búsqueda del BOE para
avisar de informes nuevos.

Extracción (``pdftotext`` de poppler):

* **Anexos tabulares** (``ANEXOS``): con ``pdftotext -bbox`` (palabras con coordenadas).
  ``parse_tabla`` separa el nombre (texto a la izquierda) de los importes (tokens numéricos
  pegados al margen derecho), fija las columnas por el borde derecho de los importes de la
  fila TOTAL y asigna a cada fila las líneas de nombre partidas en varias (la celda va
  centrada verticalmente) por proximidad vertical. Cada tabla se valida: la suma de las filas
  debe coincidir con la fila TOTAL (``validacion.csv`` en data/raw).
* **Fichas por formación** de los informes electorales (``parse_fichas_electorales``):
  límites de gasto, recursos (endeudamiento, adelantos), deuda con proveedores, etc.
* **Fichas de fundaciones** (``parse_fundaciones``): partido vinculado, resumen de
  aportaciones (personas físicas y jurídicas, número e importe) y subvenciones públicas por
  concedente; y personas jurídicas citadas por su nombre en los resultados.
* **Incidencias** (``parse_incidencias``): párrafos de las secciones de cada formación que
  tratan de condonaciones, inmuebles, enajenaciones, deuda, donaciones o irregularidades, de
  formaciones valencianas o que citan la Comunitat Valenciana.
* **Capitales de provincia** (informe n.º 1.554): filas de Valencia, Alicante y Castellón de
  los anexos y párrafos del cuerpo que las citan.

Privacidad: en ``data/semillas/tcu_partidos/`` solo hay personas jurídicas. Los proveedores
que parecen personas físicas (sin forma societaria ni palabra de empresa) se quedan en
``data/raw/tcu_partidos/entidades_133_raw.jsonl``. Los párrafos de incidencias con
tratamientos personales ("D.", "Dña.", "don", "doña") se descartan.

Ver ``docs/fuentes/tcu_partidos.md``.

Uso:
    uv run python -m ingest.tcu_partidos                 # descarga y extrae
    uv run python -m ingest.tcu_partidos --sin-descarga  # solo extrae
    uv run python -m ingest.tcu_partidos --descubrir     # busca informes nuevos en el BOE
"""

from __future__ import annotations

import csv
import html as htmlmod
import json
import re
import statistics
import subprocess
import sys
import time
import unicodedata
from dataclasses import asdict, dataclass, field
from functools import cache
from pathlib import Path

from ingest import http

RAW = http.RAW_DIR / "tcu_partidos"
SEMILLAS = http.RAW_DIR.parent / "semillas" / "tcu_partidos"
PAUSA = 1.2  # segundos entre peticiones

BOE = "https://www.boe.es"
CONGRESO = "https://www.congreso.es"


# ---------------------------------------------------------------------------
# Catálogo
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Informe:
    clave: str  # nombre del PDF en data/raw/tcu_partidos
    tipo: str  # partidos | fundaciones | electoral | capitales | mocion | transparencia
    titulo: str
    numero: str | None  # n.º del informe del Tribunal de Cuentas
    ejercicios: tuple[int, ...]
    url: str
    fuente: str  # boe | congreso
    aprobado_tcu: str | None = None  # fecha de aprobación por el Pleno del Tribunal
    proceso: str | None = None  # para los electorales: clave del proceso
    fecha_eleccion: str | None = None


def _boe(fecha: str, ident: str) -> str:
    return f"{BOE}/boe/dias/{fecha}/pdfs/{ident}.pdf"


def _congreso(leg: str, n: str) -> str:
    return f"{CONGRESO}/docu/inf_fiscTC/Leg{leg}/{n}.pdf"


INFORMES: list[Informe] = [
    # --- Estados contables / cuentas anuales de los partidos ---
    Informe(
        "BOE-A-2018-5694",
        "partidos",
        "Estados contables de los partidos políticos y aportaciones a sus fundaciones, "
        "ejercicios 2014 y 2015",
        None,
        (2014, 2015),
        _boe("2018/04/26", "BOE-A-2018-5694"),
        "boe",
    ),
    Informe(
        "BOE-A-2022-11615",
        "partidos",
        "Estados contables de los partidos políticos y aportaciones a sus fundaciones, "
        "ejercicio 2016",
        None,
        (2016,),
        _boe("2022/07/13", "BOE-A-2022-11615"),
        "boe",
    ),
    Informe(
        "BOE-A-2024-13379",
        "partidos",
        "Estados contables de los partidos políticos y aportaciones a sus fundaciones, "
        "ejercicio 2017",
        None,
        (2017,),
        _boe("2024/07/02", "BOE-A-2024-13379"),
        "boe",
    ),
    Informe(
        "BOE-A-2024-26886",
        "partidos",
        "Cuentas anuales de los partidos políticos, ejercicios 2018 y 2019",
        "1.532",
        (2018, 2019),
        _boe("2024/12/23", "BOE-A-2024-26886"),
        "boe",
        "2023-09-28",
    ),
    Informe(
        "BOE-A-2024-27233",
        "partidos",
        "Cuentas anuales de los partidos políticos, ejercicio 2020",
        "1.573",
        (2020,),
        _boe("2024/12/27", "BOE-A-2024-27233"),
        "boe",
    ),
    # --- Fundaciones y entidades vinculadas ---
    Informe(
        "BOE-A-2024-13270",
        "fundaciones",
        "Aportaciones a fundaciones y entidades vinculadas a los partidos, ejercicios 2018 y 2019",
        "1.492",
        (2018, 2019),
        _boe("2024/07/01", "BOE-A-2024-13270"),
        "boe",
    ),
    Informe(
        "BOE-A-2024-26885",
        "fundaciones",
        "Aportaciones a fundaciones y entidades vinculadas a los partidos, ejercicio 2020",
        None,
        (2020,),
        _boe("2024/12/23", "BOE-A-2024-26885"),
        "boe",
    ),
    Informe(
        "BOE-A-2026-15347",
        "fundaciones",
        "Aportaciones a fundaciones y entidades vinculadas a los partidos, ejercicios 2021 y 2022",
        None,
        (2021, 2022),
        _boe("2026/07/14", "BOE-A-2026-15347"),
        "boe",
        "2025-09-25",
    ),
    Informe(
        "congreso_XV_251-234",
        "fundaciones",
        "Aportaciones a fundaciones y entidades vinculadas a los partidos, ejercicio 2023",
        None,
        (2023,),
        _congreso("XV", "251-234"),
        "congreso",
    ),
    # --- Contabilidades electorales ---
    Informe(
        "BOE-A-2021-1738",
        "electoral",
        "Contabilidades de las elecciones a Cortes Generales de 28 de abril de 2019",
        None,
        (2019,),
        _boe("2021/02/06", "BOE-A-2021-1738"),
        "boe",
        proceso="generales_2019_04",
        fecha_eleccion="2019-04-28",
    ),
    Informe(
        "BOE-A-2021-1737",
        "electoral",
        "Contabilidades de las elecciones al Parlamento Europeo de 26 de mayo de 2019",
        None,
        (2019,),
        _boe("2021/02/06", "BOE-A-2021-1737"),
        "boe",
        proceso="europeas_2019",
        fecha_eleccion="2019-05-26",
    ),
    Informe(
        "BOE-A-2021-14022",
        "electoral",
        "Contabilidades de las elecciones locales de 26 de mayo de 2019",
        None,
        (2019,),
        _boe("2021/08/18", "BOE-A-2021-14022"),
        "boe",
        proceso="locales_2019",
        fecha_eleccion="2019-05-26",
    ),
    Informe(
        "BOE-A-2021-14021",
        "electoral",
        "Contabilidades de las elecciones a Cortes Generales de 10 de noviembre de 2019",
        None,
        (2019,),
        _boe("2021/08/18", "BOE-A-2021-14021"),
        "boe",
        proceso="generales_2019_11",
        fecha_eleccion="2019-11-10",
    ),
    Informe(
        "congreso_XV_251-153",
        "electoral",
        "Contabilidades de las elecciones locales de 28 de mayo de 2023",
        "1.612",
        (2023,),
        _congreso("XV", "251-153"),
        "congreso",
        "2025-02-27",
        proceso="locales_2023",
        fecha_eleccion="2023-05-28",
    ),
    Informe(
        "BOE-A-2026-8765",
        "electoral",
        "Contabilidades de las elecciones a Cortes Generales de 23 de julio de 2023",
        None,
        (2023,),
        _boe("2026/04/21", "BOE-A-2026-8765"),
        "boe",
        proceso="generales_2023",
        fecha_eleccion="2023-07-23",
    ),
    Informe(
        "BOE-A-2026-8766",
        "electoral",
        "Contabilidades de las elecciones al Parlamento Europeo de 9 de junio de 2024",
        None,
        (2024,),
        _boe("2026/04/21", "BOE-A-2026-8766"),
        "boe",
        proceso="europeas_2024",
        fecha_eleccion="2024-06-09",
    ),
    # --- Grupos políticos municipales en capitales de provincia ---
    Informe(
        "BOE-A-2024-27232",
        "capitales",
        "Actuaciones de los ayuntamientos de capitales de provincia sobre las dotaciones a los "
        "grupos políticos municipales, ejercicio 2022",
        "1.554",
        (2020, 2021, 2022),
        _boe("2024/12/27", "BOE-A-2024-27232"),
        "boe",
    ),
    Informe(
        "congreso_XV_251-159",
        "mocion",
        "Moción relativa a la modificación del régimen jurídico de las dotaciones económicas "
        "asignadas por las entidades locales a los grupos políticos",
        None,
        (),
        _congreso("XV", "251-159"),
        "congreso",
    ),
    Informe(
        "BOE-A-2023-13173",
        "mocion",
        "Moción relativa a la financiación, la actividad económico-financiera y el control de "
        "las formaciones políticas y de sus fundaciones",
        None,
        (),
        _boe("2023/06/02", "BOE-A-2023-13173"),
        "boe",
    ),
]


def descargar(informes: list[Informe] | None = None) -> list[Path]:
    """Descarga los PDF que falten (con pausa entre peticiones) a ``data/raw/tcu_partidos``."""
    rutas = []
    for inf in informes or INFORMES:
        dest = RAW / f"{inf.clave}.pdf"
        if not dest.exists():
            print(f"descargando {inf.url}", file=sys.stderr)
            http.download(inf.url, dest)
            time.sleep(PAUSA)
        rutas.append(dest)
    return rutas


_BUSQUEDAS_BOE = [
    "partidos políticos",
    "contabilidades elecciones",
    "grupos políticos",
    "fundaciones",
]


def descubrir_boe(desde: str = "2016-01-01") -> list[tuple[str, str]]:
    """Resoluciones de la Comisión Mixta en el BOE que no están en ``INFORMES``.

    Devuelve (BOE-A-…, título). Excluye las elecciones autonómicas que fiscaliza el Tribunal
    (Cantabria, Castilla-La Mancha, Extremadura, La Rioja, Murcia): no afectan a la CV.
    """
    conocidos = {i.clave for i in INFORMES}
    vistos: dict[str, str] = {}
    for q in _BUSQUEDAS_BOE:
        params = {
            "campo[0]": "ORIS",
            "dato[0][3]": "3",
            "campo[1]": "TITULOS",
            "dato[1]": q,
            "operador[1]": "and",
            "campo[2]": "DEM",
            "dato[2]": "Cortes Generales",
            "operador[2]": "and",
            "operador[6]": "and",
            "campo[6]": "FPU",
            "dato[6][0]": desde,
            "dato[6][1]": "",
            "page_hits": "500",
            "sort_field[0]": "FPU",
            "sort_order[0]": "desc",
            "accion": "Buscar",
        }
        t = http.get(f"{BOE}/buscar/boe.php", params=params, cache=False).decode("utf-8", "replace")
        time.sleep(PAUSA)
        for ident, titulo in filas_busqueda_boe(t):
            vistos.setdefault(ident, titulo)
    excluir = re.compile(r"Cantabria|Castilla-La Mancha|Extremadura|La Rioja|Murcia|igualdad")
    return [
        (i, t)
        for i, t in vistos.items()
        if i not in conocidos and "Tribunal de Cuentas" in t and not excluir.search(t)
    ]


def filas_busqueda_boe(page_html: str) -> list[tuple[str, str]]:
    out = []
    for m in re.finditer(r'<li class="resultado-busqueda[^"]*">(.*?)</li>', page_html, re.S):
        ids = re.findall(r"BOE-A-\d{4}-\d+", m.group(1))
        txt = re.sub(r"\s+", " ", htmlmod.unescape(re.sub(r"<[^>]+>", " ", m.group(1)))).strip()
        if ids:
            out.append((ids[0], txt))
    return out


# ---------------------------------------------------------------------------
# Texto y palabras del PDF
# ---------------------------------------------------------------------------


def _pdftotext(args: list[str]) -> str:
    r = subprocess.run(["pdftotext", *args], capture_output=True, check=True)
    return r.stdout.decode("utf-8", "replace")


@cache
def paginas_layout(pdf: Path) -> list[str]:
    """Texto de cada página con ``pdftotext -layout`` (índice 0 = página 1)."""
    return _pdftotext(["-layout", str(pdf), "-"]).split("\f")


@dataclass
class Palabra:
    x0: float
    x1: float
    y0: float
    y1: float
    texto: str

    @property
    def yc(self) -> float:
        return (self.y0 + self.y1) / 2


@dataclass
class Linea:
    pagina: int
    y: float
    palabras: list[Palabra]

    @property
    def texto(self) -> str:
        return " ".join(p.texto for p in self.palabras)


def palabras_xml(xml: str, primera_pagina: int = 1) -> list[list[Palabra]]:
    """Palabras por página a partir de la salida de ``pdftotext -bbox``.

    Las páginas apaisadas (texto girado 90°) se devuelven en coordenadas de lectura.
    """
    paginas: list[list[Palabra]] = []
    for bloque in re.split(r"<page\b", xml)[1:]:
        mh = re.search(r'width="([\d.]+)" height="([\d.]+)"', bloque)
        ancho, alto = (float(mh.group(1)), float(mh.group(2))) if mh else (595.0, 842.0)
        ps = []
        for m in re.finditer(
            r'<word xMin="([\d.]+)" yMin="([\d.]+)" xMax="([\d.]+)" yMax="([\d.]+)">(.*?)</word>',
            bloque,
        ):
            ps.append(
                Palabra(
                    float(m.group(1)),
                    float(m.group(3)),
                    float(m.group(2)),
                    float(m.group(4)),
                    htmlmod.unescape(m.group(5)),
                )
            )
        paginas.append(_endereza(ps, ancho, alto))
    return paginas


def _endereza(ps: list[Palabra], ancho: float, alto: float) -> list[Palabra]:
    """Gira las palabras de una página con texto vertical (tablas apaisadas)."""
    largas = [p for p in ps if len(p.texto) >= 4]
    if not largas or sum((p.y1 - p.y0) > (p.x1 - p.x0) for p in largas) < 0.6 * len(largas):
        return ps
    verticales = [p for p in ps if (p.y1 - p.y0) >= (p.x1 - p.x0) or len(p.texto) < 4]
    horizontales = [p for p in ps if p not in verticales]
    cands = [
        [Palabra(alto - p.y1, alto - p.y0, p.x0, p.x1, p.texto) for p in verticales],
        [Palabra(p.y0, p.y1, ancho - p.x1, ancho - p.x0, p.texto) for p in verticales],
    ]

    def puntos(pal: list[Palabra]) -> int:
        n = 0
        for ln in lineas([pal]):
            t = [p.texto for p in ln.palabras]
            if len(t) >= 2 and re.match(r"[A-Za-zÁÉÍÓÚÑáéíóúñ]", t[0]) and es_numero(t[-1]):
                n += 1
        return n

    mejor = max(cands, key=puntos)
    return horizontales + mejor


def palabras_pdf(pdf: Path, p1: int, p2: int) -> list[list[Palabra]]:
    return palabras_xml(_pdftotext(["-bbox", "-f", str(p1), "-l", str(p2), str(pdf), "-"]), p1)


def lineas(paginas: list[list[Palabra]], primera_pagina: int = 1) -> list[Linea]:
    """Agrupa las palabras de cada página en líneas por su centro vertical."""
    out: list[Linea] = []
    for npag, ps in enumerate(paginas, start=primera_pagina):
        grupos: list[list[Palabra]] = []
        for p in sorted(ps, key=lambda p: (p.yc, p.x0)):
            if grupos and abs(statistics.fmean(q.yc for q in grupos[-1]) - p.yc) < 3.0:
                grupos[-1].append(p)
            else:
                grupos.append([p])
        for g in grupos:
            g.sort(key=lambda p: p.x0)
            out.append(Linea(npag, statistics.fmean(p.yc for p in g), g))
    return out


# ---------------------------------------------------------------------------
# Números y nombres
# ---------------------------------------------------------------------------

_RE_NUM = re.compile(
    r"^-?\d{1,3}(?:\.\d{3})*(?:,\d+)?%?$|^-?\d+(?:,\d+)?%?$|^\(\d{1,3}(?:\.\d{3})*,\d+\)$"
)
_RE_IMPORTE = re.compile(r"^-?\d{1,3}(?:\.\d{3})*,\d{2}$")


def es_numero(t: str) -> bool:
    return bool(_RE_NUM.match(t.replace("−", "-")))


def num(t: str | None) -> float | None:
    """'1.234,56' -> 1234.56; '31,36%' -> 31.36; '---', '-', '' -> None."""
    if t is None:
        return None
    s = t.strip().replace("−", "-").replace("%", "").replace(" ", "")
    neg = s.startswith("(") and s.endswith(")")
    s = s.strip("()")
    if not s or not re.search(r"\d", s):
        return None
    s = s.replace(".", "").replace(",", ".")
    try:
        v = float(s)
    except ValueError:
        return None
    return -v if neg else v


def norm(s: str) -> str:
    """Clave de comparación: minúsculas, sin acentos ni signos."""
    s = unicodedata.normalize("NFKD", s.lower())
    s = "".join(c for c in s if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9]+", " ", s).strip()


def limpia_nombre(s: str) -> str:
    s = re.sub(r"\s+", " ", s).strip(" .")
    s = re.sub(r"\s*-\s*$", "", s)
    s = re.sub(r"\s+([,)])", r"\1", s)
    return s


# Formaciones, sedes y fundaciones valencianas (por nombre).
_CV_PATRONES = [
    r"compromis\b(?! per barcelona)",
    r"\bbloc\b",
    r"bloc nacionalista valencia",
    r"iniciativa del poble valencia",
    r"\bidpv\b",
    r"verds equo del pais valencia",
    r"\bpspv\b",
    r"\bppcv\b",
    r"\beupv\b",
    r"esquerra unida del pais valencia",
    r"pais valencia",
    r"comunitat valenciana",
    r"comunidad valenciana",
    r"valencian",
    r"\bvalencia\b(?! de (alcantara|don juan))",
    r"alacant",
    r"alicante",
    r"castello",
    r"castellon",
    r"som valencians",
    r"acord per guanyar",
    r"podem pv",
    r"podemos pv",
    r"societat i progres",
    r"fundacio nexe",
    r"fundacio emili castellano",
    r"fundacion ciudadania y valores",
]
_RE_CV = re.compile("|".join(_CV_PATRONES))


def es_cv(nombre: str) -> bool:
    return bool(_RE_CV.search(norm(nombre)))


_FORMA_SOCIETARIA = re.compile(
    r"\b(S\.?\s?A\.?\s?U?\.?|S\.?\s?L\.?\s?U?\.?|S\.?\s?L\.?\s?L\.?|S\.?\s?L\.?\s?N\.?\s?E\.?|"
    r"S\.?\s?COOP\.?|SCCL|S\.?C\.?C\.?L\.?|S\.?\s?A\.?\s?T\.?|C\.?\s?B\.?|S\.?\s?C\.?|"
    r"LIMITED|LTD\.?|INC\.?|LLC|GMBH|NYRT|B\.?V\.?|S\.?R\.?L\.?|S\.?P\.?A\.?|PLC|AG|SAS|"
    r"SOCIEDAD|COOPERATIVA)\b\.?",
    re.I,
)
_PALABRA_EMPRESA = re.compile(
    r"\b(BANCO|BANK|BANCA|CAIXA|CAJA|CAJAMAR|KUTXA|UNICAJA|IBERCAJA|ABANCA|BANKINTER|"
    r"FUNDACI[OÓ]N|FUNDACI[OÓ]|FUNDAZIOA|ASOCIACI[OÓ]N|GRUPO|GROUP|MEDIA|COMUNICACI[OÓ]N|"
    r"PUBLICIDAD|ADVERTISING|MARKETING|CONSULTORES|CONSULTING|CONSULTOR[IÍ]A|SERVICIOS|"
    r"SERVEIS|GR[AÁ]FICAS|GR[AÁ]FIQUES|IMPRENTA|AUDIOVISUALES|PRODUCCIONES|EDICIONES|"
    r"EDITORIAL|RADIO|TELEVISI[OÓ]N|DIARIO|PERI[OÓ]DICO|SOLUTIONS|SYSTEMS|STUDIO|ESTUDIO|"
    r"EVENTOS|EVENTS|SUMINISTROS|DISTRIBUCI|INVERSIONES|PETRONOR|TELEF[OÓ]NICA|CORREOS|"
    r"ILUMINACI[OÓ]N|AGENCIA|PLATFORMS|GOOGLE|META|TWITTER|AUTOCARES|TRANSPORTES|HOTEL|"
    r"MULTIMEDIA|DIGITAL|PRINT|ARTES)\b",
    re.I,
)


def es_persona_juridica(nombre: str) -> bool:
    """Heurística: forma societaria o palabra típica de empresa o entidad."""
    return bool(_FORMA_SOCIETARIA.search(nombre) or _PALABRA_EMPRESA.search(nombre))


_RE_NIF = re.compile(r"\b([ABCDEFGHJNPQRSUVW]-?\d{7}-?[0-9A-J])\b")


# ---------------------------------------------------------------------------
# Tablas de los anexos
# ---------------------------------------------------------------------------

_RE_RUIDO = re.compile(
    r"BOLET[IÍ]N OFICIAL|^N[uú]m\. \d+|cve: BOE|Verificable en|D\. L\.: M-1/1958|"
    r"^https://www\.boe\.es|Sec\. III\. P[aá]g|^\d+\s+Tribunal de Cuentas$|"
    r"^Tribunal de Cuentas\s+\d*$|^\d{1,3}$"
)
_PALABRAS_CABECERA = {
    "formaciones politicas",
    "formaciones",
    "ayuntamiento",
    "ayuntamientos",
    "fundaciones y",
    "fundaciones y entidades vinculadas",
    "denominacion",
    "entidad",
    "empresa",
    "partido",
    "apartado iii formaciones politicas",
}


@dataclass
class FilaTabla:
    nombre: str
    valores: dict[str, float | None]
    pagina: int
    es_total: bool = False
    marcas: list[str] = field(default_factory=list)


_RE_INICIO_ENTIDAD = re.compile(
    r"^(Fundaci[oó]n?|Asociaci[oó]n?|Sociedad|Instituto|Institut|Fundazioa|Partido|Partit|"
    r"Coalici[oó]n?|Federaci[oó]n?|Agrupaci[oó]n)\b"
)


def _es_ruido(ln: Linea) -> bool:
    return bool(_RE_RUIDO.search(ln.texto.strip()))


def _cola_numerica(ln: Linea) -> tuple[list[Palabra], list[Palabra]]:
    """Separa la línea en (nombre, valores): los valores son los tokens numéricos finales."""
    ps = ln.palabras
    i = len(ps)
    while i > 0 and (es_numero(ps[i - 1].texto) or ps[i - 1].texto in {"-", "---", "--"}):
        i -= 1
    nombre, vals = ps[:i], ps[i:]
    # índice de fila ("12  PARTIDO ...") al principio
    if nombre and re.fullmatch(r"\d{1,4}", nombre[0].texto) and (len(nombre) > 1 or vals):
        nombre = nombre[1:]
    return nombre, vals


def _sin_indice(nom: list[Palabra]) -> list[Palabra]:
    """Quita el número de orden de la fila ("12  PARTIDO …")."""
    if nom and re.fullmatch(r"\d{1,4}", nom[0].texto):
        return nom[1:]
    return nom


def _anclas(xs: list[float], tol: float = 12.0) -> list[float]:
    xs = sorted(xs)
    grupos: list[list[float]] = []
    for x in xs:
        if grupos and x - grupos[-1][-1] <= tol:
            grupos[-1].append(x)
        else:
            grupos.append([x])
    return [statistics.median(g) for g in grupos]


def _alinea_paginas(lns: list[Linea]) -> list[Linea]:
    """Corrige el desplazamiento horizontal entre páginas pares e impares del BOE.

    Toma como referencia el margen izquierdo de las filas con importes (primera palabra) de la
    última página y desplaza las demás páginas para que coincida.
    """
    margen: dict[int, float] = {}
    for ln in lns:
        if not any(_RE_IMPORTE.match(p.texto) for p in ln.palabras):
            continue
        letras = [p for p in ln.palabras if re.match(r"[^\W\d_]", p.texto)]
        if letras:
            x = letras[0].x0
            margen[ln.pagina] = min(margen.get(ln.pagina, x), x)
    if len(margen) < 2:
        return lns
    ref = margen[max(margen)]
    out = []
    for ln in lns:
        d = margen.get(ln.pagina, ref) - ref
        if abs(d) < 0.5:
            out.append(ln)
            continue
        ps = [Palabra(p.x0 - d, p.x1 - d, p.y0, p.y1, p.texto) for p in ln.palabras]
        out.append(Linea(ln.pagina, ln.y, ps))
    return out


def _ajusta_paginas(datos: list[tuple[Linea, list[Palabra], list[Palabra]]]) -> None:
    """Lleva los importes de cada página a la geometría de una página de referencia.

    Algunas páginas de un mismo anexo están compuestas a otra escala (columnas más estrechas).
    Para cada página se busca la transformación x' = a·x + b (0,85 ≤ a ≤ 1,2) que hace caer
    más bordes derechos de sus columnas sobre las de la referencia (la página de la fila
    TOTAL o, si no hay, la que tiene más columnas). Modifica las palabras en el sitio.
    """
    por_pag: dict[int, list[Palabra]] = {}
    for ln, _, vals in datos:
        por_pag.setdefault(ln.pagina, []).extend(v for v in vals if num(v.texto) is not None)
    if len(por_pag) < 2:
        return
    clus = {p: _anclas([v.x1 for v in vs], tol=6) for p, vs in por_pag.items()}
    tot = [
        ln.pagina
        for ln, nom, _ in datos
        if norm(" ".join(p.texto for p in nom)).startswith("total")
    ]
    ref = tot[-1] if tot else max(clus, key=lambda p: (len(clus[p]), len(por_pag[p])))
    glob = list(clus[ref])

    def puntos(cs: list[float], a: float, b: float) -> tuple[int, float]:
        n, err = 0, 0.0
        for c in cs:
            d = min(abs(a * c + b - g) for g in glob)
            if d <= 4:
                n += 1
                err += d
        return n, -err

    for p in sorted(clus, key=lambda p: -len(clus[p])):
        if p == ref:
            continue
        cs = clus[p]
        mejor = (puntos(cs, 1.0, 0.0), 1.0, 0.0)
        if mejor[0][0] < len(cs):
            for i in range(len(cs)):
                for j in range(i + 1, len(cs)):
                    for k in range(len(glob)):
                        for m in range(k + 1, len(glob)):
                            a = (glob[m] - glob[k]) / (cs[j] - cs[i])
                            if not 0.85 <= a <= 1.2:
                                continue
                            b = glob[k] - a * cs[i]
                            cand = (puntos(cs, a, b), a, b)
                            if cand[0] > mejor[0]:
                                mejor = cand
        (_, _), a, b = mejor
        if (a, b) != (1.0, 0.0):
            for v in por_pag[p]:
                v.x0, v.x1 = a * v.x0 + b, a * v.x1 + b
        for c in cs:
            x = a * c + b
            if all(abs(x - g) > 6 for g in glob):
                glob.append(x)
        glob.sort()


def parse_tabla(
    lns: list[Linea],
    columnas: list[str],
    *,
    tol: float = 28.0,
) -> list[FilaTabla]:
    """Filas de una tabla de anexo (nombre a la izquierda e importes alineados a la derecha).

    ``columnas``: nombres de las columnas numéricas de izquierda a derecha. Las columnas se
    anclan en el borde derecho de los valores de la fila TOTAL (o, si no hay, en los bordes
    derechos que se repiten en al menos dos filas); si el número de anclas no coincide con
    ``columnas`` se lanza ``ValueError``.
    """
    lns = _alinea_paginas([ln for ln in lns if not _es_ruido(ln)])
    # descarta lo que queda a la derecha del último importe (cabeceras de página giradas)
    derecha = max(
        (
            p.x1
            for ln in lns
            for p in ln.palabras
            if _RE_IMPORTE.match(p.texto) or re.fullmatch(r"\d+,\d+%", p.texto)
        ),
        default=None,
    )
    if derecha is not None:
        lns = [
            Linea(ln.pagina, ln.y, [p for p in ln.palabras if p.x0 <= derecha + 15]) for ln in lns
        ]
        lns = [ln for ln in lns if ln.palabras]
    partes = [(ln, *_cola_numerica(ln)) for ln in lns]
    # filas con valores: al menos un importe con decimales o porcentaje, o un entero grande
    datos = [
        (ln, nom, vals)
        for ln, nom, vals in partes
        if any(_RE_IMPORTE.match(v.texto) or v.texto.endswith("%") for v in vals)
    ]
    if not datos:
        return []
    # zona numérica: desde el borde izquierdo del importe más a la izquierda
    zona = (
        min(
            v.x0
            for _, _, vals in datos
            for v in vals
            if _RE_IMPORTE.match(v.texto) or v.texto.endswith("%")
        )
        - 30
    )
    partes = [
        (ln, _sin_indice(nom + [v for v in vals if v.x1 < zona]), [v for v in vals if v.x1 >= zona])
        for ln, nom, vals in partes
    ]
    ids = {id(d[0]) for d in datos}
    datos = [(ln, nom, vals) for ln, nom, vals in partes if vals and id(ln) in ids]
    _ajusta_paginas(datos)

    def repetidas(cand: list[float], solo_importes: bool) -> list[float]:
        out = []
        for a in cand:
            n = sum(
                1
                for _, _, vals in datos
                for v in vals
                if abs(v.x1 - a) <= 12
                and num(v.texto) is not None
                and (not solo_importes or _RE_IMPORTE.match(v.texto))
            )
            if n >= 2:
                out.append(a)
        return out

    totales = [d for d in datos if norm(" ".join(p.texto for p in d[1])).startswith("total")]
    if totales:
        anclas = sorted(v.x1 for v in totales[-1][2] if num(v.texto) is not None)
        if len(anclas) < len(columnas):
            # columnas vacías en la fila TOTAL: bordes de importes repetidos en varias filas
            cand = _anclas(
                [v.x1 for _, _, vals in datos for v in vals if _RE_IMPORTE.match(v.texto)]
            )
            for a in repetidas(cand, True):
                if all(abs(a - b) > tol for b in anclas):
                    anclas.append(a)
            anclas.sort()
    else:
        cand = _anclas([v.x1 for _, _, vals in datos for v in vals if num(v.texto) is not None])
        anclas = repetidas(cand, False)
    if len(anclas) != len(columnas):
        raise ValueError(
            f"{len(anclas)} columnas detectadas ({[round(a) for a in anclas]}) y "
            f"{len(columnas)} esperadas: {columnas}"
        )
    zona += 30

    filas: list[tuple[Linea, list[str], FilaTabla]] = []
    for ln, nom, vals in partes:
        if any(_RE_IMPORTE.match(v.texto) or v.texto.endswith("%") for v in vals):
            valores: dict[str, float | None] = dict.fromkeys(columnas)
            for v in vals:
                x = num(v.texto)
                if x is None:
                    continue
                j = min(range(len(anclas)), key=lambda k: abs(anclas[k] - v.x1))
                if abs(anclas[j] - v.x1) > tol:
                    continue
                valores[columnas[j]] = x
            nombre = [p.texto for p in nom]
            filas.append((ln, nombre, FilaTabla("", valores, ln.pagina)))
    # Celdas del nombre: cadenas de líneas (con o sin importes) separadas como mucho por
    # 1,25 veces la altura de la letra; entre filas distintas hay más aire. Una cadena con
    # una fila de importes es su nombre; sin ninguna, una fila sin importes; con varias, cada
    # línea suelta va a la fila más cercana.
    alto = statistics.median(p.y1 - p.y0 for ln in lns for p in ln.palabras)
    pasos = sorted(
        b[0].y - a[0].y
        for a, b in zip(filas, filas[1:], strict=False)
        if a[0].pagina == b[0].pagina and b[0].y - a[0].y > 1.2 * alto
    )
    paso_min = pasos[len(pasos) // 10] if pasos else 2 * alto
    salto = max(1.1 * alto, min(0.9 * paso_min, 1.6 * alto))
    nodos: list[tuple[Linea, int | None, str]] = []  # (línea, índice de fila o None, texto)
    for k, (ln, _, _) in enumerate(filas):
        nodos.append((ln, k, ""))
    for ln, _nom, vals in partes:
        if any(_RE_IMPORTE.match(v.texto) or v.texto.endswith("%") for v in vals):
            continue
        if not ln.palabras or ln.palabras[-1].x1 > zona + 4:
            continue  # cabecera o texto que invade las columnas numéricas
        txt = ln.texto.strip()
        if norm(txt) in _PALABRAS_CABECERA or re.match(r"^\(\d+\)|^\(\*+\)|^Nota|^\(en ", txt):
            continue
        if not any(f[0].pagina == ln.pagina for f in filas) or re.fullmatch(r"\d{1,4}", txt):
            continue
        nodos.append((ln, None, txt))
    nodos.sort(key=lambda n: (n[0].pagina, n[0].y))
    cadenas: list[list[tuple[Linea, int | None, str]]] = []
    for n in nodos:
        c = cadenas[-1] if cadenas else None
        if c and c[-1][0].pagina == n[0].pagina and n[0].y - c[-1][0].y <= salto:
            c.append(n)
        else:
            cadenas.append([n])

    # dentro de una cadena, una línea que empieza por "Fundación", "Asociación"… abre otra
    # entidad (tablas de fundaciones con el interlineado apretado)
    def texto_nodo(n: tuple[Linea, int | None, str]) -> str:
        if n[1] is None:
            return n[2]
        return " ".join(t for t in filas[n[1]][1] if not t.startswith("\x00"))

    trozos_c: list[list[tuple[Linea, int | None, str]]] = []
    for c in cadenas:
        actual_c: list[tuple[Linea, int | None, str]] = []
        for n in c:
            if actual_c and _RE_INICIO_ENTIDAD.match(texto_nodo(n)):
                trozos_c.append(actual_c)
                actual_c = []
            actual_c.append(n)
        trozos_c.append(actual_c)
    # alineación vertical de las celdas: centrada (hay nombres que empiezan por encima de
    # la línea de importes) o arriba (solo continúan por debajo)
    arriba = abajo = 0
    for c in trozos_c:
        idx = [i for i, n in enumerate(c) if n[1] is not None]
        if len(idx) == 1 and len(c) > 1:
            arriba += idx[0] > 0
            abajo += idx[0] == 0
    sin_nombre = sum(1 for _, nom, _ in filas if not any(not t.startswith("\x00") for t in nom))
    centrada = sin_nombre > 0 or (arriba > 0 and arriba >= 0.3 * (arriba + abajo))
    for c in trozos_c:
        con_fila = [n for n in c if n[1] is not None]
        if not con_fila:
            # fila sin importes, solo si está entre filas de la misma página
            ys = [f[0].y for f in filas if f[0].pagina == c[0][0].pagina]
            if ys and min(ys) < c[0][0].y < max(ys):
                # varias entidades seguidas sin importes: corta donde empieza otra
                grupos: list[list[tuple[Linea, int | None, str]]] = []
                for n in c:
                    if grupos and not _RE_INICIO_ENTIDAD.match(n[2]):
                        grupos[-1].append(n)
                    else:
                        grupos.append([n])
                for g in grupos:
                    ref = g[len(g) // 2][0]
                    nombre = [f"\x00{n[0].y}\x00{n[2]}" for n in g]
                    filas.append((ref, nombre, FilaTabla("", dict.fromkeys(columnas), ref.pagina)))
            continue
        # varias filas en la cadena: las celdas van centradas en la línea de importes, así
        # que cada fila se queda debajo tantas líneas como tiene encima
        encima = 0
        pend: list[tuple[Linea, int | None, str]] = []
        actual: int | None = None
        for n in c + [(c[-1][0], -1, "")]:
            if n[1] is None:
                pend.append(n)
                continue
            if actual is None:
                for x in pend:
                    filas[n[1]][1].append(f"\x00{x[0].y}\x00{x[2]}")
                encima = len(pend)
            elif n[1] == -1:
                for x in pend:
                    filas[actual][1].append(f"\x00{x[0].y}\x00{x[2]}")
            else:
                k = min(encima, len(pend)) if centrada else len(pend)
                for x in pend[:k]:
                    filas[actual][1].append(f"\x00{x[0].y}\x00{x[2]}")
                for x in pend[k:]:
                    filas[n[1]][1].append(f"\x00{x[0].y}\x00{x[2]}")
                encima = len(pend) - k
            actual = n[1] if n[1] != -1 else actual
            pend = []
    filas.sort(key=lambda f: (f[0].pagina, f[0].y))
    out = []
    for ln, partes_nom, fila in filas:
        trozos: list[tuple[float, str]] = []
        for t in partes_nom:
            if t.startswith("\x00"):
                _, y, s = t.split("\x00")
                trozos.append((float(y), s))
        propio = " ".join(t for t in partes_nom if not t.startswith("\x00"))
        if propio:
            trozos.append((ln.y, propio))
        trozos.sort()
        nombre = limpia_nombre(" ".join(s for _, s in trozos if s))
        marcas = re.findall(r"\(\*+\)|\(\d\)", nombre)
        nombre = limpia_nombre(re.sub(r"\(\*+\)|\(\d\)", "", nombre))
        fila.nombre = nombre
        fila.marcas = marcas
        fila.es_total = norm(nombre).startswith("total")
        out.append(fila)
    return out


def valida_tabla(filas: list[FilaTabla]) -> dict[str, tuple[float, float]]:
    """Columnas cuya suma de filas no cuadra con la fila TOTAL: {col: (suma, total)}."""
    tot = [f for f in filas if f.es_total]
    if not tot:
        return {}
    t = tot[-1]
    malas = {}
    for col, v in t.valores.items():
        if v is None or col.startswith("pct"):
            continue
        s = sum((f.valores.get(col) or 0) for f in filas if not f.es_total)
        if abs(s - v) > max(1.0, abs(v) * 0.001):
            malas[col] = (round(s, 2), v)
    return malas


def _pagina_titulo(paginas: list[str], patron: str, desde: int = 0) -> int | None:
    """Página (índice 0) donde empieza la última racha de páginas que casan con ``patron``
    y tienen importes detrás (las cabeceras repetidas de una tabla larga forman una racha)."""
    rx = re.compile(patron, re.I | re.S)
    hallada = None
    previa = False
    for i in range(desde, len(paginas)):
        t = re.sub(r"\s+", " ", paginas[i])
        m = rx.search(t)
        ok = bool(m and re.search(r"\d,\d\d\b", t[m.end() :]))
        if ok and not previa:
            hallada = i
        previa = ok
    return hallada


@dataclass(frozen=True)
class Anexo:
    titulo: str  # regex del título del anexo
    tabla: str  # nombre lógico de la tabla
    columnas: tuple[str, ...]
    ejercicio: int | None = None
    max_paginas: int = 12


def lineas_anexo(pdf: Path, anexo: Anexo) -> list[Linea]:
    """Líneas desde el título del anexo hasta la fila TOTAL o el siguiente anexo."""
    pags = paginas_layout(pdf)
    i = _pagina_titulo(pags, anexo.titulo)
    if i is None:
        raise LookupError(f"no se encuentra el anexo {anexo.titulo!r} en {pdf.name}")
    fin = min(len(pags), i + anexo.max_paginas)
    lns = lineas(palabras_pdf(pdf, i + 1, fin), i + 1)
    rx = re.compile(anexo.titulo, re.I)
    # empieza tras el título
    texto_acum = ""
    inicio = 0
    for k, ln in enumerate(lns):
        if ln.pagina != i + 1:
            break
        texto_acum += " " + ln.texto
        if rx.search(re.sub(r"\s+", " ", texto_acum)):
            inicio = k + 1
            break
    out = []
    for ln in lns[inicio:]:
        t = ln.texto.strip()
        if re.match(r"^(A\s?N\s?E\s?X\s?O|ANEXO)\s+[IVXL\d]+\b", t) and out:
            break
        out.append(ln)
        if re.match(r"^TOTAL(ES)?\b", t, re.I) and any(es_numero(p.texto) for p in ln.palabras):
            break
    return out


# ---------------------------------------------------------------------------
# Configuración de los anexos por informe
# ---------------------------------------------------------------------------

PUB = (
    "subv_estatales",
    "subv_gobiernos_autonomicos",
    "aport_cortes_generales",
    "aport_asambleas_autonomicas",
    "aport_entidades_locales",
    "otras_subvenciones",
    "total_financiacion_publica",
)
PRIV_A = (  # 2014-2015
    "cuotas_aportaciones_afiliados",
    "aportaciones_cargos_publicos",
    "donaciones_privadas",
    "ingresos_electorales_privados",
    "otros_recursos",
    "total_financiacion_privada",
)
PRIV_B = (  # 2016-2017
    "donaciones_personas_fisicas",
    "cuotas_aportaciones_afiliados",
    "aportaciones_cargos_publicos",
    "otros_recursos",
    "total_financiacion_privada",
)
PRIV_C = (  # 2018 en adelante
    "cuotas_aportaciones_afiliados",
    "aportaciones_cargos_publicos",
    "donaciones_personas_fisicas",
    "otros_recursos",
    "total_financiacion_privada",
)
DEUDA6 = (
    "deuda_ec_electoral",
    "deuda_ec_hipotecaria",
    "deuda_ec_no_hipotecaria",
    "deuda_terceros",
    "total_deudas",
    "pct_deudas_sobre_balance",
)
DEUDA7 = (
    "deuda_ec_electoral",
    "deuda_ec_hipotecaria",
    "deuda_ec_no_hipotecaria",
    "deuda_terceros_electoral",
    "deuda_terceros_ordinaria",
    "total_deudas",
    "pct_deudas_sobre_balance",
)
FUND = ("donaciones_aportaciones", "subvenciones_publicas")
ELEC5 = (
    "gastos_ordinarios_justificados",
    "gastos_ordinarios_no_pagados",
    "gastos_envios_justificados",
    "envios_con_derecho",
    "propuesta_reduccion_subvencion",
)
ELEC4 = (
    "gastos_ordinarios_justificados",
    "gastos_envios_justificados",
    "envios_con_derecho",
    "propuesta_reduccion_subvencion",
)

# tabla lógica: publica | privada | deuda | subv_electorales | fundaciones | electoral |
# capitales. Las columnas "concepto@AAAA" llevan el ejercicio en el nombre.
ANEXOS: dict[str, list[Anexo]] = {
    "BOE-A-2018-5694": [
        Anexo(r"FINANCIACI.N P.BLICA\. EJERCICIO 2014", "publica", PUB, 2014),
        Anexo(r"FINANCIACI.N P.BLICA\. EJERCICIO 2015", "publica", PUB, 2015),
        Anexo(
            r"ANEXO III SUBVENCIONES ELECTORALES",
            "subv_electorales",
            ("subvenciones_electorales@2014", "subvenciones_electorales@2015"),
        ),
        Anexo(r"FINANCIACI.N PRIVADA\. EJERCICIO 2014", "privada", PRIV_A, 2014),
        Anexo(r"FINANCIACI.N PRIVADA\. EJERCICIO 2015", "privada", PRIV_A, 2015),
        Anexo(
            r"ANEXO VI .{0,80}DONACIONES",
            "fundaciones",
            ("donaciones_aportaciones@2014", "donaciones_aportaciones@2015"),
        ),
        Anexo(
            r"ANEXO VII SUBVENCIONES PUBLICAS",
            "fundaciones",
            ("subvenciones_publicas@2014", "subvenciones_publicas@2015"),
        ),
    ],
    "BOE-A-2022-11615": [
        Anexo(r"ANEXO I Deuda con entidades de cr.dito", "deuda", DEUDA6, 2016),
        Anexo(r"ANEXO II RECURSOS ORDINARIOS DE LA FINANCIACI.N P.BLICA", "publica", PUB, 2016),
        Anexo(r"ANEXO III Subvenciones", "subv_electorales", ("subvenciones_electorales",), 2016),
        Anexo(r"ANEXO IV RECURSOS DE LA FINANCIACI.N PRIVADA", "privada", PRIV_B, 2016),
        Anexo(r"ANEXO VI DONACIONES Y", "fundaciones", FUND, 2016),
    ],
    "BOE-A-2024-13379": [
        Anexo(r"ANEXO III - ENDEUDAMIENTO", "deuda", DEUDA7, 2017),
        Anexo(r"ANEXO IV RECURSOS ORDINARIOS", "publica", PUB, 2017),
        Anexo(r"ANEXO V ", "subv_electorales", ("subvenciones_electorales",), 2017),
        Anexo(r"ANEXO VI RECURSOS DE LA FINANCIACI.N PRIVADA", "privada", PRIV_B, 2017),
        Anexo(r"ANEXO VIII DONACIONES Y", "fundaciones", FUND, 2017),
    ],
    "BOE-A-2024-26886": [
        Anexo(r"ANEXO III\. ENDEUDAMIENTO AL CIERRE", "deuda", DEUDA7, 2019),
        Anexo(r"ANEXO IV\. RECURSOS ORDINARIOS DE LA FINANCIACI.N P.BLICA", "publica", PUB, 2018),
        Anexo(r"ANEXO V\. RECURSOS ORDINARIOS DE LA FINANCIACI.N P.BLICA", "publica", PUB, 2019),
        Anexo(
            r"ANEXO VI\. SUBVENCIONES ELECTORALES",
            "subv_electorales",
            ("subvenciones_electorales@2018", "subvenciones_electorales@2019"),
        ),
        Anexo(r"ANEXO VII\. RECURSOS DE LA FINANCIACI.N PRIVADA", "privada", PRIV_C, 2018),
        Anexo(r"ANEXO VIII\. RECURSOS DE LA FINANCIACI.N PRIVADA", "privada", PRIV_C, 2019),
    ],
    "BOE-A-2024-27233": [
        Anexo(r"ANEXO III\. ENDEUDAMIENTO AL CIERRE", "deuda", DEUDA7, 2020),
        Anexo(r"ANEXO IV\. RECURSOS ORDINARIOS DE LA FINANCIACI.N P.BLICA", "publica", PUB, 2020),
        Anexo(r"ANEXO V\. RECURSOS ORDINARIOS DE LA FINANCIACI.N PRIVADA", "privada", PRIV_C, 2020),
        Anexo(
            r"ANEXO VI\. SUBVENCIONES ELECTORALES",
            "subv_electorales",
            ("subvenciones_electorales",),
            2020,
        ),
    ],
    "BOE-A-2024-13270": [
        Anexo(r"ANEXO III Donaciones, aportaciones y subvenciones", "fundaciones", FUND, 2018),
        Anexo(r"ANEXO IV Donaciones, aportaciones y subvenciones", "fundaciones", FUND, 2019),
    ],
    "BOE-A-2024-26885": [
        Anexo(r"ANEXO III\. DONACIONES, APORTACIONES Y SUBVENCIONES", "fundaciones", FUND, 2020),
    ],
    "BOE-A-2026-15347": [
        Anexo(r"ANEXO III\. DONACIONES, APORTACIONES Y SUBVENCIONES", "fundaciones", FUND, 2021),
        Anexo(r"ANEXO IV\. DONACIONES, APORTACIONES Y SUBVENCIONES", "fundaciones", FUND, 2022),
    ],
    "congreso_XV_251-234": [
        Anexo(r"ANEXO III\. DONACIONES, APORTACIONES Y SUBVENCIONES", "fundaciones", FUND, 2023),
    ],
    "BOE-A-2021-1738": [Anexo(r"ANEXO RESUMEN DE LOS GASTOS DECLARADOS", "electoral", ELEC5)],
    "BOE-A-2021-1737": [Anexo(r"ANEXO RESUMEN DE LOS GASTOS DECLARADOS", "electoral", ELEC5)],
    "BOE-A-2021-14021": [Anexo(r"ANEXO II Resumen de los gastos declarados", "electoral", ELEC5)],
    "BOE-A-2021-14022": [
        Anexo(r"ANEXO II Resumen de los gastos declarados", "electoral", ELEC4, max_paginas=14)
    ],
    "congreso_XV_251-153": [
        Anexo(r"Apartado III\s*.\s*Formaciones pol.ticas", "electoral", ELEC4, max_paginas=14)
    ],
    "BOE-A-2026-8765": [Anexo(r"ANEXO I RESUMEN DE LOS GASTOS DECLARADOS", "electoral", ELEC4)],
    "BOE-A-2026-8766": [Anexo(r"ANEXO I RESUMEN DE LOS GASTOS DECLARADOS", "electoral", ELEC4)],
    "BOE-A-2024-27232": [
        Anexo(
            r"ANEXO 2\. DOTACIONES A LOS GRUPOS MUNICIPALES",
            "capitales",
            ("dotacion@2020", "dotacion@2021", "dotacion@2022"),
        ),
        Anexo(
            r"ANEXO 8\. DOTACI.N ECON.MICA",
            "capitales",
            (
                "dotacion@2022",
                "gastos_personal@2022",
                "gastos_materiales@2022",
                "total_otros_gastos@2022",
                "total_recursos_asignados@2022",
            ),
        ),
        Anexo(
            r"ANEXO 9\. DOTACI.N ECON.MICA",
            "capitales",
            (
                "concejales@2022",
                "dotacion@2022",
                "dotacion_por_concejal@2022",
                "total_otros_gastos@2022",
                "otros_gastos_por_concejal@2022",
                "financiacion_por_concejal@2022",
            ),
        ),
        Anexo(
            r"ANEXO 10\. GASTOS DE PERSONAL",
            "capitales",
            (
                "n_funcionarios@2022",
                "gasto_funcionarios@2022",
                "n_eventuales@2022",
                "gasto_eventuales@2022",
                "n_otro_personal@2022",
                "gasto_otro_personal@2022",
                "n_total_personal@2022",
                "gasto_total_personal@2022",
            ),
        ),
    ],
}

CAPITALES_CV = {
    "valencia": "Valencia",
    "alicante": "Alicante",
    "alicante alacant": "Alicante",
    "castello de la plana": "Castellón de la Plana",
    "castellon de la plana": "Castellón de la Plana",
}


def _concepto(col: str, ejercicio: int | None) -> tuple[str, int | None]:
    if "@" in col:
        c, a = col.split("@")
        return c, int(a)
    return col, ejercicio


def extraer_anexos(inf: Informe, pdf: Path) -> tuple[list[dict], list[dict]]:
    """Filas largas (una por formación/entidad y concepto) de los anexos del informe, y las
    comprobaciones de cada tabla contra su fila TOTAL."""
    filas: list[dict] = []
    val: list[dict] = []
    for an in ANEXOS.get(inf.clave, []):
        try:
            tabla = parse_tabla(lineas_anexo(pdf, an), list(an.columnas))
        except (LookupError, ValueError) as e:
            print(f"  {inf.clave} {an.titulo}: {e}", file=sys.stderr)
            val.append({"informe": inf.clave, "anexo": an.titulo, "filas": 0, "error": str(e)})
            continue
        malas = valida_tabla(tabla)
        val.append(
            {
                "informe": inf.clave,
                "anexo": an.titulo,
                "filas": sum(not f.es_total for f in tabla),
                "con_total": any(f.es_total for f in tabla),
                "error": "; ".join(f"{k}: suma {s} != total {t}" for k, (s, t) in malas.items()),
            }
        )
        for f in tabla:
            if f.es_total or not f.nombre:
                continue
            for col, v in f.valores.items():
                concepto, ejercicio = _concepto(col, an.ejercicio)
                filas.append(
                    {
                        "informe": inf.clave,
                        "tabla": an.tabla,
                        "anexo": an.titulo,
                        "ejercicio": ejercicio,
                        "nombre": f.nombre,
                        "concepto": concepto,
                        "valor": v,
                        "notas": " ".join(f.marcas) or None,
                        "pagina": f.pagina,
                    }
                )
    return filas, val


# ---------------------------------------------------------------------------
# Secciones por formación / fundación (texto -layout)
# ---------------------------------------------------------------------------

_RE_LINEA_RUIDO = re.compile(
    r"BOLET[IÍ]N OFICIAL DEL ESTADO|^\s*N[uú]m\. \d+\s+\w+ \d+ de \w+ de \d{4}|cve: BOE|"
    r"Verificable en https|^\s*https://www\.boe\.es|D\. L\.: M-1/1958|^\s*\d+\s*$|"
    r"Tribunal de Cuentas\s*$|ANEXOS AL INFORME DE FISCALIZACI"
)


def secciones(paginas: list[str], prefijo: str) -> list[tuple[str, int, str]]:
    """Secciones encabezadas por "II.7. NOMBRE" (o "III.7.") en el cuerpo del informe.

    Devuelve (nombre, página de inicio, texto sin cabeceras ni pies). Se descartan las
    entradas del índice (líneas con puntos suspensivos o seguidas de otra entrada).
    """
    rx = re.compile(rf"^\s*{prefijo}\.(\d+)\.?\s+(\S.*?)\.?\s*$")
    marcas: list[tuple[int, int, str]] = []  # (página, línea, nombre)
    todas: list[tuple[int, str]] = []
    for npag, t in enumerate(paginas, start=1):
        for ln in t.split("\n"):
            if _RE_LINEA_RUIDO.search(ln):
                continue
            todas.append((npag, ln))
    for k, (npag, ln) in enumerate(todas):
        m = rx.match(ln)
        if not m or "...." in ln:
            continue
        nombre = m.group(2).strip()
        if not re.search(r"[A-ZÁÉÍÓÚÑ]{3}", nombre) or nombre != nombre.upper():
            continue
        # en el índice la siguiente línea no vacía es otra entrada
        sig = next((x for _, x in todas[k + 1 : k + 4] if x.strip()), "")
        if rx.match(sig):
            continue
        # sangría grande: encabezado centrado
        if len(ln) - len(ln.lstrip()) < 8:
            continue
        marcas.append((k, npag, limpia_nombre(nombre)))
    out = []
    for i, (k, npag, nombre) in enumerate(marcas):
        fin = marcas[i + 1][0] if i + 1 < len(marcas) else len(todas)
        texto = "\n".join(x for _, x in todas[k + 1 : fin])
        # corta en las conclusiones o los anexos
        corte = re.search(
            r"\n\s*(?:I[VX]|V|III)\.\s+(CONCLUSIONES|PROPUESTAS|RECOMENDACIONES)"
            r"|\n\s*ANEXOS\s*\n",
            texto,
        )
        if corte:
            texto = texto[: corte.start()]
        # los balances y cuentas de resultados de cada formación van como anexos propios
        anexo = re.search(r"\n\s*ANEXO I\s*\n", texto)
        if anexo:
            texto = texto[: anexo.start()]
        out.append((nombre, npag, texto))
    return out


def _colapsa(t: str) -> str:
    return re.sub(r"\s+", " ", t)


# --- fichas de las contabilidades electorales ---

_FICHA = {
    "limite_gastos": r"L[ií]mite m[aá]ximo de gastos\s+(-?[\d.]+,\d\d)",
    "gastos_computables_limite": r"Gastos a considerar a efectos de l[ií]mite m[aá]ximo de\s+"
    r"(-?[\d.]+,\d\d)",
    "exceso_limite": r"Exceso en el l[ií]mite m[aá]ximo de gastos\s+(NO|S[IÍ]|-?[\d.]+,\d\d)",
    "aportaciones_privadas": r"Aportaciones privadas\s+(-?[\d.]+,\d\d)",
    "operaciones_endeudamiento": r"Operaciones de endeudamiento\s+(-?[\d.]+,\d\d)",
    "adelantos_subvenciones": r"Adelantos de subvenciones\s+(-?[\d.]+,\d\d)",
    "aportaciones_partido": r"Aportaciones del Partido\s+(-?[\d.]+,\d\d)",
    "total_recursos": r"Total recursos\s+(-?[\d.]+,\d\d)",
    "gastos_declarados_ordinarios": r"A\) Gastos declarados\s+(-?[\d.]+,\d\d)",
    "total_gastos_ordinarios_justificados": r"F\) Total gastos electorales ordinarios "
    r"justificados\s+(-?[\d.]+,\d\d)",
    "deuda_proveedores": r"Deuda con proveedores\s+(NO|S[IÍ]|-?[\d.]+,\d\d)",
    "saldo_tesoreria": r"Saldo tesorer[ií]a electoral\s+(-?[\d.]+,\d\d)",
}


def parse_ficha_electoral(texto: str) -> dict:
    """Cuadro-resumen de una formación en los informes de contabilidades electorales."""
    t = _colapsa(texto[:9000])
    out: dict = {}
    for k, rx in _FICHA.items():
        m = re.search(rx, t)
        v = m.group(1) if m else None
        if k in ("exceso_limite", "deuda_proveedores"):
            if v is None:
                out[k] = None
            elif v.upper().startswith("NO"):
                out[k] = 0.0
            elif v.upper().startswith("S"):
                out[k] = None  # "SÍ" sin importe
            else:
                out[k] = num(v)
        else:
            out[k] = (
                num(v)
                if v
                else (
                    0.0
                    if k
                    in (
                        "operaciones_endeudamiento",
                        "adelantos_subvenciones",
                        "aportaciones_privadas",
                        "aportaciones_partido",
                    )
                    and "Total recursos" in t
                    else None
                )
            )
    return out


def parse_fichas_electorales(paginas: list[str]) -> list[dict]:
    filas = []
    for nombre, npag, texto in secciones(paginas, "III"):
        if "LIMITES DE GASTOS" not in texto.upper() and "Total recursos" not in texto:
            continue
        d = parse_ficha_electoral(texto)
        if all(v is None for v in d.values()):
            continue
        filas.append({"formacion": nombre, "pagina": npag, **d})
    return filas


# --- entidades del art. 133 de la LOREG (anexo II de los informes de 2023 y 2024) ---


def parse_entidades_133(paginas: list[str]) -> list[dict]:
    """Entidades financieras (art. 133.3) y empresas (art. 133.5) que no informaron."""
    texto = "\n".join(paginas)
    filas = []
    for bloque, tipo in (
        (r"ENTIDADES FINANCIERAS QUE HAN INCUMPLIDO EL ART[IÍ]CULO 133\.3", "entidad_financiera"),
        (r"EMPRESAS QUE HAN INCUMPLIDO EL ART[IÍ]CULO 133\.5", "proveedor"),
    ):
        for m in re.finditer(bloque, texto):
            resto = texto[m.end() :]
            fin = re.search(
                r"EMPRESAS QUE HAN INCUMPLIDO|ENTIDADES FINANCIERAS QUE|\f|"
                r"https://www\.boe\.es\s+BOLET",
                resto,
            )
            cuerpo = resto[: fin.start()] if fin else resto[:20000]
            pendiente = ""
            for ln in cuerpo.split("\n"):
                if _RE_LINEA_RUIDO.search(ln) or not ln.strip():
                    continue
                if re.search(r"Importe contabilizado|\(en euros\)|LOREG", ln):
                    continue
                mm = re.match(r"^\s*(.*?)\s{2,}(-?[\d.]+,\d\d)\s{2,}(\S.*?)\s*$", ln)
                if mm:
                    nombre = (pendiente + " " + mm.group(1)).strip() if mm.group(1) else pendiente
                    filas.append(
                        {
                            "tipo": tipo,
                            "nombre": limpia_nombre(nombre),
                            "importe": num(mm.group(2)),
                            "formacion": mm.group(3).strip(),
                        }
                    )
                    pendiente = ""
                else:
                    trozo = ln.strip()
                    if (
                        filas
                        and not pendiente
                        and re.fullmatch(r"[A-ZÁÉÍÓÚÑ0-9 ,.()&'\-]+", trozo)
                        and len(trozo) < 40
                        and filas[-1]["nombre"].endswith(tuple("ABCDEFGHIJKLMNOPQRSTUVWXYZ"))
                        and re.match(r"^\s{20,}", ln)
                        and _continua(filas[-1]["nombre"], trozo)
                    ):
                        filas[-1]["nombre"] = limpia_nombre(filas[-1]["nombre"] + " " + trozo)
                    else:
                        pendiente = (pendiente + " " + trozo).strip()
    return filas


def _continua(previo: str, trozo: str) -> bool:
    """¿``trozo`` es la segunda línea del nombre anterior (p. ej. "LIMITED (E)")?"""
    return bool(re.match(r"^(LIMITED|LTD|S\.?L|S\.?A|CONSULTORES|\(E\))", trozo))


# --- fundaciones ---


def parse_fundacion(texto: str) -> dict:
    """Datos de la ficha de una fundación: partido vinculado, ejercicio, aportaciones,
    subvenciones por concedente y personas jurídicas citadas."""
    t = _colapsa(texto)
    out: dict = {}
    m = re.search(r"PARTIDO POL[IÍ]TICO VINCULADO:\s*(.+?)\s+PROTECTORADO", t)
    out["partido"] = (
        re.split(
            r"\s+(?:Departamento|Ministerio|Consejer[ií]a|Gobierno|Generalitat)\b", m.group(1)
        )[0].strip()
        if m
        else None
    )
    m = re.search(r"(?:cuentas anuales|estados financieros) (?:del|de los) ejercicios? (20\d\d)", t)
    if not m:
        m = re.search(r"ejercicio (20\d\d)", t)
    out["ejercicio"] = int(m.group(1)) if m else None
    # resumen de aportaciones (texto con columnas)
    lineas_t = texto.split("\n")
    ini = next((i for i, x in enumerate(lineas_t) if "RESUMEN APORTACIONES" in x), None)
    aport = []
    if ini is not None:
        cab = [x for x in lineas_t[ini : ini + 8] if x.count("Número") >= 2 or "Número" in x]
        pos_num = [mm.start() for x in cab for mm in re.finditer("Número", x)]
        corte = (pos_num[0] + pos_num[1]) / 2 + 3 if len(pos_num) >= 2 else None
        for x in lineas_t[ini : ini + 25]:
            mm = re.match(
                r"^\s*(Personas f[ií]sicas|Personas jur[ií]dicas|II\) Aportaciones del Partido|"
                r"III\) Otras aportaciones|Total)\b(.*)$",
                x,
            )
            if not mm:
                if "SUBVENCIONES" in x:
                    break
                continue
            tipo = {
                "personas fisicas": "personas_fisicas",
                "personas juridicas": "personas_juridicas",
                "total": "total",
            }.get(norm(mm.group(1)))
            if tipo is None:
                tipo = "aportaciones_partido" if "Partido" in mm.group(1) else "otras"
            resto = mm.group(2)
            toks = [
                (t2.group(0), t2.end() + len(x) - len(resto))
                for t2 in re.finditer(r"-?[\d.]+(?:,\d+)?", resto)
            ]
            if not toks:
                continue  # sin importes (o la cabecera "Total aportaciones")
            total = num(toks[-1][0]) if "," in toks[-1][0] else None
            d = {
                "tipo": tipo,
                "total": total,
                "n_especie": None,
                "valor_especie": None,
                "n_dinerarias": None,
                "importe_dinerario": None,
            }
            cuerpo = toks[:-1] if total is not None else toks
            for tok, fin in cuerpo:
                es_imp = "," in tok
                especie = corte is not None and fin < corte + (14 if es_imp else 0)
                if es_imp:
                    d["valor_especie" if especie else "importe_dinerario"] = num(tok)
                else:
                    d["n_especie" if especie else "n_dinerarias"] = int(tok.replace(".", ""))
            aport.append(d)
            if tipo == "total":
                break
    out["aportaciones"] = aport
    # subvenciones públicas por concedente
    subv = []
    m = re.search(r"SUBVENCIONES P[UÚ]BLICAS", texto)
    if m:
        for x in texto[m.end() :].split("\n")[1:30]:
            if re.search(r"RENDICI[OÓ]N DE LAS CUENTAS|^\s*\d\.\s+[A-Z]", x):
                break
            mm = re.match(r"^\s*(\S.*?)\s{2,}(-?[\d.]+,\d\d)\s*$", x)
            if (
                mm
                and not re.match(r"Total\b", mm.group(1).strip())
                and "Importe" not in mm.group(1)
            ):
                subv.append({"concedente": limpia_nombre(mm.group(1)), "importe": num(mm.group(2))})
    out["subvenciones"] = subv
    # personas jurídicas nombradas en el texto
    pj = []
    for mm in re.finditer(r"personas jur[ií]dicas \(([^)]{3,300})\)", t):
        for nombre in re.split(r",\s*|\s+y\s+", mm.group(1)):
            nombre = nombre.strip(" .")
            if nombre and not re.match(r"^\d", nombre):
                pj.append(nombre)
    for mm in re.finditer(r"[“\"]([^”\"]{3,120}?(?:S\.A\.U?|S\.L\.U?|S\.L|S\.A)\.?)[”\"]", t):
        pj.append(mm.group(1).strip())
    out["personas_juridicas"] = [
        {
            "nombre": limpia_nombre(n),
            "nif": (_RE_NIF.search(t[t.find(n) : t.find(n) + 200]) or [None, None])[1]
            if n in t
            else None,
        }
        for n in dict.fromkeys(pj)
    ]
    return out


def parse_fundaciones(paginas: list[str]) -> list[dict]:
    out = []
    for nombre, npag, texto in secciones(paginas, "II"):
        if "DATOS GENERALES" not in texto[:600] and "RESUMEN APORTACIONES" not in texto:
            continue
        d = parse_fundacion(texto)
        out.append({"fundacion": nombre, "pagina": npag, **d})
    return out


# --- incidencias de partidos ---

_TEMAS = [
    ("condonacion", r"condon"),
    (
        "inmuebles",
        r"inmueble|enajenaci|compraventa|\bventa de\b|hipotec|local(es)? (de|en) "
        r"propiedad",
    ),
    ("deuda", r"deuda|pr[eé]stamo|cr[eé]dito|microcr[eé]dito|endeudamiento"),
    ("donaciones", r"donaci|donante|persona(s)? jur[ií]dica"),
    ("aportaciones", r"aportaci"),
    (
        "subvenciones_grupos",
        r"grupo(s)? (pol[ií]tico|parlamentario|municipal|institucional)|"
        r"subvenci",
    ),
    (
        "incumplimiento",
        r"incumpl|irregular|vulnera|infracci|contravin|no ha (presentado|"
        r"facilitado|remitido)",
    ),
]
_RE_TRATAMIENTO = re.compile(r"\b(D\.|Dña\.|Dª|don|doña|Sr\.|Sra\.)\s+[A-ZÁÉÍÓÚ]")


def frases(texto: str) -> list[str]:
    t = _colapsa(texto)
    t = re.sub(r"(\w)- (\w)", r"\1\2", t)
    trozos: list[str] = []
    ini = 0
    for m in re.finditer(r"(?<=[.;:])\s+(?=(?:[a-z]\)|\d{1,2}\.|[A-ZÁÉÍÓÚ–—-]))", t):
        previa = t[ini : m.start()].rsplit(" ", 1)[-1]
        if re.fullmatch(r"(D|Dña|Dª|Sr|Sra|Sres|art|arts|núm|n\.º|Excmo|Ilmo)\.", previa):
            continue  # abreviatura: no corta la frase
        trozos.append(t[ini : m.start()])
        ini = m.end()
    trozos.append(t[ini:])
    return [x.strip() for x in trozos if len(x.strip()) > 40]


def _es_cuadro(frase: str) -> bool:
    """Frase que en realidad es una fila de un cuadro de cifras."""
    importes = len(re.findall(r"\d,\d\d\b", frase))
    palabras = len(re.findall(r"[a-záéíóúñ]{4,}", frase))
    return importes >= 2 and palabras < 6 * importes


def temas(frase: str) -> list[str]:
    f = frase.lower()
    return [k for k, rx in _TEMAS if re.search(rx, f)]


def parse_incidencias(paginas: list[str], prefijo: str = "II") -> list[dict]:
    """Frases relevantes por formación: de formaciones valencianas, todas las que tratan de
    los temas; del resto, las que citan la Comunitat Valenciana o tratan de condonaciones o
    inmuebles."""
    out = []
    for nombre, npag, texto in secciones(paginas, prefijo):
        cv = es_cv(nombre)
        for fr in frases(texto):
            ts = temas(fr)
            if not ts or _RE_TRATAMIENTO.search(fr) or _es_cuadro(fr):
                continue
            menciona_cv = bool(
                re.search(
                    r"Valencian|Valenci[aà]\b|Val[eè]ncia|Alicante|Alacant|Castell[oó]|PSPV|PPCV|"
                    r"EUPV|Compromís|Bloc\b|Cortes Valencianas|Corts",
                    fr,
                )
            )
            if cv or menciona_cv or {"condonacion", "inmuebles"} & set(ts):
                if (
                    not cv
                    and not menciona_cv
                    and not re.search(r"condon|inmueble|enajen", fr, re.I)
                ):
                    continue
                out.append(
                    {
                        "formacion": nombre,
                        "pagina": npag,
                        "es_cv": cv or menciona_cv,
                        "temas": ",".join(ts),
                        "texto": fr[:2000],
                    }
                )
    return out


# --- capitales de provincia (n.º 1.554): texto del cuerpo ---


def parse_capitales_texto(paginas: list[str]) -> list[dict]:
    """Frases del cuerpo del informe que citan Valencia, Alicante o Castellón."""
    cuerpo = []
    for t in paginas:
        if re.search(r"^\s*ANEXOS\s*$", t, re.M) and re.search(r"RELACI[OÓ]N DE ANEXOS", t):
            break
        cuerpo.append("\n".join(x for x in t.split("\n") if not _RE_LINEA_RUIDO.search(x)))
    out = []
    for fr in frases("\n".join(cuerpo)):
        mun = [
            v
            for k, v in (
                ("Valencia", "Valencia"),
                ("Alicante", "Alicante"),
                ("Alacant", "Alicante"),
                ("Castell", "Castellón de la Plana"),
            )
            if re.search(rf"\b{k}", fr)
        ]
        if mun and not _RE_TRATAMIENTO.search(fr):
            out.append(
                {
                    "municipios": ",".join(dict.fromkeys(mun)),
                    "temas": ",".join(temas(fr)),
                    "texto": fr[:2000],
                }
            )
    return out


# --- metadatos ---


def metadatos(paginas: list[str]) -> dict:
    t = _colapsa(" ".join(paginas[:6]))
    m = re.search(r"N\.?\s?º\s*(1\.\d{3})", t)
    a = re.search(
        r"ha aprobado,? en (?:su )?sesi[oó]n (?:de|celebrada el) (\d{1,2} de \w+ de \d{4})", t
    )
    return {
        "numero_tcu": m.group(1) if m else None,
        "aprobado_pleno_tcu": a.group(1) if a else None,
        "paginas": len(paginas),
    }


# ---------------------------------------------------------------------------
# Ejecución y salidas
# ---------------------------------------------------------------------------

TABLAS_PARTIDOS = {"publica", "privada", "deuda", "subv_electorales"}


def _estatales(electorales: list[dict]) -> set[str]:
    """Formaciones de ámbito estatal: las de generales y europeas (para filtrar locales)."""
    return {norm(f["formacion"]) for f in electorales if not f["proceso"].startswith("locales")}


def _clave_formacion(s: str) -> str:
    return norm(re.sub(r"\(.*?\)", "", s))


def _privado(nombre: str) -> bool:
    return not es_persona_juridica(nombre)


def ejecutar(informes: list[Informe] | None = None) -> dict[str, list[dict]]:
    informes = informes or INFORMES
    out: dict[str, list[dict]] = {
        k: []
        for k in (
            "informes",
            "partidos_financiacion",
            "fundaciones_totales",
            "fundaciones_aportaciones",
            "fundaciones_subvenciones",
            "fundaciones_personas_juridicas",
            "electorales_formaciones",
            "electorales_entidades_133",
            "capitales_grupos",
            "capitales_textos",
            "incidencias",
            "validacion",
            "entidades_133_raw",
        )
    }
    for inf in informes:
        pdf = RAW / f"{inf.clave}.pdf"
        if not pdf.exists():
            print(f"falta {pdf.name}", file=sys.stderr)
            continue
        print(f"{inf.clave}: {inf.titulo}", file=sys.stderr)
        pags = paginas_layout(pdf)
        meta = metadatos(pags)
        out["informes"].append(
            {
                **{k: v for k, v in asdict(inf).items() if k != "ejercicios"},
                "ejercicios": ",".join(map(str, inf.ejercicios)),
                "numero": inf.numero or meta["numero_tcu"],
                "aprobado_pleno_tcu": inf.aprobado_tcu or meta["aprobado_pleno_tcu"],
                "paginas": meta["paginas"],
            }
        )
        filas, val = extraer_anexos(inf, pdf)
        out["validacion"] += val
        for f in filas:
            base = {
                "informe": inf.clave,
                "ejercicio": f["ejercicio"],
                "concepto": f["concepto"],
                "importe": f["valor"],
                "notas": f["notas"],
                "pagina": f["pagina"],
            }
            if f["tabla"] in TABLAS_PARTIDOS:
                out["partidos_financiacion"].append(
                    {
                        **base,
                        "tabla": f["tabla"],
                        "formacion": f["nombre"],
                        "es_cv": es_cv(f["nombre"]),
                    }
                )
            elif f["tabla"] == "fundaciones":
                out["fundaciones_totales"].append(
                    {
                        **base,
                        "entidad": f["nombre"],
                        "es_cv": es_cv(f["nombre"]),
                    }
                )
            elif f["tabla"] == "capitales":
                mun = CAPITALES_CV.get(norm(f["nombre"]))
                if mun:
                    out["capitales_grupos"].append({**base, "municipio": mun})
        if inf.tipo == "electoral":
            resumen: dict[str, dict] = {}
            for f in filas:
                if f["tabla"] != "electoral":
                    continue
                d = resumen.setdefault(
                    f["nombre"],
                    {
                        "informe": inf.clave,
                        "proceso": inf.proceso,
                        "fecha_eleccion": inf.fecha_eleccion,
                        "formacion": f["nombre"],
                        "notas": f["notas"],
                    },
                )
                d[f["concepto"]] = f["valor"]
            fichas = {_clave_formacion(x["formacion"]): x for x in parse_fichas_electorales(pags)}
            vistas = set()
            for nombre, d in resumen.items():
                fx = fichas.get(_clave_formacion(nombre), {})
                vistas.add(_clave_formacion(nombre))
                d.update({k: v for k, v in fx.items() if k not in ("formacion", "pagina")})
                d["es_cv"] = es_cv(nombre)
                out["electorales_formaciones"].append(d)
            for k, fx in fichas.items():  # fichas sin fila en el anexo
                if k not in vistas:
                    out["electorales_formaciones"].append(
                        {
                            "informe": inf.clave,
                            "proceso": inf.proceso,
                            "fecha_eleccion": inf.fecha_eleccion,
                            **{a: b for a, b in fx.items() if a != "pagina"},
                            "es_cv": es_cv(fx["formacion"]),
                        }
                    )
            for e in parse_entidades_133(pags):
                fila = {"informe": inf.clave, "proceso": inf.proceso, **e}
                out["entidades_133_raw"].append(fila)
                if es_persona_juridica(e["nombre"]):
                    out["electorales_entidades_133"].append(
                        {**fila, "es_cv_formacion": es_cv(e["formacion"])}
                    )
        if inf.tipo == "fundaciones":
            for f in parse_fundaciones(pags):
                base = {
                    "informe": inf.clave,
                    "fundacion": f["fundacion"],
                    "partido": f["partido"],
                    "ejercicio": f["ejercicio"],
                    "es_cv": es_cv(f["fundacion"]) or es_cv(f["partido"] or ""),
                }
                for a in f["aportaciones"]:
                    if len(a) > 1:
                        out["fundaciones_aportaciones"].append({**base, **a})
                for s in f["subvenciones"]:
                    out["fundaciones_subvenciones"].append(
                        {
                            **base,
                            **s,
                            "concedente_cv": es_cv(s["concedente"]),
                        }
                    )
                for p in f["personas_juridicas"]:
                    propia = norm(re.sub(r"\bS\.?\s?[AL]\.?.*$", "", p["nombre"]))
                    if propia and propia in norm(f["fundacion"]):
                        continue  # la propia entidad
                    if es_persona_juridica(p["nombre"]) or not re.search(
                        r"^[A-ZÁÉÍÓÚ][a-záéíóú]+ [A-ZÁÉÍÓÚ][a-záéíóú]+$", p["nombre"]
                    ):
                        out["fundaciones_personas_juridicas"].append({**base, **p})
        if inf.tipo == "partidos":
            for i in parse_incidencias(pags):
                out["incidencias"].append(
                    {
                        "informe": inf.clave,
                        "tipo_informe": inf.tipo,
                        "ejercicios": ",".join(map(str, inf.ejercicios)),
                        **i,
                    }
                )
        if inf.tipo == "electoral":
            for i in parse_incidencias(pags, "III"):
                if i["es_cv"]:
                    out["incidencias"].append(
                        {
                            "informe": inf.clave,
                            "tipo_informe": inf.tipo,
                            "ejercicios": ",".join(map(str, inf.ejercicios)),
                            **i,
                        }
                    )
        if inf.tipo == "capitales":
            for x in parse_capitales_texto(pags):
                out["capitales_textos"].append({"informe": inf.clave, **x})
    # locales: solo formaciones valencianas o de ámbito estatal
    est = _estatales(out["electorales_formaciones"])
    out["electorales_formaciones"] = [
        f
        for f in out["electorales_formaciones"]
        if not (f["proceso"] or "").startswith("locales")
        or f["es_cv"]
        or norm(f["formacion"]) in est
    ]
    return out


SEMILLA_TABLAS = (
    "informes",
    "partidos_financiacion",
    "fundaciones_totales",
    "fundaciones_aportaciones",
    "fundaciones_subvenciones",
    "fundaciones_personas_juridicas",
    "electorales_formaciones",
    "electorales_entidades_133",
    "capitales_grupos",
    "capitales_textos",
    "incidencias",
)


def guardar(out: dict[str, list[dict]]) -> None:
    import pandas as pd

    SEMILLAS.mkdir(parents=True, exist_ok=True)
    for k in SEMILLA_TABLAS:
        df = pd.DataFrame(out[k])
        df.to_parquet(SEMILLAS / f"{k}.parquet", index=False, compression="zstd")
    RAW.mkdir(parents=True, exist_ok=True)
    with (RAW / "validacion.csv").open("w", newline="") as fh:
        campos = ["informe", "anexo", "filas", "con_total", "error"]
        w = csv.DictWriter(fh, fieldnames=campos)
        w.writeheader()
        for v in out["validacion"]:
            w.writerow({c: v.get(c) for c in campos})
    with (RAW / "entidades_133_raw.jsonl").open("w") as fh:
        for e in out["entidades_133_raw"]:
            fh.write(json.dumps(e, ensure_ascii=False) + "\n")


def resumen(out: dict[str, list[dict]]) -> None:
    for k in SEMILLA_TABLAS:
        print(f"{k:34s} {len(out[k]):6d} filas")
    malas = [v for v in out["validacion"] if v.get("error")]
    print(f"anexos: {len(out['validacion'])}, con descuadre o error: {len(malas)}")
    for v in malas:
        print(f"  {v['informe']} {v['anexo']}: {v['error'][:200]}")


def main(argv: list[str] | None = None) -> None:
    argv = sys.argv[1:] if argv is None else argv
    if "--descubrir" in argv:
        for ident, titulo in descubrir_boe():
            print(ident, titulo)
        return
    if "--sin-descarga" not in argv:
        descargar()
    out = ejecutar()
    guardar(out)
    resumen(out)


if __name__ == "__main__":
    main()
