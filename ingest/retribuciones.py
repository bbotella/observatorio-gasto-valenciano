"""Retribuciones de GVA Oberta (descarga manual): altos cargos, directivos de sanidad,
personal eventual y direcciones de programa de fondos europeos.

No accede a la red: lee ``data/raw/manual/gvaoberta/retribuciones/<tipo>/`` (y su
``indice.csv``, del que descarta los duplicados por sha256) y escribe en
``data/raw/gvaoberta_proc/``:

* ``retribuciones_puestos.parquet``: una fila por puesto/persona y año con su cuantía.
  Columnas: ``anio``, ``tipo`` (alto_cargo | directivo_sanidad | eventual | fondos_europeus),
  ``organismo``, ``puesto``, ``grupo_nivel``, ``retribucion_anual``, ``retribucion_tipo``
  (``tabla`` = cuantía publicada; ``tope`` = límite máximo, sin cuantía individual),
  ``conceptos`` (desglose mensual en texto), ``persona`` (solo si el documento la publica),
  ``fecha_desde``, ``fecha_hasta``, ``fichero``, ``pagina``.
* ``retribuciones_nombramientos.parquet``: actos de nombramiento y cese (resoluciones del
  DOGV) de personal eventual y directivo de sanidad, y de direcciones de programa de fondos
  europeos (transcritas a mano de PDF escaneados). Sin cuantías: la retribución se deduce del
  puesto/categoría con ``retribuciones_puestos``.
* ``retribuciones_documentos.parquet``: estado de cada documento (método, filas, notas).
* ``retribuciones_contraste.parquet``: retribución de las tablas xlsx/DOGV frente a la tabla
  por categoría de las leyes de presupuestos (``data/raw/altos_cargos/retribuciones.jsonl``).

Las personas son cargos públicos o de confianza nombrados oficialmente; es dato que se queda
en local (``data/raw`` no se versiona).

Uso:  uv run python -m ingest.retribuciones
"""

from __future__ import annotations

import csv
import datetime as dt
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import polars as pl

from ingest import http

ROOT = http.ROOT
MANUAL = http.RAW_DIR / "manual" / "gvaoberta"
RETRIB = MANUAL / "retribuciones"
OUT = http.RAW_DIR / "gvaoberta_proc"
OCR_CSV = OUT / "ocr" / "fons_europeus.csv"
LEY_CATEGORIAS = http.RAW_DIR / "altos_cargos" / "retribuciones.jsonl"
PDFTOTEXT = shutil.which("pdftotext") or "/opt/homebrew/bin/pdftotext"

COLS_PUESTOS = [
    "anio",
    "tipo",
    "organismo",
    "puesto",
    "grupo_nivel",
    "retribucion_anual",
    "retribucion_tipo",
    "conceptos",
    "persona",
    "fecha_desde",
    "fecha_hasta",
    "fichero",
    "pagina",
]
COLS_NOMB = [
    "tipo",
    "accion",
    "fecha_acto",
    "fecha_efecto",
    "persona",
    "puesto",
    "num_puesto",
    "categoria",
    "organismo",
    "fichero",
    "metodo",
]

MESES = {
    "enero": 1, "gener": 1, "febrero": 2, "febrer": 2, "marzo": 3, "març": 3,
    "abril": 4, "mayo": 5, "maig": 5, "junio": 6, "juny": 6, "julio": 7, "juliol": 7,
    "agosto": 8, "agost": 8, "septiembre": 9, "setembre": 9, "octubre": 10,
    "noviembre": 11, "novembre": 11, "diciembre": 12, "desembre": 12,
}  # fmt: skip

# ---------------------------------------------------------------------------------------
# utilidades
# ---------------------------------------------------------------------------------------


def num_es(s: str | float | int | None) -> float | None:
    """'1.243,11' -> 1243.11; números ya float se devuelven tal cual; '_', '//' -> None."""
    if s is None:
        return None
    if isinstance(s, int | float):
        return float(s)
    t = str(s).strip().replace("€", "").replace(" ", "")
    if not re.fullmatch(r"-?\d{1,3}(?:\.\d{3})*(?:,\d+)?|-?\d+(?:[.,]\d+)?", t):
        return None
    if "," in t:
        return float(t.replace(".", "").replace(",", "."))
    if re.fullmatch(r"-?\d{1,3}(?:\.\d{3})+", t):  # 66.270 (miles)
        return float(t.replace(".", ""))
    return float(t)


def fecha_texto(s: str) -> dt.date | None:
    """'23 de mayo de 2025' / '10 d’agost de 2023' -> date."""
    m = re.search(r"(\d{1,2})\s+(?:de\s+|d['’]\s*)?([a-zç]+)\s+(?:de\s+|del\s+)?(\d{4})", s.lower())
    if not m or m.group(2) not in MESES:
        return None
    try:
        return dt.date(int(m.group(3)), MESES[m.group(2)], int(m.group(1)))
    except ValueError:
        return None


