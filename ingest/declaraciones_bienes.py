"""Declaraciones de actividades y bienes de cargos públicos valencianos (conflictos de interés).

Fuentes (ver ``docs/fuentes/declaraciones_bienes.md``):

* **Diputados de Les Corts Valencianes** (Registro de Intereses): las declaraciones de
  actividades y de bienes se publican en el *Butlletí Oficial de Les Corts Valencianes*
  (BOCV), art. 21.4 del Reglamento y Resolución de carácter general 3/VII. El portal
  ``cortsvalencianes.es`` consume una API JSON pública (``/publicaciones-CV/``) que lista
  las inserciones y sirve el PDF de cada número. Los formularios (modelo MD3) vienen
  unos con capa de texto (rellenables) y otros escaneados (requieren OCR).
* **Altos cargos de la Generalitat** (Ley 8/2016): el DOGV solo publicó resoluciones
  que remiten a un anexo en PDF bajo ``/datos/`` (vetado por su ``robots.txt``); desde
  2019 la publicación está en GVA Oberta, vetada para este proyecto. No se descarga nada
  de esas fuentes; ``dogv_resoluciones`` solo lista las resoluciones (metadatos).

Privacidad: se extraen solo actividades, cargos, participaciones societarias y totales
agregados de bienes. No se transcriben DNI, domicilios, cuentas, ubicación de inmuebles,
matrículas, ni datos de familiares.

Uso:
    uv run python -m ingest.declaraciones_bienes listar            # inserciones BOCV
    uv run python -m ingest.declaraciones_bienes descargar         # PDF de cada BOCV
    uv run python -m ingest.declaraciones_bienes parsear           # texto -> JSONL
    uv run python -m ingest.declaraciones_bienes pendientes        # grupos para OCR
    uv run python -m ingest.declaraciones_bienes dogv              # resoluciones DOGV
"""

from __future__ import annotations

import datetime as dt
import json
import re
import shutil
import subprocess
import sys
import time
import unicodedata
from collections import Counter
from pathlib import Path

from ingest import http

BASE = "https://www.cortsvalencianes.es"
API = f"{BASE}/publicaciones-CV"
OUT_DIR = http.RAW_DIR / "declaraciones"
PDF_DIR = OUT_DIR / "pdf"
JSONL = OUT_DIR / "declaraciones.jsonl"
INDICE = OUT_DIR / "boc_inserciones.json"
PAUSA = 1.1  # s entre peticiones
PDFTOTEXT = shutil.which("pdftotext") or "/opt/homebrew/bin/pdftotext"

CONSULTAS = ("actividades y bienes", "bienes patrimoniales", "declaraciones", "renta")
LEGISLATURAS = ("X", "XI")
TIPOS = ("inicial", "cese", "anual", "actividades")


# --------------------------------------------------------------------------- #
# API del BOCV
# --------------------------------------------------------------------------- #
def _json(texto: str) -> dict:
    return json.loads(texto.replace("\t", " ").replace("\r\n", " "))


def _post(endpoint: str, datos: dict) -> dict:
    time.sleep(PAUSA)
    r = http.client().post(f"{API}/{endpoint}", data=datos)
    r.raise_for_status()
    return _json(r.text)["dades"]


