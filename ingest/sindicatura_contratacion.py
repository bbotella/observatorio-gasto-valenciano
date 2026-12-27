"""Sindicatura de Comptes: contratos señalados en los informes de fiscalización.

Etiquetas a nivel de contrato para validar los indicadores de riesgo: contratos de la muestra
revisada por la Sindicatura de Comptes de la Comunitat Valenciana, con las incidencias que el
informe les atribuye (o sin ninguna, que sirven como negativos).

1. **Descubrimiento**: recorre el listado paginado https://www.sindicom.gva.es/va/informes
   (``?page=N``) y se queda con los informes de ejercicio >= 2019 que revisan contratos
   (``clasificar``): auditorías de la contratación de la Generalitat y de las entidades
   locales, la especial DANA, auditorías de contratación de entidades concretas, informes de
   "diversos aspectes de la gestió" de ayuntamientos, fiscalizaciones de entidades del sector
   público instrumental y los volúmenes del sector instrumental de la Cuenta General.
2. **Descarga** (reanudable, pausa de ``PAUSA`` s) a ``data/raw/sindicatura/contratacion/``
   con ``informes.jsonl``. El sitio no responde desde los runners de GitHub Actions: solo local.
3. **Extracción** con ``pdftotext -layout``: tablas "Quadre N. Mostra de contractes ..."
   (``tablas``) y párrafos de incidencias (``extraer``) que se asignan a contratos por código
   de expediente, por número de orden de la muestra ("expedients 4, 5 i 9"), por cabecera
   ("Expedient 7, “...”" / "c) Contracte 44/2023.") o por "en tots els expedients".
   Salida: ``incidencias.jsonl`` (una fila por informe y contrato).

Ver ``docs/fuentes/sindicatura_contratacion.md``.

Uso:
    uv run python -m ingest.sindicatura_contratacion             # descubre, descarga, extrae
    uv run python -m ingest.sindicatura_contratacion --sin-descarga  # solo re-extrae
"""

from __future__ import annotations

import html
import json
import re
import sys
import time
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path

from ingest import http

BASE = "https://www.sindicom.gva.es"
LISTADO_URL = f"{BASE}/va/informes"
OUT_DIR = http.RAW_DIR / "sindicatura" / "contratacion"
INFORMES_PATH = OUT_DIR / "informes.jsonl"
INCIDENCIAS_PATH = OUT_DIR / "incidencias.jsonl"
PAUSA = 1.5  # segundos entre peticiones a sindicom
EJERCICIO_MIN = 2019


# ---------------------------------------------------------------------------
# Descubrimiento
# ---------------------------------------------------------------------------


@dataclass
class Informe:
    titulo: str
    tipo: str
    entidad: str
    ejercicio: int | None  # último ejercicio fiscalizado
    ejercicios: list[int]
    url: str
    fecha_publicacion: str | None
    volumen: str | None
    fichero: str


_FILA_LISTADO_RE = re.compile(r'<tr role="row"[^>]*id="js-fila-informe(\d*)".*?</tr>', re.S)
_CELDA_RE = re.compile(r'<td role="cell"[^>]*>(.*?)</td>', re.S)
_PDF_RE = re.compile(r'href="(/public/Attachment/[^"]+\.pdf)"', re.I)


def _texto(s: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s))).strip()


def filas_listado(page_html: str) -> list[tuple[str, str, str, str, str]]:
    """Filas del listado ``/va/informes``: (id, año, título, volumen, ruta del PDF)."""
    out = []
    for m in _FILA_LISTADO_RE.finditer(page_html):
        tr = m.group(0)
        celdas = _CELDA_RE.findall(tr)
        pdf = _PDF_RE.search(tr)
        if len(celdas) < 2 or not pdf:
            continue
        vol = _texto(celdas[2]) if len(celdas) > 2 else ""
        out.append((m.group(1), _texto(celdas[0]), _texto(celdas[1]), vol, pdf.group(1)))
    return out


# Títulos de informes que revisan contratos concretos. Se excluyen los de control interno,
# entorno de control, ciberseguridad, subvenciones, personal, cuentas anuales, etc.
_EXCLUIR_RE = re.compile(
    r"control intern|entorn de control|ciberseguretat|controls bàsics|governança|"
    r"\bsubvenci|ajudes|despeses de personal|comptes anuals|compte general|"
    r"compte de l.administració|introducció|auditoria operativa|auditoria financera de|"
    r"sistemes d.informació|ingressos|informació contractual|seguiment|"
    r"comptabilitats electorals|control formal|avaluació|anàlisi|enquesta|"
    r"endeutament|reconeixement extrajudicial|acció concertada|aportacions als seus grups|"
    r"assistència a municipis",
    re.I,
)
_SECTOR_INSTR_RE = re.compile(
    r"^Informes? de fiscalització (dels organismes autònoms|de les societats mercantils|"
    r"de les fundacions|dels consorcis adscrits)",
    re.I,
)


def clasificar(titulo: str) -> str | None:
    """Tipo de informe (``None`` si no interesa para la contratación)."""
    t = titulo.replace("’", "'")
    contrat = re.search(r"contractaci|contractes", t, re.I)
    if contrat:
        if re.search(r"^Informe especial.*\bDANA\b", t):
            return "contratacion_dana"
        if re.search(r"contractació (de l'Administració de la Generalitat|en les entitats locals)",
                     t, re.I):  # fmt: skip
            return "contratacion_general"
        if not re.search(r"informació contractual", t, re.I):
            return "contratacion_entidad"
    if _EXCLUIR_RE.search(t):
        return None
    if re.search(r"diversos aspectes", t, re.I):
        return "diversos_aspectos"
    if _SECTOR_INSTR_RE.search(t):
        return "sector_instrumental"
    if re.search(r"compliment (de )?(la )?legalitat|^Informe de fiscalització d", t, re.I):
        return "entidad"
    return None


def ejercicios(titulo: str) -> list[int]:
    """Ejercicios fiscalizados según el título ("Exercicis 2021 a 2023" -> 2021..2023)."""
    t = titulo.replace("–", "-")
    m = re.search(r"(?:Exercicis?|Situació a|Curs)\b(.*)$", t, re.I)
    zona = m.group(1) if m else t
    anys = [int(a) for a in re.findall(r"\b(?:19|20)\d{2}\b", zona)]
    if not anys:
        return []
    rango = re.search(r"\b(\d{4})\s*(?:-|a)\s*(\d{4})\b", zona)
    if rango:
        a, b = int(rango.group(1)), int(rango.group(2))
        anys += list(range(a, b + 1))
    return sorted(set(anys))


