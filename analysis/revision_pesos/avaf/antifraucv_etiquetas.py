"""Agència Valenciana Antifrau (AVAF): investigaciones finalizadas sobre contratación.

Etiquetas a nivel de contrato para validar los indicadores de riesgo: investigaciones de la
AVAF (Ley 11/2016) que terminan con resolución final y tratan de un contrato o de la
contratación de una entidad concreta, con su resultado (archivo o irregularidades y
recomendaciones), las categorías de irregularidad y los códigos de expediente de contratación
que cita el texto.

1. **Descubrimiento**: listados anuales
   ``/informacion-de-relevancia-juridica/resoluciones-de-investigacion-AAAA/`` (2022 en
   adelante; los años anteriores solo están en el portal de transparencia con URLs ``?pk=``,
   que el robots.txt excluye: ``Disallow: /*?``) y las memorias anuales de ``/memorias_avaf/``
   (2020-2023 resumen cada investigación finalizada: denominación, expediente, descripción,
   resultado).
2. **Descarga** (reanudable, pausa de ``PAUSA`` s) a ``data/raw/antifraucv/``.
3. **Extracción** con ``pdftotext -layout``:
   - resoluciones finales 2022-2023 (las de 2022 son escaneadas y no tienen texto: se usan
     las fichas de la memoria 2022) y fichas de investigación 2024-2025 (anonimizadas: desde
     mediados de 2024 no nombran la entidad);
   - fichas de las memorias (``extraer_memoria``).
   Se quedan las que tratan de contratación (``es_contratacion``) y se deduplica por número
   de expediente AVAF (prevalece la resolución sobre la ficha de la memoria).
   Salida: ``data/raw/antifraucv/etiquetas_contratacion.jsonl`` y la semilla
   ``data/semillas/antifraucv/etiquetas_contratacion.jsonl``.

Las resoluciones y fichas ya vienen anonimizadas por la AVAF (nombres de personas y empresas
tachados). Aun así el resumen pasa por ``anonimizar`` y solo se guarda el NIF del
adjudicatario si es de persona jurídica.

Ver ``docs/fuentes/etiquetas_externas.md``.

Uso:
    uv run python -m ingest.antifraucv_etiquetas                # descubre, descarga, extrae
    uv run python -m ingest.antifraucv_etiquetas --sin-descarga # solo re-extrae
"""

from __future__ import annotations

import html
import json
import re
import sys
import time
import unicodedata
from dataclasses import asdict, dataclass
from datetime import date
from pathlib import Path

from ingest import http
from ingest.sindicatura_contratacion import anonimizar
from ingest.sindicatura_contratacion import categorias as _categorias_sindicatura

BASE = "https://www.antifraucv.es"
LISTADO_URL = BASE + "/informacion-de-relevancia-juridica/resoluciones-de-investigacion-{anio}/"
MEMORIAS_URL = BASE + "/memorias_avaf/"
ANIO_MIN = 2022  # primer listado anual publicado fuera del portal de transparencia (?pk=)
MEMORIA_MIN = 2020  # las memorias desde 2020 traen fichas por investigación
OUT_DIR = http.RAW_DIR / "antifraucv"
DOCUMENTOS_PATH = OUT_DIR / "documentos.jsonl"
ETIQUETAS_PATH = OUT_DIR / "etiquetas_contratacion.jsonl"
SEMILLA_PATH = http.ROOT / "data" / "raw" / "antifraucv" / "etiquetas_contratacion.jsonl"
PAUSA = 1.5  # segundos entre peticiones


# ---------------------------------------------------------------------------
# Descubrimiento
# ---------------------------------------------------------------------------


@dataclass
class Documento:
    tipo: str  # "resolucion" | "memoria"
    url: str
    fecha: str | None  # ISO
    titulo: str
    fichero: str


def _texto(s: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s))).strip()


_ENTRADA_RE = re.compile(
    r'href="(https?://www\.antifraucv\.es/wp-content/uploads/[^"]+\.pdf)".*?<strong>(.*?)</strong>',
    re.S | re.I,
)
_FECHA_TITULO_RE = re.compile(r"^(\d{1,2})\.(\d{1,2})\.(\d{4})\s*[–—-]\s*(.*)$")