def _limpia_titulo(t: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", t)).strip()


def tipo_de_titulo(titulo: str) -> str | None:
    """Tipo de declaración según el título de la inserción del BOCV (None si no aplica)."""
    t = titulo.lower()
    if re.match(r"(relación de )?(las )?declaraci\w+ de renta", t):
        return "renta"  # IRPF: no se extrae, pero delimita las páginas de cada número
    if not re.search(r"actividades y (?:de )?bienes|bienes patrimoniales", t):
        return None
    if not re.match(r"(relación|declaraci|modificaciones|resolución número)", t):
        return None  # p. ej. preguntas parlamentarias que citan las declaraciones
    if "finales" in t or "declaración final" in t:
        return "cese"
    if "modificaciones" in t:
        return "actividades"
    return "inicial"


def listar_inserciones(legislaturas=LEGISLATURAS, consultas=CONSULTAS) -> list[dict]:
    """Inserciones del BOCV (legislaturas X y XI) cuyo título trata de declaraciones de
    actividades y bienes de diputados."""
    vistas: dict[str, dict] = {}
    for leg in legislaturas:
        for q in consultas:
            miembro = 1
            while True:
                d = _post(
                    "obtenerListaNumerosBO",
                    dict(
                        idioma="es_ES",
                        member=miembro,
                        rpp=20,
                        select="",
                        f_legislatura=leg,
                        insf_titulo=q,
                        insf_texto="",
                        f_fecha_publicacion="",
                        f_fasciculo_decimal="",
                        f_numero_bocv="",
                    ),
                )
                ins = d.get("inserciones") or []
                for i in ins:
                    titulo = _limpia_titulo(i["titulo"])
                    tipo = tipo_de_titulo(titulo)
                    if tipo:
                        f = i["fecha_publicacion"]
                        vistas[i["clave"]] = {
                            "clave": i["clave"],
                            "id_bocv": i["id_bocv"],
                            "numero": int(i["numero_bocv"]),
                            "legislatura": i["legislatura"],
                            "fecha": f"{f[:4]}-{f[4:6]}-{f[6:]}",
                            "titulo": titulo,
                            "tipo": tipo,
                        }
                miembro += 20
                if not ins or miembro > int(d["total"]):
                    break
    return sorted(vistas.values(), key=lambda x: (x["fecha"], x["clave"]))


def guardar_indice(ins: list[dict], path: Path = INDICE) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(ins, ensure_ascii=False, indent=1), encoding="utf-8")


def cargar_indice(path: Path = INDICE) -> list[dict]:
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else []


def url_pdf(id_bocv: str) -> str:
    return f"{API}/obtenerPdfBO?f_id_bocv={id_bocv}&idioma=es_ES"


def descargar_pdf(id_bocv: str, destino: Path = PDF_DIR) -> Path:
    """Descarga (y cachea en disco) el PDF del número del BOCV."""
    destino.mkdir(parents=True, exist_ok=True)
    out = destino / f"{id_bocv}.pdf"
    if out.exists() and out.stat().st_size > 1000:
        return out
    time.sleep(PAUSA)
    r = http.client().get(url_pdf(id_bocv))
    r.raise_for_status()
    if not r.content.startswith(b"%PDF"):
        raise ValueError(f"{id_bocv}: la respuesta no es un PDF")
    out.write_bytes(r.content)
    return out


def sumario(id_bocv: str, numero: int, legislatura: str, fecha: str) -> list[dict]:
    """Inserciones del número (en orden de publicación), para delimitar páginas."""
    d = _post(
        "obtenerSumarioBO",
        dict(
            idioma="es_ES",
            f_id_bocv=id_bocv,
            f_numero=numero,
            f_legislatura=legislatura,
            f_data=fecha.replace("-", ""),
        ),
    )
    out = []
    for i in d.get("sumario") or []:
        out.append(
            {
                "clave": i["clave"],
                "titulo": _limpia_titulo(i["titulo"]),
                "pos": float(i["pos_sumario"]),
            }
        )
    return sorted(out, key=lambda x: x["pos"])


# --------------------------------------------------------------------------- #
# Texto del PDF
# --------------------------------------------------------------------------- #
def paginas_pdf(pdf: Path) -> list[str]:
    """Texto por página (``pdftotext -layout``); la página n es el elemento n-1."""
    r = subprocess.run(
        [PDFTOTEXT, "-layout", str(pdf), "-"], capture_output=True, text=True, check=True
    )
    pags = r.stdout.split("\f")
    if pags and not pags[-1].strip():
        pags.pop()
    return pags


_SELLO = re.compile(r"ENTRADA\s+(\d\d)/(\d\d)/(\d{4})\s+\d\d:\d\d\s+(X[I]*\d+)")
_PIE = re.compile(r"BOCV número (\d+) ¦ (\d\d)-(\d\d)-(\d{4})\s+Pág\. (\d+)")