_PREFIJO_RE = re.compile(
    r"^(?:Informes? (?:especial )?d['e] ?(?:auditoria|fiscalitzaci[óo])\s*"
    r"(?:financera i )?(?:de compliment\s*)?(?:de (?:la )?legalitat\s*)?"
    r"(?:(?:en matèria de|en la|de la|sobre la) (?:contractació(?: i personal)?|"
    r"contractes d'estudis clínics)\s*)?"
    r"(?:a la |en la )?"
    r"(?:de diversos aspectes (?:de la gestió |de l'activitat economicofinancera )?)?)",
    re.I,
)


def entidad(titulo: str) -> str:
    """Entidad auditada a partir del título (heurística)."""
    t = re.sub(r"\s+", " ", titulo.replace("’", "'").replace("´", "'")).strip()
    if re.search(r"contractació (de l'Administració de la Generalitat)", t, re.I):
        return "Administració de la Generalitat"
    if re.search(r"entitats locals", t, re.I):
        return "Entitats locals"
    if re.search(r"sector autonòmic", t, re.I):
        return "Sector públic autonòmic"
    m = _SECTOR_INSTR_RE.search(t)
    if m:
        nombre = re.sub(r"^(?:dels|de les) ", "", m.group(1)).split()[0]
        return f"{nombre.capitalize()} de la Generalitat (sector públic instrumental)"
    cuerpo = _PREFIJO_RE.sub("", t)
    cuerpo = re.split(r"\.\s", cuerpo)[0].rstrip(". ")
    cuerpo = re.sub(r"^(?:de l'|d'|de la |del |de les |dels |de )", "", cuerpo, flags=re.I)
    return cuerpo[:1].upper() + cuerpo[1:]


def _fecha(id_fila: str, ruta: str) -> str | None:
    """Fecha de publicación: el id de la fila del listado empieza por la marca de tiempo Unix
    de alta del informe (comprobado con la carpeta ``/Attachment/AAAA/M/`` del PDF); si no
    cuadra con la carpeta, se usa el mes de la carpeta."""
    carpeta = re.search(r"/Attachment/(\d{4})/(\d{1,2})/", ruta)
    if len(id_fila) >= 10:
        f = datetime.fromtimestamp(int(id_fila[:10]), UTC).date()
        if not carpeta or (f.year, f.month) == (int(carpeta[1]), int(carpeta[2])):
            return f.isoformat()
    if carpeta:
        return f"{carpeta[1]}-{int(carpeta[2]):02d}"
    return None


def informes_de_listado(page_html: str) -> list[Informe]:
    """Informes de contratación (ejercicio >= ``EJERCICIO_MIN``) de una página del listado."""
    out = []
    for id_fila, _anyo, titulo, vol, ruta in filas_listado(page_html):
        tipo = clasificar(titulo)
        ejs = ejercicios(titulo)
        if not tipo or not ejs or max(ejs) < EJERCICIO_MIN:
            continue
        out.append(
            Informe(
                titulo=titulo,
                tipo=tipo,
                entidad=entidad(titulo),
                ejercicio=max(ejs),
                ejercicios=ejs,
                url=BASE + ruta,
                fecha_publicacion=_fecha(id_fila, ruta),
                volumen=vol or None,
                fichero=Path(ruta).name,
            )
        )
    return out


def descubrir(max_paginas: int = 30) -> list[Informe]:
    """Recorre el listado paginado hasta que los informes son anteriores a 2019."""
    informes: dict[str, Informe] = {}
    for p in range(max_paginas):
        if p:
            time.sleep(PAUSA)
        txt = http.get(LISTADO_URL, {"page": p}, cache=False).decode("utf-8", "replace")
        filas = filas_listado(txt)
        if not filas:
            break
        for inf in informes_de_listado(txt):
            informes.setdefault(inf.url, inf)
        if max(int(a) for _, a, *_ in filas if a.isdigit()) < EJERCICIO_MIN:
            break  # el listado va de más reciente a más antiguo
    return list(informes.values())


def descargar(informes: list[Informe]) -> None:
    """Descarga los PDF que falten (reanudable) y escribe ``informes.jsonl``."""
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    for i, inf in enumerate(informes, 1):
        dest = OUT_DIR / inf.fichero
        if dest.exists():
            continue
        print(f"  [{i}/{len(informes)}] {inf.fichero}", file=sys.stderr)
        try:
            http.download(inf.url, dest)
        except Exception as e:  # noqa: BLE001 - se sigue con el resto
            print(f"    error: {e}", file=sys.stderr)
        time.sleep(PAUSA)
    with INFORMES_PATH.open("w", encoding="utf-8") as f:
        for inf in sorted(informes, key=lambda x: (x.fecha_publicacion or "", x.fichero)):
            f.write(json.dumps(asdict(inf), ensure_ascii=False) + "\n")


def cargar_informes() -> list[Informe]:
    if not INFORMES_PATH.exists():
        return []
    with INFORMES_PATH.open(encoding="utf-8") as f:
        return [Informe(**json.loads(linea)) for linea in f if linea.strip()]


# ---------------------------------------------------------------------------
# Texto de los PDF
# ---------------------------------------------------------------------------


@dataclass
class Linea:
    pagina: int
    texto: str


def texto_paginas(pdf: Path) -> list[str]:
    from ingest.sindicatura_control import texto_paginas as tp

    return tp(pdf)