def resoluciones_de_listado(page_html: str) -> list[Documento]:
    """Entradas de un listado anual: icono con el PDF seguido de «DD.MM.AAAA – título»."""
    out: list[Documento] = []
    vistos: set[str] = set()
    for m in _ENTRADA_RE.finditer(page_html):
        url, rotulo = m.group(1), _texto(m.group(2))
        if url in vistos:
            continue
        vistos.add(url)
        fecha = None
        f = _FECHA_TITULO_RE.match(rotulo)
        if f:
            d, mes, a, rotulo = f.groups()
            try:
                fecha = date(int(a), int(mes), int(d)).isoformat()
            except ValueError:
                fecha = None
        out.append(Documento("resolucion", url, fecha, rotulo, url.rsplit("/", 1)[-1]))
    return out


_MEMORIA_RE = re.compile(
    r'href="(https?://www\.antifraucv\.es/wp-content/uploads/(\d{4})/\d{2}/'
    r'(?:MEMORIA|Memoria)[^"/]*?(\d{4})[^"/]*\.pdf)"'
)


def memorias_de_pagina(page_html: str) -> list[Documento]:
    """PDF de las memorias anuales (castellano) con ejercicio >= ``MEMORIA_MIN``."""
    out: dict[str, Documento] = {}
    for m in _MEMORIA_RE.finditer(page_html):
        url, _, ejercicio = m.groups()
        if int(ejercicio) < MEMORIA_MIN or url in out:
            continue
        out[url] = Documento(
            "memoria", url, f"{ejercicio}-12-31", f"Memoria AVAF {ejercicio}",
            url.rsplit("/", 1)[-1],
        )  # fmt: skip
    return sorted(out.values(), key=lambda d: d.fecha or "")


def descubrir(anio_max: int | None = None) -> list[Documento]:
    docs: list[Documento] = []
    for anio in range(ANIO_MIN, (anio_max or date.today().year) + 1):
        try:
            page = http.get(LISTADO_URL.format(anio=anio), cache=False).decode("utf-8", "replace")
        except Exception as e:  # noqa: BLE001 - año sin listado (404)
            print(f"  sin listado {anio}: {e}", file=sys.stderr)
            continue
        finally:
            time.sleep(PAUSA)
        docs += resoluciones_de_listado(page)
    page = http.get(MEMORIAS_URL, cache=False).decode("utf-8", "replace")
    time.sleep(PAUSA)
    return docs + memorias_de_pagina(page)


def descargar(docs: list[Documento]) -> None:
    """Descarga los PDF que falten (reanudable) y escribe ``documentos.jsonl``."""
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    for i, d in enumerate(docs, 1):
        dest = OUT_DIR / d.fichero
        if dest.exists():
            continue
        print(f"  [{i}/{len(docs)}] {d.fichero}", file=sys.stderr)
        try:
            http.download(d.url, dest)
        except Exception as e:  # noqa: BLE001 - se sigue con el resto
            print(f"    error: {e}", file=sys.stderr)
        time.sleep(PAUSA)
    with DOCUMENTOS_PATH.open("w", encoding="utf-8") as f:
        for d in docs:
            f.write(json.dumps(asdict(d), ensure_ascii=False) + "\n")


def cargar_documentos() -> list[Documento]:
    if not DOCUMENTOS_PATH.exists():
        return []
    with DOCUMENTOS_PATH.open(encoding="utf-8") as f:
        return [Documento(**json.loads(linea)) for linea in f if linea.strip()]


# ---------------------------------------------------------------------------
# Utilidades de texto
# ---------------------------------------------------------------------------


def texto_pdf(pdf: Path) -> str:
    from ingest.sindicatura_control import texto_paginas

    return "\n".join(texto_paginas(pdf))