def sello(pag: str) -> tuple[str, str] | None:
    """(fecha ISO de registro de entrada, código de registro) de una página."""
    m = _SELLO.search(pag)
    return (f"{m[3]}-{m[2]}-{m[1]}", m[4]) if m else None


def agrupar_por_registro(pags: list[str]) -> list[dict]:
    """Agrupa páginas contiguas con el mismo sello de registro: una declaración cada una.

    Devuelve ``[{codigo, fecha, paginas:[n...], texto: str, escaneada: bool}]``.
    Una declaración es *escaneada* si sus páginas apenas tienen capa de texto."""
    grupos: list[dict] = []
    for n, p in enumerate(pags, 1):
        s = sello(p)
        if not s:
            continue
        fecha, codigo = s
        if grupos and grupos[-1]["codigo"] == codigo:
            g = grupos[-1]
        else:
            g = {"codigo": codigo, "fecha": fecha, "paginas": [], "textos": []}
            grupos.append(g)
        g["paginas"].append(n)
        g["textos"].append(p)
    for g in grupos:
        g["texto"] = "\n".join(g.pop("textos"))
        g["escaneada"] = "ACTIVITATS" not in g["texto"] or "COGNOMS" not in g["texto"]
    return grupos


# --------------------------------------------------------------------------- #
# Parser del formulario MD3 (capa de texto)
# --------------------------------------------------------------------------- #
_CABECERA = re.compile(
    r"(?i)\b(?:entitat|entidad|organisme|organismo|càrrec ocupat|cargo desempe|data de nomenament|"
    r"fecha de|nombramiento|nomenament|dd/mm|feu constar|haga constar|incompatible|"
    r"activitat realitzada|actividad desempe|data d.inici|situació de|situación de|"
    r"serveis especials|servicios especiales|qualsevol altra|cualquier otra|susceptible|"
    r"que es considere|que se considere|per a la qual|para el que|empresa en la|"
    r"públic per|público para|sector públic|sector público|activitat|actividad|"
    r"corresponga|corresponda|sol·licitat|solicitado|autorització|autorización|"
    r"realització|realización|empresa o|societat|sociedad|servei|servicio)"
)
_RUIDO = re.compile(
    r"^(CARGOS PÚBLICOS|ACTIVIDADES PÚBLICAS|ACTIVIDADES PRIVADAS|BOCV número|Corts Valencianes|"
    r"REGISTRE|ENTRADA|MD3|Data i hora|CORTS VALENCIANES|"
    r"\d\d/\d\d/\d{4} \d\d:\d\d|X[I]*\d{4,}|\d{1,2}|Informació sobre|Información sobre)"
)


def _celdas(linea: str) -> list[tuple[int, str]]:
    """Celdas (posición, texto) de una línea de ``pdftotext -layout``: separadas por 2+ espacios."""
    out = []
    pos = 0
    for trozo in re.split(r"( {2,})", linea.replace("\t", " ")):
        if trozo and not trozo.isspace():
            out.append((pos, trozo.strip()))
        pos += len(trozo)
    return out


def _es_cabecera(cs: list[tuple[int, str]]) -> bool:
    return bool(cs) and all(_CABECERA.search(c) for _, c in cs)


