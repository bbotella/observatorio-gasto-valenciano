"""Sindicatura de Comptes: financiación de partidos y grupos políticos.

Descarga y estructura tres familias de informes de https://www.sindicom.gva.es:

1. **Contabilidades electorales de las elecciones a Les Corts** (art. 45 de la Ley 1/1987,
   Electoral Valenciana): 1987 a 2023. Por formación y elección: votos y escaños, subvención
   máxima (por escaño y por voto), anticipos, gastos declarados y regulares justificados,
   importe subvencionable, desglose por naturaleza, balance (deudas con entidades de
   crédito), entidades financieras y proveedores citados por su nombre (solo personas
   jurídicas), incidencias y propuesta de reducción de la subvención.
2. **Cuentas de Les Corts** (2015 a 2024): subvenciones a los grupos parlamentarios por grupo
   y ejercicio, control financiero de la Intervención, reintegros, aportaciones de los grupos
   a sus partidos, fechas de entrega de cuentas e incidencias.
3. **Control de los ayuntamientos sobre las aportaciones a sus grupos políticos** (municipios
   de 20.000 a 50.000 habitantes, 2022): dotaciones por ayuntamiento 2020-2022, componentes
   fijo y variable, dotación por concejal, reintegros, publicación y deficiencias de control.

Flujo:
- **Descubrimiento**: recorre el listado paginado ``/va/informes`` (unas 10 páginas, pausa de
  ``PAUSA`` s) y clasifica los títulos (``clasificar``).
- **Descarga** (reanudable) a ``data/raw/sindicatura_partidos/`` con ``informes.jsonl``.
- **Extracción** con ``pdftotext -layout`` (texto por página) a
  ``data/semillas/sindicatura_partidos/*.jsonl``. Los PDF escaneados (1987, 1991 y 1995) no
  tienen capa de texto y se catalogan sin extraer. En 2003 los cuadros son imágenes: solo se
  extrae lo que está en el texto.

No se guardan nombres de personas físicas: los proveedores sin forma jurídica que parecen un
nombre propio se descartan y en los textos de incidencias se sustituyen los tratamientos
("senyor X", "Sra. X") por ``[persona]``.

Ver ``docs/fuentes/sindicatura_partidos.md``.

Uso:
    uv run python -m ingest.sindicatura_partidos                 # descubre, descarga, extrae
    uv run python -m ingest.sindicatura_partidos --sin-descarga  # solo re-extrae
"""

from __future__ import annotations

import html
import json
import re
import sys
import time
import unicodedata
from dataclasses import asdict, dataclass, field
from pathlib import Path

from ingest import http

BASE = "https://www.sindicom.gva.es"
LISTADO_URL = f"{BASE}/va/informes"
RAW_DIR = http.RAW_DIR / "sindicatura_partidos"
SEMILLAS_DIR = http.ROOT / "data" / "semillas" / "sindicatura_partidos"
INFORMES_PATH = RAW_DIR / "informes.jsonl"
PAUSA = 1.5  # segundos entre peticiones a sindicom
PESETAS_EURO = 166.386

# Fechas de las elecciones a Les Corts (para fechar los informes de contabilidad electoral).
ELECCIONES_CORTS = {
    1987: "1987-06-10",
    1991: "1991-05-26",
    1995: "1995-05-28",
    1999: "1999-06-13",
    2003: "2003-05-25",
    2007: "2007-05-27",
    2011: "2011-05-22",
    2015: "2015-05-24",
    2019: "2019-04-28",
    2023: "2023-05-28",
}


# ---------------------------------------------------------------------------
# Descubrimiento y descarga
# ---------------------------------------------------------------------------

_FILA_LISTADO_RE = re.compile(r'<tr role="row"[^>]*id="js-fila-informe(\d*)".*?</tr>', re.S)
_CELDA_RE = re.compile(r'<td role="cell"[^>]*>(.*?)</td>', re.S)
_PDF_RE = re.compile(r'href="(/public/Attachment/[^"]+\.pdf)"', re.I)


def _texto_html(s: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s))).strip()


@dataclass
class Informe:
    titulo: str
    tipo: str  # contabilidad_electoral | cuentas_corts | grupos_municipales
    anyo_listado: int | None
    ejercicio: int | None  # ejercicio fiscalizado o año de las elecciones
    fecha_eleccion: str | None
    url: str
    fichero: str


def clasificar(titulo: str) -> str | None:
    """Tipo de informe según el título (``None`` si no trata de partidos o grupos)."""
    t = titulo.replace("’", "'")
    if re.search(r"comptabilitats electorals", t, re.I):
        return "contabilidad_electoral"
    if re.search(r"(Compte General|comptes anuals) de (les )?Corts", t, re.I):
        return "cuentas_corts"
    if re.search(r"grups polítics|grupos políticos", t, re.I):
        return "grupos_municipales"
    return None


def ejercicio_informe(titulo: str, tipo: str, anyo: int | None) -> tuple[int | None, str | None]:
    """(ejercicio, fecha de la elección). Para las contabilidades electorales el ejercicio es
    el año de las elecciones (del título o, si no lo trae, el último año electoral <= año del
    listado)."""
    t = titulo.replace("’", "'")
    if tipo == "contabilidad_electoral":
        m = re.search(r"\b\d{1,2} d['e]\s*\w+ de (\d{4})|\d{2}/\d{2}/(\d{4})|-(\d{2})\"?$", t)
        any_ = None
        if m and (m.group(1) or m.group(2)):
            any_ = int(m.group(1) or m.group(2))
        elif anyo:
            any_ = max((a for a in ELECCIONES_CORTS if a <= anyo), default=None)
        return any_, ELECCIONES_CORTS.get(any_) if any_ else None
    m = re.search(r"[Ee]xercici(?: de)? (\d{4})", t)
    return (int(m.group(1)) if m else None), None


def informes_de_listado(page_html: str) -> list[Informe]:
    out = []
    for m in _FILA_LISTADO_RE.finditer(page_html):
        tr = m.group(0)
        celdas = _CELDA_RE.findall(tr)
        pdf = _PDF_RE.search(tr)
        if len(celdas) < 2 or not pdf:
            continue
        anyo_txt, titulo = _texto_html(celdas[0]), _texto_html(celdas[1])
        tipo = clasificar(titulo)
        if not tipo:
            continue
        anyo = int(anyo_txt) if anyo_txt.isdigit() else None
        ej, fecha = ejercicio_informe(titulo, tipo, anyo)
        ruta = pdf.group(1)
        out.append(Informe(titulo, tipo, anyo, ej, fecha, BASE + ruta, Path(ruta).name))
    return out


def descubrir(max_paginas: int = 40) -> list[Informe]:
    """Recorre todo el listado paginado y se queda con los informes útiles."""
    informes: dict[str, Informe] = {}
    for p in range(max_paginas):
        if p:
            time.sleep(PAUSA)
        txt = http.get(LISTADO_URL, {"page": p}, cache=False).decode("utf-8", "replace")
        if not _FILA_LISTADO_RE.search(txt):
            break
        for inf in informes_de_listado(txt):
            informes.setdefault(inf.url, inf)
    return list(informes.values())


def descargar(informes: list[Informe]) -> None:
    """Descarga los PDF que falten (reanudable) y escribe ``informes.jsonl``."""
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    for i, inf in enumerate(informes, 1):
        dest = RAW_DIR / inf.fichero
        if dest.exists():
            continue
        print(f"  [{i}/{len(informes)}] {inf.fichero}", file=sys.stderr)
        try:
            http.download(inf.url, dest)
        except Exception as e:  # noqa: BLE001 - se sigue con el resto
            print(f"    error: {e}", file=sys.stderr)
        time.sleep(PAUSA)
    with INFORMES_PATH.open("w", encoding="utf-8") as f:
        for inf in sorted(informes, key=lambda x: (x.tipo, x.ejercicio or 0, x.fichero)):
            f.write(json.dumps(asdict(inf), ensure_ascii=False) + "\n")


def cargar_informes() -> list[Informe]:
    if not INFORMES_PATH.exists():
        return []
    with INFORMES_PATH.open(encoding="utf-8") as f:
        return [Informe(**json.loads(linea)) for linea in f if linea.strip()]


# ---------------------------------------------------------------------------
# Texto
# ---------------------------------------------------------------------------


@dataclass
class Linea:
    pagina: int
    texto: str


def texto_paginas(pdf: Path) -> list[str]:
    from ingest.sindicatura_control import texto_paginas as tp

    return tp(pdf)


_NUM_PAGINA_RE = re.compile(r"^-?\s*\d{1,3}\s*-?$|^Página \d+ de \d+$")


_BORDE_SUPERIOR, _BORDE_INFERIOR = 4, 3  # líneas no vacías donde van cabeceras y pies


def _bordes(lineas_pagina: list[str]) -> set[int]:
    """Índices de las primeras y últimas líneas no vacías de una página."""
    llenas = [i for i, ln in enumerate(lineas_pagina) if ln.strip()]
    return set(llenas[:_BORDE_SUPERIOR]) | set(llenas[-_BORDE_INFERIOR:])