_PIE_RE = re.compile(
    r"^\s*(?:MEMORIA DE ACTIVIDAD DE LA AGENCIA VALENCIANA ANTIFRAUDE|20\d\d|\d{1,3}|"
    r"C/ Navellos.*|46003 VAL[EÈ]NCIA|Tel\. \+34.*|https?://www\.antifraucv.*)\s*$"
)


def limpiar(texto: str) -> str:
    """Quita cabeceras y pies de página y compacta los espacios de cada línea."""
    lineas = [ln for ln in texto.replace("\f", "\n").splitlines() if not _PIE_RE.match(ln)]
    return "\n".join(re.sub(r"[ \t]+", " ", ln).strip() for ln in lineas)


def _plano(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip()


def sin_acentos(s: str) -> str:
    return "".join(
        c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c)
    ).lower()


# ---------------------------------------------------------------------------
# Clasificación
# ---------------------------------------------------------------------------

_CONTRATACION_RE = re.compile(
    r"contrat(?!aci[oó]n (?:de|del) personal|aci[oó]n laboral|os? laboral|o de trabajo|ad[oa]s? "
    r"laboral|aci[oó]n temporal)|licitaci|adjudicaci|fraccionamiento|contracte|contractaci|"
    r"enriquecimiento injusto|reconocimiento extrajudicial|concesi[oó]n (?:administrativa|del "
    r"servicio)|encargo a medio propio|encomienda de gesti",
    re.I,
)
_NO_CONTRATACION_RE = re.compile(
    r"proceso selectivo|bolsa de (?:trabajo|empleo)|oposici[oó]n|productividad|gratificaci|"
    r"incompatibilidad|complemento|retribuci|licencias? (?:municipal|urban|de obra)|"
    r"plus de residencia|puestos? de trabajo|policía local",
    re.I,
)


_PERSONAL_TITULO_RE = re.compile(
    r"empleo|personal|bolsa|despido|selectiv|oposici|plaza|puestos?\b|incompatib|retribu|"
    r"productividad|gratificaci|indemnizaci",
    re.I,
)
_CONTRATO_FUERTE_RE = re.compile(
    r"licitaci|adjudicaci|contrato (?:administrativo|menor|de (?:obras?|servicios?|"
    r"suministros?))|contratos (?:menores|administrativos|de (?:obras?|servicios?|suministros?))|"
    r"contrataci[oó]n administrativa|fraccionamiento",
    re.I,
)


def es_contratacion(cabecera: str, titulo: str = "") -> bool:
    """¿La investigación trata de un contrato o de la contratación pública de la entidad?

    ``cabecera`` es el título más la descripción de los hechos denunciados. Se exige una
    mención a contratos; las investigaciones de personal (contratación laboral, procesos
    selectivos, retribuciones) quedan fuera salvo que además mencionen una licitación o un
    contrato administrativo (en el título, si el título es de personal)."""
    if not _CONTRATACION_RE.search(cabecera):
        return False
    if titulo and _PERSONAL_TITULO_RE.search(titulo):
        return bool(_CONTRATO_FUERTE_RE.search(titulo))
    if _NO_CONTRATACION_RE.search(cabecera):
        return bool(_CONTRATO_FUERTE_RE.search(cabecera))
    return True


# Categorías propias de la AVAF que no recoge la clasificación de la Sindicatura
_EXTRA = {
    "conflicto_interes": r"conflicto de inter[eé]s|conflicte d.interes|v[ií]nculo familiar|"
    r"parentesco|relaci[oó]n de (?:parentesco|amistad)|incompatibilidad del adjudicatario",
    "sobrecoste": r"sobrecoste|sobreprecio|pago indebido|pagos indebidos|abonad[oa]s? sin|"
    r"duplicidad (?:de|en el) pago|importe superior al (?:adjudicado|contratado)|"
    r"perjuicio (?:econ[oó]mico|para la hacienda)|menoscabo",
}
_EXTRA_RE = {k: re.compile(v, re.I) for k, v in _EXTRA.items()}
CATEGORIAS = [
    "fraccionamiento", "procedimiento_inadecuado", "emergencia_injustificada",
    "enriquecimiento_injusto", "conflicto_interes", "sobrecoste", "modificaciones_prorrogas",
    "criterios_adjudicacion", "concurrencia", "publicidad_transparencia", "ejecucion_recepcion",
    "necesidad_no_justificada", "presupuesto_valor_estimado", "plazos",
    "documentacion_expediente", "otros",
]  # fmt: skip