def _filas(seccion: str, nombre: str = "", n_celdas_min: int = 2) -> list[list[str]]:
    """Filas de datos de una tabla del formulario: descarta cabeceras y ruido de página y
    une las líneas de continuación (celda única alineada con alguna columna de la fila
    anterior). ``nombre`` (pie de página con el nombre del declarante) se ignora."""
    filas: list[list[list]] = []  # fila = [[col, texto], ...]
    nombre_n = _norm(nombre)
    for linea in seccion.splitlines():
        if not linea.strip():
            continue
        cs = _celdas(linea)
        if _es_cabecera(cs) or (_RUIDO.match(cs[0][1]) and len(cs) <= 2):
            continue
        if len(cs) == 1 and nombre_n and _norm(cs[0][1]) == nombre_n:
            continue
        if len(cs) >= n_celdas_min:
            filas.append([[c, t] for c, t in cs])
        elif filas:
            col, txt = cs[0]
            for celda in filas[-1]:
                if abs(celda[0] - col) <= 3:
                    celda[1] += " " + txt
                    break
            else:
                filas[-1].append([col, txt])
        else:
            filas.append([[c, t] for c, t in cs])
    return [[t for _, t in f] for f in filas]


def _entre(texto: str, ini: str, fin: str) -> str:
    i = texto.find(ini)
    if i < 0:
        return ""
    j = texto.find(fin, i + len(ini))
    return texto[i + len(ini) : j if j >= 0 else len(texto)]


_FECHA = re.compile(r"\d\d[-/]\d\d[-/]\d{4}")
_NIF = re.compile(r"\b([ABCDEFGHJNPQRSUVW]\d{7}[0-9A-J])\b")
_SOCIEDAD = re.compile(
    r"(?i)\b(acciones|participaci[oó]n(?:es)?|s\.?\s?l\.?u?\b|s\.?\s?a\.?u?\b|sociedad|societat|"
    r"cooperativa|c\.?b\.?\b)"
)
_PCT = re.compile(r"(\d{1,3}(?:[.,]\d+)?)\s*%")


def _num(texto: str, patron: str) -> float | int | None:
    """Importe (formato 1.234,56 o 1234) de la primera coincidencia; None si no hay."""
    m = re.search(patron, texto)
    if not m:
        return None
    v = m[1].strip(".,")
    if re.fullmatch(r"\d{1,3}(\.\d{3})+", v):
        v = v.replace(".", "")
    elif "," in v:
        v = v.replace(".", "").replace(",", ".")
    x = float(v)
    return int(x) if x.is_integer() else x


def _iso(f: str) -> str:
    d, m, a = re.split(r"[-/]", f)
    return f"{a}-{m}-{d}"


def _fusiona_continuaciones(acts: list[dict]) -> list[dict]:
    """Une filas con solo entidad (texto cortado por el salto de línea de la celda anterior,
    p. ej. «AYUNTAMIENTO DE» + «BURRIANA») con la fila anterior, trasladando su fecha."""
    out: list[dict] = []
    for a in acts:
        ant = out[-1] if out else None
        if (
            ant
            and not a.get("cargo")
            and ant["categoria"] == a["categoria"]
            and not (a.get("periodo") and ant.get("periodo"))
        ):
            ant["entidad"] = f"{ant['entidad']} {a['entidad']}"
            if a.get("periodo"):
                ant["periodo"] = a["periodo"]
        else:
            out.append(a)
    return out