def lineas(paginas: list[str]) -> list[Linea]:
    """Líneas sin las cabeceras repetidas de página ni los números de página.

    Solo se buscan cabeceras y pies en los bordes de cada página: hay frases de plantilla
    que el informe repite literalmente en el cuerpo (en el municipal de 2022, "El Ple de la
    corporació no ha sol·licitat..." en cada ayuntamiento) y no se deben borrar."""
    n = len(paginas)
    partidas = [p.splitlines() for p in paginas]
    frecuencia: dict[str, int] = {}
    for lp in partidas:
        for t in {lp[i].strip() for i in _bordes(lp)}:
            frecuencia[t] = frecuencia.get(t, 0) + 1
    umbral = max(4, min(n // 3, 15))
    repetidas = {t for t, c in frecuencia.items() if c >= umbral and len(t) > 6}
    out: list[Linea] = []
    for i, lp in enumerate(partidas, start=1):
        bordes = _bordes(lp)
        for k, ln in enumerate(lp):
            t = ln.rstrip()
            s = t.strip()
            if (k in bordes and s in repetidas) or _NUM_PAGINA_RE.match(s):
                t = ""
            out.append(Linea(i, t))
    return out


# ---------------------------------------------------------------------------
# Números y celdas
# ---------------------------------------------------------------------------

_NUM_RE = re.compile(r"^\(?-?\d{1,3}(?:\.\d{3})*(?:,\d+)?\)?%?$|^-?\d+(?:,\d+)?%?$")
_GUION = {"-", "--", "---", "–", "—"}


def _arregla_ocr(texto: str) -> str:
    """Corrige espacios sueltos del OCR dentro de números: '1. 002.439 ,51' -> '1.002.439,51'."""
    t = re.sub(r"(\d)\.\s(\d{3})\b", r"\1.\2", texto)
    t = re.sub(r"(\d) ,(\d{2})\b", r"\1,\2", t)
    return re.sub(r"(\d{3}), (\d{2})\b", r"\1,\2", t)


def es_numero(tok: str) -> bool:
    return bool(_NUM_RE.match(tok)) or tok in _GUION


def num(tok: str) -> float | None:
    """'1.234.567' -> 1234567; '1.234,56' -> 1234.56; '-'/'--' -> 0; '12,5%' -> 12.5."""
    t = tok.strip().rstrip("%")
    if t in _GUION:
        return 0.0
    negativo = t.startswith("(") and t.endswith(")")
    t = t.strip("()")
    if not re.fullmatch(r"-?[\d.]+(?:,\d+)?", t):
        return None
    if re.fullmatch(r"-?\d{1,3}(?:\.\d{3})*\.\d{2}", t):  # OCR: '309.166.37' = 309.166,37
        t = t[: t.rfind(".")] + "," + t[t.rfind(".") + 1 :]
    v = float(t.replace(".", "").replace(",", "."))
    return -v if negativo else v


def celdas(texto: str) -> list[tuple[int, int, str]]:
    """Trozos separados por dos o más espacios: (inicio, fin, texto)."""
    return [(m.start(), m.end(), m.group(0)) for m in re.finditer(r"\S+(?: \S+)*", texto)]


def separa_fila(texto: str) -> tuple[str, list[tuple[int, int, str]]]:
    """Etiqueta (texto inicial) y valores numéricos finales de una fila de cuadro.

    Las celdas se separan por dos espacios; además, una celda con varios números separados
    por un espacio ("1.000 100.907") se parte en sus números.
    """
    t = re.sub(r"(\d)\s?(?:euros|€)(?=\s|$)", r"\1", _arregla_ocr(texto))
    cs = celdas(t)
    etiqueta: list[str] = []
    valores: list[tuple[int, int, str]] = []
    for ini, _fin, t in cs:
        partes = t.split(" ")
        if all(es_numero(p) for p in partes):
            pos = ini
            for p in partes:
                valores.append((pos, pos + len(p), p))
                pos += len(p) + 1
        elif not valores:
            etiqueta.append(t)
        else:
            return " ".join(etiqueta), []  # texto después de números: no es una fila
    return " ".join(etiqueta).strip(), valores


# ---------------------------------------------------------------------------
# Formaciones y grupos
# ---------------------------------------------------------------------------

_EXCLUIR_FORMACION_RE = re.compile(
    r"Ciudadanos de Centro|Ciudadanos en blanco|Poble Democr|Vots en blanc|Total|"
    r"Esquerra Republicana|Esquerra Nacionalista|Partit Comunista|Partido Comunista|"
    r"Izquierda Republicana|Centrats|Escons en Blanc",
    re.I,
)
_FORMACIONES = [
    (r"Unides Podem|Unidas Podemos|UP-EUPV|UP-EU\b|Podem\s*-\s*EU|^Unides$|Units Podem", "UP-EUPV"),
    (r"Compromís|Compromis|COMPROMÍS|\bCC\b|Bloc-Iniciativa|Esquerra Unida-Bloc", "COMPROMIS"),
    (r"Bloc Nacionalista|\bBNV\b|\bBLOC\b", "BNV"),
    (r"L['’]Entesa|\bENTESA\b", "ENTESA"),
    (r"Partit Popular|Partido Popular|\bPP\b|^Popular$", "PP"),
    (r"Socialista|\bPSOE\b|\bPSPV\b", "PSOE"),
    (r"Ciudadanos|Ciutadans|C['’]s\b|\bCs\b|\bCS\b", "CS"),
    (r"\bVox\b|\bVOX\b", "VOX"),
    (r"\bPodem\b|\bPodemos\b|\bPODEMOS\b", "PODEM"),
    (r"Esquerra Unida|\bEU\b|EU-AC|\bEUPV\b|Acord Ciutad", "EUPV"),
    (r"Unió Valenciana|\bUV\b", "UV"),
]
_FORMACIONES_RE = [(re.compile(p), s) for p, s in _FORMACIONES]


def formacion(nombre: str) -> str | None:
    """Sigla normalizada de una formación con representación (``None`` si no se reconoce)."""
    t = re.sub(r"\s+", " ", nombre).strip(" -–")
    if not t or _EXCLUIR_FORMACION_RE.match(t):
        return None
    for rx, sigla in _FORMACIONES_RE:
        if rx.search(t):
            return sigla
    return None


_GRUPOS = [
    (r"Unides Podem|Podemos-Podem|Podemos|\bPodem\b", "UNIDES_PODEM"),
    (r"Socialista", "PSOE"),
    (r"Popular|Pooular", "PP"),
    (r"Compromís|Compromis", "COMPROMIS"),
    (r"Ciutadans|Ciudadanos", "CS"),
    (r"\bVox\b", "VOX"),
    (r"No adscrits|no adscrits", "NO_ADSCRITS"),
    (r"\bMixt\b|\bMixto\b", "MIXT"),
]
_GRUPOS_RE = [(re.compile(p), s) for p, s in _GRUPOS]
_GRUPO_FILA_RE = re.compile(
    r"^\s*(?:Grupo Parlamentario |Grup Parlamentari |Grup |G\.P\. )?"
    r"(Unides Podem|Podemos-Podem|Socialista|Popular|Pooular|Compromís|Compromis|Ciutadans|"
    r"Ciudadanos|Vox(?: Comunidad Valenciana)?|No adscrits)\b"
)


def grupo(nombre: str) -> str | None:
    nombre = nombre[:1].upper() + nombre[1:]  # "socialista" en minúscula dentro de la frase
    for rx, sigla in _GRUPOS_RE:
        if rx.search(nombre):
            return sigla
    return None


# ---------------------------------------------------------------------------
# Personas físicas
# ---------------------------------------------------------------------------

_TRATAMIENTO_RE = re.compile(
    r"\b(?:senyor|senyora|señor|señora|Sr\.|Sra\.|D\.|Dña\.|Na|En)\s+"
    r"[A-ZÀ-Ú][\wÀ-ú'’\-]+(?:\s+(?:de\s+|i\s+)?[A-ZÀ-Ú][\wÀ-ú'’\-]+){0,3}"
)
_FORMA_JURIDICA_RE = re.compile(
    r"\b(?:S\.?\s?A\.?U?|S\.?\s?L\.?U?|S\.?\s?L\.?L\.?|S\.?\s?Coop\.?|SAU|SLU|SA|SL|SLP|"
    r"Ltd|GmbH|C\.?B\.?|S\.?C\.?)\s*$|,\s*S\.?\s?[AL]\.?",
    re.I,
)
_PALABRAS_EMPRESA_RE = re.compile(
    r"Grup|Grupo|Media|Medios|Publici|Gràfi|Gráfi|Graf|Impres|Producci|Comunica|Radio|Ràdio|"
    r"Televisi|TV\b|Edicion|Edicions|Events|Espectácul|Estrategia|Marketing|Servicios|Serveis|"
    r"Associa|Asoc|Agencia|Agència|Distribu|Correos|Autocares|Viajes|Hotel|Diario|Editorial|"
    r"Prensa|Premsa|Sistemes|Sistemas|Promo|Ser-|Cadena|Imagen|Imatge|Fundaci|Banc|Caixa|"
    r"Caja|Corporaci|Compañ|Companyia|Societat|Sociedad|Sdad|Worldwide|International|Internacional|"
    r"Global|Group",
    re.I,
)
_NOMBRES_PILA = set(
    """antonio jose josé manuel francisco juan david javier jesus jesús carlos miguel rafael
    pedro angel ángel alejandro daniel luis fernando sergio pablo jorge alberto vicente vicent
    joan josep jordi marc pau enric xavier toni pep ximo maria maría carmen ana isabel laura
    cristina marta lucia lucía elena pilar rosa dolores mercedes amparo teresa nuria núria
    montserrat empar rocio rocío raquel sara silvia paula andrea clara julia júlia""".split()
)


def anonimiza(texto: str) -> str:
    """Sustituye 'senyor/senyora/Sr./Sra. Nombre Apellidos' por '[persona]'."""
    return _TRATAMIENTO_RE.sub("[persona]", texto)


def es_persona_juridica(nombre: str) -> bool:
    """Heurística: forma jurídica o palabra de empresa, y no empieza por un nombre de pila."""
    n = nombre.strip()
    if _FORMA_JURIDICA_RE.search(n):
        return True
    primera = n.split()[0].lower().strip(",.") if n.split() else ""
    if primera in _NOMBRES_PILA:
        return False
    if _PALABRAS_EMPRESA_RE.search(n):
        return True
    # una sola palabra (marca comercial: "Sundisa", "Cacsa", "Meydis") se acepta
    return len(n.split()) == 1


# ---------------------------------------------------------------------------
# Contabilidad electoral: cuadros con una fila por formación
# ---------------------------------------------------------------------------


@dataclass
class FilaFormacion:
    formacion: str | None
    nombre: str
    valores: list[tuple[int, int, str]]
    linea: int


def _texto_solo(t: str) -> bool:
    return bool(t.strip()) and not re.search(r"\d", t)


def filas_formacion(ls: list[Linea]) -> list[FilaFormacion]:
    """Filas con nombre de formación y valores numéricos (con el nombre partido en varias
    líneas: si la fila no trae etiqueta, la toma de la línea de texto anterior)."""
    out = []
    for i, ln in enumerate(ls):
        if not ln.texto.strip():
            continue
        etiqueta, valores = separa_fila(ln.texto)
        if not valores:
            continue
        nombre = etiqueta
        if not nombre:
            prev = next((ls[j].texto for j in range(i - 1, max(i - 3, -1), -1)
                         if ls[j].texto.strip()), "")  # fmt: skip
            if _texto_solo(prev):
                nombre = prev.strip()
            sig = next((ls[j].texto for j in range(i + 1, min(i + 3, len(ls)))
                        if ls[j].texto.strip()), "")  # fmt: skip
            if _texto_solo(sig) and sig.strip().startswith("("):
                nombre += " " + sig.strip()
        if not nombre:
            continue
        nombre = re.sub(r"\s+", " ", nombre).strip(" -")
        if re.match(r"^\d+(?:\.\d+)*\.?\s|^[a-z]\)\s", nombre) or len(nombre) > 90:
            continue  # índice, enumeraciones o prosa
        if (
            len(valores) == 1
            and "%" in valores[0][2]
            and out
            and i - out[-1].linea <= 2
            and not any("%" in v[2] for v in out[-1].valores)
        ):
            # porcentaje de votos en la línea siguiente al nombre partido
            prev = out[-1]
            prev.valores.append(valores[0])
            prev.nombre = f"{prev.nombre} {nombre}"
            prev.formacion = formacion(nombre) or prev.formacion
            continue
        sigla = formacion(nombre)
        if sigla is None and not re.match(r"(Vots en blanc|Total)", nombre, re.I):
            # filas de partidos minoritarios en el cuadro de votos
            if not any("%" in v[2] for v in valores):
                continue
        out.append(FilaFormacion(sigla, nombre, valores, i))
    return out


def bloques(filas: list[FilaFormacion], max_salto: int = 4) -> list[list[FilaFormacion]]:
    """Agrupa filas consecutivas (separadas por pocas líneas) en cuadros."""
    out: list[list[FilaFormacion]] = []
    for f in filas:
        if out and f.linea - out[-1][-1].linea <= max_salto:
            out[-1].append(f)
        else:
            out.append([f])
    return out


def _contexto(ls: list[Linea], ini: int, fin: int, antes: int = 14, despues: int = 3) -> str:
    a = " ".join(ls[j].texto.strip() for j in range(max(0, ini - antes), ini))
    d = " ".join(ls[j].texto.strip() for j in range(fin + 1, min(len(ls), fin + 1 + despues)))
    return re.sub(r"\s+", " ", a + " || " + d)


def _orden_cabecera(ls: list[Linea], ini: int, claves: list[tuple[str, str]]) -> list[str]:
    """Campos ordenados por la posición horizontal de sus palabras clave en las líneas de
    cabecera (las de texto inmediatamente anteriores al cuadro)."""
    pos: dict[str, int] = {}
    j = ini - 1
    vistas = 0
    while j >= 0 and vistas < 8:
        t = ls[j].texto
        if t.strip():
            vistas += 1
            if re.search(r"\d{3}", t) or (len(celdas(t)) < 2 and len(t.strip()) > 55):
                break  # fila de datos o prosa: fin de la cabecera
            for rx, campo in claves:
                m = re.search(rx, t, re.I)
                if m and campo not in pos:
                    pos[campo] = m.start()
        j -= 1
    return [c for c, _ in sorted(pos.items(), key=lambda x: x[1])]


_CLAVES_DECLARACION = [
    (r"m[àáa]xim", "subvencion_maxima"),
    (r"regulars|justificad", "gastos_regulares_justificados"),
    (r"subvencionable", "importe_subvencionable"),
]


def clasifica_bloque(ls: list[Linea], bloque: list[FilaFormacion]) -> tuple[str, list[str]]:
    """(tipo de cuadro, campos de cada columna)."""
    ctx = _contexto(ls, bloque[0].linea, bloque[-1].linea)
    antes = ctx.split("||")[0]
    nvals = max(len(f.valores) for f in bloque)
    if sum(any("%" in v[2] for v in f.valores) for f in bloque) * 2 >= len(bloque):
        return "votos", ["votos", "pct_votos", "escanos"]
    if re.search(r"Per escons", antes, re.I):
        return "subvencion", ["subvencion_escanos", "subvencion_votos", "subvencion_maxima"]
    if re.search(r"Resta de subven", antes, re.I):
        return "pendiente", ["subvencion_pendiente"]
    if re.search(r"Acompte|Bestret|Avançament|anticip", antes[-400:], re.I):
        if nvals >= 3:
            return "anticipo", ["anticipo", "anticipo_neto_cobrado", "anticipo_gastos_cobro"]
        return "anticipo", ["anticipo"]
    if re.search(r"regulars", antes[-500:], re.I):
        campos = _orden_cabecera(ls, bloque[0].linea, _CLAVES_DECLARACION)
        if len(campos) == nvals:
            return "declaracion", campos
    return "desconocido", []


# ---------------------------------------------------------------------------
# Contabilidad electoral: cuadros con una columna por formación
# ---------------------------------------------------------------------------

_ETIQUETAS_IZQ_RE = re.compile(
    r"^(Concepte|CONCEPTES?|Despeses declarades|ACTIU|PATRIMONI NET I PASSIU|\(en euros\))$", re.I
)
_SIGLAS_CABECERA = {
    "PP", "PSOE", "COMPROMÍS", "COMPROMIS", "VOX", "Vox", "CS", "Cs", "C’s", "C's", "CC",
    "EU", "EU-AC", "UP-EUPV", "Podem", "PODEMOS", "Podemos", "Unides",
}  # fmt: skip


def cabecera_formaciones(texto: str) -> list[tuple[int, int, str]] | None:
    """Columnas de formación de una línea de cabecera ("PP  PSOE COMPROMÍS  VOX")."""
    if re.search(r"\d", texto):
        return None
    cols: list[tuple[int, int, str]] = []
    cs = celdas(texto)
    for k, (ini, fin, t) in enumerate(cs):
        if k == 0 and _ETIQUETAS_IZQ_RE.match(t):
            continue
        palabras = t.split(" ")
        if len(palabras) > 1 and all(p in _SIGLAS_CABECERA for p in palabras):
            pos = ini
            for p in palabras:
                cols.append((pos, pos + len(p), p))
                pos += len(p) + 1
        elif formacion(t) or t in _SIGLAS_CABECERA:
            cols.append((ini, fin, t))
        else:
            return None
    return cols if len(cols) >= 2 else None


def _completa_cabecera(ls: list[Linea], h: int, cols: list[tuple[int, int, str]]):
    """Añade columnas partidas en las líneas de encima y debajo ("Unides" / "Podem - EU")."""
    extra: list[tuple[int, int, str]] = []
    for j in (h - 1, h + 1):
        if 0 <= j < len(ls) and _texto_solo(ls[j].texto):
            for ini, fin, t in celdas(ls[j].texto):
                if any(not (fin < a or ini > b) for a, b, _ in cols):
                    continue
                if ini < (cols[0][0] if cols else 0):
                    continue
                solapa = [e for e in extra if not (fin < e[0] or ini > e[1])]
                if solapa:
                    e = solapa[0]
                    extra.remove(e)
                    extra.append((min(e[0], ini), max(e[1], fin), e[2] + " " + t))
                else:
                    extra.append((ini, fin, t))
    extra = [e for e in extra if formacion(e[2])]
    return sorted(cols + extra)


_CONCEPTOS = [
    (r"regulars justificad", "gastos_regulares_justificados"),
    (r"fora del per[ií]ode", "gastos_fuera_periodo"),
    (r"no eleccions|no electorals", "gastos_no_electorales"),
    (r"no justificad", "gastos_no_justificados"),
    (r"Despeses totals declarades|Total despeses declarades", "gastos_declarados"),
    (r"sobres", "confeccion_sobres_papeletas"),
    (r"premsa", "publicidad_prensa_radio"),
    (r"exterior", "publicidad_exterior"),
    (r"Resta propaganda", "resto_propaganda"),
    (r"Lloguer|Arrendaments", "arrendamientos"),
    (r"gratificacions|personal no permanent", "personal_no_permanente"),
    (r"transport|despla[çc]am", "transporte_desplazamientos"),
    (r"Correspond|franqueig", "correspondencia_franqueo"),
    (r"Interessos", "intereses_creditos"),
    (r"altres despeses necess", "otros_gastos_necesarios"),
    (r"excloses", "gastos_excluidos"),
]
_CONCEPTOS_CUENTAS = [
    (r"Deutes amb entitats de cr[eè]dit", "deudas_entidades_credito"),
    (r"Deutes amb parts vinculades", "deudas_partes_vinculadas"),
    (r"Prove[ïi]dors", "deudas_proveedores"),
    (r"origen privat", "ingresos_privados"),
    (r"origen p[uú]blic", "ingresos_publicos"),
    (r"TOTAL DESPESES DE L.ACTIVITAT", "gastos_actividad_electoral"),
    (r"RESULTAT \(ESTALVI O DESESTALVI\) NET", "resultado_neto"),
]
_CONCEPTOS_RE = [(re.compile(p, re.I), c) for p, c in _CONCEPTOS]
_CONCEPTOS_CUENTAS_RE = [(re.compile(p, re.I), c) for p, c in _CONCEPTOS_CUENTAS]


def concepto(etiqueta: str, cuadro: str | None = None) -> str | None:
    """Concepto normalizado de una fila. En balance y cuenta de resultados solo se
    reconocen sus partidas (deudas, ingresos, resultado); en el resto, las de gasto."""
    if cuadro in {"balance", "resultados"}:
        listas = [_CONCEPTOS_CUENTAS_RE]
    elif cuadro in {"desglose", "naturaleza"}:
        listas = [_CONCEPTOS_RE]
    else:
        listas = [_CONCEPTOS_CUENTAS_RE, _CONCEPTOS_RE]
    for lista in listas:
        for rx, c in lista:
            if rx.search(etiqueta):
                return c
    return None


_FIN_CUADRO_RE = re.compile(r"^\s*(Font|Fuente)\b|^\s*Quadre\s+\d|^\s*\d+(\.\d+)*\.?\s+[A-ZÀ-Ú]")


@dataclass
class FilaCuadro:
    cuadro: str  # desglose | naturaleza | balance | resultados | otros
    formacion: str
    etiqueta: str
    concepto: str | None
    importe: float | None
    linea: int


def _asigna(valores: list[tuple[int, int, str]], cols) -> dict[int, str]:
    """Valor de cada columna. Con tantos importes como columnas (o el doble, importe y
    porcentaje) se asignan por orden; si no, por el borde derecho más cercano."""
    importes = [v for v in valores if "%" not in v[2]]
    n = len(cols)
    if len(valores) == 2 * n:
        return {k: valores[2 * k][2] for k in range(n)}
    if len(importes) == n:
        return {k: importes[k][2] for k in range(n)}
    out: dict[int, str] = {}
    for _ini, fin, t in importes:
        k = min(range(n), key=lambda c: abs(cols[c][1] - fin))
        out.setdefault(k, t)
    return out


def cuadros_por_columnas(ls: list[Linea]) -> list[FilaCuadro]:
    """Cuadros con una columna por formación: desglose de gastos, naturaleza, balance y
    cuenta de resultados."""
    out: list[FilaCuadro] = []
    i = 0
    while i < len(ls):
        cols = cabecera_formaciones(ls[i].texto) if ls[i].texto.strip() else None
        if not cols:
            i += 1
            continue
        cols = _completa_cabecera(ls, i, cols)
        siglas = [formacion(c[2]) or c[2] for c in cols]
        filas: list[tuple[str, list, int]] = []
        j = i + 1
        solo_texto = 0
        while j < len(ls):
            t = ls[j].texto
            if not t.strip():
                j += 1
                continue
            if (
                _FIN_CUADRO_RE.search(t)
                and (_texto_solo(t) or re.match(r"^\s*(Font|Quadre)", t))
                or cabecera_formaciones(t)
            ):
                break
            etiqueta, valores = separa_fila(t)
            if not valores:
                solo_texto += 1
                if solo_texto > 3:
                    break
                j += 1
                continue
            solo_texto = 0
            if all("%" in v[2] for v in valores):
                j += 1
                continue
            if not etiqueta:  # etiqueta partida: línea anterior (+ siguiente en minúscula)
                prev = next((ls[k].texto.strip() for k in range(j - 1, i, -1)
                             if ls[k].texto.strip()), "")  # fmt: skip
                etiqueta = prev if _texto_solo(prev) else ""
            sig = next((ls[k].texto.strip() for k in range(j + 1, min(j + 3, len(ls)))
                        if ls[k].texto.strip()), "")  # fmt: skip
            if _texto_solo(sig) and (sig[:1].islower() or sig.startswith("(")):
                etiqueta = f"{etiqueta} {sig}"
            filas.append((etiqueta.strip(" -"), valores, j))
            j += 1
        conceptos = {concepto(e) for e, _, _ in filas}
        etiquetas = " ".join(e for e, _, _ in filas)
        if conceptos & {"ingresos_publicos", "gastos_actividad_electoral"}:
            tipo = "resultados"
        elif conceptos & {"deudas_entidades_credito", "deudas_proveedores"} or re.search(
            r"ACTIU|Tresoreria|Deutors|PATRIMONI NET|PASSIU", etiquetas
        ):
            tipo = "balance"
        elif conceptos & {"confeccion_sobres_papeletas", "publicidad_exterior"}:
            tipo = "naturaleza"
        elif "gastos_regulares_justificados" in conceptos:
            tipo = "desglose"
        else:
            tipo = "otros"
        for etiqueta, valores, linea in filas:
            asignados = _asigna(valores, cols)
            for k, tok in asignados.items():
                out.append(FilaCuadro(tipo, siglas[k], etiqueta, concepto(etiqueta, tipo),
                                      num(tok), linea))  # fmt: skip
        i = j if j > i else i + 1
    return out


# ---------------------------------------------------------------------------
# Contabilidad electoral: apartados por formación (texto)
# ---------------------------------------------------------------------------

_APARTADO_RE = re.compile(r"^\s*((?:\d+\.){1,2}\d*\.?)\s+(\S.{2,80}?)\s*$")
_SUBAPARTADO_RE = re.compile(
    r"^\s*\d+\.\d+(?:\.\d+)?\.?\s+(Informació presentada|Recursos declarats|Ingressos|"
    r"Despeses|Informació de tercers|Incompliments? de tercers|Conclusió|Altres)",
    re.I,
)
_FIN_APARTADOS_RE = re.compile(
    r"^\s*(?:\d+\.\s+)?(DECLARACI[ÓO] DE L.IMPORT|TRÀMIT D.AL|APROVACIÓ DE L.INFORME|APÈNDIX|"
    r"ANNEX|Apèndix 2|Resultats electorals$)",
)


@dataclass
class Apartado:
    formacion: str
    nombre: str
    ini: int
    fin: int
    subapartados: dict[str, str] = field(default_factory=dict)


def apartados_formacion(ls: list[Linea]) -> list[Apartado]:
    """Apartados de observaciones de cada formación ("2.2 Partit Popular (PP)",
    "1. PARTIT POPULAR (PP)"): encabezado numerado con el nombre de la formación seguido en
    pocas líneas por "Informació presentada"."""
    cabeceras: list[tuple[int, str, str]] = []
    for i, ln in enumerate(ls):
        m = _APARTADO_RE.match(ln.texto)
        if not m or re.search(r"\d{3}", m.group(2)) or re.search(r"\.\s", m.group(2)):
            continue
        sigla = formacion(m.group(2))
        if not sigla:
            continue
        sig = [ls[k].texto for k in range(i + 1, min(i + 12, len(ls)))]
        if any(re.search(r"Informació presentada", s) for s in sig):
            cabeceras.append((i, sigla, m.group(2).strip()))
    out = []
    for k, (i, sigla, nombre) in enumerate(cabeceras):
        fin = cabeceras[k + 1][0] if k + 1 < len(cabeceras) else len(ls)
        for j in range(i + 1, fin):
            if _FIN_APARTADOS_RE.search(ls[j].texto):
                fin = j
                break
        ap = Apartado(sigla, nombre, i, fin)
        actual = "general"
        for j in range(i + 1, fin):
            m = _SUBAPARTADO_RE.match(ls[j].texto)
            if m:
                actual = _sub(m.group(1))
                continue
            ap.subapartados[actual] = ap.subapartados.get(actual, "") + "\n" + ls[j].texto
        out.append(ap)
    return out


def _sub(nombre: str) -> str:
    n = nombre.lower()
    if "tercers" in n:
        return "terceros"
    if "conclusi" in n:
        return "conclusion"
    if "recursos" in n or "ingressos" in n:
        return "recursos"
    if "despeses" in n:
        return "gastos"
    if "presentada" in n:
        return "informacion_presentada"
    return "otros"


def _prosa(texto: str) -> str:
    return re.sub(r"\s+", " ", texto).strip()


def frases(texto: str) -> list[str]:
    """Frases de un texto (separadas por punto final o por viñeta)."""
    texto = texto.replace("\uf0b7", "\n§ ")  # viñeta de la fuente Symbol (2019 y 2021)
    t = _prosa(re.sub(r"(?m)^\s*(?:[•−‒]|-\s)", "\n§ ", texto))
    # número de la lista siguiente pegado tras el punto: "... de 2023. 3. El grup"
    t = re.sub(r"(?<=\.)\s+\d{1,2}\.(?=\s+[A-ZÀ-ÚÇ]|\s*$)", " ", t)
    # enumeraciones "a) ... b) ..." tras punto, dos puntos o punto y coma
    t = re.sub(r"(?<=[.:;])\s+(?=[a-h]\)\s)", " § ", t)
    trozos = re.split(
        r"(?<=[a-zà-ú\d)%”\"])\.\s+(?=[A-ZÀ-ÚÇ“\"(])"
        r"|(?<=[A-Z]{2})\.\s+(?=[A-ZÀ-ÚÇ][a-zà-ú])"  # tras sigla: "LOREG. Sobre"
        r"|(?<=\bS\.[AL])\.\s+(?=[A-ZÀ-ÚÇ][a-zà-ú]+\s)"  # tras forma jurídica: "S.L. Pel"
        r"|§",
        t,
    )
    return [x.strip(" .;") + "." for x in trozos if len(x.strip()) > 15]


_IMPORTE_RE = re.compile(
    r"(\d{1,3}(?:\.\d{3})+(?:,\d+)?|\d+(?:,\d+)?)\s*(milions de pessetes|milions d.euros|"
    r"euros|pessetes|€)",
    re.I,
)


def importe_texto(texto: str) -> tuple[float | None, str | None]:
    m = _IMPORTE_RE.search(texto)
    if not m:
        return None, None
    v = num(m.group(1))
    unidad = m.group(2).lower()
    if v is not None and "milions" in unidad:
        v *= 1_000_000
    return v, ("ESP" if "pesset" in unidad else "EUR")


_GASTOS_REGULARES_RE = re.compile(
    r"despeses (?:electorals )?regulars(?: justificades)?[^.]*?(?:pugen|ascendeixen|han pujat|"
    r"puja|han ascendit|ascendix|s.eleven)\s+a\s+(?:la quantitat de\s+)?"
    r"(\d{1,3}(?:\.\d{3})+(?:,\d+)?|\d+)\s*(euros|pessetes)",
    re.I,
)
_BANCO_RE = re.compile(
    r"\b(?:Banco|Banc|Caixa|Caja|Bancaixa|Bankia|Banesto|Cajamar|Ibercaja|BBVA|Santander|"
    r"Sabadell|CaixaBank|Kutxabank|Unicaja|Abanca|Triodos|Bankinter|Deutsche Bank)"
    r"(?:\s+(?:de\s+|del\s+|d['’]|dels\s+|de\s+la\s+)?[A-ZÀ-Ú][\wÀ-ú'’\-]*){0,4}"
    r"(?:,?\s*S\.?\s?A\.?)?"
)
_PROVEEDOR_LINEA_RE = re.compile(r"^\s{3,}(\S.*?\S)\s{2,}(\d{1,3}(?:\.\d{3})+|\d{3,})\s*$")
_NUMEROS_CAT = {
    "un": 1, "una": 1, "u": 1, "dos": 2, "dues": 2, "tres": 3, "quatre": 4, "cinc": 5, "sis": 6,
    "set": 7, "huit": 8, "vuit": 8, "nou": 9, "deu": 10, "onze": 11, "dotze": 12, "tretze": 13,
    "catorze": 14, "quinze": 15, "setze": 16, "disset": 17, "divuit": 18, "dinou": 19,
    "vint": 20, "cap": 0,
}  # fmt: skip
_INCIDENCIA_RE = re.compile(
    r"incompl|no ha complit|no han complit|no han remés|no ha remés|excedit|ha superat|"
    r"han superat|irregular|no justificad|insuficient|no s.ha|no consta|fora del termini|"
    r"fora de termini|pendents? de pagament|no es corresponen|no és correcte|inadequad|"
    r"incorrect|no hem pogut|limitació|no ha presentat|no presenta|reducció de la subvenció|"
    # ampliación tras la verificación manual (diciembre de 2026)
    r"no (?:degudament|prou) justificad|no s.han justificat|manquen de justificació|"
    r"no consider\w* com a tals|no hem rebut informació|compte no electoral|"
    r"no conté la indicació expressa|cap indicació expressa|\bno corresponen\b|"
    r"despeses no electorals|després del termini|"
    r"\bretard\b|s.haurien d.haver|hauria d.haver|s.ha detectat un error|"
    r"pendents? de comptabilitzar|no ens consta|no es presenta|no compleix|"
    r"no n.hi ha cap que complisca|cap compleix|no ha declarat cap despesa|"
    r"^Cap de les \w+ empreses .*\bha complit|superior en [\d.]+ euros a la que resulta",
    re.I,
)
_NO_INCIDENCIA_RE = re.compile(
    r"^(?:De l.anàlisi efectuada es conclou que totes|Pel que fa a la centralització)|"
    r"\bno (?:ha|han) superat\b|\bTampoc (?:ha|han) superat\b|\bCap formació política|"
    r"\bno (?:ha|han) excedit\b|\bque és correcte\b|^L.única empresa .* ha complit",
    re.I,
)
# Frases que continúan la anterior ("En conseqüència, aquestes despeses no s'han
# considerat...") y no se entienden solas.
_CONTINUACION_RE = re.compile(r"^(?:En conseqüència|Per tant|Per això)\b")


def _n_cat(t: str) -> int | None:
    t = t.lower()
    return int(t) if t.isdigit() else _NUMEROS_CAT.get(t)


def proveedores_contados(texto: str) -> tuple[int | None, int | None]:
    """(proveedores por encima del umbral, de ellos los que no informaron a la Sindicatura)."""
    p = _prosa(texto)
    m = re.search(r"(\w+) dels? (\w+) prove[ïi]dors", p, re.I)
    if m:
        return _n_cat(m.group(2)), _n_cat(m.group(1))
    m = re.search(r"De les (\w+) empreses(?:[^.]|\.\d)*?,\s*totes han complit", p, re.I)
    m = m or re.search(r"\bLes (\w+) empreses que han facturat(?:[^.]|\.\d)*?han complit", p)
    if m:
        return _n_cat(m.group(1)), 0
    m = re.search(r"De les (\w+) empreses(?:[^.]|\.\d)*?,\s*(\w+) no ha", p, re.I)
    if m:
        return _n_cat(m.group(1)), _n_cat(m.group(2))
    m = re.search(r"Cap de les (\w+) empreses(?:[^.]|\.\d)*?no ha complit", p, re.I)
    if m:
        n = _n_cat(m.group(1))
        return n, n
    m = re.search(
        r"(?:Totes|Tots) (?:les|els) (\w+) (?:empreses|proveïdors)(?:[^.]|\.\d)*?han complit", p
    )
    if m:
        return _n_cat(m.group(1)), 0
    return None, None


@dataclass
class Entidad:
    formacion: str
    tipo: str  # proveedor | entidad_financiera
    nombre: str
    importe: float | None
    moneda: str | None
    contexto: str


def entidades_apartado(ap: Apartado, moneda: str) -> list[Entidad]:
    """Entidades financieras citadas en los recursos y proveedores listados en "tercers"."""
    out: list[Entidad] = []
    vistos: set[str] = set()
    for sub in ("recursos", "terceros", "general", "gastos"):
        for fr in frases(ap.subapartados.get(sub, "")):
            for m in _BANCO_RE.finditer(fr):
                nombre = m.group(0).strip(" ,")
                if nombre in {"Banc", "Banco", "Caixa", "Caja"} or nombre in vistos:
                    continue
                vistos.add(nombre)
                imp, mon = importe_texto(fr[m.end() :] or fr)
                out.append(Entidad(ap.formacion, "entidad_financiera", nombre, imp, mon,
                                   anonimiza(fr)))  # fmt: skip
    txt = ap.subapartados.get("terceros", "")
    for ln in txt.splitlines():
        m = _PROVEEDOR_LINEA_RE.match(ln)
        if not m or re.match(r"(Total|TOTAL)\b", m.group(1)):
            continue
        nombre = re.sub(r"\s+", " ", m.group(1))
        if re.search(r"[;:]$|\b(euros|pessetes|article|que|amb|per)\b", nombre) or len(nombre) > 70:
            continue
        if not es_persona_juridica(nombre):
            continue
        out.append(Entidad(ap.formacion, "proveedor", nombre, num(m.group(2)), moneda,
                           "No comunicó a la Sindicatura la facturación electoral "
                           "(art. 133 LOREG), según el informe."))  # fmt: skip
    return out


def frases_unidas(texto: str) -> list[str]:
    """``frases`` uniendo a la anterior las que solo la continúan ("En conseqüència...")."""
    out: list[str] = []
    for fr in frases(texto):
        if out and _CONTINUACION_RE.match(fr):
            out[-1] = out[-1] + " " + fr
        else:
            out.append(fr)
    return out


def incidencias_apartado(ap: Apartado) -> list[dict]:
    out = []
    for sub, txt in ap.subapartados.items():
        for fr in frases_unidas(txt):
            if _INCIDENCIA_RE.search(fr) and not _NO_INCIDENCIA_RE.search(fr):
                out.append({"formacion": ap.formacion, "apartado": sub, "texto": anonimiza(fr)})
    return out


def propuesta_reduccion(ap: Apartado) -> bool | None:
    t = _prosa(ap.subapartados.get("conclusion", "") + " " + ap.subapartados.get("otros", ""))
    if re.search(r"no formular cap|no formular la|resol no formular|no proposar", t, re.I):
        return False
    if re.search(r"propo\w* (?:la )?(?:no adjudicació|reducció)", t, re.I):
        return True
    return None


def limites(ls: list[Linea]) -> list[dict]:
    out = []
    for ln in ls:
        m = re.match(r"^\s*(Alacant|Castelló|València|Alicante|Castellón|Valencia)\s{2,}"
                     r"([\d.,]+)\s*$", ln.texto)  # fmt: skip
        if m:
            out.append({"circunscripcion": m.group(1), "limite": num(m.group(2))})
    vistos: dict[str, dict] = {}
    for r in out:
        vistos.setdefault(r["circunscripcion"], r)
    return list(vistos.values())


# ---------------------------------------------------------------------------
# Contabilidad electoral: informe completo
# ---------------------------------------------------------------------------

CAMPOS_FORMACION = [
    "votos", "pct_votos", "escanos", "subvencion_escanos", "subvencion_votos",
    "subvencion_maxima", "anticipo", "anticipo_neto_cobrado", "anticipo_gastos_cobro",
    "subvencion_pendiente", "gastos_declarados", "gastos_regulares_justificados",
    "gastos_no_electorales", "gastos_no_justificados", "gastos_fuera_periodo",
    "importe_subvencionable", "deudas_entidades_credito", "ingresos_privados",
]  # fmt: skip


def extrae_electoral(ls: list[Linea], eleccion: int, fichero: str) -> dict[str, list[dict]]:
    moneda = "ESP" if eleccion < 2002 else "EUR"
    factor = 1 / PESETAS_EURO if moneda == "ESP" else 1.0
    base = {"eleccion": eleccion, "fecha_eleccion": ELECCIONES_CORTS.get(eleccion),
            "fichero": fichero}  # fmt: skip
    form: dict[str, dict] = {}

    def fila(sigla: str, nombre: str | None = None) -> dict:
        if sigla not in form:
            form[sigla] = {**base, "formacion": sigla, "nombre": nombre, "moneda": moneda}
            form[sigla].update({c: None for c in CAMPOS_FORMACION})
        if nombre and not form[sigla]["nombre"]:
            form[sigla]["nombre"] = nombre
        return form[sigla]

    # cuadros con una fila por formación
    for bloque in bloques(filas_formacion(ls)):
        if len(bloque) < 2:
            continue
        tipo, campos = clasifica_bloque(ls, bloque)
        if tipo == "desconocido":
            continue
        for f in bloque:
            if f.formacion is None:
                continue
            vals = [v[2] for v in f.valores]
            if tipo == "votos":
                pct = next((v for v in vals if "%" in v), None)
                enteros = [v for v in vals if "%" not in v]
                if not enteros:
                    continue
                d = {"votos": num(enteros[0]), "pct_votos": num(pct) if pct else None,
                     "escanos": num(enteros[-1]) if len(enteros) >= 2 else None}  # fmt: skip
            else:
                d = {c: num(v) for c, v in zip(campos, vals, strict=False)}
            r = fila(f.formacion, f.nombre)
            for c, v in d.items():
                if r.get(c) is None and v is not None:
                    r[c] = v

    # cuadros con una columna por formación
    cuentas = []
    deudas: dict[str, float] = {}
    for fc in cuadros_por_columnas(ls):
        if fc.importe is None:
            continue
        cuentas.append({**base, "formacion": fc.formacion, "cuadro": fc.cuadro,
                        "concepto": fc.concepto, "etiqueta": fc.etiqueta,
                        "importe": fc.importe, "moneda": moneda})  # fmt: skip
        if fc.cuadro == "desglose" and fc.concepto:
            r = fila(fc.formacion)
            if r.get(fc.concepto) is None and fc.concepto in CAMPOS_FORMACION:
                r[fc.concepto] = fc.importe
        if fc.cuadro == "naturaleza" and fc.concepto == "gastos_declarados":
            r = fila(fc.formacion)
            if r["gastos_declarados"] is None:
                r["gastos_declarados"] = fc.importe
        if fc.cuadro == "balance" and fc.concepto == "deudas_entidades_credito":
            deudas[fc.formacion] = deudas.get(fc.formacion, 0) + fc.importe
        if fc.cuadro == "resultados" and fc.concepto == "ingresos_privados":
            fila(fc.formacion)["ingresos_privados"] = fc.importe
    for sigla, v in deudas.items():
        fila(sigla)["deudas_entidades_credito"] = v

    # apartados de texto por formación
    entidades, incidencias = [], []
    for ap in apartados_formacion(ls):
        r = fila(ap.formacion, ap.nombre)
        texto = "\n".join(ap.subapartados.values())
        if r["gastos_regulares_justificados"] is None:
            conclusion = ap.subapartados.get("conclusion", "")
            m = _GASTOS_REGULARES_RE.search(_prosa(conclusion)) or _GASTOS_REGULARES_RE.search(
                _prosa(texto)
            )
            if m:
                r["gastos_regulares_justificados"] = num(m.group(1))
        n, no = proveedores_contados(ap.subapartados.get("terceros", ""))
        r["proveedores_umbral"] = n
        r["proveedores_no_informan"] = no
        r["propuesta_reduccion"] = propuesta_reduccion(ap)
        r["excede_limite"] = any(
            re.search(r"(?:excedit|superat) (?:el|els) límits?", fr)
            and not re.search(r"\bno (?:ha|han)\b|\bCap\b|\bTampoc\b|\bni\b", fr)
            for fr in frases(texto)
        )
        for e in entidades_apartado(ap, moneda):
            entidades.append({**base, **asdict(e)})
        for inc in incidencias_apartado(ap):
            incidencias.append({**base, **inc})

    filas_f = []
    for r in form.values():
        # art. 127.1 LOREG: la subvención no puede superar los gastos regulares justificados
        r["importe_subvencionable_calculado"] = False
        if (
            r["importe_subvencionable"] is None
            and r["subvencion_maxima"] is not None
            and r["gastos_regulares_justificados"] is not None
        ):
            r["importe_subvencionable"] = min(
                r["subvencion_maxima"], r["gastos_regulares_justificados"]
            )
            r["importe_subvencionable_calculado"] = True
        r.setdefault("proveedores_umbral", None)
        r.setdefault("proveedores_no_informan", None)
        r.setdefault("propuesta_reduccion", None)
        r.setdefault("excede_limite", None)
        for c in CAMPOS_FORMACION:
            if c not in {"votos", "pct_votos", "escanos"} and r[c] is not None:
                r[c + "_eur"] = round(r[c] * factor, 2)
        if any(r[c] is not None for c in CAMPOS_FORMACION if c not in {"votos", "pct_votos"}):
            filas_f.append(r)
    lims = [{**base, **x, "moneda": moneda} for x in limites(ls)]
    return {
        "electoral_formaciones": filas_f,
        "electoral_cuentas": cuentas,
        "electoral_limites": lims,
        "electoral_entidades": entidades,
        "electoral_incidencias": incidencias,
    }


# ---------------------------------------------------------------------------
# Grupos parlamentarios de Les Corts
# ---------------------------------------------------------------------------

# (regex sobre el contexto anterior al cuadro, ejercicio relativo, columnas)
_CUADROS_GRUPOS: list[tuple[str, int | None, list[str]]] = [
    (r"Subvencions a grups parlamentaris", None,
     ["subvencion_fija", "subvencion_variable_diputados", "subvencion_variable_asistentes",
      "subvencion_aparcamiento", "subvencion_total", "reintegros"]),
    (r"desglose de las asignaciones", None,
     ["subvencion_asignacion", "subvencion_aparcamiento", "subvencion_total"]),
    (r"desglose de las subvenciones reconocidas", None,
     ["subvencion_asignacion", "subvencion_aparcamiento", "subvencion_variable_asistentes",
      "subvencion_total", "reintegros"]),
    (r"Control financer de la Intervenci", None,
     ["subvencion_total", "subvencion_justificada", "subvencion_no_justificada",
      "otros_reintegros", "total_a_reintegrar"]),
    (r"Aportacions dels grups parlamentaris als partits pol[ií]tics 2022", None,
     ["aportacion_partido_cuentas", "aportacion_partido_convenio"]),
    (r"Aportacions dels grups parlamentaris als partits pol[ií]tics 2023", None,
     ["aportacion_convenio_x_legislatura", "aportacion_convenio_xi_legislatura",
      "aportacion_partido_cuentas"]),
    (r"Aportacions dels grups parlamentaris als partits pol[ií]tics 2024", None,
     ["aportacion_convenio_xi_legislatura", "aportacion_partido_cuentas"]),
    (r"Compte 441", None,
     ["saldo_a_reintegrar_inicial", "cobros_reintegros", "bajas_reintegros",
      "altas_reintegros", "saldo_a_reintegrar_final"]),
    (r"Subvencions de l.exercici 2023 a reintegrar", -1,
     ["total_a_reintegrar", "cobros_reintegros_2023_2024", "saldo_a_reintegrar_2024",
      "cobros_reintegros_2025", "bajas_reintegros_2025", "saldo_a_reintegrar_2025"]),
    (r"Dates de lliurament dels comptes", None,
     ["fecha_entrega_cuentas_primer_periodo", "fecha_entrega_cuentas"]),
    (r"Lliurament dels comptes anuals", None, ["fecha_entrega_cuentas"]),
    (r"Presentació de comptes anuals i certificats", None,
     ["fecha_entrega_cuentas_final_x_legislatura", "fecha_entrega_cuentas",
      "fecha_certificados_tributarios"]),
    (r"Presentació dels comptes justificatius trimestrals", None,
     ["fecha_cuenta_trimestre_1", "fecha_cuenta_trimestre_2", "fecha_cuenta_trimestre_3",
      "fecha_cuenta_trimestre_4"]),
]  # fmt: skip
_CUADROS_GRUPOS_CLAVE = {
    rx: re.sub(r"[^a-z0-9]+", "_", re.sub(r"\\.|\[.*?\]|[()?]", "", rx.lower())).strip("_")
    for rx, _, _ in _CUADROS_GRUPOS
}
_VALOR_GRUPO_RE = re.compile(
    r"^(?:\d{1,2}[/-]\d{1,2}[/-]\d{4}|No hi ha conveni|No consta|No s.informa|N/A|NO|"
    r"No presentats|No aplica|-?[\d.]+(?:,\d+)?)$"
)


def _valores_grupo(texto: str) -> list[str] | None:
    """Celdas de valor de una fila de grupo (números, fechas o textos tipo 'No consta')."""
    t = _arregla_ocr(texto)
    m = _GRUPO_FILA_RE.match(t)
    if not m:
        return None
    resto = t[m.end() :]
    cs = [c[2] for c in celdas(resto)]
    out: list[str] = []
    for c in cs:
        if _VALOR_GRUPO_RE.match(c):
            out.append(c)
        elif all(_VALOR_GRUPO_RE.match(p) for p in c.split(" ")):
            out.extend(c.split(" "))
        else:
            return None
    return out or None


def cuadros_grupos(ls: list[Linea], ejercicio: int, fichero: str) -> list[dict]:
    """Filas (grupo, ejercicio, concepto, importe o texto) de los cuadros por grupo."""
    filas: list[tuple[int, str, str, list[str]]] = []
    for i, ln in enumerate(ls):
        vals = _valores_grupo(ln.texto)
        if vals:
            nombre = _GRUPO_FILA_RE.match(_arregla_ocr(ln.texto)).group(1)
            filas.append((i, nombre, grupo(nombre) or nombre, vals))
    bloques_g: list[list] = []
    for f in filas:
        if bloques_g and f[0] - bloques_g[-1][-1][0] <= 8:
            bloques_g[-1].append(f)
        else:
            bloques_g.append([f])
    out = []
    tramos: dict[str, int] = {}  # tramo siguiente de cada tipo de cuadro en el informe
    for b in bloques_g:
        if len(b) < 2:
            continue
        ctx = _contexto(ls, b[0][0], b[-1][0], antes=20, despues=0).split("||")[0]
        spec = None
        for rx, rel, cols in _CUADROS_GRUPOS:
            ultimas = list(re.finditer(rx, ctx, re.I))
            m = ultimas[-1] if ultimas else None
            if m and (spec is None or m.start() > spec[0]):
                spec = (m.start(), rel, cols, rx)
        if spec is None:
            continue
        _, rel, cols, rx = spec
        ej = ejercicio + (rel or 0)
        cuadro = _CUADROS_GRUPOS_CLAVE[rx]
        tramo, vistos = tramos.get(cuadro, 0), set()
        for i, nombre, sigla, vals in b:
            if sigla in vistos:  # el mismo grupo otra vez: segundo periodo (p. ej. X y XI leg.)
                tramo, vistos = tramo + 1, set()
            vistos.add(sigla)
            if len(vals) != len(cols):
                continue
            for c, v in zip(cols, vals, strict=True):
                es_fecha = c.startswith("fecha")
                importe = None if es_fecha else num(v)
                out.append({
                    "ejercicio": ej, "grupo": sigla, "grupo_nombre": nombre, "concepto": c,
                    "importe": importe,
                    "valor_texto": v if (es_fecha or importe is None) else None,
                    "cuadro": cuadro, "tramo": tramo, "fichero": fichero,
                    "pagina": ls[i].pagina,
                })  # fmt: skip
        tramos[cuadro] = tramo + 1
    return out


_SECCION_GRUPOS_RE = re.compile(
    r"^\s*(?:\d+(?:\.\d+)*\.?\s+|[a-z]\)\s+)?(?:SUBVENCIONS (?:ALS|A) GRUPS PARLAMENTARIS|"
    r"Subvencions (?:als|a) grups parlamentaris|(?:Règim de )?[Cc]omptabilitat i control de les "
    r"subvencions als grups)",
)
_FIN_SECCION_RE = re.compile(
    r"^\s*\d+\.\s+[A-ZÀ-Ú][A-ZÀ-Ú ,’'·]{5,}$|^\s*(?:Romanent de tresoreria|ROMANENT|"
    r"CONTRACTACIÓ|Quadre \d+\. (?:Contractes|Mostra))",
)
_GRUPO_MENCION_RE = re.compile(
    r"\b(?:grups? (?:parlamentaris? )?)?(Socialista|socialista|Popular|Compromís|Ciutadans|Vox|"
    r"Unides Podem|Podemos-Podem|Podem)\b"
)


_VINETA_GRUPO_RE = re.compile(
    r"^Grup parlamentari (Socialista|Popular|Ciutadans|Compromís|Vox|Podemos-Podem|Unides Podem)"
    r"\.?$"
)
_EJERCICIO_REFERIDO_RE = re.compile(
    r"(?:subvencions (?:reintegrables )?de l.exercici|Intervenció de l.exercici) (\d{4})"
)


def incidencias_grupos(ls: list[Linea], ejercicio: int, fichero: str) -> list[dict]:
    """Frases de las secciones sobre subvenciones a grupos que mencionan a un grupo y
    describen una incidencia (fuera de plazo, no justificado, reintegro...)."""
    fin_doc = next((i for i, ln in enumerate(ls)
                    if re.match(r"^\s*TRÀMIT D.AL·LEGACIONS\s*$", ln.texto)), len(ls))  # fmt: skip
    out: list[dict] = []
    vistos: set[tuple[str, str]] = set()
    i = 0
    while i < fin_doc:
        if not _SECCION_GRUPOS_RE.match(ls[i].texto):
            i += 1
            continue
        j = i + 1
        while j < fin_doc and j - i < 400 and not _FIN_SECCION_RE.match(ls[j].texto):
            j += 1
        texto = "\n".join(
            ls[k].texto
            for k in range(i + 1, j)
            if len(celdas(ls[k].texto)) < 3 and not re.match(r"^\s*(Quadre|Font)\b", ls[k].texto)
        )  # sin filas de cuadros
        # viñetas encabezadas por "Grup parlamentari X." (2019): las frases siguientes
        # ("aquest grup...") son de ese grupo hasta la próxima viñeta de grupo
        ctx, resto_ctx = None, 0
        for fr in frases(texto):
            m_ctx = _VINETA_GRUPO_RE.match(fr)
            if m_ctx:
                ctx, resto_ctx = grupo(m_ctx.group(1)), 4
                continue
            resto_ctx -= 1
            if resto_ctx < 0 or re.search(r"\bgrups\b", fr):  # vuelve a hablar de todos
                ctx = None
            if not re.search(r"grup|Grup|fitxes? de tercers", fr) and not ctx:
                continue
            if not (_INCIDENCIA_RE.search(fr) or re.search(
                r"reinteg|retard|termini|excedent|resultats? positi|no inclou|no desglossen|"
                r"NIF|compte bancari|titular|"
                # ampliación tras la verificación manual (diciembre de 2026)
                r"fitxes? de tercers|\bexcepte\b|s.havien d.haver|no (?:els )?(?:va|han) presentat|"
                r"no ha subscrit conveni|no coincideix|difereix|Desconeixem|aparcament, no\b",
                fr, re.I)):  # fmt: skip
                continue
            siglas = {grupo(m.group(1)) for m in _GRUPO_MENCION_RE.finditer(fr)} - {None}
            if not siglas and ctx:
                siglas = {ctx}
            # el informe de un año comenta a veces las subvenciones del anterior
            m_ej = _EJERCICIO_REFERIDO_RE.search(fr)
            ej = int(m_ej.group(1)) if m_ej else ejercicio
            for s in sorted(siglas) or ["TODOS"]:
                clave = (s, fr)
                if clave in vistos:
                    continue
                vistos.add(clave)
                out.append({"ejercicio": ej, "grupo": s, "texto": anonimiza(fr),
                            "fichero": fichero, "pagina": ls[i].pagina})  # fmt: skip
        i = j
    return out


_RESUMEN_GRUPOS = [
    "subvencion_total", "subvencion_justificada", "subvencion_no_justificada", "reintegros",
    "total_a_reintegrar", "aportacion_partido_cuentas", "fecha_entrega_cuentas",
]  # fmt: skip


def resumen_grupos(filas: list[dict], incidencias: list[dict]) -> list[dict]:
    """Una fila por grupo y ejercicio con los importes principales y el n.º de incidencias.

    Para cada concepto se usa el primer cuadro del informe que lo trae; si ese cuadro tiene
    varios periodos (tramos), los importes se suman."""
    elegido: dict[tuple, str] = {}
    sumas: dict[tuple, float | str] = {}
    for f in filas:
        if f["concepto"] not in _RESUMEN_GRUPOS:
            continue
        k = (f["ejercicio"], f["grupo"], f["concepto"])
        if elegido.setdefault(k, (f["fichero"], f["cuadro"])) != (f["fichero"], f["cuadro"]):
            continue
        if f["importe"] is not None:
            previo = sumas.get(k)
            sumas[k] = f["importe"] + (previo if isinstance(previo, float) else 0.0)
        elif k not in sumas:
            sumas[k] = f["valor_texto"]
    out: dict[tuple[int, str], dict] = {}
    for (ej, g, c), v in sumas.items():
        r = out.setdefault((ej, g), {"ejercicio": ej, "grupo": g,
                                     **{x: None for x in _RESUMEN_GRUPOS}})  # fmt: skip
        r[c] = round(v, 2) if isinstance(v, float) else v
    for inc in incidencias:
        k = (inc["ejercicio"], inc["grupo"])
        if inc.get("es_incidencia") is False:  # descartada en la verificación manual
            continue
        if k in out:
            out[k]["n_incidencias"] = out[k].get("n_incidencias", 0) + 1
    for r in out.values():
        r.setdefault("n_incidencias", 0)
    return sorted(out.values(), key=lambda r: (r["ejercicio"], r["grupo"]))


# ---------------------------------------------------------------------------
# Grupos políticos municipales (informe de 2022)
# ---------------------------------------------------------------------------


def _norm_municipio(nombre: str) -> str:
    t = unicodedata.normalize("NFKD", nombre.replace("’", "'").lower())
    t = "".join(c for c in t if not unicodedata.combining(c))
    t = re.sub(r"^(?:ajuntament\s+)?(?:de la |de l'|del |de |d'|la |l'|el )", "", t.strip())
    t = re.sub(r"^(?:la |l'|el )", "", t)
    return re.sub(r"\s+", " ", t).strip()


_APENDICES_MUN = {
    4: ("dotacion", ["2020", "2021", "2022"]),
    5: ("componentes", ["componente_fijo", "componente_variable", "asignacion_teorica",
                        "pct_variable", "pct_fijo"]),
    6: ("por_concejal", ["concejales_con_dotacion", "dotacion_total", "dotacion_por_concejal"]),
    7: ("reintegros", ["2020", "2021", "2022"]),
}  # fmt: skip


_PLANTILLA_MUN_RE = re.compile(
    r"\bLRBRL\b.*\bNIF\b.*;|^Es considera, per tant, necessari|necessari que aquest es complete"
)  # recomendaciones de plantilla que enumeran lo que debería regularse


def _tres_estados(frases_: list[str], tema: str, negacion: str) -> bool | None:
    """True/False según la primera frase que trata el tema (``tema``) y si la niega
    (``negacion``, buscada antes de "encara que" o "si bé"); ``None`` si el informe no lo
    dice."""
    for fr in frases_:
        if re.search(tema, fr) and not _PLANTILLA_MUN_RE.search(fr):
            principal = re.split(r"\bencara que\b|\bsi bé\b", fr)[0]
            return not re.search(negacion, principal)
    return None


def _si_no(frases_: list[str], si: str, no: str) -> bool | None:
    """True si alguna frase dice ``si``; si no, False si alguna dice ``no``; si no, None."""
    validas = [fr for fr in frases_ if not _PLANTILLA_MUN_RE.search(fr)]
    if any(re.search(si, fr) for fr in validas):
        return True
    if any(re.search(no, fr) for fr in validas):
        return False
    return None


# Indicadores de control municipal (apéndice 1). Revisados contra el PDF en diciembre de 2026.
_NIF_TEMA = (
    r"(?:s.exigeix|exigència|exigeix)[^.]*?\bNIF\b|grups polítics disposen d.un NIF|"
    r"exigeix aquesta obligació|grups polítics compten amb NIF"
)
_NIF_NO = r"(?<!Encara que )\bno s.exigeix|\bno exigeix"
_PLE_SI = (
    r"Ple de la corporació ha rebut|(?<!no )(?<!ni )\bha rebut la comptabilitat|"
    r"(?<!no )s.han remés al Ple|"
    r"(?:es va donar|[Ss].ha donat) compte al Ple (?:del compte|dels inf)|"
    r"és remesa a aquest òrgan|comunicat al Ple"
)
_PLE_NO = (
    r"\bPle(?: de la corporació)? no ha (?:sol·licitat|rebut)|no s.han remés al Ple|"
    r"hauria de ser objecte d.aprovació expressa per part del Ple"
)
_INTERV_NO = r"Tampoc s.ha|\bno s.ha(?:n)? sotmés|no ha estat sotmés"
_INTERV_SI = (
    r"sí que (?:ha|s.ha|s.han) (?:estat )?sotmés|van ser fiscalitzats per la Intervenció|"
    r"objecte de control per part de la Intervenció|La Intervenció municipal ha fiscalitzat|"
    r"després de la fiscalització efectuada per la Intervenció|"
    r"informe d.Intervenció sobre la valoració|revisió efectuada per la Intervenció|"
    r"amb fiscalització prèvia (?:per part )?de la Intervenció|sotmetre a fiscalització|"
    r"(?:sotmesos|sotmés) al control de la Intervenció"
)
_BDNS_TEMA = r"[Bb]ase de [Dd]ades (?:Nacional )?de [Ss]ubvencions"
_BDNS_NO = (
    r"\bno (?:es )?(?:publiquen|publica|ha publicat|s.han publicat)\b|"
    r"\b(?:no|tampoc) (?:es )?va donar publicitat|\bTampoc (?:ha publicat|publica)\b|"
    r"\btampoc publica\b"
)


def _control_intervencion(frases_: list[str]) -> bool | None:
    """False si "Tampoc s'han sotmés al control..." salvo que otra frase diga que sí
    ("sí que s'han sotmés", "fiscalització prèvia de la Intervenció"...)."""
    validas = [fr for fr in frases_ if not _PLANTILLA_MUN_RE.search(fr)]
    if any(re.search(r"\bsí que\b", fr) and re.search(_INTERV_SI, fr) for fr in validas):
        return True
    if any(re.search(_INTERV_NO, fr) for fr in validas):
        return False
    return _si_no(validas, _INTERV_SI, r"$^")


def grupos_municipales(ls: list[Linea], ejercicio: int, fichero: str):
    """(filas de importes por ayuntamiento, filas de control por ayuntamiento)."""
    apendice = None
    filas: list[dict] = []
    publica: dict[str, bool] = {}
    for ln in ls:
        m = re.match(r"^\s*APÈNDIX (\d+)\.", ln.texto)
        if m:
            apendice = int(m.group(1))
            continue
        if re.match(r"^\s*TRÀMIT D.AL·LEGACIONS", ln.texto):
            apendice = None
        if apendice not in _APENDICES_MUN and apendice != 8:
            continue
        cs = celdas(ln.texto)
        if not cs or re.match(r"(Ajuntament|Total|Exercicis|Imports|Component|\(|Nombre|"
                              r"regidors|dotació)", cs[0][2], re.I):  # fmt: skip
            continue
        nombre = cs[0][2]
        if re.search(r"\d", nombre) or not nombre[:1].isalpha():
            continue
        if apendice == 8:
            if len(nombre) < 40:
                publica[nombre] = not any(c[2] == "X" for c in cs[1:])
            continue
        tipo, cols = _APENDICES_MUN[apendice]
        vals = [c[2] for c in cs[1:]]
        if len(vals) != len(cols) or not all(es_numero(v) for v in vals):
            continue
        for c, v in zip(cols, vals, strict=True):
            if tipo in {"dotacion", "reintegros"}:
                ej, concepto_ = int(c), ("dotacion" if tipo == "dotacion" else "reintegro")
            else:
                ej, concepto_ = ejercicio, c
            filas.append({"ayuntamiento": nombre, "ejercicio": ej, "concepto": concepto_,
                          "valor": num(v), "fichero": fichero})  # fmt: skip
    # deficiencias de control por ayuntamiento (apéndice 1)
    control = []
    nombres = {_norm_municipio(f["ayuntamiento"]): f["ayuntamiento"] for f in filas}
    secciones: list[tuple[int, str]] = []
    for i, ln in enumerate(ls):
        m = re.match(r"^\s*\d+\.\s+AJUNTAMENT\s+(.+?)\s*$", ln.texto)
        if m:
            secciones.append((i, m.group(1)))
    for k, (i, nombre_sec) in enumerate(secciones):
        fin = secciones[k + 1][0] if k + 1 < len(secciones) else len(ls)
        for j in range(i + 1, fin):
            if re.match(r"^\s*APÈNDIX", ls[j].texto):
                fin = j
                break
        texto = _prosa("\n".join(ls[j].texto for j in range(i + 1, fin)))
        norm = _norm_municipio(nombre_sec)
        nombre = nombres.get(norm) or nombre_sec.title()
        dot, _ = importe_texto(
            (re.search(r"dotació econòmica global[^.]*?(\d[\d.]*\s*euros)", texto) or [""])[0]
        )
        fr = frases(texto)
        control.append({
            "ayuntamiento": nombre, "ejercicio": ejercicio, "dotacion_global": dot,
            "exige_nif_propio": _tres_estados(fr, _NIF_TEMA, _NIF_NO),
            "pleno_recibe_contabilidad": _si_no(fr, _PLE_SI, _PLE_NO),
            "control_intervencion": _control_intervencion(fr),
            "publica_bdns": _tres_estados(fr, _BDNS_TEMA, _BDNS_NO),
            "publica_transparencia": publica.get(nombre),
            "fichero": fichero,
        })  # fmt: skip
    return filas, control


# ---------------------------------------------------------------------------
# Orquestación
# ---------------------------------------------------------------------------


# ---------------------------------------------------------------------------
# Correcciones manuales (verificación contra los PDF, diciembre de 2026)
# ---------------------------------------------------------------------------

CORRECCIONES_PATH = SEMILLAS_DIR / "correcciones.json"
_LARGO_CLAVE = 100  # caracteres del texto que identifican una frase


def _norm_texto(t: str) -> str:
    return re.sub(r"\s+", " ", t.replace("’", "'")).strip()


def cargar_correcciones(path: Path | None = None) -> dict:
    path = path or CORRECCIONES_PATH
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def _corrige_incidencias(filas: list[dict], corr: list[dict], clave: str) -> list[dict]:
    """Añade ``verificado``, ``es_incidencia``, ``gravedad`` y ``nota`` a cada frase.

    ``clave`` es el campo de la entidad (``formacion`` o ``grupo``). Cada corrección se
    identifica por el año (``eleccion`` o ``ejercicio``), la entidad y el comienzo del texto
    (``texto_inicio``); puede cambiar la entidad (``<clave>_correcto``), el año
    (``ejercicio_correcto``), el apartado (``apartado_correcto``) o eliminar la fila."""
    anyo = "eleccion" if clave == "formacion" else "ejercicio"
    idx: dict[tuple, list[dict]] = {}
    for c in corr:
        idx.setdefault((c[anyo], c[clave]), []).append(c)
    out = []
    for f in filas:
        texto = _norm_texto(f["texto"])
        c = next(
            (
                c
                for c in idx.get((f[anyo], f[clave]), [])
                if texto.startswith(_norm_texto(c["texto_inicio"])[:_LARGO_CLAVE])
            ),
            None,
        )
        if c and c.get("eliminar"):
            continue
        f = {**f, "verificado": c is not None,
             "es_incidencia": c.get("es_incidencia") if c else None,
             "gravedad": c.get("gravedad") if c else None,
             "nota": c.get("nota") if c else None}  # fmt: skip
        if c:
            for campo in (clave, "ejercicio", "apartado"):
                if f"{campo}_correcto" in c:
                    f[campo] = c[f"{campo}_correcto"]
        out.append(f)
    return out


def _corrige_filas(filas: list[dict], corr: list[dict], claves: tuple[str, ...]) -> list[dict]:
    """Corrige campos de filas identificadas por ``claves`` (``campos``) o las elimina."""
    idx = {tuple(c[k] for k in claves): c for c in corr}
    out = []
    for f in filas:
        c = idx.get(tuple(f.get(k) for k in claves))
        if c and c.get("eliminar"):
            continue
        if c:
            f = {**f, **c.get("campos", {})}
            if "nota" in c:
                f["nota_verificacion"] = c["nota"]
        out.append(f)
    return out


def aplica_correcciones(tablas: dict[str, list[dict]], corr: dict) -> dict[str, list[dict]]:
    """Aplica ``correcciones.json`` a las tablas extraídas (antes de calcular el resumen)."""
    if "electoral_incidencias" in tablas:
        tablas["electoral_incidencias"] = _corrige_incidencias(
            tablas["electoral_incidencias"], corr.get("electoral_incidencias", []), "formacion"
        )
    if "grupos_parlamentarios_incidencias" in tablas:
        tablas["grupos_parlamentarios_incidencias"] = _corrige_incidencias(
            tablas["grupos_parlamentarios_incidencias"],
            corr.get("grupos_parlamentarios_incidencias", []),
            "grupo",
        )
    if "electoral_formaciones" in tablas:
        tablas["electoral_formaciones"] = _corrige_filas(
            tablas["electoral_formaciones"],
            corr.get("electoral_formaciones", []),
            ("eleccion", "formacion"),
        )
    if "grupos_municipales_control" in tablas:
        mc = corr.get("grupos_municipales_control", {})
        verificados = set(mc.get("verificados", []))
        filas = _corrige_filas(
            tablas["grupos_municipales_control"], mc.get("filas", []), ("ayuntamiento",)
        )
        tablas["grupos_municipales_control"] = [
            {**f, "verificado": f["ayuntamiento"] in verificados} for f in filas
        ]
    if "grupos_municipales" in tablas:
        tablas["grupos_municipales"] = _corrige_filas(
            tablas["grupos_municipales"],
            corr.get("grupos_municipales", []),
            ("ayuntamiento", "ejercicio", "concepto"),
        )
    return tablas


def _escribe(nombre: str, filas: list[dict]) -> None:
    SEMILLAS_DIR.mkdir(parents=True, exist_ok=True)
    with (SEMILLAS_DIR / f"{nombre}.jsonl").open("w", encoding="utf-8") as f:
        for r in filas:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")


def extraer(informes: list[Informe]) -> dict[str, int]:
    tablas: dict[str, list[dict]] = {
        k: []
        for k in (
            "electoral_formaciones", "electoral_cuentas", "electoral_limites",
            "electoral_entidades", "electoral_incidencias", "grupos_parlamentarios",
            "grupos_parlamentarios_incidencias", "grupos_municipales",
            "grupos_municipales_control",
        )
    }  # fmt: skip
    catalogo = []
    for inf in informes:
        pdf = RAW_DIR / inf.fichero
        estado = "sin_pdf"
        if pdf.exists():
            ls = lineas(texto_paginas(pdf))
            con_texto = sum(bool(ln.texto.strip()) for ln in ls) > 50
            estado = "extraido" if con_texto else "escaneado_sin_texto"
            if con_texto and inf.ejercicio:
                if inf.tipo == "contabilidad_electoral" and "addenda" not in inf.titulo.lower():
                    for k, v in extrae_electoral(ls, inf.ejercicio, inf.fichero).items():
                        tablas[k].extend(v)
                elif inf.tipo == "cuentas_corts" and "errades" not in inf.titulo.lower():
                    tablas["grupos_parlamentarios"] += cuadros_grupos(
                        ls, inf.ejercicio, inf.fichero
                    )
                    tablas["grupos_parlamentarios_incidencias"] += incidencias_grupos(
                        ls, inf.ejercicio, inf.fichero)  # fmt: skip
                elif inf.tipo == "grupos_municipales":
                    f, c = grupos_municipales(ls, inf.ejercicio, inf.fichero)
                    tablas["grupos_municipales"] += f
                    tablas["grupos_municipales_control"] += c
                else:
                    estado = "catalogado"
        catalogo.append({**asdict(inf), "estado": estado})
    tablas = aplica_correcciones(tablas, cargar_correcciones())
    tablas["grupos_parlamentarios_resumen"] = resumen_grupos(
        tablas["grupos_parlamentarios"], tablas["grupos_parlamentarios_incidencias"]
    )
    tablas["informes"] = catalogo
    for k, v in tablas.items():
        _escribe(k, v)
    return {k: len(v) for k, v in tablas.items()}


def main(argv: list[str] | None = None) -> None:
    argv = sys.argv[1:] if argv is None else argv
    if "--sin-descarga" in argv:
        informes = cargar_informes()
    else:
        informes = descubrir()
        print(f"{len(informes)} informes", file=sys.stderr)
        descargar(informes)
    for k, n in extraer(informes).items():
        print(f"{k}: {n}")


if __name__ == "__main__":
    main()