def categorias(texto: str) -> list[str]:
    """Categorías de irregularidad del texto de conclusiones (vacío si no hay ninguna).

    Reutiliza la clasificación de la Sindicatura (mismas claves, para cruzarlas con las
    alertas en ``analysis.validacion_contratos``) y añade conflicto de interés y sobrecoste."""
    cats = set(_categorias_sindicatura(texto))
    for frase in re.split(r"(?<=[.;:])\s+", texto):
        cats |= {k for k, r in _EXTRA_RE.items() if r.search(frase)}
    if len(cats) > 1:
        cats.discard("otros")
    return [c for c in CATEGORIAS if c in cats]


_ARCHIVO_RE = re.compile(
    r"archivo de (?:las )?actuaciones|archivar|se archiva|sin (?:apreciar|que se aprecien) "
    r"irregularidades|no (?:se )?(?:han? )?(?:podido )?(?:acreditad|constatad|apreciad)[oa]s? "
    r"(?:irregularidades|indicios)|no se aprecian? (?:irregularidades|indicios)",
    re.I,
)
_IRREGULAR_RE = re.compile(
    r"recomenda|recomienda|irregularidad|incumpl|deficien|vulnera|infracci|nulidad|"
    r"Ministerio Fiscal|Fiscal[ií]a|Tribunal de Cuentas|Sindicatura|responsabilidad|"
    r"reintegro|revisi[oó]n de oficio|no se ajust|contrari[oa] a",
    re.I,
)
_REMISION_RE = re.compile(r"Ministerio Fiscal|Fiscal[ií]a|Tribunal de Cuentas|Juzgado", re.I)


def resultado(texto: str) -> str:
    """``remision`` (a Fiscalía, Tribunal de Cuentas o juzgado), ``irregularidades`` (con
    recomendaciones) o ``archivo``. ``texto`` es el resultado o la parte dispositiva."""
    if _REMISION_RE.search(texto) and re.search(r"remi|traslad|comunica|d[aá]r cuenta", texto,
                                                 re.I):  # fmt: skip
        return "remision"
    if _IRREGULAR_RE.search(texto):
        return "irregularidades"
    if _ARCHIVO_RE.search(texto):
        return "archivo"
    return "irregularidades" if re.search(r"se concluye", texto, re.I) else "archivo"


# ---------------------------------------------------------------------------
# Expedientes
# ---------------------------------------------------------------------------

_AVAF_RE = re.compile(r"(20\d\d)\s*/?\s*(G\d\d_\d\d)\s*/\s*0*(\d+)")
_AVAF_CORTO_RE = re.compile(r"Expediente:\s*(?:\w+:\s*)?(20\d\d)\s*/\s*0*(\d+)\b")
_AVAF_FICHERO_RE = re.compile(r"(?<!\d)(\d{1,3})[-_](20\d\d)(?:\.pdf|_|$)|_(20\d\d)_(\d{1,3})(?:\.pdf|_|$)")


def expediente_avaf(texto: str, fichero: str = "") -> str | None:
    """Número de expediente de la AVAF normalizado (``2021/G01_02/222`` o ``2022/356``)."""
    m = _AVAF_RE.search(texto)
    if m:
        return f"{m.group(1)}/{m.group(2)}/{int(m.group(3))}"
    m = _AVAF_CORTO_RE.search(texto)
    if m:
        return f"{m.group(1)}/{int(m.group(2))}"
    m = _AVAF_FICHERO_RE.search(fichero)
    if m:
        num, anio = (m.group(1), m.group(2)) if m.group(1) else (m.group(4), m.group(3))
        return f"{anio}/{int(num)}"
    return None