def parsear_declaracion(g: dict) -> dict | None:
    """Convierte un grupo con capa de texto en un registro (sin ``fuente_url``/``tipo``)."""
    t = g["texto"]
    m = re.search(r"NOM\s+(.*?)\s{2,}COGNOMS\s+(.+?)(?:\s{2,}|\n)", t)
    nombre = None
    if m and m[1].strip().upper() != "NOMBRE":
        nombre = f"{m[1].strip()} {m[2].strip()}".strip()
    if not nombre or nombre.upper().startswith("NOMBRE"):
        pies = Counter(
            x.strip()
            for x in t.splitlines()
            if re.fullmatch(r"[A-ZÁÉÍÓÚÑÜa-zàéíóúñü'’ .-]{8,}", x.strip())
            and x.strip() == x.lstrip()
            and "Corts" not in x
            and "CORTS" not in x
            and "Data" not in x
            and not re.search(
                r"(?i)nombre|apellidos|primera|modifica|finaliz|partit|partido|registre|registro|entrada|legislatura|activit",
                x,
            )
        )
        nombre = pies.most_common(1)[0][0] if pies else None
    if not nombre:
        return None
    pm = re.search(r"CONCURRENCIA A LAS ELECCIONES\s+(.+)", t)
    cm = re.search(r"CIRCUMSCRIPCIÓ ELECTORAL\s+(\S+)", t)
    prev = re.search(r"ha ocupat el càrrec públic de:\s+(.+)", t)
    actividades: list[dict] = []

    # Cargos públicos: entidad | cargo | fecha nombramiento | renuncia/cese
    for f in _filas(_entre(t, "CÀRRECS PÚBLICS", "ACTIVITATS PÚBLIQUES"), nombre):
        fecha = next((_iso(c) for c in f if _FECHA.fullmatch(c)), None)
        resto = [c for c in f if not _FECHA.fullmatch(c)]
        a = {
            "categoria": "cargo_publico",
            "entidad": resto[0],
            "cargo": resto[1] if len(resto) > 1 else None,
        }
        if fecha:
            a["periodo"] = {"inicio": fecha}
        if len(resto) > 2:
            a["observaciones"] = resto[2]
        actividades.append(a)

    # Actividades públicas: entidad | actividad | fecha inicio | situación
    for f in _filas(_entre(t, "ACTIVITATS PÚBLIQUES", "ACTIVITATS PRIVADES"), nombre):
        fecha = next((_iso(c) for c in f if _FECHA.fullmatch(c)), None)
        resto = [c for c in f if not _FECHA.fullmatch(c)]
        a = {
            "categoria": "actividad_publica",
            "entidad": resto[0],
            "cargo": resto[1] if len(resto) > 1 else None,
        }
        if fecha:
            a["periodo"] = {"inicio": fecha}
        actividades.append(a)

    actividades = _fusiona_continuaciones(actividades)

    # Actividades privadas: actividad | organismo público destinatario | empresa en la que trabaja
    privadas = _entre(t, "ACTIVITATS PRIVADES", "DECLARACIÓ DE BÉNS")
    for f in _filas(privadas, nombre):
        a = {
            "categoria": "actividad_privada",
            "cargo": f[0],
            "entidad": f[-1] if len(f) > 1 else None,
        }
        if len(f) > 2:
            a["sector_publico"] = f[1]
        actividades.append(a)

    # Bienes: solo totales y participaciones societarias.
    bienes = t[t.find("DECLARACIÓ DE BÉNS") :] if "DECLARACIÓ DE BÉNS" in t else ""
    sec1 = _entre(bienes, "1.- BÉNS IMMOBLES", "2.- BÉNS I DRETS")
    sec2 = _entre(bienes, "2.- BÉNS I DRETS", "3.- PASSIU")
    sec3 = bienes[bienes.find("3.- PASSIU") :] if "3.- PASSIU" in bienes else ""
    totales = [
        _num(sec1, r"Valor cadastral del conjunt \(I\)\s+(\d[\d.,]*)"),
        _num(sec2, r"Valor global conjunt\s+(\d[\d.,]*)"),
        _num(sec3, r"Valor global conjunt\s+(\d[\d.,]*)"),
    ]
    participaciones: list[dict] = []
    for linea in sec2.splitlines():
        cs = _celdas(linea)
        if not cs or _es_cabecera(cs) or not _SOCIEDAD.search(cs[0][1]):
            continue
        if re.search(r"(?i)veh[ií]culo|cuenta|dep[oó]sito|plan de pensiones", cs[0][1]):
            continue
        desc = cs[0][1]
        nombre_soc = re.sub(r"\s*[\d.,]+\s*%?$", "", desc).strip()
        if re.fullmatch(r"(?i)(acciones|participaciones|sociedad(es)?)", nombre_soc):
            continue  # sin identificar la sociedad: no aporta para el cruce
        p = {"sociedad": nombre_soc}
        if n := _NIF.search(desc):
            p["nif"] = n[1]
        if pc := _PCT.search(desc):
            p["porcentaje"] = float(pc[1].replace(",", "."))
        participaciones.append(p)

    return {
        "persona": nombre.title() if nombre.isupper() else nombre,
        "cargo": "Diputado/a de Les Corts Valencianes",
        "organismo": "Corts Valencianes",
        "partido": pm[1].strip() if pm else None,
        "circunscripcion": cm[1].strip().title() if cm else None,
        "cargo_publico_previo": prev[1].strip() if prev else None,
        "fecha_declaracion": g["fecha"],
        "actividades": actividades,
        "participaciones": participaciones,
        "bienes_totales": {
            "inmuebles_valor_catastral": totales[0],
            "no_inmobiliarios": totales[1],
            "pasivo": totales[2],
        },
    }


