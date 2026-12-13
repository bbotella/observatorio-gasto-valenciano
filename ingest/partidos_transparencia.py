"""Webs de transparencia de los partidos con presencia en la Comunitat Valenciana.

Descarga las cuentas anuales, los informes de fiscalización y las relaciones de deuda que los
partidos publican en su web (art. 14.8 de la LO 8/2007) y extrae:

- ``data/semillas/partidos/cuentas_anuales.parquet``: formato largo con una fila por partido,
  ejercicio, entidad y concepto. ``tipo`` distingue las partidas del balance y de la cuenta de
  resultados (``partida``) de la deuda con cada entidad financiera (``deuda_entidad``).
- ``data/semillas/partidos/donaciones_pj.parquet``: donaciones de **personas jurídicas**
  (solo pueden recibirlas las fundaciones vinculadas).
- ``data/raw/partidos/donaciones_pf.parquet``: donaciones de más de 25.000 € de **personas
  físicas**. Son datos personales: se quedan en ``data/raw`` (fuera de git) y no se publican.
- ``data/semillas/partidos/registro_partidos.parquet``: formaciones con ámbito estatal o
  valenciano, siglas y NIF documentado (ver ``registro_partidos``).
- ``data/raw/partidos/documentos.parquet``: inventario de los documentos descargados.

Fuentes y bloqueos (robots.txt, Cloudflare, Incapsula…) en
``docs/fuentes/partidos_transparencia.md``. Solo se usan dominios cuyo robots.txt lo permite;
los PDF se extraen con ``pdftotext -layout`` (poppler).

Uso:  uv run python -m ingest.partidos_transparencia [--sin-descarga]
"""

from __future__ import annotations

import argparse
import re
import subprocess
import time
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import quote, unquote, urljoin, urlparse

import polars as pl
from lxml import html as lhtml

from ingest.http import RAW_DIR, ROOT, download, get

OUT_RAW = RAW_DIR / "partidos"
OUT_SEMILLAS = ROOT / "data" / "semillas" / "partidos"
PAUSA = 1.2  # segundos entre peticiones
EJERCICIO_MIN = 2017

# --------------------------------------------------------------------------------------------
# Descubrimiento de documentos
# --------------------------------------------------------------------------------------------


@dataclass
class Documento:
    partido: str  # clave corta: PP, COMPROMIS, CS, EUPV
    entidad: str  # quién rinde las cuentas (partido, federación, fundación…)
    ambito: str  # estatal | autonomico_cv
    ejercicio: int | None
    tipo: str  # cuentas | balance | resultados | memoria | deuda | ingresos | informe_tcu …
    url: str
    titulo: str = ""

    @property
    def fichero(self) -> Path:
        nombre = unquote(Path(urlparse(self.url).path).name).replace(" ", "_")
        return OUT_RAW / self.partido.lower() / nombre


_ultima_peticion = 0.0


def _pausa() -> None:
    global _ultima_peticion
    espera = PAUSA - (time.monotonic() - _ultima_peticion)
    if espera > 0:
        time.sleep(espera)
    _ultima_peticion = time.monotonic()


def html_arbol(contenido: bytes) -> lhtml.HtmlElement:
    return lhtml.fromstring(contenido.decode("utf-8", errors="replace"))


def _pagina(url: str) -> lhtml.HtmlElement:
    _pausa()
    return html_arbol(get(url, cache=False))


def _texto(el) -> str:
    return re.sub(r"\s+", " ", el.text_content()).strip()


def _anyo(s: str) -> int | None:
    m = re.findall(r"(?<!\d)(20[0-3]\d)(?!\d)", s)
    return int(m[-1]) if m else None


def tipo_por_nombre(nombre: str) -> str:
    """Clasifica un documento por su nombre de fichero o texto del enlace."""
    n = _norm(unquote(nombre))
    if re.search(r"informe.?c\.?i\.?|control.?(intern|econom)|auditoria.?interna", n):
        return "control_interno"
    if re.search(r"tcu|tribunal|fiscaliz|sindicatura|^i1\d{3}|informe.?tc|informe.?def|examen", n):
        return "informe_fiscalizacion"
    if re.search(r"deute|deuda|evolucion", n):
        return "deuda"
    if re.search(r"memori", n):
        return "memoria"
    if re.search(r"balan|bal.?sit", n):
        return "balance"
    if re.search(r"resulta|perdu|perdid|p.?i.?g|pyg|cta.?rdos|compte.?resultats", n):
        return "resultados"
    if re.search(r"ingres|fons|financ|subvenc", n):
        return "ingresos"
    if re.search(r"presupuesto", n):
        return "presupuesto"
    if re.search(r"elecc|eleccions|municipal|generales|europea|gasto", n):
        return "electoral"
    if re.search(r"cuenta|comptes", n):
        return "cuentas"
    return "otro"


def descubrir_pp() -> list[Documento]:
    """pp.es: robots.txt sin restricciones (``Disallow:`` vacío)."""
    docs: list[Documento] = []
    paginas = [
        "https://www.pp.es/transparencia/cuentas-y-presupuestos/",
        "https://www.pp.es/fuentes-de-financiacion/",
        "https://www.pp.es/evolucion-de-la-deuda/",
    ]
    vistos: set[str] = set()
    for p in paginas:
        arbol = _pagina(p)
        for a in arbol.xpath("//a[@href]"):
            url = urljoin(p, a.get("href"))
            if not url.lower().endswith(".pdf") or "/storage/" not in url or url in vistos:
                continue
            vistos.add(url)
            nombre = Path(urlparse(url).path).name
            tipo = tipo_por_nombre(nombre)
            if re.search(r"cuentas", nombre, re.I) and tipo in ("cuentas", "otro"):
                tipo = "cuentas"
            if re.search(r"territorio", nombre, re.I):
                tipo = "gasto_territorio"
            if re.search(r"inmueble", nombre, re.I):
                tipo = "inmuebles"
            docs.append(
                Documento("PP", "Partido Popular", "estatal", _anyo(nombre), tipo, url,
                          _texto(a) or nombre)
            )  # fmt: skip
    return docs


