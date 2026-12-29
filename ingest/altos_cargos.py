"""Altos cargos de la Generalitat Valenciana (2019-hoy): nombramientos, ceses y retribuciones.

Fuentes (sólo abiertas y permitidas; ``gvaoberta.gva.es`` y ``www.gva.es`` NO se consultan):

* **DOGV** (``dogv.gva.es``, vía ``legal.dogv``): decretos del Consell y del president de
  nombramiento y cese (``DECRETO nn/aaaa ... por el que se nombra / se dispone el cese ...``).
* **BOE** (sumarios diarios): nombramientos y ceses de la Presidencia de la Generalitat.
* **Leyes anuales de Presupuestos de la Generalitat** (DOGV): artículo "Retribuciones de las
  personas que ocupen puestos de altos cargos" identificado en cada edición.

Salidas (``data/raw/altos_cargos/``, gitignored):

* ``nombramientos.jsonl``  un registro por persona y acto (nombramiento | cese);
* ``periodos.jsonl``       (persona, cargo, desde, hasta) derivado de los anteriores;
* ``retribuciones.jsonl``  ejercicio, categoría y retribución anual de la Ley de Presupuestos.

Uso:
    uv run python -m ingest.altos_cargos                 # todo, reanudable
    uv run python -m ingest.altos_cargos --desde 2024-01-01 --hasta 2024-12-31
    uv run python -m ingest.altos_cargos --solo-derivar  # reparsea sólo con lo ya descargado

Reanudable: el índice de decretos y los textos se guardan en ``data/raw/altos_cargos/``
(``indice.jsonl`` y ``textos/``). Las leyes se comparten con el portal en
``data/raw/ampliacion/``. Tras consultar el índice, sólo se pide a la red lo que falta,
con ≥ 1 s entre peticiones y el User-Agent genérico de ``ingest.http``.
"""

from __future__ import annotations

import argparse
import datetime as dt
import difflib
import html as htmllib
import json
import re
import time
import unicodedata
from collections import defaultdict
from pathlib import Path

from ingest import http

OUT_DIR = http.RAW_DIR / "altos_cargos"
TEXTOS_DIR = OUT_DIR / "textos"
PAUSA_S = 1.0

DESDE_DEFECTO = dt.date(2019, 1, 1)


# --------------------------------------------------------------------------- #
# Utilidades de texto
# --------------------------------------------------------------------------- #
MESES = {
    "enero": 1, "febrero": 2, "marzo": 3, "abril": 4, "mayo": 5, "junio": 6, "julio": 7,
    "agosto": 8, "septiembre": 9, "setiembre": 9, "octubre": 10, "noviembre": 11,
    "diciembre": 12, "gener": 1, "febrer": 2, "març": 3, "abril ": 4, "maig": 5, "juny": 6,
    "juliol": 7, "agost": 8, "setembre": 9, "octubre ": 10, "novembre": 11, "desembre": 12,
}  # fmt: skip
_FECHA_TXT_RE = re.compile(r"(\d{1,2})\s+de\s+([a-zçñ]+)\s+de\s+(\d{4})", re.I)
_BLOQUE_RE = re.compile(r"</?(?:p|div|br|li|tr|h[1-6]|table|blockquote|ul|ol)\b[^>]*>", re.I)
_TAG_RE = re.compile(r"<[^>]+>")


def sin_acentos(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn")


def norm(s: str) -> str:
    """Minúsculas, sin acentos ni puntuación, espacios colapsados (clave de comparación)."""
    s = sin_acentos(s).lower().replace("·", "")
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9 ]+", " ", s)).strip()


def fecha_de_texto(s: str) -> dt.date | None:
    """'25 de julio de 2023' / '19 de juliol de 2023' -> date."""
    m = _FECHA_TXT_RE.search(s)
    if not m:
        return None
    mes = MESES.get(m.group(2).lower())
    if not mes:
        return None
    try:
        return dt.date(int(m.group(3)), mes, int(m.group(1)))
    except ValueError:
        return None


def lineas_de_html(texto: str) -> list[str]:
    """HTML (o texto plano) de una disposición del DOGV -> líneas limpias."""
    t = _BLOQUE_RE.sub("\n", texto)
    t = htmllib.unescape(_TAG_RE.sub("", t)).replace("\xa0", " ")
    out = []
    for ln in t.splitlines():
        ln = re.sub(r"\s+", " ", ln).strip()
        if ln:
            out.append(ln)
    return out


# --------------------------------------------------------------------------- #
# Clasificación de cargos
# --------------------------------------------------------------------------- #
# Primera aparición, en minúscula, de un nombre de cargo (separa el nombre de la persona).
_CARGO_INICIO_RE = re.compile(
    r"\b(?:vicepresident|president|conseller|secretari|subsecretari|director|directora|"
    r"gerent|vicegerent|subdirector|personal directivo|comisionad|delegad|portavo|jef[ea]\b|"
    r"interventor|abogad|síndic|coordinador|"
    r"asesor|rector|consejer|vocal|miembro|letrad|inspector|apoderad|tesorer|presidència|"
    r"gabinete|titular)"
)
_PARTICULAS = {"de", "del", "la", "las", "los", "el", "i", "y", "van", "von", "da", "di", "dels",
               "en", "d", "l", "a", "al", "san", "sant"}  # fmt: skip
_ENTIDAD_RE = re.compile(
    r"instituto|institut|agencia|agència|entidad|entitat|fundaci|corporaci|consorcio|"
    r"ferrocarrils|autoridad|sociedad|s\.a\.|empresa|ente\b|ciudad de las artes|palau|museu|"
    r"museo|teatre|teatro|ivam|ivace|ivf|fgv|radiotelevisi|apunt|sindicatura|consell de"
    r" l'audiovisual|servicio valenciano|servei valencià|turisme|"
    r"cor de la generalitat|circuit|ciudad|patronat|visit|spt|sociedad proyectos|innovaci|"
    r"vaersa|cacsa|invassat|"
    r"avfga|avi\b"
)
_EXCLUIR_RE = re.compile(
    r"\bmiembros?\b|\bvocal|consejo social|\brector(?:a)?\b|junta electoral|academia|acadèmia|"
    r"consejo valenciano|consell valencià|consejo de participaci|comit[eé]|tribunal|"
    r"consejo asesor|patronato de|consejo rector|consejo de administraci|consejera?\b(?! delegad)"
)

CATEGORIAS = (
    "presidente", "vicepresidente", "conseller", "secretario_autonomico", "subsecretario",
    "director_general", "director_gabinete", "comisionado", "directivo_sector_publico",
)  # fmt: skip
# Categorías de la Administración (mutuamente excluyentes para una misma persona).
CATEGORIAS_ADMIN = {
    "presidente", "vicepresidente", "conseller", "secretario_autonomico", "subsecretario",
    "director_general", "director_gabinete", "comisionado",
}  # fmt: skip
# Categorías con retribución fijada por la Ley de Presupuestos.
CATEGORIA_RETRIBUTIVA = {
    "presidente": "presidente",
    "vicepresidente": "vicepresidente",
    "conseller": "conseller",
    "secretario_autonomico": "secretario_autonomico",
    "subsecretario": "subsecretario",
    "director_general": "director_general",
}