def _confianza(reg: dict) -> str:
    acts = reg["actividades"]
    if not acts:
        return "alta"  # declaración sin actividades: formulario vacío legible
    ok = all(a.get("entidad") or a.get("cargo") for a in acts)
    pegadas = any(len(str(a.get("entidad") or "")) > 90 for a in acts)
    return "media" if ok and not pegadas else "baja"


# --------------------------------------------------------------------------- #
# Orquestación
# --------------------------------------------------------------------------- #
def _pagina_titulo(pags: list[str], titulo: str, desde: int = 0) -> int | None:
    """Página (1-based) donde empieza el cuerpo de una inserción: la última que contiene
    el comienzo de su título (el sumario/índice la repite al principio)."""
    clave = re.sub(r"\W+", " ", titulo.lower())[:50]
    hit = None
    for n, p in enumerate(pags, 1):
        if n <= desde:
            continue
        if clave and clave in re.sub(r"\W+", " ", p.lower()):
            hit = n
    return hit


def registros_de_boc(ins_boc: list[dict], pdf: Path, fuente: str) -> tuple[list[dict], list[dict]]:
    """Registros parseados (texto) y grupos pendientes de OCR de un número del BOCV.

    ``ins_boc``: inserciones de declaraciones del número (del índice), con ``tipo``.
    Cada declaración se asigna a la inserción de declaraciones que la precede."""
    pags = paginas_pdf(pdf)
    grupos = agrupar_por_registro(pags)
    pos = []
    for i in ins_boc:
        n = _pagina_titulo(pags, i["titulo"], desde=0)
        if n:
            pos.append((n, i))
    pos.sort(key=lambda x: x[0])
    regs: list[dict] = []
    pend: list[dict] = []
    for g in grupos:
        previas = [i for n, i in pos if n <= g["paginas"][0]]
        if not previas:
            continue
        ins = previas[-1]
        if ins["tipo"] == "renta":
            continue  # declaración de renta (IRPF), fuera de alcance
        base = {
            "tipo": ins["tipo"],
            "fuente_url": f"{url_pdf(ins['id_bocv'])}",
            "bocv": f"{ins['id_bocv']}",
            "fecha_publicacion": ins["fecha"],
        }
        if g["escaneada"]:
            pend.append(
                {
                    **base,
                    "codigo_registro": g["codigo"],
                    "fecha_declaracion": g["fecha"],
                    "paginas": g["paginas"],
                    "fuente": fuente,
                }
            )
            continue
        reg = parsear_declaracion(g)
        if not reg:
            continue
        reg.update(base)
        reg["pagina"] = g["paginas"][0]
        reg["metodo"] = "texto"
        reg["confianza"] = _confianza(reg)
        regs.append(reg)
    # Números antiguos (legislatura X, 2019-2023): las páginas escaneadas no llevan sello
    # con capa de texto. Se listan como pendientes por rango de páginas de la inserción.
    cubiertas = {n for g in grupos for n in g["paginas"]}
    for k, (n, ins) in enumerate(pos):
        fin = pos[k + 1][0] if k + 1 < len(pos) else len(pags) + 1
        sin_texto = [m for m in range(n + 1, fin) if m not in cubiertas and _es_imagen(pags[m - 1])]
        if sin_texto and not any(n < g["paginas"][0] < fin for g in grupos):
            pend.append(
                {
                    "tipo": ins["tipo"],
                    "fuente_url": url_pdf(ins["id_bocv"]),
                    "bocv": ins["id_bocv"],
                    "fecha_publicacion": ins["fecha"],
                    "codigo_registro": None,
                    "fecha_declaracion": None,
                    "paginas": sin_texto,
                    "fuente": fuente,
                    "titulo": ins["titulo"],
                }
            )
    return regs, pend