_ENTIDADES_COMPROMIS = {
    "coalicio compromis": ("Coalició Compromís", "partido"),
    "bloc nacionalista valencia": ("Bloc Nacionalista Valencià (Més Compromís)", "partido"),
    "iniciativa del poble valencia": ("Iniciativa del Poble Valencià", "partido"),
    "verds-equo": ("Verds-Equo del País Valencià", "partido"),
    "grup parlamentari corts valencianes": ("Grup Parlamentari Compromís (Corts)", "grupo"),
}


def descubrir_compromis() -> list[Documento]:
    """compromis.net/transparencia/comptes: robots.txt solo excluye ``/wp-admin/``.

    La página encadena: año (texto ``2025``) → entidad (``Coalició Compromís``) → enlaces.
    """
    url = "https://compromis.net/transparencia/comptes/"
    arbol = _pagina(url)
    contenido = arbol.xpath("//main")[0]
    anyo, entidad = None, "Coalició Compromís"
    docs: list[Documento] = []
    for el in contenido.iter():
        if not isinstance(el.tag, str):
            continue
        txt = (el.text or "").strip()
        if el.tag != "a" and re.fullmatch(r"20\d\d", txt):
            anyo, entidad = int(txt), "Coalició Compromís"
            continue
        if el.tag != "a" and _norm(txt) in _ENTIDADES_COMPROMIS:
            entidad = _ENTIDADES_COMPROMIS[_norm(txt)][0]
            continue
        if el.tag == "a" and (el.get("href") or "").lower().endswith(".pdf"):
            href = urljoin(url, el.get("href"))
            titulo = _texto(el)
            tipo = tipo_por_nombre(titulo + " " + Path(urlparse(href).path).name)
            if titulo.lower().startswith("balanç de situació i compte"):
                tipo = "cuentas"
            if "comptes-" in href and tipo == "otro":
                tipo = "cuentas"
            if anyo is None:
                continue
            docs.append(Documento("COMPROMIS", entidad, "autonomico_cv", anyo, tipo, href, titulo))
    return docs


def descubrir_cs() -> list[Documento]:
    """ciudadanos-cs.org: no publica robots.txt (la ruta redirige a la portada)."""
    url = "https://www.ciudadanos-cs.org/transparencia"
    arbol = _pagina(url)
    docs: list[Documento] = []
    vistos: set[str] = set()
    for a in arbol.xpath("//a[@href]"):
        href = a.get("href")
        if "/page-transparencia/" not in href or ".pdf" not in href:
            continue
        href = urljoin(url, href.split("?")[0])
        if href in vistos:
            continue
        vistos.add(href)
        nombre = Path(urlparse(href).path).name
        entidad, ambito = "Ciudadanos-Partido de la Ciudadanía", "estatal"
        if "entidades_vinculadas" in nombre:
            entidad = (
                "Fundación Tribuna Cívica" if "tribuna" in nombre
                else "Cataluña Constitucional" if "cataluna" in nombre
                else "Movimiento Ciudadano"
            )  # fmt: skip
        tipo = tipo_por_nombre(nombre)
        if nombre.startswith("cuentas_") or "entidades_vinculadas" in nombre:
            tipo = "cuentas"
        if "elecciones-a-las-cortes-valencianas" in nombre or "cortes-valencianas" in nombre:
            ambito = "autonomico_cv"
        if "corts" in nombre:
            ambito = "autonomico_cv"
        docs.append(Documento("CS", entidad, ambito, _anyo(nombre), tipo, href, nombre))
    return docs


def descubrir_eupv() -> list[Documento]:
    """eupv.org: robots.txt sin restricciones (``Disallow:`` vacío)."""
    url = "https://eupv.org/portal-de-transparencia/comptes/"
    arbol = _pagina(url)
    docs: list[Documento] = []
    vistos: set[str] = set()
    for a in arbol.xpath("//a[@href]"):
        href = urljoin(url, a.get("href"))
        if not href.lower().endswith(".pdf") or href in vistos:
            continue
        vistos.add(href)
        nombre = unquote(Path(urlparse(href).path).name)
        entidad = "Esquerra Unida del País Valencià"
        if re.search(r"fundaci", nombre, re.I):
            entidad = "Fundació d'Estudis i Iniciatives Sociolaborals (IEP)"
        elif re.search(r"consolidada-IU", nombre):
            entidad = "Izquierda Unida (consolidado)"
        docs.append(
            Documento("EUPV", entidad, "autonomico_cv", _anyo(nombre), tipo_por_nombre(nombre),
                      href, nombre)
        )  # fmt: skip
    return docs


DESCUBRIDORES = {
    "PP": descubrir_pp,
    "COMPROMIS": descubrir_compromis,
    "CS": descubrir_cs,
    "EUPV": descubrir_eupv,
}

# Tipos que se descargan (los presupuestos, informes electorales sueltos y otros no).
TIPOS_DESCARGA = {
    "cuentas", "balance", "resultados", "memoria", "deuda", "ingresos", "informe_fiscalizacion",
    "control_interno", "gasto_territorio",
}  # fmt: skip


# De los informes de fiscalización solo interesan los de cuentas anuales, fundaciones y
# elecciones con efecto en la CV (locales, generales, europeas y Corts).
_FISCALIZACION_UTIL = re.compile(
    r"partidos|fundacion|ejercicio|cuentas-anuales|locales|corts|valencian|TCU|I1\d{3}|"
    r"FISCALIZACION|Fiscaliz|generales|europe",
    re.I,
)
_FISCALIZACION_AJENA = re.compile(
    r"andalucia|catalu|madrid|murcia|extremadura|rioja|mancha|cantabria|baleares|canarias|"
    r"asturias|aragon|castilla",
    re.I,
)