def clasificar_cargo(cargo: str, titulo: str = "") -> str | None:
    """Categoría normalizada de un cargo, o None si no es alto cargo (vocales, rectores...).

    ``titulo`` (del decreto) sólo se usa para los decretos de "personal directivo" de una
    entidad, cuyo cuerpo da el cargo sin la entidad ('directora adjunta administrativa')."""
    if re.search(
        r"alto consejo|consell escolar|consejo escolar|asociaci|associaci|cervantes", norm(cargo)
    ):
        return None
    cat = _clasificar(cargo)
    if cat is None and re.search(r"personal directivo", titulo, re.I) and re.match(
        r"(?:(?:el|la) )?(?:director|directora|subdirector|subdirectora|secretari|gerent|"
        r"personal directivo|jef[ea]|presidente|presidenta|responsable)",
        norm(cargo),
    ):  # fmt: skip
        return "directivo_sector_publico"
    return cat


def _clasificar(cargo: str) -> str | None:
    c = norm(cargo)
    if not c:
        return None
    if "subsecretari" in c:
        return "subsecretario"
    if re.search(r"secretari[oa]s? autonomic", c) or "secretaria autonomica" in c:
        return "secretario_autonomico"
    if re.match(r"(?:(?:el|la) )?vicepresident", c) and "agencia" not in c:
        return "vicepresidente"
    if re.match(r"(?:(?:el|la) )?conseller[ao]?(?: de| para| d)", c):
        return "conseller"
    if re.match(r"(?:(?:el|la) )?president[ea]? (?:de la )?generalitat", c):
        return "presidente"
    if "gabinete" in c and re.match(r"(?:(?:el|la) )?(?:director|jef)", c):
        return "director_gabinete"
    if _EXCLUIR_RE.search(sin_acentos(cargo).lower()):
        return None
    if "comisionad" in c:
        return "comisionado"
    if re.search(r"director[a]? general|direccion general", c):
        return "director_general"
    if re.match(
        r"(?:(?:el|la) )?(?:titular de la )?(?:director|directora|presidente|presidenta|gerente|"
        r"consejero delegado|"
        r"vicepresident[ea] ejecutiv[oa]|vicegerent[ea]|secretari[oa] general|direccion|"
        r"presidencia|gerencia|subdirector)\b",
        c,
    ) and _ENTIDAD_RE.search(c):  # fmt: skip
        return "directivo_sector_publico"
    return None


_ORGANO_RE = re.compile(
    r"^(?:(?:el|la|los|las)\s+)?(?:vicepresident[ea]\s+\w+\s+y\s+)?"
    r"(?:subsecretari[oa]|secretari[oa]\s+autonómic[oa]|director[a]?\s+general|"
    r"director[a]?|presidente|presidenta|gerente|comisionad[oa])\s*"
    r"(?:de la\s+|del\s+|de\s+|para\s+)?",
    re.I,
)


def organo_de(cargo: str) -> str:
    """Parte del cargo posterior a la categoría ('director general de Salud' -> 'Salud')."""
    return _ORGANO_RE.sub("", cargo.strip(), count=1).strip(" .,") or cargo.strip(" .,")


def _clave_organo(s: str) -> str:
    c = norm(s)
    c = re.sub(
        r"\b(?:conselleria|consellerias|vicepresidencia|presidencia|de|del|la|el|las|los|y|e|i)\b",
        " ",
        c,
    )
    return re.sub(r"\s+", " ", c).strip()


# --------------------------------------------------------------------------- #
# Parsing del texto de un decreto
# --------------------------------------------------------------------------- #
_VERBO_RE = re.compile(
    r"\b(?P<v>cese|ceses|cesa|cesan|cesar|renuncia|nombramiento|nombramientos|nombra|nombran|nombrar|"
    r"designa|designar)\b",
    re.I,
)
_FIN_ITEM_RE = re.compile(
    r"\s*(?:,|\.|;|\s)\s*(?:agradeci|con efectos|a partir|por haber|por (?:renuncia|motivo)|"
    r"a petici|cargo en el que|cargo para el|con derecho|y como suplente|"
    r"y se (?:le|les|la|lo)\b|dándo|dando|en virtud|en calidad|con la|para un|de acuerdo|"
    r"de conformidad)",
    re.I,
)
_FIRMA_RE = re.compile(
    r"^(?:València|Valencia|Alicante|Alacant|Castelló(?: de la Plana)?|Elx|Elche|Benidorm)"
    r"[ ,]+(?:a )?\d{1,2}(?:\s+de|\s+d')\s*[a-zçñ]+(?:\s+de|\s+de[l']?)?\s*\d{4}",
    re.I,
)
_ORDINAL_RE = re.compile(
    r"^(?:(?:Primero|Segundo|Tercero|Cuarto|Quinto|Sexto|Único|Única|Artículo\s+\w+|"
    r"Artículo único|Disposición\s+\w+|DISPOSICIÓN\s+\w+|Primer|Apartado\s+\w+)"
    r"\s*[.:\-–]?\s*)+",
    re.I,
)
_PREFIJO_RE = re.compile(
    r"^[\s,:;\-–•·*]*(?:\d+[.)]\s*|[a-z]\)\s*)?"
    r"(?:(?:a petición (?:propia|del interesad[oa])|por renuncia|por (?:su )?(?:pase|jubilación|"
    r"incompatibilidad|fallecimiento)|por (?:su )?(?:propia )?(?:solicitud|petición)|"
    r"como miembros? del consell)\s*[,:]?\s*)*"
    r"(?:(?:presentada por|de(?:l)?|a|al)\s+)?",
    re.I,
)


def _nombre_valido(n: str) -> bool:
    n = n.strip(" ,.;:-–")
    toks = n.split()
    if not 2 <= len(toks) <= 9 or re.search(r"\d|[,;:]", n):
        return False
    for t in toks:
        if t.lower().strip(".'’") in _PARTICULAS:
            continue
        if not t[0].isupper() and not re.match(r"[A-ZÀ-Ý]", t[0]):
            return False
    return toks[0].lower() not in _PARTICULAS


def _limpiar_cargo(c: str) -> str:
    m = _FIN_ITEM_RE.search(c)
    if m:
        c = c[: m.start()]
    c = re.sub(r"\s+", " ", c).strip(" .,;:-–")
    return re.sub(r"[\s,]+y$", "", c).strip(" .,;:-–")