def _es_imagen(pag: str) -> bool:
    """Página escaneada: solo el pie «BOCV número ... Pág.» y casi ningún otro texto."""
    return len(re.sub(r"BOCV número.*|\s+", "", pag)) < 40


def clave_registro(r: dict) -> tuple:
    return (r["persona"].lower(), r["cargo"], r["fecha_declaracion"], r["tipo"], r.get("bocv"))


def guardar_jsonl(regs: list[dict], path: Path = JSONL, *, reemplaza_texto: bool = True) -> int:
    """Escribe ``regs`` en el JSONL conservando las filas OCR ya transcritas.

    Las filas ``metodo: "texto"`` de los mismos BOCV se reemplazan; las ``ocr`` se mantienen
    salvo que lleguen nuevas con la misma clave."""
    path.parent.mkdir(parents=True, exist_ok=True)
    previas = leer_jsonl(path)
    nuevos_bocv = {r.get("bocv") for r in regs if r["metodo"] == "texto"}
    mantener = [
        r
        for r in previas
        if not (reemplaza_texto and r["metodo"] == "texto" and r.get("bocv") in nuevos_bocv)
    ]
    por_clave = {clave_registro(r): r for r in mantener}
    for r in regs:
        por_clave[clave_registro(r)] = r
    filas = sorted(por_clave.values(), key=lambda r: (r["fecha_declaracion"], r["persona"]))
    with path.open("w", encoding="utf-8") as f:
        for r in filas:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    return len(filas)


def leer_jsonl(path: Path = JSONL) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]


def pendientes_ocr(path: Path = OUT_DIR / "pendientes_ocr.json") -> list[dict]:
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else []


def numeros_con_declaraciones(solo: set[str] | None = None) -> dict[str, list[dict]]:
    """Inserciones del índice por número del BOCV, sin los números que solo traen rentas."""
    por_boc: dict[str, list[dict]] = {}
    for i in cargar_indice():
        if solo is None or i["id_bocv"] in solo:
            por_boc.setdefault(i["id_bocv"], []).append(i)
    return {k: v for k, v in por_boc.items() if any(i["tipo"] != "renta" for i in v)}


def parsear_todo(solo: set[str] | None = None) -> tuple[int, int]:
    """Descarga y parsea todos los números del índice. Devuelve (parseadas, pendientes OCR)."""
    por_boc = numeros_con_declaraciones(solo)
    regs: list[dict] = []
    pend: list[dict] = []
    for id_bocv, lst in sorted(por_boc.items()):
        pdf = descargar_pdf(id_bocv)
        r, p = registros_de_boc(lst, pdf, id_bocv)
        print(f"{id_bocv}: {len(r)} con texto, {len(p)} escaneadas", file=sys.stderr)
        regs += r
        pend += p
    guardar_jsonl(regs)
    hechas = {(r.get("bocv"), r.get("pagina")) for r in leer_jsonl() if r["metodo"] == "ocr"}
    pend = [p for p in pend if (p["bocv"], p["paginas"][0]) not in hechas]
    (OUT_DIR / "pendientes_ocr.json").write_text(
        json.dumps(pend, ensure_ascii=False, indent=1), encoding="utf-8"
    )
    return len(regs), len(pend)