def _descargar_variantes(url: str, dest: Path) -> bool:
    """Algunas webs enlazan nombres con acentos descompuestos (NFD) y sirven el fichero en NFC."""
    variantes = [url]
    nfc = unicodedata.normalize("NFC", unquote(url))
    if nfc != unquote(url):
        variantes.append(quote(nfc, safe=":/%"))
    for i, v in enumerate(variantes):
        if i:
            _pausa()
        try:
            download(v.replace(" ", "%20"), dest)
            return True
        except Exception as e:  # noqa: BLE001 — se anota y se sigue con el resto
            ultimo = e
    print(f"  ! {url}: {ultimo}")
    return False


def descargar(docs: list[Documento]) -> list[Documento]:
    hechos = []
    for d in docs:
        if d.ejercicio is None or d.ejercicio < EJERCICIO_MIN:
            continue
        if d.tipo == "informe_fiscalizacion" and (
            not _FISCALIZACION_UTIL.search(d.url) or _FISCALIZACION_AJENA.search(d.url)
        ):
            continue
        if d.tipo not in TIPOS_DESCARGA:
            continue
        if not d.fichero.exists():
            _pausa()
            if not _descargar_variantes(d.url, d.fichero):
                continue
        hechos.append(d)
    return hechos


# --------------------------------------------------------------------------------------------
# Utilidades de texto
# --------------------------------------------------------------------------------------------