_HONORIFICO_RE = re.compile(r"^(?:D\.ª|D\.|Dña\.|Dª\.?|don|doña|Sr\.|Sra\.)\s*", re.I)
_A_NOMBRE_RE = re.compile(r",?\s+(?:a|de)\s+(?=(?:D\.|Dña\.|D\.ª|Dª|don|doña)?\s*[A-ZÁÉÍÓÚÑÀÈÒÇ])")
_SEPARA_NOMBRES_RE = re.compile(r"\s+y\s+(?:de\s+|a\s+)?(?=[A-ZÁÉÍÓÚÀÈÒÇÑ])")
_MOTIVO_RE = re.compile(
    r"[,\s]*(?:a petición (?:propia|del interesad[oa])|por renuncia|por (?:su )?"
    r"(?:pase|jubilación|incompatibilidad))[,\s]*",
    re.I,
)
_CARGO_INICIO_I_RE = re.compile(
    r"(?:comisionad|director|directora|subdirector|gerent|presidente|presidenta|"
    r"vicepresident|secretari|subsecretari|titular)",
    re.I,
)


def _nombres(txt: str) -> list[str] | None:
    """Uno o varios nombres válidos ('A B y C D'), o None."""
    txt = _HONORIFICO_RE.sub("", _MOTIVO_RE.sub(" ", txt).strip(" ,.;:-–"))
    partes = _SEPARA_NOMBRES_RE.split(txt)
    if len(partes) > 1 and all(_nombre_valido(_HONORIFICO_RE.sub("", x)) for x in partes):
        return [_HONORIFICO_RE.sub("", x).strip(" ,.;:") for x in partes]
    return [txt] if _nombre_valido(txt) else None


def parse_persona_cargo(resto: str) -> tuple[list[str], str] | None:
    """'Clara Ferrando Estrella como secretaria autonómica de Hacienda' -> ([nombre], cargo).

    Admite también el orden inverso ('directora-gerente de la ATMV a María Martínez',
    ', como presidente de la AVSF, a D. Antonio Esparza', 'como personal directivo de FGV,
    de Vanessa Montañana') y varios nombres con el mismo cargo ('A B y C D, como ...')."""
    r = _PREFIJO_RE.sub("", resto.strip(), count=1)
    r = re.sub(r"^[\s,:;\-–•·*]*(?:\d+[.)]\s*)?", "", r)
    r = re.sub(r"^como\s+", "", r)
    m = _CARGO_INICIO_RE.search(r)
    if not m and _CARGO_INICIO_I_RE.match(r):
        m = _CARGO_INICIO_I_RE.match(r)
    if not m:
        return None
    if m.start() == 0:  # cargo primero, nombre después
        for a in reversed(list(_A_NOMBRE_RE.finditer(r))):
            cola = _FIN_ITEM_RE.split(r[a.end() :], maxsplit=1)[0]
            nombres = _nombres(cola)
            if nombres:
                cargo = _limpiar_cargo(r[: a.start()])
                return (nombres, cargo) if cargo else None
        return None
    nombre = re.sub(r"[\s,]*(?:como|en calidad de|,)?\s*$", "", r[: m.start()]).strip(" ,.;:-–")
    nombre = re.sub(r"[\s,]+como?$", "", nombre).strip(" ,")  # 'com': errata frecuente
    nombres = _nombres(nombre)
    if not nombres:
        return None
    cargo = _limpiar_cargo(r[m.start() :])
    return (nombres, cargo) if cargo else None


def cuerpo_dispositivo(lineas: list[str]) -> tuple[list[str], dt.date | None]:
    """Líneas de la parte dispositiva y fecha de la firma ('València, 25 de julio de 2023')."""
    ini = 0
    for i, ln in enumerate(lineas):
        if re.fullmatch(r"(?:DECRETO|DISPONGO|DISPONE|DISPOSO)\.?", ln.strip()):
            ini = i + 1
            break
    else:
        for i, ln in enumerate(lineas):
            if re.search(r"previa deliberaci[oó]n|a propuesta d", ln, re.I):
                ini = i + 1
                break
    cuerpo: list[str] = []
    firma = None
    for ln in lineas[ini:]:
        if _FIRMA_RE.match(ln):
            firma = fecha_de_texto(ln)
            break
        cuerpo.append(ln)
    return cuerpo, firma


_EFECTO_PROPIO_RE = re.compile(
    r",?\s*con efectos?\s+(?:de(?:l)?|desde el|a partir del?)\s+(?:día\s+)?"
    r"(\d{1,2}\s+de\s+[a-zçñ]+\s+de\s+\d{4}),?",
    re.I,
)


_SEP_LISTA_RE = re.compile(
    r",\s+(?:y\s+)?(?:a\s+|de\s+)?|\s+y\s+(?:a\s+|de\s+)?|;\s*(?:y\s+)?(?:a\s+|de\s+)?"
)


def dividir_items(resto: str) -> list[str]:
    """Parte una frase con varias personas ('A B, directora ..., a C D, director ...') en
    trozos que empiezan en un nombre seguido de su cargo."""
    seps = list(_SEP_LISTA_RE.finditer(resto))
    cortes: list[tuple[int, int]] = []  # (inicio del separador, inicio del trozo)
    for m in seps:
        trozo = resto[m.end() :]
        pc = parse_persona_cargo(trozo)
        if pc and re.match(r"[A-ZÁÉÍÓÚÀÈÒÇÑ]", trozo) and _CARGO_INICIO_RE.search(trozo):
            m2 = _CARGO_INICIO_RE.search(trozo)
            if m2 and m2.start() > 0:  # nombre primero
                cortes.append((m.start(), m.end()))
    if not cortes:
        return [resto]
    out, ini = [], 0
    for sep_ini, trozo_ini in cortes:
        out.append(resto[ini:sep_ini])
        ini = trozo_ini
    out.append(resto[ini:])
    return out


_ENTIDAD_TITULO_RE = re.compile(
    r"personal directivo (?:de|del)\s+(?:la |l')?(?:entidad |entitat )?(.+?)\.?$", re.I
)