def _numero_avaf(exp: str | None) -> str | None:
    """Año y número, sin la serie (para deduplicar ``2021/G01_02/222`` con ``2021/222``)."""
    if not exp:
        return None
    partes = exp.split("/")
    return f"{partes[0]}/{partes[-1]}"


# Códigos de expediente de contratación: tras "expediente (de contratación) (nº)" o
# "contrato ... (expte. X)". Deben tener cifras y algún separador o letras (no un año suelto).
_EXP_CONTRATO_RE = re.compile(
    r"(?:expedientes?|expedients?|exptes?\.?|exp\.)\s*(?:de\s+contrataci[oó]n\s*|"
    r"administrativo\s*|de\s+contrato\s*)?(?:n[úu]m(?:ero)?\.?\s*|n\.?\s*[º°o]\.?\s*|"
    r"n[º°o]\.?\s*)?:?\s*([A-Z0-9][A-Z0-9./_\-]*\d[A-Z0-9./_\-]*)",
    re.I,
)


def _codigo_valido(c: str) -> bool:
    c = c.strip(".-/_")
    if len(c) < 4 or re.fullmatch(r"(?:19|20)\d\d", c):
        return False
    if _AVAF_RE.search(c) or re.search(r"G\d\d_\d\d", c, re.I):
        return False
    if re.fullmatch(r"\d{1,3}", c):
        return False
    # Número de registro de la AVAF ("Expediente: 1466337E: 2022/356")
    if re.match(r"\d{6,8}[A-Z](?:$|_)", c):
        return False
    # "2089/2021" es plausible; "1/2022" también (expediente municipal). Un número suelto
    # largo (registro de entrada) no.
    return bool(re.search(r"[/\-_.]", c) or re.search(r"[A-Z]", c, re.I))


def expedientes_contratacion(texto: str) -> list[str]:
    """Códigos de expediente de contratación citados cerca de una mención a contratos."""
    plano = _plano(texto)
    out: list[str] = []
    for m in _EXP_CONTRATO_RE.finditer(plano):
        c = m.group(1).strip(".-/_,")
        if not _codigo_valido(c):
            continue
        contexto = plano[max(0, m.start() - 200) : m.end() + 120]
        if not re.search(r"contrat|licitaci|adjudic|suministro|obras?\b|servicios?\b", contexto,
                         re.I):  # fmt: skip
            continue
        if re.search(r"sancionador|selectiv|personal|urban[ií]stic|infracci[oó]n|disciplina",
                     plano[max(0, m.start() - 60) : m.start()], re.I):  # fmt: skip
            continue
        if c not in out:
            out.append(c)
    return out


# NIF de sociedades y entidades privadas (las letras P, Q y S son de administraciones y
# organismos públicos: no pueden ser el adjudicatario que se busca; K, L, M, X, Y, Z y los
# DNI son de personas físicas y nunca se guardan).
_NIF_JURIDICA_RE = re.compile(r"\b([ABCDEFGHJNRUVW])[-\s]?(\d{7})[-\s]?([0-9A-J])\b")
NIF_AVAF = "Q4601431B"  # la propia Agencia (pie de las resoluciones)


def nifs_juridicos(texto: str) -> list[str]:
    """NIF de personas jurídicas privadas (nunca DNI/NIE de personas físicas)."""
    out: list[str] = []
    for m in _NIF_JURIDICA_RE.finditer(texto):
        nif = "".join(m.groups()).upper()
        if nif not in out and nif != NIF_AVAF:
            out.append(nif)
    return out


# ---------------------------------------------------------------------------
# Órgano
# ---------------------------------------------------------------------------