# --------------------------------------------------------------------------- #
# DOGV: resoluciones de altos cargos (solo metadatos)
# --------------------------------------------------------------------------- #
def dogv_resoluciones(desde: str = "2016-01-01", hasta: str | None = None) -> list[dict]:
    """Resoluciones del DOGV que ordenan publicar declaraciones de altos cargos (Decreto
    56/2016 y Ley 8/2016). El texto remite a un anexo PDF en ``/datos/`` que no se descarga."""
    from legal import dogv  # import diferido: solo se usa para este listado

    hasta = hasta or dt.date.today().isoformat()
    res = dogv.buscar(
        desde, hasta, tipos=["resolucion", "correccion"], texto="declaraciones de actividades"
    )
    return [x for x in res if "ordena la publicación de las declaraciones" in x["titulo"]]


CAMPOS_OCR = ("persona", "cargo", "tipo", "fecha_declaracion", "fuente_url", "pagina")


def renderizar(id_bocv: str, pagina: int, dpi: int = 110, destino: Path | None = None) -> Path:
    """Renderiza una página del PDF del BOCV a PNG (para transcribirla a mano/OCR visual)."""
    destino = destino or OUT_DIR / "img"
    destino.mkdir(parents=True, exist_ok=True)
    base = destino / f"{id_bocv}_{pagina}"
    subprocess.run(
        [
            shutil.which("pdftoppm") or "/opt/homebrew/bin/pdftoppm",
            "-r",
            str(dpi),
            "-f",
            str(pagina),
            "-l",
            str(pagina),
            "-png",
            "-singlefile",
            str(descargar_pdf(id_bocv)),
            str(base),
        ],
        check=True,
    )
    return base.with_suffix(".png")


def normaliza_ocr(r: dict) -> dict:
    """Completa y valida una fila transcrita visualmente (``metodo: "ocr"``)."""
    faltan = [c for c in CAMPOS_OCR if not r.get(c)]
    if faltan:
        raise ValueError(f"faltan campos {faltan} en {r.get('persona')}")
    if r["tipo"] not in TIPOS:
        raise ValueError(f"tipo inválido: {r['tipo']}")
    r = {**r, "metodo": "ocr"}
    r.setdefault("organismo", "Corts Valencianes")
    r.setdefault("actividades", [])
    r.setdefault("participaciones", [])
    r.setdefault("confianza", "media")
    if r["confianza"] not in ("alta", "media", "baja"):
        raise ValueError("confianza inválida")
    for k in ("dni", "domicilio", "cuenta", "matricula"):
        r.pop(k, None)  # privacidad: nunca se guardan
    return r


def anadir_ocr(path: Path) -> int:
    """Añade al JSONL las filas OCR de un fichero JSON (lista) transcritas por el analista."""
    filas = [normaliza_ocr(r) for r in json.loads(path.read_text(encoding="utf-8"))]
    return guardar_jsonl(filas, reemplaza_texto=False)


def _norm(s: str) -> str:
    return unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()


def main(argv: list[str]) -> None:
    cmd = argv[0] if argv else "listar"
    if cmd == "listar":
        ins = listar_inserciones()
        guardar_indice(ins)
        for i in ins:
            print(i["fecha"], i["id_bocv"], i["tipo"], i["titulo"][:110])
        print(f"{len(ins)} inserciones -> {INDICE}")
    elif cmd == "descargar":
        for id_bocv in sorted(numeros_con_declaraciones()):
            print(descargar_pdf(id_bocv))
    elif cmd == "parsear":
        n, p = parsear_todo(set(argv[1:]) or None)
        print(f"{n} declaraciones con texto -> {JSONL}; {p} pendientes de OCR")
    elif cmd == "pendientes":
        for p in pendientes_ocr():
            print(p["bocv"], p["tipo"], p["fecha_declaracion"], p["codigo_registro"], p["paginas"])
    elif cmd == "render":
        print(renderizar(argv[1], int(argv[2]), int(argv[3]) if len(argv) > 3 else 110))
    elif cmd == "ocr-add":
        print(f"{anadir_ocr(Path(argv[1]))} filas en {JSONL}")
    elif cmd == "dogv":
        for x in dogv_resoluciones():
            print(x["fecha_publicacion"], x["id_norma"], x["titulo"][:140])
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