def extraer_eventos(cuerpo: list[str]) -> list[dict]:
    """Eventos ``{tipo, nombre, cargo_texto, contexto}`` de la parte dispositiva."""
    eventos: list[dict] = []
    modo: str | None = None
    ctx = ""
    for ln in cuerpo:
        if re.match(r"(?:este|el presente) decreto", ln, re.I):
            modo = None
            continue
        ln = _ORDINAL_RE.sub("", ln).strip()
        if not ln:
            modo = None
            continue
        marcas = list(_VERBO_RE.finditer(ln))
        if marcas:
            for i, m in enumerate(marcas):
                fin = marcas[i + 1].start() if i + 1 < len(marcas) else len(ln)
                tipo = (
                    "cese" if m.group("v").lower().startswith(("ces", "renun")) else "nombramiento"
                )
                modo = tipo
                resto = ln[m.end() : fin]
                ef = _EFECTO_PROPIO_RE.search(resto)
                f_prop = None
                if ef:
                    f_prop = fecha_de_texto(ef.group(1))
                    resto = resto[: ef.start()] + " " + resto[ef.end() :]
                # 'Cese de X como Y y nombramiento de ...': recorta el 'y' final
                resto = re.sub(r"\s+y\s*$", "", resto)
                for trozo in dividir_items(resto):
                    pc = parse_persona_cargo(trozo)
                    if pc:
                        for n in pc[0]:
                            eventos.append(
                                {
                                    "tipo": tipo,
                                    "nombre": n,
                                    "cargo_texto": pc[1],
                                    "contexto": ctx,
                                    "efecto_propio": f_prop,
                                }
                            )
            continue
        if modo:
            pc = parse_persona_cargo(ln)
            if pc:
                for n in pc[0]:
                    eventos.append(
                        {"tipo": modo, "nombre": n, "cargo_texto": pc[1], "contexto": ctx}
                    )
            elif (
                len(ln) < 200
                and re.match(r"[A-ZÁÉÍÓÚÀÈÒÇÑ]", ln)
                and not ln.endswith((".", ":", ";"))
                and not re.search(r"\d| como |^(?:Y|Se|El|La|Los|Las) ", ln)
                and not _CARGO_INICIO_RE.search(ln[: max(0, len(ln) - 1)])
            ):
                ctx = ln  # rótulo de conselleria/entidad que agrupa los cargos siguientes
    return eventos


def fecha_efecto(
    cuerpo: list[str], tipo: str, f_dogv: dt.date | None, f_decreto: dt.date | None
) -> tuple[dt.date | None, str]:
    """Fecha de efectos del acto según la cláusula del decreto -> (fecha, origen)."""
    txt = " ".join(cuerpo)
    frases = [
        f
        for f in re.split(r"(?<=[.;])\s+", txt)
        if re.search(r"efectos?|producir[aá]|surtir[aá]", f, re.I)
    ]
    # Una misma frase puede distinguir ceses y nombramientos ("..., y desde el día siguiente...")
    clausulas = [
        c
        for f in frases
        for c in re.split(r",?\s+y,?\s+(?=desde|respecto|en cuanto|con efectos)", f)
    ]
    esp = [c for c in clausulas if re.search(r"\bces(?:an|a|e|es|ados?)\b", c, re.I)]
    nom = [c for c in clausulas if re.search(r"nombr|siguiente", c, re.I) and c not in esp]
    cand = (esp if tipo == "cese" else nom) or clausulas
    for f in cand:
        d = fecha_de_texto(f)
        if d:
            return d, "decreto"
        if re.search(r"d[ií]a siguiente", f, re.I) and f_dogv:
            return f_dogv + dt.timedelta(days=1), "decreto"
        if re.search(r"d[ií]a de (?:su )?(?:la )?(?:publicaci|aprobaci|adopci)", f, re.I):
            ref = f_decreto if re.search(r"aprobaci|adopci", f, re.I) else f_dogv
            if ref:
                return ref, "decreto"
        if re.search(r"mismo d[ií]a", f, re.I) and f_dogv:
            return f_dogv, "decreto"
    if tipo == "nombramiento" and f_dogv:
        return f_dogv + dt.timedelta(days=1), "inferido"
    return (f_dogv or f_decreto), "inferido"


def numero_decreto(titulo: str) -> str | None:
    m = re.search(r"DECRETO\s+(\d+/\d{4})", titulo, re.I)
    return m.group(1) if m else None


def parsear_decreto(meta: dict, texto: str) -> list[dict]:
    """Registros de nombramiento/cese de un decreto (sólo altos cargos clasificables)."""
    lineas = lineas_de_html(texto)
    cuerpo, firma = cuerpo_dispositivo(lineas)
    f_dogv = _fecha(meta.get("fecha_publicacion"))
    f_dec = _fecha(meta.get("fecha_disposicion")) or firma or fecha_de_texto(meta.get("titulo", ""))
    out = []
    for e in extraer_eventos(cuerpo):
        cat = clasificar_cargo(e["cargo_texto"], meta.get("titulo", ""))
        if not cat:
            continue
        f_ef, origen = fecha_efecto(cuerpo, e["tipo"], f_dogv, f_dec)
        if e.get("efecto_propio"):
            f_ef, origen = e["efecto_propio"], "decreto"
        ctx = e["contexto"]
        if cat == "directivo_sector_publico" and not ctx:
            m_ent = _ENTIDAD_TITULO_RE.search(meta.get("titulo", "").strip())
            ctx = m_ent.group(1).strip(" .") if m_ent else ""
        out.append(
            {
                "persona": _nombre_canonico(e["nombre"]),
                "tipo": e["tipo"],
                "cargo_texto": e["cargo_texto"],
                "categoria": cat,
                "categoria_retributiva": CATEGORIA_RETRIBUTIVA.get(cat),
                "organo": organo_de(e["cargo_texto"]),
                "contexto": ctx or None,
                "fecha_decreto": f_dec.isoformat() if f_dec else None,
                "fecha_dogv": f_dogv.isoformat() if f_dogv else None,
                "fecha_efecto": f_ef.isoformat() if f_ef else None,
                "fecha_efecto_origen": origen,
                "numero_decreto": numero_decreto(meta.get("titulo", "")),
                "signatura": meta.get("signatura"),
                "numero_dogv": meta.get("numero_dogv"),
                "url": meta.get("url"),
                "titulo": meta.get("titulo"),
                "fuente": "DOGV",
            }
        )
    vistos: set[tuple] = set()
    unicos = []
    for r in out:  # el mismo acto repetido (p. ej. versión bilingüe) en los cargos únicos
        k = (persona_id(r["persona"]), r["tipo"], r["categoria"])
        if r["categoria"] in ("presidente", "vicepresidente", "conseller"):
            if k in vistos:
                continue
            vistos.add(k)
        unicos.append(r)
    return unicos


def _nombre_canonico(n: str) -> str:
    return re.sub(r"\s+", " ", n).strip(" ,.;:")


def _fecha(s) -> dt.date | None:
    if isinstance(s, dt.date):
        return s
    if not s:
        return None
    try:
        return dt.date.fromisoformat(str(s)[:10])
    except ValueError:
        return None


# --------------------------------------------------------------------------- #
# Presidente de la Generalitat (Real Decreto, BOE)
# --------------------------------------------------------------------------- #
# Los decretos de Presidencia se publican en el BOE. El histórico contiene los actos
# revisados, no un calendario de futuras consultas.
_BOE_NOMBRA_RE = re.compile(
    r"^Real Decreto (\d+/\d{4}), de (\d{1,2} de \w+), por el que se nombra President[ae]? de la "
    r"Generalitat Valenciana a (?:don |doña )?(.+?)\.?$"
)
_BOE_CESE_RE = re.compile(
    r"^Real Decreto (\d+/\d{4}), de (\d{1,2} de \w+), por el que se (?:declara|dispone) el cese de "
    r"(?:don |doña )?(.+?) como President[ae]? de la Generalitat Valenciana\.?$"
)