_ORGANO_TITULO_RE = re.compile(
    r"(?:Resoluci[oó]n de conclusi[oó]n de actuaciones|Resoluci[oó]n final|Ficha de "
    r"investigaci[oó]n finalizada)\s*[.:]\s*(.+)$",
    re.I,
)
_DENUNCIADO_RE = re.compile(r"Denunciad[oa]s?:\s*(.+)")
_ENTIDAD_RE = re.compile(
    r"^((?:Excm[oa]\.?\s+)?(?:Ayuntamiento|Ajuntament|Diputaci[oó]n|Diputaci[oó]|Conseller[ií]a|"
    r"Consorci[oa]?|Generalitat|Universi(?:dad|tat)|Instituto|Institut|Fundaci[oó]n?|"
    r"Entidad|Empresa|Sociedad|Agencia|Ag[eè]ncia|Mancomunidad|Mancomunitat|Hospital|"
    r"Departamento|Direcci[oó]n|Servicio|Divalterra|Labora|GVA|Turisme|Ens|Ente|Puerto|Port|"
    r"Autoridad|Feria|Fira|Palau|Radio|Metro|Ferrocarrils|FGV|IVACE|IVAM|IVIA|IVASPE|EMT|EMSHI|"
    r"SAMC|Valencia Activa|UPV|Presidencia|Vicepresidencia|Televisi[oó]n|C[aá]mara|Organismo|"
    r"OAM|Patronato|Palau)[^.]*)",
    re.I,
)


def organo_de(titulo: str, texto: str = "") -> str | None:
    """Entidad investigada: del título del listado o de la línea «Denunciado:»."""
    candidatos = []
    m = _ORGANO_TITULO_RE.search(titulo)
    if m:
        candidatos.append(m.group(1))
    candidatos.append(titulo)
    m = _DENUNCIADO_RE.search(texto[:3000])
    if m:
        candidatos.insert(0, m.group(1))
    for c in candidatos:
        c = _plano(c).strip(" .")
        e = _ENTIDAD_RE.match(c)
        if e:
            org = e.group(1).strip(" .,")
            # "Ayuntamiento." a secas (fichas anonimizadas) no identifica nada
            if len(org.split()) >= 2 and not re.fullmatch(r"(?i)ayuntamiento|entidad local", org):
                return org
    return None


# ---------------------------------------------------------------------------
# Extracción
# ---------------------------------------------------------------------------


@dataclass
class Caso:
    fuente: str
    url: str
    fecha: str | None
    expediente_avaf: str | None
    organo: str | None
    titulo: str
    cabecera: str  # título + descripción de los hechos
    conclusiones: str  # investigación/resultado o parte dispositiva


def _seccion(texto: str, inicio: str, fin: str | None = None, maximo: int = 6000) -> str:
    m = re.search(inicio, texto, re.I | re.M)
    if not m:
        return ""
    resto = texto[m.end() :]
    if fin:
        f = re.search(fin, resto, re.I | re.M)
        if f:
            resto = resto[: f.start()]
    return resto[:maximo]


def extraer_resolucion(texto: str, doc: Documento) -> Caso | None:
    """Caso de una resolución final (2022-2023) o de una ficha de investigación (2024-)."""
    t = limpiar(texto)
    if len(t.split()) < 40:  # escaneada, sin capa de texto
        return None
    if re.search(r"^\s*Descripci[oó]n:", t, re.M):  # ficha (como las de la memoria)
        cab = _seccion(t, r"^\s*Descripci[oó]n:", r"^\s*(?:Investigaci[oó]n|Resultado):", 2500)
        concl = _seccion(t, r"^\s*Investigaci[oó]n:", r"^\s*Fase de seguimiento", 8000)
        concl = concl or _seccion(t, r"^\s*Resultado:", r"^\s*Fase de seguimiento", 4000)
        encabezado = t[: t.find("Descripci")] if "Descripci" in t else ""
    else:
        cab = (
            _seccion(t, r"^\s*(?:Denuncia|Referencia):", r"^\s*(?:RESOLUCI|Visto)", 800)
            + "\n"
            + _seccion(t, r"ANTECEDENTES DE HECHO", r"^\s*(?:SEGUNDO|2\))", 2500)
        )
        concl = _seccion(t, r"^\s*(?:CONCLUSIONES|FUNDAMENTOS DE DERECHO)", None, 12000)
        concl = concl or t[-8000:]
        encabezado = t[:1500]
    titulo = doc.titulo
    if re.match(r"(?i)ficha de investigaci", titulo):
        titulo = re.sub(r"(?i)^ficha de investigaci[oó]n finalizada:\s*", "", titulo)
    return Caso(
        fuente="antifraucv_resolucion",
        url=doc.url,
        fecha=doc.fecha,
        expediente_avaf=expediente_avaf(t[:4000], doc.fichero),
        organo=organo_de(doc.titulo, encabezado + "\n" + t[:3000]),
        titulo=_plano(titulo),
        cabecera=_plano(titulo + ". " + encabezado[-600:] + " " + cab),
        conclusiones=_plano(concl),
    )