def lineas(paginas: list[str]) -> list[Linea]:
    """Líneas del informe sin la cabecera repetida de cada página ni el número de página."""
    n = len(paginas)
    frecuencia: dict[str, int] = {}
    for p in paginas:
        for t in {ln.strip() for ln in p.splitlines() if ln.strip()}:
            frecuencia[t] = frecuencia.get(t, 0) + 1
    umbral = max(3, min(n // 4, 8))
    repetidas = {t for t, c in frecuencia.items() if c >= umbral and len(t) > 6}
    out: list[Linea] = []
    for i, p in enumerate(paginas, start=1):
        for ln in p.splitlines():
            t = ln.rstrip()
            s = t.strip()
            if s in repetidas or re.fullmatch(r"\d{1,3}", s):
                t = ""
            out.append(Linea(i, t))
    return out


def _celdas(texto: str) -> list[tuple[int, int, str]]:
    """Trozos separados por dos o más espacios: (inicio, fin, texto)."""
    return [(m.start(), m.end(), m.group(0)) for m in re.finditer(r"\S+(?: \S+)*", texto)]


# ---------------------------------------------------------------------------
# Tablas de la muestra
# ---------------------------------------------------------------------------

_CAPTION_RE = re.compile(r"^\s*(?:Quadre|Cuadro)\s+\d+[.\w]*\.?\s+(.*)$")
_CAPTION_MUESTRA_RE = re.compile(
    r"mostra|muestra|revisats|revisados|seleccionats|seleccionados|fiscalitzats|fiscalizados|"
    r"analitzats|analizados|examinats",
    re.I,
)
_CAPTION_CONTRATO_RE = re.compile(r"contract|contrat|expedient|licitaci", re.I)
_CAPTION_EXCLUIR_RE = re.compile(
    r"per tipus|por tipo|préstecs|subvenci|convenis|convenios|personal|objeccions|reparos|"
    r"nombre|número de|caixes",
    re.I,
)
_FIN_TABLA_RE = re.compile(r"^\s*(?:Font|Fuente)\b|^\s*(?:Quadre|Cuadro)\s+\d|^\s*Total\b", re.I)
_SECCION_RE = re.compile(r"^\s*\d+(?:\.\d+)*\.?\s+[A-ZÀ-ÚÇ][^.]{2,90}$")

_VOCAB_CABECERA = set(
    """núm núm. número num num. nre nre. n.º nº exped exped. expedient expedients expediente
    codi código codi d'expedient referència referencia ref ref. ordre orden tipus tipo de del
    d' la el i y contracte contrato contractes contratos objecte objeto import importe iva sense
    sin amb con inclòs incluido inclòs) incluido) (iva (sense (sin procediment procedimiento
    d'adjudicació adjudicació adjudicación adjudicació) tramitació tramitación tramit. conselleria
    entitat entidad conselleria/entitat data fecha adj. adj formalització formalización
    adjudicatari adjudicatario contractista contratista total euros en milions millones (en
    títol/objecte títol título sistema contractació contratación tercer estudi clínic proc.
    d'adjud./ d'adjud. adjud./ licitació licitación òrgan órgano a per durada duración import(*)
    (*) modificacions modificaciones lot lots lote d'estudi d’adjudicació d’expedient pressupost
    presupuesto base valor estimat estimado inicial final preu precio actual resum resumen
    covid-19 rocg nota formal formalitz. formaliz. data/import""".split()
)


def _es_cabecera(texto: str) -> bool:
    toks = [
        re.sub(r"\(\d\)|\(\*+\)", "", t.lower().replace("’", "'")).strip(",:;()")
        for t in texto.split()
    ]
    toks = [t for t in toks if t]
    if not toks:
        return False
    ok = sum(1 for t in toks if t in _VOCAB_CABECERA or len(t) <= 2)
    return ok / len(toks) >= 0.75 and any(len(t) > 3 for t in toks)


@dataclass
class Columna:
    ini: int
    fin: int
    nombre: str


@dataclass
class Fila:
    num: int | None
    expediente: str | None
    objeto: str | None
    importe: float | None
    importe_texto: str | None
    procedimiento: str | None
    tipo_contrato: str | None
    adjudicatario: str | None
    organo: str | None
    pagina: int
    linea: int  # índice de la línea ancla


@dataclass
class Tabla:
    titulo: str
    ini: int
    fin: int
    filas: list[Fila]


_ID_HDR_RE = re.compile(
    r"^(?:núm|número|num|n\.º|nº|exped|expedient|codi|código|referència|referencia|ref|ordre)",
    re.I,
)


def _columnas(cabecera: list[str]) -> list[Columna]:
    """Columnas a partir de las líneas de cabecera (fusiona trozos solapados en vertical)."""
    # En encabezados compactos el número de orden y el órgano se tocan. Mantener el
    # ancho de ambas columnas para separar también los organismos de varias líneas.
    cabecera = [re.sub(r"(?i)(núm)\. (?=conselleria\b)", r"\1  ", t) for t in cabecera]
    trozos = sorted((c for t in cabecera for c in _celdas(t)), key=lambda c: c[0])
    cols: list[Columna] = []
    for ini, fin, txt in trozos:
        for c in cols:
            if ini < c.fin + 1 and fin > c.ini - 1:
                c.ini, c.fin = min(c.ini, ini), max(c.fin, fin)
                c.nombre = f"{c.nombre} {txt}"
                break
        else:
            cols.append(Columna(ini, fin, txt))
    cols.sort(key=lambda c: c.ini)
    # el orden de las palabras de la cabecera es por línea; se reordena por línea original
    for c in cols:
        palabras = []
        for t in cabecera:
            palabras += [x for a, b, x in _celdas(t) if a < c.fin + 1 and b > c.ini - 1]
        c.nombre = " ".join(palabras)
    return cols


def _columna_de(cols: list[Columna], ini: int, fin: int) -> int:
    mejor, solape_max = 0, -1
    # límites a medio camino entre el final de una cabecera y el inicio de la siguiente
    # (las cabeceras suelen ir centradas sobre la columna)
    for i, _c in enumerate(cols):
        lim_ini = (cols[i - 1].fin + cols[i].ini) / 2 if i else 0
        lim_fin = (cols[i].fin + cols[i + 1].ini) / 2 if i + 1 < len(cols) else 10_000
        solape = min(fin, lim_fin) - max(ini, lim_ini)
        if solape > solape_max:
            mejor, solape_max = i, solape
    return mejor


def _num(texto: str) -> float | None:
    m = re.search(r"(?<![\d/])(\d{1,3}(?:\.\d{3})+|\d+)(,\d+)?(?![\d/])", texto)
    if not m:
        return None
    return float(m.group(1).replace(".", "") + (m.group(2) or "").replace(",", "."))


_ID_VALOR_RE = re.compile(r"^[A-Za-zÀ-Ú0-9][\w./\-_ ]{0,45}$")


def _es_id(texto: str) -> bool:
    texto = texto.strip()
    if not texto or not re.search(r"\d", texto) or not _ID_VALOR_RE.match(texto):
        return False
    # una celda de texto con palabras largas en minúscula no es un identificador
    return not re.search(r"\b[a-zà-ú]{5,}\b", texto)


_JURIDICA_RE = re.compile(
    r"\b(?:S\.?\s?A\.?(?:U\.?)?|S\.?\s?L\.?(?:U\.?|P\.?)?|S\.?\s?Coop\.?(?:\s?V\.?)?|SAU|SLU|SLP|"
    r"UTE|AIE|Cooperativa|Fundació|Fundación|Associació|Asociación|Universitat|Universidad|"
    r"Ltd\.?|GmbH|S\.?p\.?A\.?|Inc\.?|B\.?V\.?|SCV|Consorci|Consorcio|Mutua|Mútua)(?=\W|$)",
)


def persona_juridica(nombre: str | None) -> str | None:
    """Devuelve el nombre solo si parece una persona jurídica (nunca personas físicas)."""
    if not nombre:
        return None
    nombre = re.sub(r"\s+", " ", nombre).strip()
    return nombre if _JURIDICA_RE.search(nombre) else None


def _unidad(titulo: str) -> float:
    if re.search(r"milions|millones", titulo, re.I):
        return 1e6
    if re.search(r"milers|miles", titulo, re.I):
        return 1e3
    return 1.0


def _fila(
    cols: list[Columna], lineas_fila: list[tuple[int, Linea]], unidad: float, asignar=None
) -> Fila:
    asignar = asignar or (lambda a, b: _columna_de(cols, a, b))
    valores: dict[int, list[str]] = {}
    for _, ln in lineas_fila:
        for ini, fin, txt in _celdas(ln.texto):
            valores.setdefault(asignar(ini, fin), []).append(txt)

    def col(patron: str, excluir: str | None = None) -> int | None:
        for i, c in enumerate(cols):
            if re.search(patron, c.nombre, re.I) and not (
                excluir and re.search(excluir, c.nombre, re.I)
            ):
                return i
        return None

    def val(i: int | None) -> str | None:
        if i is None or i not in valores:
            return None
        return re.sub(r"\s+", " ", " ".join(valores[i])).replace("- ", "-").strip() or None

    ids = [i for i, c in enumerate(cols) if _ID_HDR_RE.match(c.nombre)]
    num: int | None = None
    expediente: str | None = None
    for i in ids:
        v = val(i)
        if not v:
            continue
        m = re.match(r"^(\d{1,3})(?:\s+(\S.*))?$", v)
        if m and (
            m.group(2)
            or len(ids) > 1
            or re.match(r"^(núm|número|n\.º|nº|ordre)", cols[i].nombre, re.I)
        ):
            num = int(m.group(1))
            if m.group(2) and _es_id(m.group(2)):
                expediente = m.group(2)
        elif expediente is None:
            expediente = v
    i_imp = col(r"import|adjudicaci[óo]\b(?!.*procediment)", r"modificaci|procediment|proc\.")
    if i_imp is None:
        i_imp = len(cols) - 1
    imp_txt = val(i_imp)
    importe = _num(imp_txt) if imp_txt else None
    i_tipo = col(r"^tipus(?! i objecte)|^tipo")
    tipo = val(i_tipo)
    objeto = val(col(r"objecte|objeto|títol|título|descripci"))
    if objeto is None and i_tipo is not None and re.search(r"objecte", cols[i_tipo].nombre, re.I):
        objeto = tipo
    return Fila(
        num=num,
        expediente=expediente,
        objeto=objeto,
        importe=round(importe * unidad, 2) if importe is not None else None,
        importe_texto=imp_txt,
        procedimiento=val(col(r"procediment|procedimiento|tramitaci|sistema|proc\.")),
        tipo_contrato=tipo,
        adjudicatario=persona_juridica(
            val(col(r"adjudicatari|contractista|contratista|empresa|^tercer"))
        ),
        organo=val(col(r"conselleria|entitat|entidad|òrgan|órgano")),
        pagina=lineas_fila[0][1].pagina,
        linea=lineas_fila[0][0],
    )


def _es_prosa(texto: str, sangria_max: int) -> bool:
    """Línea de párrafo (fin de la tabla): un único trozo largo pegado al margen."""
    celdas = _celdas(texto)
    return len(celdas) == 1 and len(celdas[0][2]) >= 70 and celdas[0][0] < sangria_max


def _agrupar(cols: list[Columna], cuerpo: list[tuple[int, Linea]], unidad: float) -> list[Fila]:
    """Agrupa las líneas del cuerpo en filas alrededor de las líneas con identificador.

    Las celdas de varias líneas pueden ir alineadas arriba, abajo o centradas respecto a la
    línea que lleva el identificador. Si las filas van separadas por líneas en blanco, cada
    bloque es una fila; si no, se decide la alineación con las líneas anteriores a la
    primera ancla y posteriores a la última."""
    from collections import Counter

    ids = {i for i, c in enumerate(cols) if _ID_HDR_RE.match(c.nombre)}
    id_ini = min(cols[i].ini for i in ids)
    # segunda pasada: inicio más frecuente de las celdas de cada columna; una celda que empieza
    # justo donde suele empezar otra columna se asigna a esa (cabeceras muy desplazadas)
    inicios: dict[int, Counter] = {}
    for _, ln in cuerpo:
        for a, b, _t in _celdas(ln.texto):
            inicios.setdefault(_columna_de(cols, a, b), Counter())[a] += 1
    modas = {i: c.most_common(1)[0][0] for i, c in inicios.items() if c.most_common(1)[0][1] >= 2}

    def asignar(a: int, b: int) -> int:
        cerca = [(abs(m - a), i) for i, m in modas.items() if abs(m - a) <= 1]
        return min(cerca)[1] if cerca else _columna_de(cols, a, b)

    def es_ancla(ln: Linea) -> bool:
        trozos = [(a, t) for a, b, t in _celdas(ln.texto) if asignar(a, b) in ids]
        if not trozos or trozos[0][0] > cols[max(ids)].fin + 2 or trozos[0][0] < id_ini - 6:
            return False
        return _es_id(" ".join(t for _, t in trozos))

    bloques: list[list[tuple[int, Linea]]] = []
    actual: list[tuple[int, Linea]] = []
    for idx, ln in cuerpo:
        if ln.texto.strip():
            actual.append((idx, ln))
        elif actual:
            bloques.append(actual)
            actual = []
    if actual:
        bloques.append(actual)

    anclas = [idx for b in bloques for idx, ln in b if es_ancla(ln)]
    if not anclas:
        return []
    datos = [idx for b in bloques for idx, _ in b]
    antes = sum(1 for d in datos if d < anclas[0])
    despues = sum(1 for d in datos if d > anclas[-1])
    modo = "arriba" if antes == 0 else ("abajo" if despues == 0 else "centro")

    grupos: dict[int, list[tuple[int, Linea]]] = {a: [] for a in anclas}
    for b in bloques:
        propias = [idx for idx, ln in b if idx in grupos]
        for idx, ln in b:
            if not propias:  # bloque sin ancla: continuación de la fila anterior
                previas = [a for a in anclas if a < idx]
                destino = previas[-1] if previas else anclas[0]
            elif len(propias) == 1:
                destino = propias[0]
            elif modo == "arriba":
                destino = max([a for a in propias if a <= idx] or [propias[0]])
            elif modo == "abajo":
                destino = min([a for a in propias if a >= idx] or [propias[-1]])
            else:
                destino = min(propias, key=lambda a: (abs(a - idx), -a))
            grupos[destino].append((idx, ln))

    filas = []
    for a in anclas:
        g = sorted(grupos[a], key=lambda x: x[0])
        f = _fila(cols, g, unidad, asignar)
        anc = next(ln for idx, ln in g if idx == a)
        f.linea, f.pagina = a, anc.pagina
        if (f.num is not None or f.expediente) and (f.objeto or f.importe is not None):
            filas.append(f)
    return filas


def tablas(ls: list[Linea]) -> list[Tabla]:
    """Tablas de contratos de la muestra (``Quadre N. Mostra de contractes ...``)."""
    out: list[Tabla] = []
    i = 0
    while i < len(ls):
        m = _CAPTION_RE.match(ls[i].texto)
        if not m:
            i += 1
            continue
        titulo = m.group(1).strip()
        j = i + 1
        sig = ls[j].texto.strip() if j < len(ls) else ""
        if sig and len(_celdas(ls[j].texto)) == 1 and len(sig) < 70 and not _es_cabecera(sig):
            titulo = f"{titulo} {sig}"
            j += 1
        if (
            not _CAPTION_MUESTRA_RE.search(titulo)
            or not _CAPTION_CONTRATO_RE.search(titulo)
            or _CAPTION_EXCLUIR_RE.search(titulo)
        ):
            i = j
            continue
        cab: list[str] = []
        k = j
        while k < len(ls) and k < j + 15:
            t = ls[k].texto
            if not t.strip():
                k += 1
            elif _es_cabecera(t):
                cab.append(t)
                k += 1
            else:
                break
        cols = _columnas(cab) if cab else []
        if not any(_ID_HDR_RE.match(c.nombre) for c in cols):
            i = k
            continue
        obj = [c.ini for c in cols if re.search(r"objecte|objeto|títol", c.nombre, re.I)]
        sangria = (obj[0] - 4) if obj else 10
        cuerpo: list[tuple[int, Linea]] = []
        while k < len(ls) and k < j + 600:
            t = ls[k].texto
            if (
                _FIN_TABLA_RE.match(t)
                or (len(_celdas(t)) == 1 and _SECCION_RE.match(t))
                or re.match(r"^\s*[a-z]\)\s", t)
            ):
                break
            if t.strip() and _es_prosa(t, sangria):
                break
            if not (t.strip() and _es_cabecera(t)):
                cuerpo.append((k, ls[k]))
            k += 1
        filas = _agrupar(cols, cuerpo, _unidad(titulo))
        if filas:
            out.append(Tabla(titulo, i, k, filas))
        i = k
    return out


# ---------------------------------------------------------------------------
# Incidencias
# ---------------------------------------------------------------------------

# Categorías normalizadas (valenciano y castellano). Un párrafo puede tener varias.
CATEGORIAS: dict[str, str] = {
    "fraccionamiento": r"fraccion|fragmentaci|unitat funcional|unidad funcional|"
    r"eludir (?:els|los) (?:requisits|requisitos|llindars|umbrales)",
    "necesidad_no_justificada": r"(?:justificació|justificación|informe) de (?:la )?necessitat|"
    r"(?:justificación|informe) de (?:la )?necesidad|necessitat.{0,60}(?:no|insuficient)|"
    r"no (?:queda|està|está|ha quedat) (?:suficientment |suficientemente )?justificada la necess",
    "procedimiento_inadecuado": r"procediment (?:inadequat|incorrecte)|procedimiento "
    r"(?:inadecuado|incorrecto)|negociat sense publicitat|negociado sin publicidad|"
    r"contractes? menors?.{0,80}(?:superen|superar|excedi|llindar)|contracte pont|"
    r"(?:supera|superen|excedeix|supere|superan).{0,40}(?:límit|llindar|límite|umbral).{0,40}"
    r"(?:contractació|contracte|contratación|contrato) menor|"
    r"contrato puente|sense (?:la )?tramitació d.un procediment|sin (?:procedimiento|"
    r"expediente) de contrat|adjudicació directa|adjudicación directa|"
    r"no (?:és|resulta) (?:procedent|aplicable) (?:el|la)",
    "emergencia_injustificada": r"emergè?ncia.{0,200}(?:justifica|concorre|concurre|"
    r"supòsit|supuesto|requisit|immediat|inmediat|un mes|causes excepcionals|causas "
    r"excepcionales|article 120|artículo 120)|(?:justifica|requisit|supòsit|supuesto|"
    r"article 120|artículo 120).{0,200}emergè?ncia",
    "enriquecimiento_injusto": r"enriquiment injust|enriquecimiento injusto|reconeixement "
    r"extrajudicial|reconocimiento extrajudicial|sense (?:contracte|cobertura contractual)|"
    r"sin (?:contrato|cobertura contractual)|omissió de la funció interventora|omisión de la "
    r"función interventora|nul·litat|nulidad",
    "modificaciones_prorrogas": r"modificaci|modificat|pròrrog|prórrog|preus contradictoris|"
    r"precios contradictorios|excés d.amidament|exceso de medici|obres complementàries|"
    r"obras complementarias",
    "criterios_adjudicacion": r"criteris? (?:d.adjudicació|de valoració|subjectius|automàtic|"
    r"sotmesos)|criterios? (?:de adjudicación|de valoración|subjetivos|automátic|sometidos)|"
    r"judici de valor|juicio de valor|ponderaci|baixa temerària|anormalment baix|"
    r"anormalmente baj|solvència|solvencia|valoració de les ofertes|valoración de las ofertas",
    "publicidad_transparencia": r"publicitat|publicidad|perfil de contractant|perfil del "
    r"contratante|plataforma de contracta|plataforma de contrata|no s.ha publicat|"
    r"no se ha publicado|registre (?:oficial )?de contractes|registro (?:oficial )?de contratos|"
    r"ROCG|transparència|transparencia",
    "plazos": r"termini|plazo|retard|demora|període mitjà de pagament|interessos de demora",
    "ejecucion_recepcion": r"recepció|recepción|acta de conformitat|penalitats|penalidades|"
    r"certificaci(?:ó|ons|ón|ones) d.obra|certificaci(?:ón|ones) de obra|execució del contracte|"
    r"ejecución del contrato|garantia definitiva|garantía definitiva|liquidació del contracte|"
    r"factur",
    "documentacion_expediente": r"no consta|no figura|no s.ha acreditat|no se ha acreditado|"
    r"no s.aporta|no se aporta|informe jurídic|informe jurídico|fiscalització prèvia|"
    r"fiscalización previa|plec|pliego|declaraci(?:ó|ón) d.absència de conflicte|"
    r"conflicte d.interessos|conflicto de intereses|DACI",
    "presupuesto_valor_estimado": r"valor estimat|valor estimado|pressupost base|presupuesto "
    r"base|preu de mercat|precio de mercado|revisió de preus|revisión de precios",
    "concurrencia": r"un (?:sol|únic) licitador|un (?:solo|único) licitador|una (?:sola|única) "
    r"oferta|escassa concurrència|escasa concurrencia|(?:sol·licitud|petició|solicitud|petición) "
    r"de (?:tres )?(?:ofertes|ofertas|pressupostos|presupuestos)",
}
_CATEGORIAS_RE = {k: re.compile(v, re.I) for k, v in CATEGORIAS.items()}
# Marcas de que el párrafo describe un incumplimiento (y no una mera descripción)
_NEGATIVO_RE = re.compile(
    r"no consta|no figura|no s.ha|no se ha|no ha |no han |no es |no és |no està|no está|"
    r"no hi ha|no hay|incompl|incorrect|insuficien|deficièn|deficienc|irregular|incidènci|"
    r"incidenci|excedi|exced|superat|superado|\bsupera\b|\bsuperen\b|falta|manca|carece|"
    r"sense (?:que|la|el|cap)|"
    r"sin (?:que|la|el)|retard|indegud|indebid|inadequa|inadecua|no s.ajust|no se ajust|"
    r"no queda|no justific|contrari|vulnera|omissió|omisión|no acredit|no s.adequ|no se adecu|"
    r"hauria|debería|caldria|no és procedent|improcedent|no ajustad|desajust|errors?\b|demora|"
    r"fora de termini|fuera de plazo|"
    r"no (?:ha|han) sigut|no ha estat|\ben cap\b|\bcap d(?:els|e les)\b|ningún|ninguno",
    re.I,
)
_ALEGACIONES_RE = re.compile(
    r"^\s*(?:TRÀMIT D.AL·LEGACIONS|TRÁMITE DE ALEGACIONES|Al·legacions presentades|"
    r"Alegaciones presentadas|ANNEX\s+I+\s*$|ANEXO\s+I+\s*$)",
)
_CABECERA_CONTRATO_RE = re.compile(
    r"^\s*(?:[a-z]\)\s*|\d{1,2}[.)]\s*|[-−•–‒]\s*)?(?:Contractes?|Expedients?|Contratos?|Expedientes?)"
    r"\s+(?:núm(?:ero)?\.?\s*|n\.º\s*)?((?:[A-Z]{1,6}\s+)?[A-Za-z0-9][\w./\-]*\d[\w./\-]*|\d{1,3})"
    r"(?:[\s,.:(“\"]|$)",
)
_LETRA_RE = re.compile(r"^\s*(?:[a-z]\)|\d+\.\d+(?:\.\d+)*\.?)\s+\S")
_NUMS_RE = re.compile(
    r"\b(?:expedients?|contractes?|expedientes?|contratos?)\s*:?\s*(?:\(?\s*)"
    r"(?:núm(?:eros?|\.)?|números?|n\.º|nre\.)?\s*"
    r"(\d{1,3}(?:\s*(?:,|\bi\b|\by\b|-)\s*\d{1,3})*)(?![\d/%,.]\d|\s*(?:%|euros|mesos|meses|"
    r"dies|días|anys|años|milions|millones|de (?:\d|gener|febrer|març|abril|maig|juny|juliol|"
    r"agost|setembre|octubre|novembre|desembre)))",
    re.I,
)
_NUMS_CONSELLERIA_RE = re.compile(r"\bnúmeros?\s+(\d{1,3})\s+de\s+la\s+Conselleria", re.I)
_TODOS_RE = re.compile(
    r"\b(?:en|a) (?:tots|totes) (?:els|les) (?:contractes|expedients)|en cap (?:dels |de les |"
    r"d.aquests )?(?:contractes?|expedients?)|ningú dels|todos los (?:contratos|expedientes)|"
    r"ninguno de los (?:contratos|expedientes)|en ningún (?:contrato|expediente)",
    re.I,
)


# Patrones que por sí solos ya describen una irregularidad (sin necesidad de negación)
_FUERTES_RE = re.compile(
    r"fraccionament|fraccionamiento|contracte pont|contrato puente|enriquiment injust|"
    r"enriquecimiento injusto|sense cobertura contractual|sin cobertura contractual",
    re.I,
)
_FRASE_RE = re.compile(r"(?<=[.;:])\s+(?=[A-ZÀ-ÚÇ(\-•–])")


# "En la revisió d'aquest contracte no s'han observat (altres) incidències": negativo explícito
_SIN_INCIDENCIAS_RE = re.compile(
    r"no s.han (?:observat|detectat|posat de manifest) (?:altres )?(?:incidències|"
    r"incompliments)|no se han (?:observado|detectado|puesto de manifiesto) (?:otras )?"
    r"(?:incidencias|incumplimientos)|sense incidències|sin incidencias",
    re.I,
)


def categorias(texto: str) -> list[str]:
    """Categorías de incidencia de un párrafo (vacío si no describe un incumplimiento).

    Se evalúa frase a frase: una categoría solo cuenta si su patrón aparece en una frase con
    alguna marca de incumplimiento (o es un patrón "fuerte", como el fraccionamiento)."""
    cats: list[str] = []
    hay_incumplimiento = False
    if _SIN_INCIDENCIAS_RE.search(texto):
        return []
    for frase in _FRASE_RE.split(texto):
        fuerte = bool(_FUERTES_RE.search(frase))
        if not (fuerte or _NEGATIVO_RE.search(frase)):
            continue
        hay_incumplimiento = True
        cats += [k for k, r in _CATEGORIAS_RE.items() if r.search(frase) and k not in cats]
    if (
        not cats
        and hay_incumplimiento
        and re.search(r"incompl|irregular|incidènci|incidenci", texto, re.I)
    ):
        cats = ["otros"]
    return [c for c in CATEGORIAS if c in cats] + (["otros"] if cats == ["otros"] else [])


def _norm_codigo(c: str) -> str:
    c = re.sub(r"\s*\(.*$", "", c).strip().lower()
    c = re.sub(r"\s+", "", c)
    return re.sub(r"(?<![\d])0+(?=\d)", "", c)


def _numeros(texto: str) -> list[int]:
    out: list[int] = []
    for m in _NUMS_RE.finditer(texto):
        out += [int(x) for x in re.findall(r"\d{1,3}", m.group(1))]
    out += [int(m.group(1)) for m in _NUMS_CONSELLERIA_RE.finditer(texto)]
    return out


_PERSONA_RE = re.compile(
    r"\b(?:Sr|Sra|D|Dª|Dña|Don|Doña|En|Na)\.?\s+(?:[A-ZÀ-Ú][a-zà-ú·'’]+\s*){1,4}"
)
_DNI_RE = re.compile(r"\b(?:\d{8}-?[A-Z]|[XYZ]-?\d{7}-?[A-Z])\b")


def anonimizar(texto: str) -> str:
    """Quita DNI/NIE y tratamientos seguidos de nombre propio."""
    texto = _DNI_RE.sub("[DNI]", texto)
    return _PERSONA_RE.sub("[persona] ", texto)


@dataclass
class Parrafo:
    linea: int
    pagina: int
    texto: str


def parrafos(ls: list[Linea], ini: int, fin: int, saltar: list[tuple[int, int]]) -> list[Parrafo]:
    out: list[Parrafo] = []
    actual: list[str] = []
    inicio = (0, 0)

    def cerrar():
        if actual:
            out.append(Parrafo(inicio[0], inicio[1], re.sub(r"\s+", " ", " ".join(actual))))
            actual.clear()

    for i in range(ini, fin):
        if any(a <= i < b for a, b in saltar):
            cerrar()
            continue
        t = ls[i].texto.strip()
        nuevo = bool(re.match(r"^(?:[-−•–‒]\s|[a-z]\)\s|\d{1,2}[.)]\s)", t)) or bool(
            _CABECERA_CONTRATO_RE.match(t)
        )
        if not t or nuevo:
            cerrar()
        if t:
            if not actual:
                inicio = (i, ls[i].pagina)
            actual.append(t)
    cerrar()
    return out


def _base_codigo(c: str) -> str:
    """Parte identificativa del código: "PAS 14/2024 (5 lots)" -> "pas14/2024"."""
    toks = re.sub(r"\s*\(.*$", "", c).split()
    if len(toks) >= 2 and re.fullmatch(r"[A-Za-z]{1,6}", toks[0]) and re.search(r"\d", toks[1]):
        toks = [toks[0] + toks[1]]
    return _norm_codigo(toks[0].rstrip(".,;:-/")) if toks else ""


def _codigo_valido(c: str | None) -> bool:
    """Código de expediente con entidad suficiente para buscarlo literalmente en el texto."""
    if not c:
        return False
    base = _base_codigo(c)
    return (
        len(base) >= 4
        and bool(re.search(r"\d", base))
        and not re.fullmatch(r"\d{1,4}", base)
        and not re.fullmatch(r"[a-z]*(?:19|20)\d\d", base)
    )


_TOKEN_RE = re.compile(r"[A-Za-z0-9][\w./\-]*\d[\w./\-]*")


def _codigos_en(texto: str) -> set[str]:
    texto = re.sub(r"(?<=[/\-])\s+(?=\w)", "", texto)
    out = {_norm_codigo(t.rstrip(".,;:-/")) for t in _TOKEN_RE.findall(texto)}
    out |= {
        _norm_codigo(a + b.rstrip(".,;:-/"))
        for a, b in re.findall(r"\b([A-Z]{1,6})\s+(\d[\w./\-]*)", texto)
    }
    return out


_CONTRATO_RE = re.compile(
    r"contract|contrat|subministra|suministr|servei|servici|obres?\b|obras?\b|lloguer|"
    r"arrendament|manteniment|mantenimiento|adquisici|redacci|assistència|asistencia|"
    r"licitaci|adjudica",
    re.I,
)
_NO_CONTRATO_RE = re.compile(
    r"crèdit|crédito|romanent|remanente|modificació pressupost|subvenci|transferència|"
    r"préstec|préstamo|nòmina|nómina|plantilla|conveni|convenio",
    re.I,
)


def _objeto_cabecera(resto: str) -> str | None:
    """Objeto del contrato tras el código en una cabecera ("Expedient X, “Objeto”...")."""
    m = re.match(r"^[\s,.:]*[“\"«]([^”\"»]{5,250})[”\"»]", resto)
    if m:
        return m.group(1).strip()
    m = re.match(r"^[\s,.:]+([A-ZÀ-ÚÇ][^.]{5,200})\.", resto)
    if m and not _NEGATIVO_RE.search(m.group(1)):
        return m.group(1).strip()
    return None


def _parece_contrato(texto: str) -> bool:
    """Cabecera "Expedient X, ..." que se refiere a un contrato (no a un crédito, etc.)."""
    cab = texto[:250]
    if re.match(r"^\s*(?:[a-z]\)\s*|\d{1,2}[.)]\s*|-\s*)?(?:Contracte|Contrato)", cab):
        return not _NO_CONTRATO_RE.search(cab)
    return bool(_CONTRATO_RE.search(cab)) and not _NO_CONTRATO_RE.search(cab)


def codigos_explicitos(ls: list[Linea]) -> dict[int, tuple[str, int]]:
    """Referencias unívocas entre número de muestra y expediente en el mismo informe.

    Las alegaciones pueden identificar el contrato al que responden. No se usan
    para clasificar la incidencia ni para cambiar las conclusiones de fiscalización.
    """
    patron = re.compile(
        r"\bexpediente?\s+n[úu]m(?:ero)?\.?\s*(\d{1,3})\s*[:.-]?\s+"
        r"(CMAYOR/\d{4}/[A-Z0-9]+/\d+)\b",
        re.I,
    )
    por_numero: dict[int, dict[str, int]] = {}
    por_codigo: dict[str, set[int]] = {}
    for linea in ls:
        for m in patron.finditer(linea.texto):
            num, cod = int(m[1]), m[2].upper()
            por_numero.setdefault(num, {}).setdefault(cod, linea.pagina)
            por_codigo.setdefault(cod, set()).add(num)
    return {
        num: (cod, pagina)
        for num, codigos in por_numero.items()
        for cod, pagina in codigos.items()
        if len(codigos) == 1 and len(por_codigo[cod]) == 1
    }


def extraer(ls: list[Linea], informe: Informe | None = None) -> list[dict]:
    """Contratos de la muestra con sus incidencias (y los citados en el texto con incidencias).

    Devuelve una fila por contrato. ``tipo_incidencia`` es la lista de categorías (``None``
    si el contrato está en la muestra y no se le ha asignado ningún párrafo de incidencia).
    """
    fin = len(ls)
    for i, ln in enumerate(ls):
        if ln.pagina > 3 and _ALEGACIONES_RE.match(ln.texto):
            fin = i
            break
    ts = tablas(ls[:fin])
    claves: dict[tuple, Fila] = {}
    por_codigo: dict[str, list[tuple]] = {}
    por_num: dict[int, list[tuple[int, tuple]]] = {}
    for ti, t in enumerate(ts):
        for fi, f in enumerate(t.filas):
            k = ("tabla", ti, fi)
            claves[k] = f
            if _codigo_valido(f.expediente):
                por_codigo.setdefault(_base_codigo(f.expediente), []).append(k)
            if f.num is not None:
                por_num.setdefault(f.num, []).append((t.ini, k))

    def por_numero(n: int, linea: int) -> list[tuple]:
        cands = por_num.get(n, [])
        previas = [c for c in cands if c[0] <= linea]
        elegido = max(previas, key=lambda c: c[0]) if previas else (cands[0] if cands else None)
        return [elegido[1]] if elegido else []

    extra: dict[tuple, dict] = {}
    incid: dict[tuple, list[tuple[list[str], Parrafo, str]]] = {}
    sin_incid: set[tuple] = set()  # "no s'han observat incidències" referido al contrato
    contexto: list[tuple] = []
    ultima_tabla = -1
    for p in parrafos(ls, 0, fin, [(t.ini, t.fin) for t in ts]):
        tabla_prev = max((ti for ti, t in enumerate(ts) if t.ini <= p.linea), default=-1)
        if tabla_prev != ultima_tabla:
            contexto, ultima_tabla = [], tabla_prev
        h = _CABECERA_CONTRATO_RE.match(p.texto)
        if h:
            cod = h.group(1).rstrip(".,;:-/")
            if re.fullmatch(r"\d{1,3}", cod):
                contexto = por_numero(int(cod), p.linea)
            elif _codigo_valido(cod):
                contexto = por_codigo.get(_base_codigo(cod), [])
                if not contexto and _parece_contrato(p.texto):
                    k = ("texto", _base_codigo(cod))
                    if k not in extra:
                        extra[k] = {
                            "expediente": cod,
                            "objeto": _objeto_cabecera(p.texto[h.end(1) :]),
                            "parr": p,
                        }
                    contexto = [k]
            else:
                contexto = []
        elif _LETRA_RE.match(p.texto) or (len(p.texto) < 90 and _SECCION_RE.match(p.texto)):
            contexto = []
        cats = categorias(p.texto)
        limpio = bool(_SIN_INCIDENCIAS_RE.search(p.texto))
        refs: list[tuple] = []
        via = ""
        for c in _codigos_en(p.texto):
            refs += por_codigo.get(c, [])
        if refs:
            via = "codigo"
        if not refs and por_num:
            for n in _numeros(p.texto):
                refs += por_numero(n, p.linea)
            via = "numero" if refs else ""
        if not cats and not limpio:
            # título de apartado que cita contratos ("Obres d'ampliació ... (expedient 40)"):
            # los párrafos siguientes se refieren a ellos
            if refs and not h and len(p.texto) < 200 and not p.texto.rstrip().endswith("."):
                contexto = list(dict.fromkeys(refs))
            continue
        if not refs and contexto:
            refs, via = list(contexto), "cabecera"
        todos = _TODOS_RE.search(p.texto)
        if (
            not refs
            and tabla_prev >= 0
            and cats != ["otros"]
            and todos
            and todos.start() < 120
            and not re.match(r"^\W*En (?:aquest|este|dit|dicho) contra", p.texto)
        ):
            if p.linea - ts[tabla_prev].fin < 400:
                refs = [k for k in claves if k[1] == tabla_prev]
                via = "todos"
        for k in dict.fromkeys(refs):
            if limpio:
                sin_incid.add(k)
            else:
                incid.setdefault(k, []).append((cats, p, via))

    base = {
        "informe": informe.fichero if informe else None,
        "titulo_informe": informe.titulo if informe else None,
        "tipo_informe": informe.tipo if informe else None,
        "entidad": informe.entidad if informe else None,
        "ejercicio": informe.ejercicio if informe else None,
        "url": informe.url if informe else None,
    }
    out = []

    def fila_salida(k, datos: dict, en_muestra: bool, pagina_def: int, tabla: str | None):
        lst = incid.get(k, [])
        cats = sorted({c for cs, _, _ in lst for c in cs})
        if len(cats) > 1 and "otros" in cats:
            cats.remove("otros")
        primero = next((p for cs, p, _ in lst if cs != ["otros"]), lst[0][1] if lst else None)
        out.append(
            {
                **base,
                **datos,
                "en_muestra": en_muestra,
                "tabla": tabla,
                "con_incidencia": bool(lst),
                "tipo_incidencia": cats or None,
                "texto": anonimizar(primero.texto)[:500] if primero else None,
                "pagina": primero.pagina if primero else pagina_def,
                "n_parrafos": len(lst),
                "sin_incidencias_explicito": k in sin_incid,
                "paginas_incidencia": sorted({p.pagina for _, p, _ in lst}) or None,
                "via": sorted({v for _, _, v in lst}) or None,
            }
        )

    referencias = codigos_explicitos(ls)
    for k, f in claves.items():
        datos = {
            "num": f.num,
            "expediente": f.expediente,
            "objeto": anonimizar(f.objeto) if f.objeto else None,
            "importe": f.importe,
            "importe_texto": f.importe_texto,
            "procedimiento": f.procedimiento,
            "tipo_contrato": f.tipo_contrato,
            "organo": f.organo,
            "adjudicatario": f.adjudicatario,
            "pagina_tabla": f.pagina,
        }
        if f.num in referencias and not f.expediente and len(por_num[f.num]) == 1:
            ref, pagina = referencias[f.num]
            if _base_codigo(ref) not in por_codigo:
                datos["expediente"] = ref
                datos["pagina_codigo"] = pagina
        fila_salida(k, datos, True, f.pagina, ts[k[1]].titulo)
    for k, e in extra.items():
        if k not in incid:
            continue
        datos = {
            "num": None,
            "expediente": e["expediente"],
            "objeto": anonimizar(e["objeto"]) if e["objeto"] else None,
            "importe": None,
            "importe_texto": None,
            "procedimiento": None,
            "tipo_contrato": None,
            "organo": None,
            "adjudicatario": None,
            "pagina_tabla": None,
        }
        fila_salida(k, datos, False, e["parr"].pagina, None)
    return out


def procesar(informes: list[Informe]) -> list[dict]:
    filas: list[dict] = []
    for inf in informes:
        pdf = OUT_DIR / inf.fichero
        if not pdf.exists():
            print(f"  falta {pdf.name}", file=sys.stderr)
            continue
        try:
            filas += extraer(lineas(texto_paginas(pdf)), inf)
        except Exception as e:  # noqa: BLE001 - un PDF problemático no para el resto
            print(f"  error en {pdf.name}: {e}", file=sys.stderr)
    return filas


def guardar(filas: list[dict]) -> None:
    INCIDENCIAS_PATH.parent.mkdir(parents=True, exist_ok=True)
    with INCIDENCIAS_PATH.open("w", encoding="utf-8") as f:
        for r in filas:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")


def resumen(informes: list[Informe], filas: list[dict]) -> None:
    from collections import Counter

    con = [r for r in filas if r["con_incidencia"]]
    print(
        f"informes: {len(informes)}; con contratos extraídos: {len({r['informe'] for r in filas})}"
    )
    n_sin = len(filas) - len(con)
    print(f"contratos: {len(filas)} (con incidencia {len(con)}, sin incidencia {n_sin})")
    print(f"  en muestra: {sum(r['en_muestra'] for r in filas)}; solo en texto: "
          f"{sum(not r['en_muestra'] for r in filas)}")  # fmt: skip
    cats = Counter(c for r in con for c in r["tipo_incidencia"])
    for c, n in cats.most_common():
        print(f"  {c:28s} {n}")


def main(argv: list[str] | None = None) -> None:
    import argparse

    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument(
        "--sin-descarga", action="store_true", help="usa informes.jsonl y los PDF ya descargados"
    )
    ap.add_argument("--solo-descarga", action="store_true")
    a = ap.parse_args(argv)
    if a.sin_descarga:
        informes = cargar_informes()
    else:
        informes = descubrir()
        print(f"{len(informes)} informes de contratación (ejercicio >= {EJERCICIO_MIN})")
        descargar(informes)
    if a.solo_descarga:
        return
    filas = procesar(informes)
    guardar(filas)
    resumen(informes, filas)
    print(f"-> {INCIDENCIAS_PATH}")


if __name__ == "__main__":
    main(sys.argv[1:])