def _items_boe(obj):
    if isinstance(obj, dict):
        if "titulo" in obj and "identificador" in obj:
            yield obj
        for v in obj.values():
            yield from _items_boe(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from _items_boe(v)


def actos_boe(cuerpo: bytes, fecha: dt.date) -> list[dict]:
    """Lee el sumario completo. Un cambio de estructura no significa cero actos."""
    datos = json.loads(cuerpo)
    sumario = datos["data"]["sumario"]
    meta = sumario["metadatos"]
    if (
        str(datos["status"]["code"]) != "200"
        or meta["publicacion"] != "BOE"
        or meta["fecha_publicacion"] != fecha.strftime("%Y%m%d")
    ):
        raise ValueError("Sumario del BOE de otro día o boletín")
    items = list(_items_boe(sumario["diario"]))
    if not items:
        raise ValueError("Sumario del BOE sin disposiciones")
    out = []
    for it in items:
        t = " ".join(it["titulo"].split())
        for rx, tipo in ((_BOE_NOMBRA_RE, "nombramiento"), (_BOE_CESE_RE, "cese")):
            m = rx.match(t)
            if not m:
                continue
            num, dia_mes, nombre = m.groups()
            # Un real decreto de diciembre puede publicarse en enero.
            f_dec = fecha_de_texto(f"{dia_mes} de {num.split('/')[1]}")
            ref = it["identificador"]
            url = f"https://www.boe.es/diario_boe/txt.php?id={ref}"
            if (
                not f_dec
                or f_dec > fecha
                or not re.fullmatch(rf"BOE-A-{fecha.year}-\d+", ref)
                or it["url_html"] != url
            ):
                raise ValueError("Revisar fecha, identificador o enlace del real decreto")
            out.append(
                {
                    "persona": nombre.strip(),
                    "tipo": tipo,
                    "cargo_texto": "Presidente de la Generalitat",
                    "categoria": "presidente",
                    "categoria_retributiva": "presidente",
                    "organo": "Generalitat",
                    "contexto": None,
                    "fecha_decreto": f_dec.isoformat(),
                    "fecha_dogv": None,
                    "fecha_efecto": fecha.isoformat(),
                    "fecha_efecto_origen": "inferido",
                    "numero_decreto": f"RD {num}",
                    "signatura": ref,
                    "numero_dogv": None,
                    "url": url,
                    "titulo": t,
                    "fuente": "BOE",
                }
            )
            break
        else:
            if re.search(
                r"^Real Decreto \d+/\d{4}, .*(?:nombra|ces[ea]).*\bPresident[ae]? de la "
                r"Generalitat Valenciana\b",
                t,
                re.I,
            ):
                raise ValueError("Hay un decreto de Presidencia con un título nuevo")
    return out


def presidentes_boe(*, red=True, desde=DESDE_DEFECTO, hasta=None) -> list[dict]:
    """Respeta el intervalo y permite derivar en local sin abrir una sesión de red."""
    from ingest import presidencia
    from ingest.publicos import RAW, Descargas

    hasta = min(hasta or dt.date.today(), dt.date.today())
    if red:
        d = Descargas(hoy=hasta)
        try:
            rutas = presidencia.archivos(d)
        finally:
            d.sesion.close()
    else:
        rutas = sorted(RAW.glob(presidencia.PATRON))
    registros = {r["signatura"]: r for r in presidencia.historico()}
    if rutas:
        filas, _ = presidencia.leer(rutas)
        registros.update({r["signatura"]: r for r in filas})
    return [
        {k: v for k, v in r.items() if k != "persona_id"}
        for r in registros.values()
        if desde <= dt.date.fromisoformat(r["fecha_efecto"]) <= hasta
    ]


# --------------------------------------------------------------------------- #
# Periodos
# --------------------------------------------------------------------------- #
_PART_ID = {
    "de",
    "del",
    "la",
    "las",
    "los",
    "el",
    "i",
    "y",
    "van",
    "von",
    "da",
    "di",
    "dels",
    "d",
    "l",
}


_TITULO_GOBIERNO_RE = re.compile(r"personas titulares de las vicepresidencias", re.I)


def _apellidos(nombre: str) -> tuple[str, list[str]]:
    """(dos últimos apellidos, nombres de pila) normalizados y sin partículas."""
    toks = [t for t in norm(nombre).split() if t not in _PART_ID]
    return " ".join(toks[-2:]), toks[:-2]


def persona_id(nombre: str) -> str:
    """Clave de persona por los dos últimos apellidos (sin acentos ni partículas).

    Agrupa variantes de grafía y de orden del nombre de pila ('Marian Cano García' / 'María
    Ángela Cano García', 'Vicente José' / 'José Vicente Barrera Simó', 'M.ª José'). Dos personas
    con los mismos apellidos (hermanos) se separan con :func:`construir_ids`."""
    return _apellidos(nombre)[0]


def _nombres_compatibles(a: list[str], b: list[str]) -> bool:
    """¿Pueden ser la misma persona? Comparten algún nombre de pila (o su comienzo)."""
    if not a or not b:
        return True
    for x in a:
        for y in b:
            n = min(len(x), len(y), 4)
            if x == y or (n >= 1 and x[:n] == y[:n] and (n >= 4 or min(len(x), len(y)) == 1)):
                return True
    return False


def construir_ids(nombres) -> dict[str, str]:
    """Identificador estable por nombre: apellidos, más sufijo si hay homónimos de apellidos."""
    grupos: dict[str, list[tuple[str, list[str]]]] = defaultdict(list)  # apellidos -> clusters
    ids: dict[str, str] = {}
    for nombre in sorted(set(nombres)):
        ap, pila = _apellidos(nombre)
        for cid, pila_c in grupos[ap]:
            if _nombres_compatibles(pila, pila_c):
                ids[nombre] = cid
                pila_c.extend(x for x in pila if x not in pila_c)
                break
        else:
            cid = ap if not grupos[ap] else f"{ap} #{pila[0] if pila else len(grupos[ap])}"
            grupos[ap].append((cid, list(pila)))
            ids[nombre] = cid
    return ids


def derivar_periodos(regs: list[dict]) -> list[dict]:
    """(persona, cargo, desde, hasta) a partir de los actos ordenados por fecha de efecto.

    Reglas:
    * un cese cierra el periodo abierto de la persona (el de igual cargo si hay varios);
    * un nombramiento a otro cargo de la Administración cierra los periodos abiertos de la
      misma persona el día anterior (``cierre='reasignacion'``: reestructuraciones);
    * el decreto del president que nombra a todo el Consell ("por el que nombra a las personas
      titulares de las vicepresidencias y de las consellerias": 2019 y 2023) cierra los periodos
      abiertos de conseller/vicepresidente de quien no repite (``cierre='cambio_gobierno'``);
      las remodelaciones parciales (2022, 2024, 2025) traen sus ceses explícitos;
    * un cese sin nombramiento previo en el rango da un periodo con ``desde`` vacío.
    """
    regs = sorted(
        regs, key=lambda r: (r["fecha_efecto"] or "", r["tipo"] != "cese", r["signatura"] or "")
    )
    ids = construir_ids(r["persona"] for r in regs)
    abiertos: dict[str, list[dict]] = defaultdict(list)
    periodos: list[dict] = []

    def cerrar(p: dict, hasta: dt.date | None, cierre: str, r: dict | None):
        p["hasta"] = hasta.isoformat() if hasta else None
        p["cierre"] = cierre
        if r:
            p["decreto_cese"] = r["numero_decreto"]
            p["signatura_cese"] = r["signatura"]
            p["url_cese"] = r["url"]

    # decretos que nombran un gobierno/remodelación completa
    por_decreto: dict[str, list[dict]] = defaultdict(list)
    for r in regs:
        if r["tipo"] == "nombramiento" and r["categoria"] in ("conseller", "vicepresidente"):
            por_decreto[r["signatura"]].append(r)
    decretos_gobierno = {
        s
        for s, rs in por_decreto.items()
        if len(rs) >= 5 and _TITULO_GOBIERNO_RE.search(rs[0]["titulo"] or "")
    }
    procesados: set[str] = set()

    for r in regs:
        pid = ids[r["persona"]]
        f_ef = _fecha(r["fecha_efecto"])
        if r["tipo"] == "nombramiento":
            sig = r["signatura"]
            if sig in decretos_gobierno and sig not in procesados:
                procesados.add(sig)
                nuevos = {ids[x["persona"]] for x in por_decreto[sig]}
                for otro, lista in abiertos.items():
                    for p in list(lista):
                        if p["categoria"] in ("conseller", "vicepresidente") and otro not in nuevos:
                            cerrar(p, (f_ef - dt.timedelta(days=1)) if f_ef else None,
                                   "cambio_gobierno", r)  # fmt: skip
                            lista.remove(p)
            if any(
                p["signatura_nombramiento"] == sig and p["categoria"] == r["categoria"]
                for p in abiertos[pid]
            ):
                continue  # el mismo decreto repite a la persona (p. ej. cargo y portavocía)
            for p in list(abiertos[pid]):
                misma_admin = (
                    r["categoria"] in CATEGORIAS_ADMIN and p["categoria"] in CATEGORIAS_ADMIN
                )
                mismo = p["categoria"] == r["categoria"] and _clave_organo(
                    p["organo"]
                ) == _clave_organo(r["organo"])
                if misma_admin or mismo:
                    cerrar(p, (f_ef - dt.timedelta(days=1)) if f_ef else None, "reasignacion", r)
                    abiertos[pid].remove(p)
            p = {
                "persona": r["persona"],
                "persona_id": pid,
                "cargo_texto": r["cargo_texto"],
                "categoria": r["categoria"],
                "categoria_retributiva": r["categoria_retributiva"],
                "organo": r["organo"],
                "contexto": r["contexto"],
                "desde": r["fecha_efecto"],
                "hasta": None,
                "cierre": "abierto",
                "decreto_nombramiento": r["numero_decreto"],
                "signatura_nombramiento": r["signatura"],
                "url_nombramiento": r["url"],
            }
            abiertos[pid].append(p)
            periodos.append(p)
        else:
            lista = abiertos[pid]
            cand = None
            if not lista:
                # Erratas del DOGV en apellidos ('Aparacio' / 'Aparicio'): mismo cargo y órgano,
                # apellidos casi idénticos
                for otro_pid, otras in abiertos.items():
                    for p in otras:
                        if (
                            p["categoria"] == r["categoria"]
                            and _clave_organo(p["organo"]) == _clave_organo(r["organo"])
                            and difflib.SequenceMatcher(None, otro_pid, pid).ratio() >= 0.85
                        ):
                            lista = [p]
                            break
                    if lista:
                        break
            if lista:
                igual = [
                    p
                    for p in lista
                    if p["categoria"] == r["categoria"]
                    and _clave_organo(p["organo"]) == _clave_organo(r["organo"])
                ]
                cat = [p for p in lista if p["categoria"] == r["categoria"]]
                cand = (igual or cat or lista)[0] if (igual or cat or len(lista) == 1) else None
            if cand:
                cerrar(cand, f_ef, "cese", r)
                for otras in abiertos.values():
                    if cand in otras:
                        otras.remove(cand)
            else:
                p = {
                    "persona": r["persona"],
                    "persona_id": pid,
                    "cargo_texto": r["cargo_texto"],
                    "categoria": r["categoria"],
                    "categoria_retributiva": r["categoria_retributiva"],
                    "organo": r["organo"],
                    "contexto": r["contexto"],
                    "desde": None,
                    "hasta": None,
                    "cierre": "cese",
                    "decreto_nombramiento": None,
                    "signatura_nombramiento": None,
                    "url_nombramiento": None,
                }
                cerrar(p, f_ef, "cese", r)
                periodos.append(p)
    periodos.sort(key=lambda p: (p["desde"] or "0000", p["persona_id"]))
    return periodos


# --------------------------------------------------------------------------- #
# Retribuciones (Leyes de Presupuestos)
# --------------------------------------------------------------------------- #
_IMPORTE = r"(\d{1,3}(?:\.\d{3})*,\d{2})"
_FILAS_NIVEL1 = (
    ("presidente", r"Presidenta? o president[e]? de la Generalitat\s+"),
    ("vicepresidente", r"Vicepresidenta o vicepresidente\s+"),
    ("conseller", r"Consellera o conseller\s+"),
    ("secretario_autonomico", r"Secretaria autonómica o secretario autonómico\s+"),
)
_FILAS_NIVEL2 = (
    ("subsecretario", r"Subsecretario o subsecretaria\s+"),
    ("director_general", r"Director o directora general\s+"),
)


def _eur(s: str) -> float:
    return float(s.replace(".", "").replace(",", "."))


def parsear_retribuciones(
    texto_ley: str, ejercicio: int, ley: str, articulo: str, url: str, signatura: str
) -> list[dict]:
    """Filas ``categoria`` de la tabla de retribuciones del artículo de altos cargos."""
    t = re.sub(r"(?:&nbsp;|\s)+", " ", htmllib.unescape(_TAG_RE.sub(" ", texto_ley)))
    i = t.find("Retribuciones de las personas que ocupen puestos de altos cargos")
    if i < 0:
        return []
    # El artículo aparece también en el índice; se toma la última aparición con tabla
    pos = [m.start() for m in re.finditer(r"Retribuciones de las personas que ocupen puestos", t)]
    buenas = [p for p in pos if "consellera o conseller" in t[p : p + 4000].lower()]
    if not buenas:
        return []
    t = t[max(buenas) :][:6000]
    base = {
        "ejercicio": ejercicio,
        "fuente": f"{ley}, de presupuestos de la Generalitat para el ejercicio {ejercicio}",
        "articulo": articulo,
        "signatura": signatura,
        "url": url,
        "derivado": False,
    }
    out = []
    for cat, patron in _FILAS_NIVEL1:
        m = re.search(patron + _IMPORTE, t, re.I)
        if m:
            v = _eur(m.group(1))
            out.append(
                base
                | {
                    "categoria": cat,
                    "retribucion_anual": v,
                    "retribucion_anual_con_extras": v,
                    "sueldo_base": None,
                    "complemento_destino": None,
                    "complemento_especifico": None,
                    "pagas_extra": 0,
                }
            )
    for cat, patron in _FILAS_NIVEL2:
        m = re.search(patron + _IMPORTE + r"\s+" + _IMPORTE + r"\s+" + _IMPORTE, t, re.I)
        if m:
            sb, cd, ce = (_eur(g) for g in m.groups())
            out.append(
                base
                | {
                    "categoria": cat,
                    "retribucion_anual": round(sb + cd + ce, 2),
                    # dos pagas extra de una mensualidad de sueldo base (sb / 12) cada una
                    "retribucion_anual_con_extras": round(sb + cd + ce + 2 * sb / 12, 2),
                    "sueldo_base": sb,
                    "complemento_destino": cd,
                    "complemento_especifico": ce,
                    "pagas_extra": 2,
                }
            )
    return out


def completar_retribuciones(filas: list[dict]) -> list[dict]:
    """Ejercicios sin tabla de subsecretarios/directores generales en la ley.

    La Ley 8/2023 (ejercicio 2024) no repite esa tabla; la Ley 6/2025 (ejercicio 2025) dice que
    las retribuciones de 2025 "no experimentarán incremento respecto de las vigentes a 31 de
    diciembre de 2024", de modo que los importes de 2025 son los vigentes en 2024. Se añade esa
    fila marcada ``derivado=True``."""
    tiene = {(f["ejercicio"], f["categoria"]) for f in filas}
    por = {(f["ejercicio"], f["categoria"]): f for f in filas}
    extra = []
    for cat in ("subsecretario", "director_general"):
        if (2024, cat) not in tiene and (2025, cat) in por:
            f = dict(por[(2025, cat)])
            f |= {
                "ejercicio": 2024,
                "derivado": True,
                "fuente": por[(2025, cat)]["fuente"]
                + " (art. 33.2: sin incremento respecto de las vigentes a 31/12/2024)",
            }
            extra.append(f)
    return filas + extra


# --------------------------------------------------------------------------- #
# Descarga (DOGV)
# --------------------------------------------------------------------------- #
# Títulos de decretos que pueden contener nombramientos o ceses de altos cargos.
TITULO_RE = re.compile(
    r"nombra|nomena|\bces[eaoa]|cesa[n]?\b|nombramiento|designa|dispon\w*\s+el\s+cese|"
    r"cessament|renuncia",
    re.I,
)


def _leer_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]