_CABECERA_MEMORIA_RE = re.compile(r"^\s*\d+(?:\.\d+){2,4}\.?\s+(?!.*\.{5})(.+)$")
_EXPEDIENTE_MEMORIA_RE = re.compile(r"^\s*Expediente:\s*(.+)$")


def extraer_memoria(texto: str, doc: Documento) -> list[Caso]:
    """Fichas «N.N.N Denominación: Entidad. Asunto / Expediente: / Descripción: / ...
    Resultado:» de las investigaciones finalizadas que resume cada memoria anual."""
    ls = [ln for ln in texto.replace("\f", "\n").splitlines() if not _PIE_RE.match(ln)]
    inicios: list[tuple[int, str, str]] = []  # (línea de cabecera, título, expediente)
    for i, ln in enumerate(ls):
        m = _EXPEDIENTE_MEMORIA_RE.match(ln)
        if not m:
            continue
        # La cabecera numerada está justo encima (puede ocupar 2-3 líneas)
        for j in range(i - 1, max(-1, i - 5), -1):
            c = _CABECERA_MEMORIA_RE.match(ls[j])
            if c:
                titulo = _plano(" ".join([c.group(1)] + [x.strip() for x in ls[j + 1 : i]]))
                titulo = re.sub(r"(?i)^denominaci[oó]n:\s*", "", titulo)
                inicios.append((j, titulo, m.group(1)))
                break
            if not ls[j].strip():
                break
    casos: list[Caso] = []
    for k, (j, titulo, exp) in enumerate(inicios):
        fin = inicios[k + 1][0] if k + 1 < len(inicios) else min(len(ls), j + 400)
        bloque = "\n".join(re.sub(r"[ \t]+", " ", x).strip() for x in ls[j:fin])
        cab = _seccion(bloque, r"^\s*Descripci[oó]n:", r"^\s*(?:Se ha verificado|Investigaci"
                       r"[oó]n|Resultado|En la fase)", 2500)  # fmt: skip
        concl = _seccion(bloque, r"^\s*(?:Se ha verificado|Investigaci[oó]n:|En la fase)",
                         r"^\s*Fase de seguimiento", 8000)  # fmt: skip
        res = _seccion(bloque, r"^\s*Resultado:", r"^\s*Fase de seguimiento", 4000)
        casos.append(
            Caso(
                fuente="antifraucv_memoria",
                url=doc.url,
                fecha=doc.fecha,
                expediente_avaf=expediente_avaf("Expediente: " + exp),
                organo=organo_de(titulo),
                titulo=titulo,
                cabecera=_plano(titulo + ". " + cab),
                conclusiones=_plano(concl + "\nResultado: " + res),
            )
        )
    return casos


def _resultado_de(caso: Caso) -> str:
    c = caso.conclusiones
    m = re.search(r"Resultado:(.*)$|RESUELV[OE](.*)$", c, re.I | re.S)
    parte = (m.group(1) or m.group(2)) if m else c[-3000:]
    return resultado(parte)