def _norm(s: str) -> str:
    s = unicodedata.normalize("NFKD", s)
    s = "".join(c for c in s if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", s.lower()).strip()


def pdf_texto(path: Path) -> str:
    r = subprocess.run(["pdftotext", "-layout", str(path), "-"], capture_output=True, check=False)
    return r.stdout.decode("utf-8", errors="replace")


# Importe en formato español: 1.234.567,89 (signo opcional, a veces separado: "-   12,00").
# Se excluyen tipos de interés ("Euribor+1,25", "3,25%").
_IMPORTE = re.compile(r"(?<![\w.,+])(\(?-?\s{0,20}\d{1,3}(?:\.\d{3})*,\d{2}\)?)(?![\d%])")


def importe(s: str) -> float:
    """``"-  1.234,56"`` -> -1234.56; ``"(12,00)"`` -> -12.0."""
    neg = "-" in s or s.strip().startswith("(")
    v = float(re.sub(r"[^\d,]", "", s).replace(",", "."))
    return -v if neg else v


def importes(linea: str) -> list[float]:
    return [importe(m) for m in _IMPORTE.findall(linea)]


def _etiqueta(linea: str) -> str:
    """Texto de la partida sin importes, notas (``T.4-A.I``) ni numeración (``a.1)``, ``VI.``)."""
    t = _IMPORTE.sub(" ", linea)
    t = re.sub(r"\bT\.[\w.\-]+", " ", t)
    t = re.sub(r"[€]|\s-\s*$", " ", t)
    t = _norm(t)
    for _ in range(3):
        t = re.sub(
            r"^(?:[a-z]-?\d?\)|[a-z]{1,2}\.\d\)|[a-z]\d\)|\d{1,4}\s*[.)]|[ivx]{1,4}(?:[.)]|\s)|"
            r"[a-z]\.|\d{1,4}(?=\s)|t\d+\b)\s*",
            "",
            t,
        )
    return re.sub(r"\s*[-.]\s*$", "", t).strip()


# --------------------------------------------------------------------------------------------
# Balance y cuenta de resultados (Plan de contabilidad adaptado a las formaciones políticas)
# --------------------------------------------------------------------------------------------

# (concepto, sección, patrón sobre la etiqueta normalizada). Se toma la primera aparición con
# importe a partir del inicio de cada estado; el primer importe de la línea es el del ejercicio.
PARTIDAS_BALANCE = [
    ("activo_total", r"^total,? activo"),
    ("tesoreria", r"^(tesoreria|efectivo y otros activos liquidos)"),
    ("patrimonio_neto", r"^patrimonio neto$"),
    ("pasivo_no_corriente", r"^pasivo no corriente"),
    ("pasivo_corriente", r"^pasivo corriente"),
    ("excedente_ejercicio", r"^(excedente del ejercicio|resultado del ejercicio)$"),
]
PARTIDAS_RESULTADOS = [
    ("ingresos_publicos", r"^ingresos de origen publico"),
    ("subv_funcionamiento", r"^subvenciones anuales para gastos de funcionamiento"),
    ("aportaciones_grupos_institucionales", r"^aportaciones de grupos institucionales"),
    ("subv_seguridad", r"^imputacion de subvenciones para gastos? de seguridad"),
    ("ingresos_privados", r"^ingresos de origen privado"),
    ("cuotas_afiliados", r"^cuotas de afiliados"),
    ("aportaciones_cargos", r"^aportaciones de (afiliados y )?cargos publicos"),
    ("donaciones_legados", r"^donaciones y legados$"),
    ("otros_ingresos_ordinarios", r"^otros ingresos de la actividad ordinaria"),
    ("total_ingresos_ordinarios", r"^total ingresos de la gestion ordinaria"),
    ("ingresos_actividad_propia", r"^ingresos de la actividad propia"),
    ("gastos_personal", r"^gastos de personal"),
    ("servicios_exteriores", r"^servicios exteriores$"),
    ("total_gastos_ordinarios", r"^total (de )?gastos de la gestion ordinaria"),
    ("ingresos_electorales_publicos", r"^ingresos electorales de origen publico"),
    ("ingresos_electorales_privados", r"^ingresos electorales de origen privado"),
    ("gastos_electorales", r"^gastos de las operaciones de la actividad electoral"),
    ("gastos_financieros", r"^gastos financieros$"),
    ("resultado_ejercicio", r"^resultado (\(ahorro o desahorro\) )?del ejercicio"),
]
# Los gastos se guardan en positivo (cada formato usa un signo distinto).
GASTOS = {
    "gastos_personal", "servicios_exteriores", "total_gastos_ordinarios", "gastos_electorales",
    "gastos_financieros",
}  # fmt: skip
_DEUDA_BALANCE = re.compile(
    r"^deudas? (a (corto|largo) plazo )?con (entidades de credito|partes vinculadas)"
)


def _lineas_con_etiqueta(texto: str) -> list[tuple[str, list[float]]]:
    """(etiqueta, importes) por línea con importe. Si la etiqueta se partió en varias líneas
    (el importe queda solo, entre dos trozos de texto), se unen los trozos vecinos."""
    lineas = texto.splitlines()
    salida = []
    for i, ln in enumerate(lineas):
        imps = importes(ln)
        if not imps:
            continue
        et = _etiqueta(ln)
        if len(re.sub(r"[^a-z]", "", et)) < 3:
            prev = lineas[i - 1] if i > 0 and not importes(lineas[i - 1]) else ""
            sig = lineas[i + 1] if i + 1 < len(lineas) and not importes(lineas[i + 1]) else ""
            et = _etiqueta(prev + " " + sig)
        salida.append((et, imps))
    return salida


def extraer_partidas(texto: str) -> dict[str, float]:
    """Partidas principales del balance y de la cuenta de resultados de un texto ``-layout``."""
    filas = _lineas_con_etiqueta(texto)
    res: dict[str, float] = {}

    def inicio(patron: str) -> int | None:
        return next((i for i, (et, _) in enumerate(filas) if re.search(patron, et)), None)

    ib = inicio(r"^activo no corriente")
    if ib is not None:
        tramo = None
        for et, imps in filas[ib:]:
            if re.search(r"^pasivo no corriente", et):
                tramo = "lp"
            elif re.search(r"^pasivo corriente", et):
                tramo = "cp"
            for clave, patron in PARTIDAS_BALANCE:
                if clave not in res and re.search(patron, et):
                    res[clave] = imps[0]
            m = _DEUDA_BALANCE.search(et)
            if m:
                plazo = {"corto": "cp", "largo": "lp"}.get(m.group(2) or "", tramo or "cp")
                tipo = "entidades_credito" if "credito" in m.group(3) else "partes_vinculadas"
                clave = f"deuda_{tipo}_{plazo}"
                res.setdefault(clave, abs(imps[0]))
            if et.startswith("total patrimonio neto y pasivo"):
                # Algunos balances (PP 2017-2018) presentan el pasivo con signo negativo.
                if imps[0] < 0:
                    for clave in ("patrimonio_neto", "pasivo_no_corriente", "pasivo_corriente",
                                  "excedente_ejercicio"):  # fmt: skip
                        if clave in res:
                            res[clave] = -res[clave]
                break
    ir = inicio(r"^ingresos de origen publico|^ingresos de la actividad propia")
    if ir is not None:
        for et, imps in filas[ir:]:
            for clave, patron in PARTIDAS_RESULTADOS:
                if clave not in res and re.search(patron, et):
                    res[clave] = abs(imps[0]) if clave in GASTOS else imps[0]
    if "deuda_entidades_credito_lp" in res or "deuda_entidades_credito_cp" in res:
        res["deuda_entidades_credito"] = res.get("deuda_entidades_credito_lp", 0.0) + res.get(
            "deuda_entidades_credito_cp", 0.0
        )
    return res


# --------------------------------------------------------------------------------------------
# Deuda por entidad financiera
# --------------------------------------------------------------------------------------------

# Anexos I y II de las cuentas del PP: "sede  cuenta  ENTIDAD  TIPO  [interés vto]  saldo  …".
_PP_DEUDA = re.compile(
    r"^\s*(?P<sede>[0-9]{1,3}[0-9A-Z]?)\s+(?P<cuenta>(?:17|52|58)\d{2}[0-9A-Z]{7,}(?:-\d+)?)\s+"
    r"(?P<resto>\S.*)$"
)
_PP_TIPOS = re.compile(
    r"\s(HIPOTECARIO|PR[EÉ]STAMO|P[OÓ]LIZA DE CR[EÉ]DITO|ELECC?\.?(?:IONES)?\b.*)$", re.I
)


# Códigos de sede del PP: el primero y segundo dígito identifican la comunidad autónoma.
PP_TERRITORIOS = {
    "10": "Andalucía", "11": "Aragón", "12": "Canarias", "13": "Castilla y León",
    "15": "Castilla-La Mancha", "16": "Cataluña", "17": "Extremadura", "18": "Galicia",
    "19": "Comunitat Valenciana", "20": "País Vasco", "21": "Illes Balears", "22": "Asturias",
    "23": "Cantabria", "24": "Madrid", "25": "Región de Murcia", "26": "La Rioja", "27": "Ceuta",
    "28": "Melilla", "29": "Navarra",
}  # fmt: skip


def pp_territorio(sede: str) -> str:
    sede = sede.lstrip("0") or "1"
    if len(sede) < 3:
        return "Sede central"
    return PP_TERRITORIOS.get(sede[:2], "Desconocido")


def ambito_territorio(territorio: str | None, defecto: str) -> str:
    if territorio is None:
        return defecto
    if territorio == "Comunitat Valenciana":
        return "autonomico_cv"
    if territorio in ("Sede central", "Nacional"):
        return "estatal"
    return "otra_ccaa"


def deudas_pp(texto: str) -> list[dict]:
    filas = []
    for ln in texto.splitlines():
        m = _PP_DEUDA.match(ln)
        if not m:
            continue
        resto = m["resto"]
        montos = list(_IMPORTE.finditer(resto))
        if not montos:
            continue
        partes = [x for x in re.split(r"\s{2,}", resto[: montos[0].start()].strip()) if x]
        interes = next((x for x in partes[1:] if re.search(r"%|euribor|mibor", x, re.I)), None)
        partes = [x for x in partes if x != interes and not re.fullmatch(r"[\d/]+", x)]
        entidad, tipo = partes[0], " ".join(partes[1:])
        if not tipo:
            t = _PP_TIPOS.search(" " + entidad)
            if t:
                tipo = t.group(1)
                entidad = (" " + entidad)[: t.start()].strip()
        if interes is None and len(montos) > 1:
            entre = resto[montos[0].end() : montos[1].start()].strip()
            interes = entre or None
        cuenta = m["cuenta"]
        filas.append({
            "sede": m["sede"].lstrip("0") or "1",
            "entidad_financiera": re.sub(r"\s+", " ", entidad).strip(),
            "plazo": "lp" if cuenta.startswith("17") else "cp",
            "tipo_operacion": tipo.strip() or None,
            "electoral": cuenta.startswith("58") or bool(re.match(r"ELEC", tipo, re.I)),
            "importe": importe(montos[0].group(1)),
            "capital_concedido": importe(montos[1].group(1)) if len(montos) > 1 else None,
            "interes": interes,
        })  # fmt: skip
    return filas


_CIFRA_TABLA = re.compile(r"(?<![\w.,])(\d{1,3}(?:\.\d{3})+(?:,\d{2})?|\d{1,3},\d{2}|0)(?![\w.,%])")


def _cifra(s: str) -> float:
    return importe(s) if "," in s else float(s.replace(".", ""))


def deudas_tabla(texto: str) -> list[dict]:
    """«Classes de deute / Clases de deuda» (EUPV): entidad, capital, saldo inicial y final.

    Las filas de entidad no empiezan por numeral romano ni por TOTAL. Si el nombre de la
    entidad ocupa dos líneas («Banco Popular Español, S.A/Banco» + «Santander …»), se unen.
    """
    filas = []
    lineas = texto.splitlines()
    for i, ln in enumerate(lineas):
        cifras = list(_CIFRA_TABLA.finditer(ln))
        if len(cifras) < 2:
            continue
        et = ln[: cifras[0].start()].strip()
        if not re.search(r"[A-Za-z]{3}", et) or re.match(r"^(?:[IVX]+\.|TOTAL|CR[EÉ]DITO)", et):
            continue
        previa = lineas[i - 1].strip() if i > 0 else ""
        if previa.endswith("/Banco") or re.search(r"/\w*$", previa):
            et = previa + " " + et
        valores = [_cifra(c.group(1)) for c in cifras]
        filas.append({
            "entidad_financiera": re.sub(r"\s+", " ", et).strip(),
            "plazo": None,
            "tipo_operacion": "PRÉSTAMO",
            "electoral": False,
            "importe": valores[-1],
            "capital_concedido": valores[0] if len(valores) >= 3 else None,
            "interes": None,
        })  # fmt: skip
    # El mismo documento trae a veces la tabla en valenciano y en castellano.
    unicas = {(f["entidad_financiera"], f["importe"]): f for f in filas}
    return list(unicas.values())


_POLIZA = re.compile(
    r"p[oó]liza de cr[eé]dito de ([\d.]+(?:,\d{2})?)\s*€? en la entidad (?:bancaria|financiera)\s+"
    r"([A-ZÀ-Ý][\w\s]+?)\s+con",
    re.I,
)
_BANCOS = {"caixa popilar": "Caixa Popular"}


def polizas_memoria(texto: str) -> list[dict]:
    """Pólizas citadas en la memoria (Compromís). Es el límite concedido, no el saldo."""
    filas = []
    for m in _POLIZA.finditer(re.sub(r"\s+", " ", texto)):
        ent = re.sub(r"\s+", " ", m.group(2)).strip()
        ent = _BANCOS.get(ent.lower(), ent)
        lim = m.group(1)
        lim_v = importe(lim) if "," in lim else float(lim.replace(".", ""))
        filas.append({
            "entidad_financiera": ent, "plazo": "cp", "tipo_operacion": "PÓLIZA DE CRÉDITO",
            "electoral": False, "importe": None, "capital_concedido": lim_v, "interes": None,
        })  # fmt: skip
    return filas


def _euros(v: str | None) -> float | None:
    if not v or not re.search(r"\d", v):
        return None
    return float(re.sub(r"[^\d,]", "", v).replace(",", ".") or 0)


def _col(fila: dict[str, str], prefijo: str) -> str | None:
    return next((v for k, v in fila.items() if k.startswith(prefijo)), None)


def prestamos_cs(arbol: lhtml.HtmlElement) -> list[dict]:
    """Tabla «Préstamos y créditos» de ciudadanos-cs.org/transparencia (HTML)."""
    filas = []
    anyo, cabecera = None, None
    for li in arbol.xpath("//li[contains(@class,'super-title') or contains(@class,'credito-row')]"):
        clase = li.get("class")
        celdas = [
            re.sub(r"\s+", " ", " ".join(c.itertext())).strip()
            for c in li.xpath(".//div[contains(@class,'title') or contains(@class,'right-column')]")
        ]
        if "super-title" in clase:
            anyo = _anyo(celdas[0]) if celdas else None
            cabecera = None
            continue
        if "credito-row-title" in clase:
            cabecera = [_norm(c) for c in celdas]
            continue
        if not cabecera or anyo is None or len(celdas) != len(cabecera):
            continue
        fila = dict(zip(cabecera, celdas, strict=True))
        concepto = _col(fila, "concepto") or ""
        pendiente = _col(fila, "deuda pendiente")
        situacion = _col(fila, "situacion")
        saldo = _euros(pendiente) if pendiente else (0.0 if situacion == "PAGADO" else None)
        filas.append({
            "ejercicio": anyo,
            "entidad_financiera": _col(fila, "entidad"),
            "plazo": None,
            "tipo_operacion": concepto,
            "electoral": bool(re.search(r"elec|general|europea|municipal|auton", concepto, re.I)),
            "importe": saldo,
            "capital_concedido": _euros(_col(fila, "valor")),
            "interes": _col(fila, "tipo"),
        })  # fmt: skip
    return filas


# --------------------------------------------------------------------------------------------
# Otros anexos del PP con detalle territorial
# --------------------------------------------------------------------------------------------

_PP_ANEXO_INGRESOS = re.compile(
    r"(?P<cuenta>\b7(?:001|020|021|210)\d{4}[0-9A-Z]\d{4})(?:-\d)?\s+(?P<desc>\S.*?)\s{2,}"
    r"(?P<importe>\d{1,3}(?:\.\d{3})*(?:,\d{2})?)\s*$"
)
_PP_CONCEPTO_CUENTA = {
    "7001": "subv_autonomica_funcionamiento",
    "7020": "aportacion_grupo_parlamentario",
    "7021": "aportacion_grupos_locales",
    "7210": "subv_electoral",
}


def ingresos_territoriales_pp(texto: str) -> list[dict]:
    """Anexos de subvenciones autonómicas, electorales y aportaciones de grupos (por sede)."""
    filas = []
    for ln in texto.splitlines():
        m = _PP_ANEXO_INGRESOS.search(ln)
        if not m:
            continue
        cuenta = m["cuenta"]
        sede = cuenta[4:8].lstrip("0") or "1"
        imp = m["importe"]
        filas.append({
            "concepto": _PP_CONCEPTO_CUENTA[cuenta[:4]],
            "sede": sede,
            "detalle": re.sub(r"\s+", " ", m["desc"]).strip(),
            "importe": importe(imp) if "," in imp else float(imp.replace(".", "")),
        })  # fmt: skip
    return filas


def gasto_territorio_pp(texto: str) -> list[dict]:
    """«Gastos totales por territorio» (una línea por comunidad)."""
    filas = []
    for ln in texto.splitlines():
        imps = importes(ln)
        et = _IMPORTE.sub(" ", ln).replace("€", " ").strip()
        if len(imps) != 1 or not et or re.search(r"total|gastos", et, re.I):
            continue
        filas.append({"territorio": re.sub(r"\s+", " ", et), "importe": imps[0]})
    return filas


_TERRITORIO_NOMBRE = {
    "sede central": "Sede central", "valencia": "Comunitat Valenciana",
    "comunidad valenciana": "Comunitat Valenciana", "comunitat valenciana": "Comunitat Valenciana",
}  # fmt: skip


# --------------------------------------------------------------------------------------------
# Donaciones
# --------------------------------------------------------------------------------------------

_FILA_DONACION = re.compile(r"(\d{2}/\d{2}/20\d{2})\s+(SI|NO|SÍ)\s+(\d[\d.,]*)\s*$")


def donaciones_relacion(texto: str) -> list[dict]:
    """«Relación de donaciones privadas» (anexo de la memoria, modelo del Tribunal de Cuentas).

    Solo se guardan fecha, importe y ejercicio: el texto extraído no trae la identidad del
    donante (la columna es imagen o está vacía) y aunque la trajera no se publicaría.
    """
    filas = []
    ejercicio = None
    dentro = False
    for ln in texto.splitlines():
        n = _norm(ln)
        if "relacion de donaciones privadas" in n:
            dentro = True
        elif re.search(r"relacion de (subvenciones|aportaciones)", n):
            dentro = False
        m = re.search(r"ejercicio:\s*(20\d\d)", n)
        if m:
            ejercicio = int(m.group(1))
        if not dentro:
            continue
        m = _FILA_DONACION.search(ln)
        if not m:
            continue
        txt = m.group(3)
        valor = importe(txt) if "," in txt else float(txt)
        d, mes, a = m.group(1).split("/")
        filas.append({
            "ejercicio": ejercicio or int(a), "fecha": f"{a}-{mes}-{d}", "importe": valor,
            "cuenta_no_especifica": m.group(2) != "NO",
        })  # fmt: skip
    return filas


_DECLARADAS = re.compile(r"recepci[oó]n de (\d+) donaciones (\w+) de ([\d.]+) euros", re.I)


def donaciones_declaradas(texto: str) -> list[tuple[int, float, str]]:
    """«…informamos sobre la recepción de 4 donaciones ordinarias de 50.000 euros…»."""
    return [
        (int(m.group(1)), float(m.group(3).replace(".", "")), m.group(2).lower())
        for m in _DECLARADAS.finditer(re.sub(r"\s+", " ", texto))
    ]


# --------------------------------------------------------------------------------------------
# Registro de partidos (tabla de referencia)
# --------------------------------------------------------------------------------------------

# La consulta del Registro de Partidos Políticos (sede.mir.gob.es/nfrontal/webpartido_politico,
# enlazada como «aplicación» desde datos.gob.es) no responde desde fuera y interior.gob.es
# prohíbe ClaudeBot en su robots.txt. La tabla se construye a mano con las formaciones con
# ámbito estatal o valenciano y el NIF que consta en un documento público: las cuentas que la
# propia formación publica o la BDNS (beneficiario de la subvención electoral de la Generalitat).
REGISTRO_PARTIDOS = [
    # (denominación, siglas, tipo, ámbito, NIF, fuente del NIF, web)
    ("Partido Popular", "PP", "partido", "estatal", "G28570927", "BDNS", "pp.es"),
    ("Partido Popular de la Comunitat Valenciana", "PPCV", "organización territorial",
     "autonomico_cv", None, None, "ppcv.com"),
    ("Partido Socialista Obrero Español", "PSOE", "partido", "estatal", "G28477727", "BDNS",
     "psoe.es"),
    ("Partit Socialista del País Valencià-PSOE", "PSPV-PSOE", "federación", "autonomico_cv",
     None, None, "pspv-psoe.org"),
    ("Coalició Compromís: Bloc-Iniciativa-VerdsEquo", "COMPROMÍS", "coalición",
     "autonomico_cv", "V98725781", "BDNS; memoria de cuentas 2023", "compromis.net"),
    ("Coalició Compromís (partido)", "CCPV", "partido", "autonomico_cv", "G98282213",
     "memoria de cuentas 2025 (Compromís)", "compromis.net"),
    ("Bloc Nacionalista Valencià (Més Compromís)", "BLOC / MÉS", "partido", "autonomico_cv",
     "G96763321", "memoria de cuentas 2025 (Compromís)", "mescompromis.net"),
    ("Iniciativa del Poble Valencià", "IdPV", "partido", "autonomico_cv", "B97958821",
     "memoria de cuentas 2025 (Compromís), tal como figura", "iniciativa.compromis.net"),
    ("Verds Equo del País Valencià", "VERDS-EQUO", "partido", "autonomico_cv", "G97527311",
     "memoria de cuentas 2025 (Compromís)", None),
    ("VOX", "VOX", "partido", "estatal", "G86867108", "BDNS", "voxespana.es"),
    ("Podemos", "PODEMOS", "partido", "estatal", "G86976941", "BDNS", "podemos.info"),
    ("Podem (Comunitat Valenciana)", "PODEM", "organización territorial", "autonomico_cv",
     "G98394091", "BDNS («ASOC PODEM.»)", None),
    ("Movimiento Sumar", "SUMAR", "partido", "estatal", None, None, "movimientosumar.es"),
    ("Esquerra Unida del País Valencià", "EUPV", "partido", "autonomico_cv", "G96028899",
     "BDNS", "eupv.org"),
    ("Coalició electoral Unides Podem-Esquerra Unida (Corts 2023)", "UP-EU", "coalición",
     "autonomico_cv", "V13665450", "BDNS", None),
    ("Ciudadanos-Partido de la Ciudadanía", "Cs", "partido", "estatal", "G64283310",
     "BDNS; cuentas anuales 2025 (Cs)", "ciudadanos-cs.org"),
]  # fmt: skip


def registro_partidos() -> pl.DataFrame:
    cols = ["denominacion", "siglas", "tipo", "ambito", "nif", "fuente_nif", "web"]
    return pl.DataFrame([dict(zip(cols, r, strict=True)) for r in REGISTRO_PARTIDOS])


# --------------------------------------------------------------------------------------------
# Ensamblado
# --------------------------------------------------------------------------------------------

COLUMNAS_CUENTAS = {
    "partido": pl.Utf8, "entidad": pl.Utf8, "ambito": pl.Utf8, "sede": pl.Utf8,
    "territorio": pl.Utf8, "ejercicio": pl.Int32, "tipo": pl.Utf8, "concepto": pl.Utf8,
    "entidad_financiera": pl.Utf8, "plazo": pl.Utf8, "tipo_operacion": pl.Utf8,
    "electoral": pl.Boolean, "importe": pl.Float64, "capital_concedido": pl.Float64,
    "interes": pl.Utf8, "detalle": pl.Utf8, "documento_url": pl.Utf8,
}  # fmt: skip
COLUMNAS_DONACIONES = {
    "partido": pl.Utf8, "entidad_receptora": pl.Utf8, "ejercicio": pl.Int32, "fecha": pl.Utf8,
    "donante_nombre": pl.Utf8, "donante_nif": pl.Utf8, "importe": pl.Float64,
    "supera_25000": pl.Boolean, "fuente_url": pl.Utf8, "nota": pl.Utf8,
}  # fmt: skip
# Prioridad de los documentos cuando una partida aparece en varios (estado suelto > memoria).
_PRIORIDAD = {"balance": 0, "resultados": 0, "cuentas": 1, "memoria": 2}
_AMBITO_ENTIDAD = {"Izquierda Unida (consolidado)": "estatal"}


def _fila(d: Documento, **kw) -> dict:
    base = {k: None for k in COLUMNAS_CUENTAS}
    base.update(
        partido=d.partido, entidad=d.entidad, ambito=_AMBITO_ENTIDAD.get(d.entidad, d.ambito),
        ejercicio=d.ejercicio, documento_url=d.url,
    )  # fmt: skip
    base.update(kw)
    return base


def _territorio_pp(nombre: str) -> str:
    n = _norm(nombre)
    return _TERRITORIO_NOMBRE.get(n, nombre.title())


def procesar(docs: list[Documento], html_cs: bytes | None = None) -> dict[str, pl.DataFrame]:
    filas: list[dict] = []
    prioridad: list[int] = []
    pf: list[dict] = []
    estado: list[dict] = []
    for d in docs:
        if not d.fichero.exists():
            estado.append({**d.__dict__, "fichero": None, "texto": False})
            continue
        texto = pdf_texto(d.fichero)
        legible = len(re.sub(r"\s", "", texto)) > 200
        estado.append({**d.__dict__, "fichero": str(d.fichero.relative_to(ROOT)), "texto": legible})
        if not legible:
            continue
        if d.tipo in _PRIORIDAD:
            for concepto, valor in extraer_partidas(texto).items():
                filas.append(_fila(d, tipo="partida", concepto=concepto, importe=valor))
                prioridad.append(_PRIORIDAD[d.tipo])
        if d.partido == "PP" and d.tipo == "cuentas":
            for x in deudas_pp(texto):
                terr = pp_territorio(x["sede"])
                filas.append(
                    _fila(
                        d,
                        tipo="deuda_entidad",
                        concepto="deuda_entidades_credito",
                        territorio=terr,
                        ambito=ambito_territorio(terr, d.ambito),
                        **x,
                    )
                )
                prioridad.append(0)
            for x in ingresos_territoriales_pp(texto):
                terr = pp_territorio(x["sede"])
                filas.append(
                    _fila(
                        d,
                        tipo="partida_territorial",
                        territorio=terr,
                        ambito=ambito_territorio(terr, d.ambito),
                        **x,
                    )
                )
                prioridad.append(0)
        if d.partido == "PP" and d.tipo == "gasto_territorio":
            for x in gasto_territorio_pp(texto):
                terr = _territorio_pp(x["territorio"])
                filas.append(
                    _fila(
                        d,
                        tipo="partida_territorial",
                        concepto="gasto_total",
                        territorio=terr,
                        ambito=ambito_territorio(terr, d.ambito),
                        importe=x["importe"],
                    )
                )
                prioridad.append(0)
        if d.tipo == "deuda" and d.partido == "EUPV":
            for x in deudas_tabla(texto):
                filas.append(
                    _fila(d, tipo="deuda_entidad", concepto="deuda_entidades_credito", **x)
                )
                prioridad.append(0)
        if d.tipo == "memoria" and d.partido == "COMPROMIS":
            for x in polizas_memoria(texto):
                filas.append(_fila(d, tipo="deuda_entidad", concepto="poliza_credito_limite", **x))
                prioridad.append(0)
            for x in donaciones_relacion(texto):
                pf.append({
                    "partido": d.partido, "entidad_receptora": d.entidad,
                    "ejercicio": x["ejercicio"], "fecha": x["fecha"], "donante_nombre": None,
                    "donante_nif": None, "importe": x["importe"],
                    "supera_25000": x["importe"] > 25000, "fuente_url": d.url,
                    "nota": "relación de donaciones privadas de la memoria; la identidad del "
                            "donante no es extraíble del PDF",
                })  # fmt: skip
    if html_cs:
        arbol = html_arbol(html_cs)
        dcs = Documento(
            "CS",
            "Ciudadanos-Partido de la Ciudadanía",
            "estatal",
            None,
            "html",
            "https://www.ciudadanos-cs.org/transparencia",
        )
        for x in prestamos_cs(arbol):
            filas.append(_fila(dcs, tipo="deuda_entidad", concepto="deuda_entidades_credito", **x))
            prioridad.append(0)
        pf.extend(donaciones_declaradas_cs(arbol, dcs.url))
    df = pl.DataFrame(filas, schema=COLUMNAS_CUENTAS).with_columns(
        pl.Series("_prio", prioridad, dtype=pl.Int8)
    )
    # Una partida por partido, entidad, ejercicio y concepto (la del documento más específico).
    partidas = (
        df.filter(pl.col("tipo") == "partida")
        .sort("_prio")
        .unique(["partido", "entidad", "ejercicio", "concepto"], keep="first", maintain_order=True)
    )
    resto = df.filter(pl.col("tipo") != "partida").unique(
        [c for c in COLUMNAS_CUENTAS if c != "documento_url"], keep="first", maintain_order=True
    )
    cuentas = (
        pl.concat([partidas, resto]).drop("_prio")
        .sort(["partido", "ejercicio", "entidad", "tipo", "concepto"], nulls_last=True)
    )  # fmt: skip
    return {
        "cuentas": cuentas,
        "donaciones_pf": pl.DataFrame(pf, schema=COLUMNAS_DONACIONES),
        # Ninguna web publica donaciones de personas jurídicas (prohibidas a los partidos; las
        # fundaciones vinculadas que publican cuentas no detallan donantes): tabla vacía.
        "donaciones_pj": pl.DataFrame([], schema=COLUMNAS_DONACIONES),
        "documentos": pl.DataFrame(estado).drop("titulo", strict=False),
    }


def donaciones_declaradas_cs(arbol: lhtml.HtmlElement, url: str) -> list[dict]:
    """Avisos del tipo «recepción de 4 donaciones ordinarias de 50.000 euros» por año."""
    texto = "\n".join(t.strip() for t in arbol.itertext() if t.strip())
    filas = []
    for m in _DECLARADAS.finditer(texto.replace("\n", " ")):
        previo = texto.replace("\n", " ")[: m.start()]
        anyos = re.findall(r"(?<![\d.,/])(20[0-3]\d)(?![\d.,/])", previo)
        n, valor, clase = int(m.group(1)), float(m.group(3).replace(".", "")), m.group(2)
        for _ in range(n):
            filas.append({
                "partido": "CS", "entidad_receptora": "Ciudadanos-Partido de la Ciudadanía",
                "ejercicio": int(anyos[-1]) if anyos else None, "fecha": None,
                "donante_nombre": None, "donante_nif": None, "importe": valor,
                "supera_25000": valor > 25000, "fuente_url": url,
                "nota": f"donación {clase} declarada en la web sin identidad del donante",
            })  # fmt: skip
    return filas


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument(
        "--sin-descarga",
        action="store_true",
        help="reutiliza data/raw/partidos/documentos.parquet y los PDF ya bajados",
    )
    args = ap.parse_args(argv)
    OUT_RAW.mkdir(parents=True, exist_ok=True)
    OUT_SEMILLAS.mkdir(parents=True, exist_ok=True)
    html_cs_path = OUT_RAW / "cs" / "transparencia.html"
    manifiesto = OUT_RAW / "documentos.parquet"
    if args.sin_descarga and manifiesto.exists():
        campos = Documento.__dataclass_fields__
        docs = [
            Documento(**{k: v for k, v in r.items() if k in campos})
            for r in pl.read_parquet(manifiesto).to_dicts()
        ]
    else:
        docs = []
        for nombre, descubrir in DESCUBRIDORES.items():
            try:
                encontrados = descubrir()
            except Exception as e:  # noqa: BLE001
                print(f"! {nombre}: {e}")
                continue
            print(f"{nombre}: {len(encontrados)} enlaces")
            docs += encontrados
        docs = descargar(docs)
        _pausa()
        html_cs_path.parent.mkdir(parents=True, exist_ok=True)
        html_cs_path.write_bytes(get("https://www.ciudadanos-cs.org/transparencia", cache=False))
    html_cs = html_cs_path.read_bytes() if html_cs_path.exists() else None
    res = procesar(docs, html_cs)
    res["documentos"].write_parquet(manifiesto)
    res["cuentas"].write_parquet(OUT_SEMILLAS / "cuentas_anuales.parquet")
    res["donaciones_pj"].write_parquet(OUT_SEMILLAS / "donaciones_pj.parquet")
    # Personas físicas: solo en data/raw (fuera de git, no se publica).
    res["donaciones_pf"].write_parquet(OUT_RAW / "donaciones_pf.parquet")
    registro_partidos().write_parquet(OUT_SEMILLAS / "registro_partidos.parquet")
    c = res["cuentas"]
    print(
        f"cuentas: {c.height} filas ({c['partido'].n_unique()} partidos); "
        f"donaciones PJ: {res['donaciones_pj'].height}; PF (raw): {res['donaciones_pf'].height}"
    )


if __name__ == "__main__":
    main()