def _escribir_jsonl(path: Path, filas: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        for x in filas:
            f.write(json.dumps(x, ensure_ascii=False) + "\n")


def _meses(desde: dt.date, hasta: dt.date):
    a = dt.date(desde.year, desde.month, 1)
    while a <= hasta:
        sig = dt.date(a.year + (a.month == 12), a.month % 12 + 1, 1)
        yield max(a, desde), min(sig - dt.timedelta(days=1), hasta)
        a = sig


def indexar_decretos(desde: dt.date, hasta: dt.date) -> list[dict]:
    """Decretos publicados entre ``desde`` y ``hasta`` cuyo título sugiere nombramiento/cese.
    Reanudable: los meses ya cerrados (anteriores al mes actual) se guardan en ``indice.jsonl``."""
    from legal import dogv

    ruta = OUT_DIR / "indice.jsonl"
    previo = _leer_jsonl(ruta)
    hechos = {x["mes"] for x in previo if x.get("_mes_completo")}
    filas = [x for x in previo if not x.get("_mes_completo")]
    hoy = dt.date.today()
    for a, b in _meses(desde, hasta):
        mes = a.strftime("%Y-%m")
        if mes in hechos:
            continue
        res = dogv.buscar(a, b, ("decreto",), "")
        time.sleep(PAUSA_S)
        sel = [x for x in res if TITULO_RE.search(x["titulo"])]
        filas = [x for x in filas if x.get("mes") != mes] + [dict(x, mes=mes) for x in sel]
        if (a.day == 1 and b >= (dt.date(a.year + (a.month == 12), a.month % 12 + 1, 1)
                                 - dt.timedelta(days=1))) and b < hoy:  # fmt: skip
            filas.append({"mes": mes, "_mes_completo": True})
        _escribir_jsonl(ruta, filas)
        print(f"  índice {mes}: {len(sel)} decretos candidatos", flush=True)
    return [x for x in filas if not x.get("_mes_completo")]


def texto_decreto(meta: dict, *, red: bool = True) -> str | None:
    """Texto HTML del decreto, desde ``textos/`` o (si ``red``) del DOGV con pausa de cortesía."""
    from legal import dogv

    ruta = TEXTOS_DIR / (meta["signatura"].replace("/", "_") + ".json")
    if ruta.exists():
        return json.loads(ruta.read_text(encoding="utf-8")).get("texto")
    if not red:
        return None
    d = dogv.disposicion(meta["id_interno"])
    time.sleep(PAUSA_S)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_text(
        json.dumps(
            {"signatura": meta["signatura"], "texto": d.get("texto", "")}, ensure_ascii=False
        ),
        encoding="utf-8",
    )
    return d.get("texto")


def ley_presupuestaria(titulo):
    """La publicación de una ley en diciembre puede corresponder al ejercicio siguiente."""
    m = re.fullmatch(
        r"Ley (\d+/\d{4})[.,]? de (\d{1,2} de [a-z]+)(?: de \d{4})?,? "
        r"de presupuestos de la Generalitat para el ejercicio (\d{4})\.?",
        " ".join(titulo.split()),
        re.I,
    )
    if not m:
        raise ValueError("Título inesperado de la ley de presupuestos del DOGV")
    return int(m[3]), f"Ley {m[1]}, de {m[2].lower()}"


def descargar_leyes(d):
    from legal import dogv

    leyes = dogv.buscar(
        dt.date(DESDE_DEFECTO.year - 1, 1, 1),
        d.hoy,
        tipos=("ley",),
        texto="presupuestos de la Generalitat",
    )
    rutas = {}
    for fila in leyes:
        titulo = fila["titulo"]
        if not re.match(
            r"^ley \d+/\d{4}.*?\bde presupuestos de la Generalitat para el ejercicio\b",
            titulo,
            re.I,
        ):
            continue
        ejercicio, _ = ley_presupuestaria(titulo)
        if ejercicio < DESDE_DEFECTO.year:
            continue
        if ejercicio in rutas:
            raise ValueError("Dos leyes de presupuestos distintas para el mismo ejercicio")
        codigo = int(fila["id_interno"])
        ruta = d.archivo(
            f"ley-retribuciones-{codigo}.json",
            f"{dogv.API}/disposicion/{codigo}?lang={dogv.LANG}",
            dias=30,
        )
        doc = json.loads(ruta.read_bytes())
        if (
            doc["id"] != codigo
            or doc["codigoInsercion"] != fila["signatura"]
            or ley_presupuestaria(doc["titulo"]) != ley_presupuestaria(titulo)
        ):
            raise ValueError("El texto del DOGV no corresponde a la ley buscada")
        rutas[ejercicio] = ruta
    if not rutas:
        raise ValueError("No se localizaron leyes presupuestarias en el DOGV")
    return list(rutas.values())


def tabla_ley(doc):
    from legal import dogv

    ejercicio, ley = ley_presupuestaria(doc["titulo"])
    sig = doc["codigoInsercion"]
    texto = doc["texto"]
    plano = norm(htmllib.unescape(_TAG_RE.sub(" ", texto)))
    articulos = list(
        re.finditer(
            r"articulo (\d+) retribuciones de las personas que ocupen puestos de altos cargos\b",
            plano,
        )
    )
    if not articulos or len({m[1] for m in articulos}) != 1:
        raise ValueError("No se ha identificado un artículo único de altos cargos")
    articulo = "art. " + articulos[-1][1]
    # El propio artículo cita a otros, por ejemplo «en el artículo 31.1».
    # Exigir un nuevo encabezado de retribuciones, no una referencia interior.
    cuerpo = re.split(r"\barticulo \d+ retribuciones ", plano[articulos[-1].end() :], maxsplit=1)[0]
    filas = parsear_retribuciones(texto, ejercicio, ley, articulo, dogv.url_oficial(sig), sig)
    if (
        not re.fullmatch(r"\d{4}/\d+", sig)
        or len(filas) != (4 if sig == "2023/13194" else 6)
        or "doce mensualidades sin derecho a pagas extraordinarias" not in cuerpo
        or (
            len(filas) == 6
            and (
                "las pagas extraordinarias seran dos al ano" not in cuerpo
                or "una mensualidad del sueldo base" not in cuerpo
            )
        )
    ):
        raise ValueError("Revisar el régimen retributivo de altos cargos del DOGV")
    return filas


def retribuciones_leyes(rutas):
    leyes = {}
    for ruta in rutas:
        doc = json.loads(ruta.read_bytes())
        if ruta.name != f"ley-retribuciones-{doc['id']}.json":
            raise ValueError("Texto de la ley de presupuestos equivocado")
        filas = tabla_ley(doc)
        ejercicio = filas[0]["ejercicio"]
        if ejercicio in leyes:
            raise ValueError("Ejercicio presupuestario repetido")
        leyes[ejercicio] = filas
    return completar_retribuciones([f for ej in sorted(leyes) for f in leyes[ej]])


def recopilar_retribuciones(*, red: bool = True) -> list[dict]:
    from ingest.publicos import RAW, Descargas

    if red:
        d = Descargas()
        try:
            return retribuciones_leyes(descargar_leyes(d))
        finally:
            d.sesion.close()
    if rutas := list(RAW.glob("ley-retribuciones-*.json")):
        return retribuciones_leyes(rutas)

    # La caché anterior solo guardaba el texto, sin título ni número de ley.
    semilla = http.ROOT / "data/semillas/altos_cargos/retribuciones.jsonl"
    leyes = {r["signatura"]: r for r in _leer_jsonl(semilla) if not r["derivado"]}
    filas = []
    for sig, r in leyes.items():
        ruta = TEXTOS_DIR / ("ley_" + sig.replace("/", "_") + ".json")
        if ruta.exists():
            texto = json.loads(ruta.read_bytes())["texto"]
            ley = r["fuente"].split(", de presupuestos")[0]
            filas += parsear_retribuciones(texto, r["ejercicio"], ley, r["articulo"], r["url"], sig)
    return completar_retribuciones(filas)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--desde", type=dt.date.fromisoformat, default=DESDE_DEFECTO)
    ap.add_argument("--hasta", type=dt.date.fromisoformat, default=dt.date.today())
    ap.add_argument("--solo-derivar", action="store_true", help="no usa la red")
    a = ap.parse_args(argv)

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    if a.solo_derivar:
        indice = [x for x in _leer_jsonl(OUT_DIR / "indice.jsonl") if not x.get("_mes_completo")]
    else:
        print("Indexando decretos de nombramiento/cese en el DOGV...")
        indice = indexar_decretos(a.desde, a.hasta)
    indice = [
        x
        for x in indice
        if a.desde.isoformat() <= (x["fecha_publicacion"] or "") <= a.hasta.isoformat()
    ]
    print(f"{len(indice)} decretos candidatos; descargando textos pendientes...")
    regs: list[dict] = []
    sin_texto = 0
    for i, meta in enumerate(sorted(indice, key=lambda x: x["fecha_publicacion"]), 1):
        txt = texto_decreto(meta, red=not a.solo_derivar)
        if txt is None:
            sin_texto += 1
            continue
        regs += parsear_decreto(meta, txt)
        if i % 100 == 0:
            print(f"  {i}/{len(indice)}", flush=True)
    regs += presidentes_boe(red=not a.solo_derivar, desde=a.desde, hasta=a.hasta)
    ids = construir_ids(r["persona"] for r in regs)
    for r in regs:
        r["persona_id"] = ids[r["persona"]]
    regs.sort(key=lambda r: (r["fecha_efecto"] or "", r["signatura"] or "", r["persona"]))
    periodos = derivar_periodos(regs)
    retrib = recopilar_retribuciones(red=not a.solo_derivar)
    _escribir_jsonl(OUT_DIR / "nombramientos.jsonl", regs)
    _escribir_jsonl(OUT_DIR / "periodos.jsonl", periodos)
    _escribir_jsonl(OUT_DIR / "retribuciones.jsonl", retrib)
    print(
        f"nombramientos.jsonl: {len(regs)} actos "
        f"({sum(r['tipo'] == 'nombramiento' for r in regs)} nombramientos, "
        f"{sum(r['tipo'] == 'cese' for r in regs)} ceses, "
        f"{len({persona_id(r['persona']) for r in regs})} personas); "
        f"periodos.jsonl: {len(periodos)}; retribuciones.jsonl: {len(retrib)}; "
        f"sin texto: {sin_texto}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