def etiqueta(caso: Caso) -> dict | None:
    """Registro de la semilla (``None`` si el caso no es de contratación)."""
    if not es_contratacion(caso.cabecera, caso.titulo):
        return None
    res = _resultado_de(caso)
    cats = categorias(caso.conclusiones) if res != "archivo" else []
    exps = expedientes_contratacion(caso.cabecera + " " + caso.conclusiones)
    nifs = nifs_juridicos(caso.cabecera + " " + caso.conclusiones)
    return {
        "fuente": caso.fuente,
        "url": caso.url,
        "fecha": caso.fecha,
        "expediente_avaf": caso.expediente_avaf,
        "organo": caso.organo,
        "expediente": exps[0] if exps else None,
        "expedientes": exps,
        "adjudicatario_nif": nifs[0] if nifs else None,
        "resultado": res,
        "con_irregularidad": res != "archivo",
        "categoria": cats[0] if cats else None,
        "categorias": cats,
        "titulo": anonimizar(caso.titulo)[:300],
        "resumen": anonimizar(caso.cabecera)[:600],
    }


def procesar(docs: list[Documento]) -> list[dict]:
    casos: list[Caso] = []
    for d in docs:
        pdf = OUT_DIR / d.fichero
        if not pdf.exists():
            print(f"  falta {pdf.name}", file=sys.stderr)
            continue
        try:
            texto = texto_pdf(pdf)
        except Exception as e:  # noqa: BLE001 - un PDF problemático no para el resto
            print(f"  error en {pdf.name}: {e}", file=sys.stderr)
            continue
        if d.tipo == "memoria":
            casos += extraer_memoria(texto, d)
        else:
            c = extraer_resolucion(texto, d)
            if c:
                casos.append(c)
    return deduplicar([e for c in casos if (e := etiqueta(c))])


def deduplicar(etiquetas: list[dict]) -> list[dict]:
    """Un registro por expediente AVAF; la resolución prevalece sobre la ficha de memoria y
    se le añaden los expedientes de contratación que solo cite la ficha."""
    orden = {"antifraucv_resolucion": 0, "antifraucv_memoria": 1}
    out: dict[str, dict] = {}
    for e in sorted(etiquetas, key=lambda x: orden.get(x["fuente"], 9)):
        clave = _numero_avaf(e["expediente_avaf"]) or e["url"] + "#" + e["titulo"]
        if clave not in out:
            out[clave] = e
            continue
        prev = out[clave]
        for c in e["expedientes"]:
            if c not in prev["expedientes"]:
                prev["expedientes"].append(c)
        prev["expediente"] = prev["expediente"] or (prev["expedientes"] or [None])[0]
        prev["organo"] = prev["organo"] or e["organo"]
        if not prev["categorias"] and e["categorias"]:
            prev["categorias"], prev["categoria"] = e["categorias"], e["categoria"]
    return sorted(out.values(), key=lambda x: (x["fecha"] or "", x["expediente_avaf"] or ""))


def guardar(filas: list[dict]) -> None:
    for path in (ETIQUETAS_PATH, SEMILLA_PATH):
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("w", encoding="utf-8") as f:
            for r in filas:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")


def resumen(docs: list[Documento], filas: list[dict]) -> None:
    from collections import Counter

    print(f"documentos: {len(docs)}; casos de contratación: {len(filas)}")
    print(f"  con órgano identificado: {sum(bool(r['organo']) for r in filas)}; "
          f"con expediente de contratación: {sum(bool(r['expediente']) for r in filas)}")  # fmt: skip
    print("  resultado:", dict(Counter(r["resultado"] for r in filas)))
    for c, n in Counter(c for r in filas for c in r["categorias"]).most_common():
        print(f"  {c:28s} {n}")


def main(argv: list[str] | None = None) -> None:
    import argparse

    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument(
        "--sin-descarga", action="store_true", help="usa documentos.jsonl y los PDF descargados"
    )
    a = ap.parse_args(argv)
    if a.sin_descarga:
        docs = cargar_documentos()
    else:
        docs = descubrir()
        print(f"{len(docs)} documentos (resoluciones >= {ANIO_MIN}, memorias >= {MEMORIA_MIN})")
        descargar(docs)
    filas = procesar(docs)
    guardar(filas)
    resumen(docs, filas)
    print(f"-> {SEMILLA_PATH}")


if __name__ == "__main__":
    main(sys.argv[1:])