def pdf_paginas(path: Path, *, layout: bool = True, crop_derecha: bool = False) -> list[str]:
    """Texto por página con pdftotext (poppler). ``crop_derecha``: solo la mitad derecha
    (columna en castellano de los DOGV bilingües a dos columnas)."""
    cmd = [PDFTOTEXT]
    if layout:
        cmd.append("-layout")
    if crop_derecha:
        cmd += ["-x", "297", "-y", "0", "-W", "298", "-H", "842"]
    cmd += [str(path), "-"]
    out = subprocess.run(cmd, capture_output=True, check=False).stdout.decode("utf-8", "replace")
    return out.split("\f")


def _fila(**kw) -> dict:
    base = dict.fromkeys(COLS_PUESTOS)
    base["retribucion_tipo"] = "tabla"
    base.update(kw)
    return base


def _fmt_importe(x: float | None) -> str:
    return "" if x is None else f"{x:.2f}"


# ---------------------------------------------------------------------------------------
# 1. altos cargos: tablas xlsx
# ---------------------------------------------------------------------------------------

_CATEGORIA_AC = [
    (r"sots?secret|subsecret", "Subsecretario/a"),
    (r"secretari|sec\. ?auton", "Secretario/a autonómico/a"),
    (r"direcci[óo] general|director/a general|director general", "Director/a general"),
    (r"vicep|conseller", "Vicepresidente/a y conseller/a"),
    (r"presid", "President/a"),
]


def categoria_alto_cargo(texto: str) -> str | None:
    """Normaliza el nombre de cargo de las tablas (bilingüe, mayúsculas o no)."""
    t = texto.lower()
    for pat, nombre in _CATEGORIA_AC:
        if re.search(pat, t):
            return nombre
    return None


def filas_alto_cargo_hoja(filas: list[list], anio: int, fichero: str, hoja: str) -> list[dict]:
    """Filas de una hoja de las tablas de retribuciones de altos cargos del Consell.

    Cada hoja tiene el cargo en la primera columna y, a la derecha, el importe mensual y el
    total anual (último número de la fila). En 2018 y 2019 hay bloques por semestre y un bloque
    final «retribuciones totales»: se queda con la última aparición de cada cargo.
    """
    por_cargo: dict[str, dict] = {}
    for r in filas:
        if not r or r[0] is None:
            continue
        cargo = categoria_alto_cargo(str(r[0]).replace("\n", " / "))
        if cargo is None or str(r[0]).lower().startswith(("font", "fuente")):
            continue
        nums = [num_es(c) for c in r[1:]]
        nums = [n for n in nums if n is not None]
        if not nums:
            continue
        anual = nums[-1]
        conceptos = ""
        if len(nums) >= 5:  # sueldo, destino, específico, mensual, extra, [anual]
            s, d, e, m, x = nums[:5]
            conceptos = (
                f"sueldo_base_mes={_fmt_importe(s)}; complemento_destino_mes={_fmt_importe(d)}; "
                f"complemento_especifico_mes={_fmt_importe(e)}; importe_mensual={_fmt_importe(m)}; "
                f"paga_extra={_fmt_importe(x)}"
            )
        elif len(nums) == 2:
            conceptos = f"importe_mensual={_fmt_importe(nums[0])}"
        previo = por_cargo.get(cargo)
        if previo and not conceptos and previo["conceptos"] and len(nums) == 1:
            conceptos = previo["conceptos"]  # bloque «totales»: conserva el desglose mensual
        por_cargo[cargo] = {"anual": anual, "conceptos": conceptos}
    return [
        _fila(
            anio=anio,
            tipo="alto_cargo",
            organismo="Consell / Administración de la Generalitat",
            puesto=cargo,
            retribucion_anual=round(v["anual"], 2),
            conceptos=v["conceptos"] or None,
            fichero=fichero,
            pagina=hoja,
        )
        for cargo, v in por_cargo.items()
    ]


def leer_xlsx_alto_cargo(path: Path) -> list[dict]:
    import openpyxl

    wb = openpyxl.load_workbook(path, data_only=True)
    filas = []
    for ws in wb:
        if not re.fullmatch(r"20\d\d", ws.title.strip()):
            continue
        datos = [list(r) for r in ws.iter_rows(values_only=True)]
        filas += filas_alto_cargo_hoja(datos, int(ws.title), path.name, ws.title)
    return filas


# ---------------------------------------------------------------------------------------
# 2. directivos de sanidad con contrato de alta dirección (ods): con nombre
# ---------------------------------------------------------------------------------------


def filas_ods_directivos(hojas: dict[str, list[list]], fichero: str) -> list[dict]:
    """Hoja «2022»/«2023»: conselleria, cargo, nombre, sexo, trienios, retribución, total."""
    filas = []
    for hoja, datos in hojas.items():
        if not re.fullmatch(r"20\d\d", str(hoja).strip()):
            continue
        for r in datos:
            r = list(r) + [None] * (7 - len(r))
            org, cargo, persona = r[0], r[1], r[2]
            if not cargo or not persona or not isinstance(org, str):
                continue
            if not org.lower().startswith("conseller"):
                continue
            total = num_es(r[6])
            tri, base = num_es(r[4]), num_es(r[5])
            if total is None:  # en algunas filas el total queda en la columna anterior
                total = base or tri
            org1 = re.split(r"\s*\n\s*|\s{2,}", org.strip())[0]
            filas.append(
                _fila(
                    anio=int(hoja),
                    tipo="directivo_sanidad",
                    organismo=org1,
                    puesto=re.sub(r"\s+", " ", str(cargo)).strip(),
                    retribucion_anual=total,
                    conceptos=(
                        f"trienios={_fmt_importe(tri)}; retribucion_base={_fmt_importe(base)}"
                        if tri is not None or base is not None
                        else None
                    ),
                    persona=re.sub(r"\s+", " ", str(persona)).strip(),
                    fichero=fichero,
                    pagina=str(hoja),
                )
            )
    return filas


def leer_ods(path: Path) -> list[dict]:
    import pandas as pd

    x = pd.read_excel(path, sheet_name=None, header=None, engine="odf")
    hojas = {k: d.where(d.notna(), None).values.tolist() for k, d in x.items()}
    return filas_ods_directivos(hojas, path.name)


# ---------------------------------------------------------------------------------------
# 3. tablas retributivas publicadas en el DOGV (acuerdos del Consell 2024 y 2026)
# ---------------------------------------------------------------------------------------

_NUM = r"\d{1,3}(?:\.\d{3})*,\d{2}"
_RE_NUMS_FIN = re.compile(rf"((?:\s+{_NUM})+)\s*$")
_RUIDO = re.compile(
    r"CVE:|https?://|^\s*Núm\.|IMP\.|IMPORT|Descripci|G\.S\.|G\. SALARIAL|MENSUAL|EXTRA|"
    r"S\. BASE|SOU BASE|SUELDO|CARGO|CÀRREC|Categor|COMPLEMENT|PERSONAL ALT|PERSONAL EVENTUAL|"
    r"RETRIBUC|TAULA|TABLA|^\s*\d+\s*/\s*\d+\s*$"
)


def _importes(s: str) -> list[float]:
    return [num_es(x) for x in re.findall(_NUM, s)]  # type: ignore[misc]


def parse_tabla5(paginas: list[str], anio: int, fichero: str) -> list[dict]:
    """Tabla 5 «Retribuciones del personal alto cargo y eventual» (2024, 2026)."""
    filas: list[dict] = []
    for npag, txt in enumerate(paginas, 1):
        if not re.search(
            r"PERSONAL (?:ALT[O ] ?C[AÀ]RR?E?C?G?O?|ALTO CARGO)|PERSONAL EVENTUAL", txt
        ):
            continue
        if "PERSONAL EVENTUAL" not in txt and "PERSONAL ALT" not in txt:
            continue
        bilingue = "TAULA 5" in txt or "ALT CÀRREC" in txt
        zona = None
        pendiente: list[str] = []
        for linea in txt.splitlines():
            if "PERSONAL ALT" in linea:
                zona, pendiente = "ac", []
                continue
            if "PERSONAL EVENTUAL" in linea:
                zona, pendiente = "ev", []
                continue
            if zona is None:
                continue
            if re.search(r"ANNEX II|ANEXO II", linea):
                zona = None
                continue
            m = _RE_NUMS_FIN.search(linea)
            if zona == "ac":
                if not m:
                    if linea.strip() and not _RUIDO.search(linea):
                        pendiente.append(linea.strip())
                    continue
                imp = _importes(m.group(1))
                izq = linea[: m.start()].strip()
                etiqueta = " ".join([*pendiente, izq]).strip()
                pendiente = []
                cargo = categoria_alto_cargo(izq) or categoria_alto_cargo(etiqueta)
                if cargo is None or not imp:
                    continue
                if len(imp) >= 5:
                    s, d, e, mes, x = imp[:5]
                    anual = round(12 * mes + 2 * x, 2)
                    conc = (
                        f"sueldo_base_mes={s:.2f}; complemento_destino_mes={d:.2f}; "
                        f"complemento_especifico_mes={e:.2f}; importe_mensual={mes:.2f}; "
                        f"paga_extra={x:.2f}"
                    )
                else:
                    anual, conc = round(12 * imp[0], 2), f"importe_mensual={imp[0]:.2f}"
                filas.append(
                    _fila(
                        anio=anio,
                        tipo="alto_cargo",
                        organismo="Consell / Administración de la Generalitat",
                        puesto=cargo,
                        retribucion_anual=anual,
                        conceptos=conc,
                        fichero=fichero,
                        pagina=str(npag),
                    )
                )
            else:  # eventual: descripción, categoría, grupo salarial, 4 importes
                mc = re.search(rf"\b(C[1-5]|A[12])\s+(GS-\d+)((?:\s+{_NUM}){{4}})\s*$", linea)
                if not mc:
                    if linea.strip() and not _RUIDO.search(linea):
                        pendiente.append(linea.strip())
                    continue
                gb, gx, cb, cx = _importes(mc.group(3))
                izq = linea[: mc.start()].strip()
                partes = [*pendiente, izq] if izq else list(pendiente)
                pendiente = []
                if bilingue and len(partes) == 2:
                    # «Assessor/a de premsa ... Asesor/a» + «de prensa ...»: parte castellana
                    mm = re.search(r"\s(Asesor/a|Director/a|Secretario/a)\b", partes[0])
                    partes = [partes[0][mm.start() :].strip(), partes[1]] if mm else partes[1:]
                elif bilingue and len(partes) > 2 and not izq:
                    partes = partes[len(partes) // 2 :]
                desc = re.sub(r"\s+", " ", " ".join(partes)).strip()
                if not desc:
                    continue
                anual = round(12 * (gb + cb) + 2 * (gx + cx), 2)
                filas.append(
                    _fila(
                        anio=anio,
                        tipo="eventual",
                        organismo="Consell / Administración de la Generalitat",
                        puesto=desc,
                        grupo_nivel=f"{mc.group(1)} {mc.group(2)}",
                        retribucion_anual=anual,
                        conceptos=(
                            f"grupo_mes={gb:.2f}; grupo_extra={gx:.2f}; "
                            f"complemento_mes={cb:.2f}; complemento_extra={cx:.2f}"
                        ),
                        fichero=fichero,
                        pagina=str(npag),
                    )
                )
    return filas


_RE_DIRECTIVO = re.compile(r"^\s*(4[1-9]|50)\s+(.+?)\s{2,}(A[12])\s+(\d{2})\s+(.*)$")


def parse_anexo_sanidad(paginas: list[str], anio: int, fichero: str) -> list[dict]:
    """Cargos directivos de instituciones sanitarias (códigos 41-50 del Anexo II)."""
    filas: list[dict] = []
    dentro = False
    for npag, txt in enumerate(paginas, 1):
        for linea in txt.splitlines():
            if re.search(r"Càrrecs directius\s*/\s*Cargos directivos", linea):
                dentro = True
                continue
            if dentro and re.search(r"Personal facultatiu|Personal facultativo", linea):
                return filas
            if not dentro:
                continue
            m = _RE_DIRECTIVO.match(linea)
            if not m:
                continue
            imp = _importes(m.group(5))
            if len(imp) < 5:
                continue
            *fijos, mensual, extra, anual = imp
            nombre = m.group(2).split("/")[-1].strip()
            sueldo, destino, espec = fijos[0], fijos[1], round(sum(fijos[2:]), 2)
            filas.append(
                _fila(
                    anio=anio,
                    tipo="directivo_sanidad",
                    organismo="Instituciones sanitarias (Conselleria de Sanidad)",
                    puesto=f"{nombre} (cód. {m.group(1)})",
                    grupo_nivel=f"{m.group(3)}/{m.group(4)}",
                    retribucion_anual=anual,
                    conceptos=(
                        f"sueldo_mes={sueldo:.2f}; complemento_destino_mes={destino:.2f}; "
                        f"complemento_especifico_mes={espec:.2f}; mensual={mensual:.2f}; "
                        f"paga_extra={extra:.2f}"
                    ),
                    fichero=fichero,
                    pagina=str(npag),
                )
            )
    return filas


def leer_tablas_dogv(path: Path, anio: int) -> list[dict]:
    pags = pdf_paginas(path, layout=True)
    return parse_tabla5(pags, anio, path.name) + parse_anexo_sanidad(pags, anio, path.name)


# ---------------------------------------------------------------------------------------
# 4. nombramientos y ceses (DOGV): personal eventual y directivos de sanidad
# ---------------------------------------------------------------------------------------

_P = r"(?:de|del|de la|la|las|los|el|i|y|da|di|van|von|d['’]|l['’])"
_CAP = r"[A-ZÁÉÍÓÚÑÀÈÒÇÜ][\wÁÉÍÓÚÑÀÈÒÇÜáéíóúñàèòçü.ªº'’-]*"
NOMBRE = rf"{_CAP}(?:\s+(?:{_P}\s+)*{_CAP})+"
_ROL = (
    r"(?:director(?:a)?|directora|asesor(?:a)?|assessor(?:a)?|secretari[oa]|conductor(?:a)?|"
    r"jefe|jefa|cap|subdirector(?:a)?)"
)
_MES = "|".join(MESES)
_FECHA = rf"\d{{1,2}}\s+(?:de\s+|d['’]\s*)?(?:{_MES})\s+(?:de\s+|del\s+)?\d{{4}}"


def normalizar_texto(txt: str) -> str:
    """Une líneas partidas y guiones de partición; conserva los saltos de párrafo."""
    txt = re.sub(r"(?<=[a-záéíóúñà-ü])-\n(?=[a-záéíóúñà-ü])", "", txt)
    txt = re.sub(r"\n\s*\n+", "\n¶\n", txt)
    lineas = [ln.strip() for ln in txt.split("\n")]
    out: list[str] = []
    for ln in lineas:
        if not ln:
            continue
        if ln == "¶":
            out.append("¶")
            continue
        if (
            out
            and out[-1] != "¶"
            and not out[-1].endswith((".", ":", ";"))
            and not re.match(r"^[–•-]\s", ln)
        ):
            out[-1] += " " + ln
        else:
            out.append(ln)
    return "\n".join(o for o in out if o != "¶")


def _es_bilingue(raw: str) -> bool:
    va = re.search(r"per la qual|per la que|per al qual|pel qual|pel que", raw)
    es = re.search(r"por la que|por el que|por la cual", raw)
    return bool(va and es)


def texto_dogv(path: Path) -> str:
    raw = "\n".join(pdf_paginas(path, layout=False))
    if _es_bilingue(raw):
        raw = "\n".join(pdf_paginas(path, layout=False, crop_derecha=True))
    return normalizar_texto(raw)


def _accion(p: str) -> str | None:
    pl_ = p.lower()
    ic = min(
        (i for i in (pl_.find("cese"), pl_.find("cessament"), pl_.find("cesar")) if i >= 0),
        default=-1,
    )
    inn = min(
        (i for i in (pl_.find("nombr"), pl_.find("nomen"), pl_.find("adjudic")) if i >= 0),
        default=-1,
    )
    if ic < 0 and inn < 0:
        return None
    if ic >= 0 and (inn < 0 or ic < inn):
        return "cese"
    return "nombramiento"


_RE_NUM_PUESTO = re.compile(
    r"(?:puesto|lloc)(?: de trabajo| de treball)?(?:\s+n[úu]m(?:ero|\.)?|\s+n[.º]+)?\s*(\d[\d.]*)",
    re.I,
)
_RE_ENTRADA = re.compile(
    rf"(?:^|[–‡•]\s*"
    rf"|(?:Nombrar|Nomenar|Cesar|nombramiento|nomenament|cese|cessament)"
    rf"(?:\s+personal\s+eventual)?(?:,[^,:]{{0,90}},)?(?:\s+de(?:\s+la\s+persona)?|\s+a|:)?\s*:?\s*"
    rf"|personal eventual a\s+)"
    rf"(?P<n>{NOMBRE})(?=\s*(?:,|\s+como|\s+com\s+a|\s+con\s|\s+amb\s|\s+para|\s+per\s|\s+personal|"
    rf"\s+{_ROL}\b|\s+en\s+el|\s+al\s+lloc|\s*$))"
)


def parse_resolucion(texto: str, tipo: str, fichero: str) -> list[dict]:
    """Extrae acciones (nombrar / cesar) de una resolución de nombramientos y ceses del DOGV."""
    t = texto
    m_fecha = re.search(rf"(?:RESOLUCI[ÓO]N?|DECRET[O]?)(?:\s+\d+/\d{{4}},)?\s+de\s+({_FECHA})", t)
    fecha_acto = fecha_texto(m_fecha.group(1)) if m_fecha else None
    # organismo: encabezado antes del título
    pre = t[: t.find("RESOLUCI")] if "RESOLUCI" in t else t[:300]
    mo = re.search(r"((?:Vicepresid[eè]ncia|Presid[eè]ncia|Conselleria|Conseller[ií]a)[^\n]*)", pre)
    organismo = mo.group(1).strip() if mo else None
    titulo_m = re.search(r"RESOLUCI[ÓO]N?[^\n]*", t)
    titulo = titulo_m.group(0) if titulo_m else ""
    # cuerpo: tras RESUELVO / RESOLC hasta la firma
    ini = re.search(r"\b(?:RESUELVO|resuelvo|RESOLC|resolc|resolc:)\b:?", t)
    cuerpo = t[ini.end() :] if ini else t[len(titulo) :]
    fin = re.search(
        r"\n(?:València|Valencia|Valéncia),? [^\n]{0,40}\d{4}|\nContra (?:la|aquesta)", cuerpo
    )
    if fin:
        cuerpo = cuerpo[: fin.start()]
    cuerpo = cuerpo.replace("\n–", "\n‡").replace("\n-", "\n‡")
    # fechas de efecto por acción
    ef = {"cese": None, "nombramiento": None}
    for acc, pat in (
        (
            "cese",
            r"ceses?\s+(?:tendr[áa]n|tindran)\s+efectos?\s+(?:del\s+d[ií]a\s+|de\s+)?("
            + _FECHA
            + ")",
        ),
        (
            "nombramiento",
            r"nombramientos?\s+(?:tendr[áa]n|tindran)\s+efectos?\s+(?:del\s+d[ií]a\s+|de\s+)?("
            + _FECHA
            + ")",
        ),
    ):
        m = re.search(pat, cuerpo, re.I)
        if m:
            ef[acc] = fecha_texto(m.group(1))
    # sanidad: puesto/organismo desde el título
    puesto_t = org_t = None
    if tipo == "directivo_sanidad":
        mp = re.search(
            r"(?:plaza|plaça)\s+de\s+(?:de\s+)?(.+?)(?:\s+del?\s+(?:Hospital|Departament|Centro|Centre)|\s+de\s+l['’]Hospital|,|\s*\(|\s+dependi|\s+dependent)",
            titulo,
        )
        if mp:
            puesto_t = mp.group(1).strip()
        mq = re.search(
            r"((?:Hospital|Departament)[^,(]*?)"
            r"(?:\s*\(|,\s*(?:de la|dependi|dependent|por|pel|del Dep)"
            r"|\s+dependi|\s+dependent|\s+por el|\s+pel\s|\.|$)",
            titulo,
        )
        if mq:
            org_t = mq.group(1).strip()
    filas: list[dict] = []
    modo = None
    f_ctx: dict[str, dt.date | None] = {}
    for par in cuerpo.split("\n"):
        par = par.strip()
        if not par:
            continue
        acc = _accion(par)
        if acc:
            modo = acc
            f_ctx[acc] = None
        if modo is None:
            continue
        # fecha de efectos propia del párrafo
        mef = re.search(
            rf"efect(?:os|es)\s+(?:de|del d[ií]a|a partir del d[ií]a|des del dia|desde el)?"
            rf"\s*({_FECHA})",
            par,
            re.I,
        )
        f_ef = fecha_texto(mef.group(1)) if mef else None
        # entradas en el párrafo (listas con viñetas -> varias)
        trozos = [x for x in re.split(r"‡", par) if x.strip()]
        if f_ef and not any(_RE_ENTRADA.search(x.strip()) for x in trozos):
            f_ctx[modo] = f_ef  # «Nombrar, con efectos de ..., al siguiente personal:»
        for tr in trozos:
            me = _RE_ENTRADA.search(tr.strip())
            if not me:
                continue
            nombre = re.sub(r"\s+", " ", me.group("n")).strip(" ,")
            resto = tr[me.end() :]
            if re.match(r"(Consell|Generalitat|Conselleria|Único|Unico)\b", nombre):
                continue
            rol = None
            for mr in re.finditer(
                rf"\b({_ROL})\b\s*([^,.;(‡]*?)(?=,|\.|;|\(|\s+con\s+unas|\s+amb\s+unes|\s+con\s+efectos|\s+puesto|\s+lloc|$)",
                resto,
                re.I,
            ):
                if mr.group(1).lower() == "cap" and not mr.group(2).strip():
                    continue
                rol = re.sub(r"\s+", " ", (mr.group(1) + " " + mr.group(2)).strip())
            if tipo == "directivo_sanidad":
                rol = puesto_t or rol
            cat = re.search(r"categor[ií]a\s+de\s+(C\d|A\d)|\b(C[1-5]|A[12])\b", resto)
            mnp = _RE_NUM_PUESTO.search(resto) or (
                _RE_NUM_PUESTO.search(titulo) if tipo == "directivo_sanidad" else None
            )
            if rol and re.search(r"director(?:a)? general|subsecretari", rol, re.I):
                continue  # decretos de altos cargos: fuera de alcance (ver ingest.altos_cargos)
            if tipo == "eventual" and not rol and not mnp:
                continue  # decretos de titulares de conselleria, no personal eventual
            f_efecto = (
                f_ef
                or f_ctx.get(modo)
                or ef[modo]
                or (fecha_acto if modo == "cese" and not ef["cese"] else None)
            )
            filas.append(
                {
                    "tipo": tipo,
                    "accion": modo,
                    "fecha_acto": fecha_acto,
                    "fecha_efecto": f_efecto,
                    "persona": nombre,
                    "puesto": rol,
                    "num_puesto": (mnp.group(1).rstrip(".") if mnp else None),
                    "categoria": (cat.group(1) or cat.group(2)) if cat else None,
                    "organismo": org_t if tipo == "directivo_sanidad" and org_t else organismo,
                    "fichero": fichero,
                    "metodo": "texto",
                }
            )
    return filas


def leer_resolucion(path: Path, tipo: str) -> list[dict]:
    return parse_resolucion(texto_dogv(path), tipo, path.name)


# ---------------------------------------------------------------------------------------
# 5. fondos europeos (PDF escaneados transcritos a mano) + tope del Decreto 121/2021
# ---------------------------------------------------------------------------------------


def leer_ocr_fondos(csv_path: Path = OCR_CSV) -> list[dict]:
    if not csv_path.exists():
        return []
    with csv_path.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def tope_director_general(anio: int, ley: Path = LEY_CATEGORIAS) -> float | None:
    """Retribución anual de director general (límite del Decreto 121/2021, art. único.1)."""
    if not ley.exists():
        return None
    for ln in ley.read_text(encoding="utf-8").splitlines():
        r = json.loads(ln)
        if r["ejercicio"] == anio and r["categoria"] == "director_general":
            return r.get("retribucion_anual_con_extras") or r["retribucion_anual"]
    return None


def filas_fondos(registros: list[dict]) -> tuple[list[dict], list[dict]]:
    puestos, nombr = [], []
    for r in registros:
        fa = dt.date.fromisoformat(r["fecha_acto"]) if r.get("fecha_acto") else None
        fe = dt.date.fromisoformat(r["fecha_efecto"]) if r.get("fecha_efecto") else None
        nombr.append(
            {
                "tipo": "fondos_europeus",
                "accion": r["accion"],
                "fecha_acto": fa,
                "fecha_efecto": fe,
                "persona": r.get("persona") or None,
                "puesto": r["puesto"],
                "num_puesto": r.get("num_puesto") or None,
                "categoria": None,
                "organismo": r["organismo"],
                "fichero": r["fichero"],
                "metodo": r.get("metodo", "transcripcion"),
            }
        )
        if r["accion"] == "nombramiento" and not r.get("solo_cita") == "1" and fa:
            tope = tope_director_general(fa.year)
            puestos.append(
                _fila(
                    anio=fa.year,
                    tipo="fondos_europeus",
                    organismo=r["organismo"],
                    puesto=r["puesto"],
                    grupo_nivel=None,
                    retribucion_anual=tope,
                    retribucion_tipo="tope",
                    conceptos="tope = retribución íntegra de director general; 88 % fija y 12 % "
                    "variable por objetivos (Decreto 121/2021)",
                    persona=r.get("persona") or None,
                    fecha_desde=fe or fa,
                    fichero=r["fichero"],
                    pagina="1",
                )
            )
    return puestos, nombr


# ---------------------------------------------------------------------------------------
# contraste con la tabla por categoría de las leyes de presupuestos
# ---------------------------------------------------------------------------------------

_MAPA_LEY = {
    "President/a": "presidente",
    "Vicepresidente/a y conseller/a": "conseller",
    "Secretario/a autonómico/a": "secretario_autonomico",
    "Subsecretario/a": "subsecretario",
    "Director/a general": "director_general",
}


def contraste(puestos: pl.DataFrame, ley: Path = LEY_CATEGORIAS) -> pl.DataFrame:
    """Une las filas alto_cargo con la tabla por categoría de las leyes (con extras)."""
    if not ley.exists():
        return pl.DataFrame()
    leyes = pl.DataFrame(
        [json.loads(x) for x in ley.read_text(encoding="utf-8").splitlines()]
    ).select(
        pl.col("ejercicio").alias("anio"),
        pl.col("categoria").alias("cat_ley"),
        pl.col("retribucion_anual_con_extras").alias("ley_con_extras"),
        pl.col("retribucion_anual").alias("ley_sin_extras"),
        pl.col("fuente").alias("ley"),
    )
    ac = (
        puestos.filter(pl.col("tipo") == "alto_cargo")
        .with_columns(pl.col("puesto").replace_strict(_MAPA_LEY, default=None).alias("cat_ley"))
        .select("anio", "puesto", "cat_ley", "retribucion_anual", "fichero")
    )
    return (
        ac.join(leyes, on=["anio", "cat_ley"], how="left")
        .with_columns(
            (pl.col("retribucion_anual") - pl.col("ley_con_extras"))
            .round(2)
            .alias("dif_con_extras"),
            ((pl.col("retribucion_anual") / pl.col("ley_con_extras") - 1) * 100)
            .round(2)
            .alias("dif_pct"),
        )
        .sort("anio", "cat_ley", "fichero")
    )


# ---------------------------------------------------------------------------------------
# orquestación
# ---------------------------------------------------------------------------------------


def indice(manual: Path = MANUAL) -> list[dict]:
    with (manual / "indice.csv").open(encoding="utf-8", newline="") as f:
        return [r for r in csv.DictReader(f) if r["seccion"] == "retribuciones"]


def _anio_de(nombre: str) -> int | None:
    m = re.search(r"\b(20[12]\d)\b", nombre)
    return int(m.group(1)) if m else None


def _preferir_es(nombre: str, hermanos: set[str]) -> bool:
    """True si es el .pdf en valenciano y existe el gemelo en castellano (mismo contenido)."""
    return nombre.endswith(" va.pdf") and nombre[: -len(" va.pdf")] + " es.pdf" in hermanos


def _clave_orden(r: dict) -> tuple:
    """Procesa antes los ficheros con fecha más antigua en el nombre (los nuevos sustituyen)."""
    m = re.search(r"\b(20\d{6})\b", r["ruta"])
    return (r["ruta"].split("/")[1], m.group(1) if m else "", r["ruta"])


def _sustituir_xlsx(puestos: list[dict]) -> list[dict]:
    """Una tabla xlsx posterior sustituye a la anterior para el mismo año y cargo."""
    ultimo: dict[tuple, int] = {}
    for i, f in enumerate(puestos):
        if f["tipo"] == "alto_cargo" and str(f["fichero"]).endswith(".xlsx"):
            ultimo[(f["anio"], f["puesto"])] = i
    return [
        f
        for i, f in enumerate(puestos)
        if not (
            f["tipo"] == "alto_cargo"
            and str(f["fichero"]).endswith(".xlsx")
            and ultimo[(f["anio"], f["puesto"])] != i
        )
    ]


def _sin_xlsx_duplicado(puestos: list[dict]) -> list[dict]:
    """Si el DOGV publica el mismo año y cargo que un xlsx, prevalece el DOGV (oficial)."""
    en_dogv = {
        (f["anio"], f["puesto"])
        for f in puestos
        if f["tipo"] == "alto_cargo" and str(f["fichero"]).endswith(".pdf")
    }
    return [
        f
        for f in puestos
        if not (
            f["tipo"] == "alto_cargo"
            and str(f["fichero"]).endswith(".xlsx")
            and (f["anio"], f["puesto"]) in en_dogv
        )
    ]


def construir(manual: Path = MANUAL) -> dict[str, pl.DataFrame]:
    puestos: list[dict] = []
    nombr: list[dict] = []
    docs: list[dict] = []
    vistos_sha: set[str] = set()
    nombres = {Path(r["ruta"]).name for r in indice(manual)}

    def doc(r, metodo, n, nota=""):
        docs.append(
            {
                "fichero": Path(r["ruta"]).name,
                "tipo": r["ruta"].split("/")[1],
                "sha256": r["sha256"],
                "metodo": metodo,
                "filas": n,
                "nota": nota,
            }
        )

    for r in sorted(indice(manual), key=_clave_orden):
        ruta = manual / r["ruta"]
        nombre, seccion = ruta.name, r["ruta"].split("/")[1]
        if r["duplicado_de"] or r["sha256"] in vistos_sha:
            doc(r, "duplicado", 0, f"copia de {r['duplicado_de']}")
            continue
        vistos_sha.add(r["sha256"])
        if not ruta.exists():
            doc(r, "ausente", 0)
            continue
        if seccion == "altos_cargos":
            if ruta.suffix == ".xlsx":
                f = leer_xlsx_alto_cargo(ruta)
                puestos += f
                doc(r, "xlsx", len(f))
            elif ruta.suffix == ".ods":
                f = leer_ods(ruta)
                puestos += f
                doc(r, "ods", len(f))
            elif (m := re.match(r"(20\d\d) \1 \d+ es\.pdf$", nombre)) and m.group(1) in (
                "2024",
                "2026",
            ):
                f = leer_tablas_dogv(ruta, int(m.group(1)))
                puestos += f
                doc(r, "pdf-texto", len(f), "tablas retributivas del Consell")
            elif nombre.startswith("2025"):
                doc(r, "omitido", 0, "Ley 6/2025 de presupuestos: ya en ingest.altos_cargos")
            else:
                doc(r, "omitido", 0, "no es una tabla de retribuciones")
        elif seccion in ("personal_eventual", "sanidad"):
            tipo = "eventual" if seccion == "personal_eventual" else "directivo_sanidad"
            if _preferir_es(nombre, nombres):
                doc(r, "omitido", 0, "gemelo en valenciano de un PDF en castellano")
                continue
            if nombre.lower().startswith(("anexo", "funciones")):
                doc(r, "omitido", 0, "decreto 2012: denominaciones y funciones, sin cuantías")
                continue
            f = leer_resolucion(ruta, tipo)
            nombr += f
            doc(r, "pdf-texto", len(f), "" if f else "sin entradas reconocidas")
        elif seccion == "fons_europeus":
            n_csv = sum(1 for x in leer_ocr_fondos() if x["fichero"] == nombre)
            doc(
                r,
                "ocr-manual" if not _tiene_texto(ruta) else "pdf-texto+transcripcion",
                n_csv,
                "transcrito a mano en gvaoberta_proc/ocr/fons_europeus.csv",
            )
        else:
            doc(r, "omitido", 0)

    p_f, n_f = filas_fondos(leer_ocr_fondos())
    puestos += p_f
    nombr += n_f
    puestos_df = _a_df(
        _sin_xlsx_duplicado(_sustituir_xlsx(puestos)),
        COLS_PUESTOS,
        {"anio": pl.Int32, "retribucion_anual": pl.Float64},
    )
    # duplicados entre fuentes (p. ej. tabla 2024 en xlsx y en DOGV): se queda la primera
    puestos_df = puestos_df.unique(
        subset=["anio", "tipo", "puesto", "persona", "retribucion_anual"],
        keep="first",
        maintain_order=True,
    )
    nombr_df = _a_df(nombr, COLS_NOMB, {"fecha_acto": pl.Date, "fecha_efecto": pl.Date}).unique(
        subset=["tipo", "accion", "persona", "puesto", "num_puesto", "fecha_efecto", "fecha_acto"],
        keep="first",
        maintain_order=True,
    )
    return {
        "retribuciones_puestos": puestos_df,
        "retribuciones_nombramientos": nombr_df,
        "retribuciones_documentos": pl.DataFrame(docs),
        "retribuciones_contraste": contraste(puestos_df),
    }


def _tiene_texto(ruta: Path) -> bool:
    return len("".join(pdf_paginas(ruta, layout=False)).strip()) > 200


def _a_df(filas: list[dict], cols: list[str], tipos: dict) -> pl.DataFrame:
    schema = {c: tipos.get(c, pl.Utf8) for c in cols}
    if "fecha_desde" in cols:
        schema["fecha_desde"] = schema["fecha_hasta"] = pl.Date
    return pl.DataFrame(
        [{c: f.get(c) for c in cols} for f in filas], schema=schema, infer_schema_length=None
    )


def main(argv: list[str] | None = None) -> None:
    argv = sys.argv[1:] if argv is None else argv
    res = construir()
    OUT.mkdir(parents=True, exist_ok=True)
    for nombre, df in res.items():
        if df.height:
            df.write_parquet(OUT / f"{nombre}.parquet")
        print(f"{nombre}: {df.height} filas")
    p = res["retribuciones_puestos"]
    print(p.group_by("tipo", "anio").len().sort("tipo", "anio"))
    n = res["retribuciones_nombramientos"]
    print(n.group_by("tipo", "accion").len().sort("tipo", "accion"))


if __name__ == "__main__":
    main()
